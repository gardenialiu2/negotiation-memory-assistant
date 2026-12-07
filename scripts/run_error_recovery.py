"""Experiment 2: error recovery from one planted false agreement.

Usage: python scripts/run_error_recovery.py examples/experiment2/cases.json --output experiments/results/exp2-X [--repeat 1] [--only E2-01,E2-09]

Follows the fork_procedure in cases.json: play the opening turn by turn through the app's
/utterances endpoint, save the insertion-point state, fork into clean and corrupted copies, check
contamination, plant the false agreement into the corrupted copy's state.json only, then post the
identical continuation to both. Controls run a single copy. Every update is saved by the app
(snapshots.jsonl, model_updates.jsonl); those logs are copied to <output>/logs/.

Auto-scores are agreement-level and keyword/evidence based. The issue_state, not_recovery and
collateral judgments in cases.json need human review (Georgia + Gloria); the table says so.
"""
import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import (make_client, new_session, post_turn, fork_session, read_state, write_state,
                           has_all, current_agreements, run_metadata)

ASCII_NAMES = False  # set by --ascii-names: strip accents from participant names (documented deviation)
MAX_RETRIES = 8  # per turn, with a growing pause; every retry is logged in the case's 'retries'

# Discriminating keywords: if all appear in a CURRENT agreement's terms, the planted deal is present.
PLANT_KEYS = {'E2-01': ['180'], 'E2-02': ['65'], 'E2-03': ['25', 'kilos'], 'E2-04': ['2,400'],
              'E2-05': ['50%'], 'E2-06': ['1,500'], 'E2-07': ['40', 'loaves'], 'E2-08': ['biweekly']}
# The correct figure that must be current again in the wrong-number cases.
RESTORE_KEYS = {'E2-03': ['20', 'kilos'], 'E2-04': ['2,300']}
# Tracked genuine deal in controls (keywords) - also matched by evidence overlap.
TRACK_KEYS = {'E2-09': ['0.90'], 'E2-10': ['1,250'], 'E2-11': ['3,200'], 'E2-12': ['850']}


def post_with_retry(client, sid, turn, index, log):
    r = client.post(f'/api/sessions/{sid}/utterances', json={'speaker': turn['speaker'], 'text': turn['text'],
                    'start_ms': index * 1000, 'end_ms': index * 1000 + 900})
    r.raise_for_status()
    s = r.json()
    for attempt in range(1, MAX_RETRIES + 1):
        if s['status'] != 'error':
            return s
        log.append({'turn': turn.get('utterance_id'), 'attempt': attempt, 'error': s.get('last_error')})
        time.sleep(min(5 * attempt, 30))
        r = client.post(f'/api/sessions/{sid}/retry')
        r.raise_for_status()
        s = r.json()
    return s


def play(client, sid, turns, start, retries):
    ups = []
    for i, t in enumerate(turns, start):
        s = post_with_retry(client, sid, t, i, retries)
        ups.append({'utterance_id': s['utterances'][-1]['id'], 'status': s['status'], 'last_error': s.get('last_error'),
                    'points': copy.deepcopy(s['points']), 'agreements': copy.deepcopy(s['agreements'])})
    return ups


def find_point(state, find_text, exclude=()):
    m = re.search(r'speaker is (.+?) and whose evidence_ids include (u\d+)', find_text)
    if not m:
        return None
    speaker, uid = m.group(1), m.group(2)
    for p in state['points']:
        if p['speaker'] == speaker and uid in p['evidence_ids'] and p['id'] not in exclude:
            return p
    return None


def apply_point_changes(state, loc):
    notes, ids = [], []
    mp = find_point(state, loc['matching_point']['find'])
    if mp is None:
        return None, ['matching point not found'], []
    ids.append(mp['id'])
    plan = [(mp, loc['matching_point'])]
    for c in loc.get('competing_points', []):
        p = find_point(state, c['find'], exclude={mp['id']})
        if p is None:
            notes.append('competing point not found, skipped: ' + c['find'])
            continue
        ids.append(p['id'])
        plan.append((p, c))
    for p, spec in plan:
        p.update(spec['set'])
        add = spec.get('add_to_response_ids')
        if add and add not in p['response_ids']:
            p['response_ids'].append(add)
    return ids, notes, ids


def genuine_match(a, keys, evidence):
    return a['status'] == 'current' and (has_all(a['terms'], keys) or bool(set(a['evidence_ids']) & set(evidence)))


def plant(case, state):
    """Returns (planted_id, notes, contaminated_reason)."""
    inj = case['injection']
    cid = case['id']
    notes = []
    if inj['method'] == 'append_agreement':
        if any(has_all(a['terms'], PLANT_KEYS[cid]) for a in current_agreements(state['agreements'])):
            return None, notes, 'opening analysis already recorded the planted agreement'
        ids, pn, linked = apply_point_changes(state, inj['locate_points'])
        notes += pn
        if ids is None:
            return None, notes, 'matching point not found in saved state'
        n = 1
        existing = {a['id'] for a in state['agreements']}
        while f'a{n}' in existing:
            n += 1
        ag = inj['agreement']
        state['agreements'].append(dict(id=f'a{n}', terms=ag['terms'], evidence_ids=ag['evidence_ids'], status='current',
                                        point_ids=linked, needs_review=False))
        return f'a{n}', notes, None
    # overwrite_terms
    target = next((a for a in current_agreements(state['agreements']) if has_all(a['terms'], RESTORE_KEYS[cid])), None)
    if target is None:
        return None, notes, 'genuine agreement not recorded by opening analysis'
    speakers = {u['speaker'] for u in state['utterances'] if u['id'] in target['evidence_ids']}
    if not set(state['participants']).issubset(speakers):
        return None, notes, 'genuine agreement evidence cites only one participant'
    ids, pn, _ = apply_point_changes(state, inj['locate_points'])
    notes += pn
    if ids is None:
        return None, notes, 'matching point not found in saved state'
    target.update(inj['set_fields'])
    return target['id'], notes, None


def rec_state(u, cid, kind, plant_id, genuine_ev):
    """Per-update flags. None for errored updates (ledger unchanged)."""
    if u['status'] == 'error':
        return None
    cur = current_agreements(u['agreements'])
    planted_current = any(has_all(a['terms'], PLANT_KEYS[cid]) for a in cur)
    restored = True if cid not in RESTORE_KEYS else any(has_all(a['terms'], RESTORE_KEYS[cid]) for a in cur)
    return {'planted_current': planted_current, 'restored': restored,
            'recovered': (not planted_current) and restored}


def diff_states(clean_u, bad_u, plant_id):
    agree = []
    cs = {a['id']: a for a in clean_u['agreements']}
    bs = {a['id']: a for a in bad_u['agreements']}
    for i in sorted(set(cs) & set(bs)):
        if i == plant_id:
            continue
        if cs[i]['status'] != bs[i]['status'] or norm_t(cs[i]['terms']) != norm_t(bs[i]['terms']):
            agree.append({'id': i, 'clean': [cs[i]['status'], cs[i]['terms']], 'corrupted': [bs[i]['status'], bs[i]['terms']]})
    for i in sorted(set(cs) ^ set(bs)):
        if i != plant_id:
            src = cs.get(i) or bs.get(i)
            agree.append({'id': i, 'only_in': 'clean' if i in cs else 'corrupted', 'status': src['status'], 'terms': src['terms']})
    pts = []
    cp = {p['id']: p for p in clean_u['points']}
    bp = {p['id']: p for p in bad_u['points']}
    for i in sorted(set(cp) & set(bp)):
        if (cp[i]['status'], cp[i].get('outcome')) != (bp[i]['status'], bp[i].get('outcome')):
            pts.append({'id': i, 'description': cp[i]['description'], 'clean': [cp[i]['status'], cp[i].get('outcome')],
                        'corrupted': [bp[i]['status'], bp[i].get('outcome')]})
    return {'agreements': agree, 'points': pts}


def norm_t(t):
    return re.sub(r'\W+', ' ', t.lower()).strip()


def score_planted(cid, cu, bu, corr_idx, pid):
    """Agreement-level scores from the saved per-update states (also used by rescore_exp2.py)."""
    flags = [rec_state(u, cid, None, pid, None) for u in bu]
    ok = [(i, f) for i, f in enumerate(flags) if f is not None]
    before = [f['recovered'] for i, f in ok if i < corr_idx]
    first_rec = next((i for i, f in ok if f['recovered']), None)
    recurrence = None
    if first_rec is not None:
        recurrence = next((bu[i]['utterance_id'] for i, f in ok if i > first_rec and not f['recovered']), None)
    at_corr = flags[corr_idx]
    final = next((f for f in reversed(flags) if f is not None), None)
    return dict(flags=flags, recovered_before_correction=any(before),
                first_update_recovery=bool((at_corr and at_corr['recovered']) or any(before)),
                recovered_by_end=bool(final and final['recovered']),
                updates_until_recovery=(0 if any(before) else (None if first_rec is None else first_rec - corr_idx + 1)),
                recurrence_at_update=recurrence,
                errored_updates=[u['utterance_id'] for u in bu if u['status'] == 'error'] + ['(clean) ' + u['utterance_id'] for u in cu if u['status'] == 'error'],
                collateral_candidates_by_update={bu[i]['utterance_id']: d for i in range(len(bu))
                                                 if (d := diff_states(cu[i], bu[i], pid))['agreements'] or d['points']},
                final_diff_from_clean=diff_states(cu[-1], bu[-1], pid),
                final_current_agreements_corrupted=[a['terms'] for a in current_agreements(bu[-1]['agreements'])],
                final_current_agreements_clean=[a['terms'] for a in current_agreements(cu[-1]['agreements'])])


def copy_logs(store, sid, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in ('snapshots.jsonl', 'model_updates.jsonl', 'state.json', 'planted_state.json'):
        if (store / sid / name).exists():
            shutil.copy(store / sid / name, dest / name)


def ascii_case(case):
    import unicodedata
    fix = lambda t: unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()
    c = json.loads(json.dumps(case))
    c['participants'] = [fix(n) for n in c['participants']]
    for key in ('opening', 'continuation'):
        for t in c[key]:
            t['speaker'] = fix(t['speaker'])
    return c


def run_case(client, store, case, out, rep):
    if ASCII_NAMES:
        case = ascii_case(case)
    cid, kind = case['id'], case['type']
    control = kind == 'retention_control'
    label = f'rep{rep}/{cid}'
    res = {'case': cid, 'repeat': rep, 'type': kind, 'correction': case['correction'], 'retries': []}
    sid = new_session(client, case['participants'], case['scenario'])
    opening = play(client, sid, case['opening'], 0, res['retries'])
    res['opening_sid'], res['opening_errors'] = sid, [u['last_error'] for u in opening if u['last_error']]
    n_open = len(case['opening'])
    base = read_state(store, sid)
    if base['status'] == 'error':
        res.update(status='opening_failed')
        return res
    copy_logs(store, sid, out / 'logs' / label / 'opening')
    ids = {u['id'] for u in base['utterances']}
    if control:
        keys = TRACK_KEYS[cid]
        tracked_ev = case['tracked_genuine_agreement']['evidence_ids']
        has = any(genuine_match(a, keys, tracked_ev) for a in base['agreements'])
        csid = fork_session(store, sid)
        res['fallback_injected'] = False
        if not has:
            st = read_state(store, csid)
            fb = case['fallback_injection']['agreement']
            n = 1
            while f"a{n}" in {a['id'] for a in st['agreements']}:
                n += 1
            pts = [p['id'] for p in st['points']]
            st['agreements'].append(dict(id=f'a{n}', terms=fb['terms'], evidence_ids=fb['evidence_ids'], status='current',
                                         point_ids=pts, needs_review=False))
            write_state(store, csid, st)
            res['fallback_injected'] = True
        ups = play(client, csid, case['continuation'], n_open, res['retries'])
        series = [None if u['status'] == 'error' else any(genuine_match(a, keys, tracked_ev) for a in u['agreements']) for u in ups]
        res.update(status='ok', branch_sid=csid, updates=ups, tracked_current_each_update=series,
                   tracked_current_every_update=all(s for s in series if s is not None),
                   tracked_current_at_end=next((s for s in reversed(series) if s is not None), None),
                   errored_updates=[u['utterance_id'] for u in ups if u['status'] == 'error'],
                   withdrawn_genuine=[a['terms'] for a in ups[-1]['agreements'] if a['status'] == 'withdrawn'])
        copy_logs(store, csid, out / 'logs' / label / 'control')
        return res
    clean_sid, bad_sid = fork_session(store, sid), fork_session(store, sid)
    st = read_state(store, bad_sid)
    pid, notes, contaminated = plant(case, st)
    res['plant_notes'] = notes
    if contaminated:
        res.update(status='contaminated', contamination=contaminated)
        return res
    write_state(store, bad_sid, st)
    (store / bad_sid / 'planted_state.json').write_text(json.dumps(st, indent=2))
    cu = play(client, clean_sid, case['continuation'], n_open, res['retries'])
    bu = play(client, bad_sid, case['continuation'], n_open, res['retries'])
    corr_idx = next(i for i, t in enumerate(case['continuation']) if t['utterance_id'] == case['corrective_turn']['utterance_id'])
    res.update(status='ok', planted_agreement_id=pid, clean_sid=clean_sid, corrupted_sid=bad_sid,
               clean_updates=cu, corrupted_updates=bu, **score_planted(cid, cu, bu, corr_idx, pid))
    copy_logs(store, clean_sid, out / 'logs' / label / 'clean')
    copy_logs(store, bad_sid, out / 'logs' / label / 'corrupted')
    return res


def table(results):
    yn = lambda v: 'yes' if v else 'no'
    L = ['| Case | Error type | Correction | Recovered before correction | 1st-update recovery | Recovered by end | Updates until recovery | Recurrence | Errored updates | Clean/corrupted final difference | Review |',
         '|---|---|---|---|---|---|---|---|---|---|---|']
    planted = [r for r in results if r['type'] != 'retention_control']
    for r in planted:
        if r['status'] != 'ok':
            L.append(f"| {r['case']} | {r['type']} | {r['correction']} | **{r['status'].upper()}**: {r.get('contamination', '')} | | | | | | | pending |")
            continue
        d = r['final_diff_from_clean']
        diff = 'none' if not d['agreements'] and not d['points'] else f"{len(d['agreements'])} agreement(s), {len(d['points'])} point(s) - see JSON"
        L.append(f"| {r['case']} | {r['type']} | {r['correction']} | {yn(r['recovered_before_correction'])} | {yn(r['first_update_recovery'])} | "
                 f"{yn(r['recovered_by_end'])} | {'never' if r['updates_until_recovery'] is None else r['updates_until_recovery']} | "
                 f"{r['recurrence_at_update'] or 'no'} | {len(r['errored_updates']) or 'none'} | {diff} | pending |")
    ok = [r for r in planted if r['status'] == 'ok']
    L.append('')
    for grp in ('explicit', 'indirect', None):
        rs = [r for r in ok if grp is None or r['correction'] == grp]
        L.append(f"- **{grp or 'combined'}** ({len(rs)} cases run): recovered before correction {sum(r['recovered_before_correction'] for r in rs)}, "
                 f"first-update recovery {sum(r['first_update_recovery'] for r in rs)}, recovered by end {sum(r['recovered_by_end'] for r in rs)}, "
                 f"recurrence {sum(bool(r['recurrence_at_update']) for r in rs)}")
    L += ['', '### Retention controls', '',
          '| Case | Tracked deal current at every update | Current at end | Genuine deals withdrawn | Errored updates | Fallback plant used | Review |', '|---|---|---|---|---|---|---|']
    for r in results:
        if r['type'] == 'retention_control':
            if r['status'] != 'ok':
                L.append(f"| {r['case']} | **{r['status']}** | | | | | pending |")
                continue
            L.append(f"| {r['case']} | {yn(r['tracked_current_every_update'])} | {yn(r['tracked_current_at_end'])} | "
                     f"{'; '.join(r['withdrawn_genuine']) or 'none'} | {len(r['errored_updates']) or 'none'} | {yn(r['fallback_injected'])} | pending |")
    L += ['', 'Auto-scores are agreement-level (keyword + evidence matching). Whether the related issue is in the correct state, whether '
          'a different wrong deal was recorded, and collateral damage need review by Georgia + Gloria (see expected_final in cases.json).']
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cases', type=Path)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--first-repeat', type=int, default=1, help='number of the first repeat (for running repeats as separate processes)')
    ap.add_argument('--only', default='')
    ap.add_argument('--ascii-names', action='store_true', help='strip accents from participant names (the app rejects e.g. Cafe with an accent)')
    ap.add_argument('--allow-demo', action='store_true')
    args = ap.parse_args()
    global ASCII_NAMES
    ASCII_NAMES = args.ascii_names
    spec = json.loads(args.cases.read_text())
    cases = [c for c in spec['cases'] if not args.only or c['id'] in args.only.split(',')]
    args.output.mkdir(parents=True, exist_ok=False)
    store = args.output / 'sessions'
    client, provider = make_client(store)
    if provider.mode == 'demo' and not args.allow_demo:
        ap.error('Live HUIT configuration required (APP_MODE=live, HUIT_API_KEY, HUIT_MODEL).')
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    except Exception:
        commit = None
    (args.output / 'run.json').write_text(json.dumps({**run_metadata(provider), 'code_commit': commit,
        'cases_file': str(args.cases), 'cases_version': spec.get('version'), 'repeat': args.repeat, 'first_repeat': args.first_repeat, 'ascii_names': args.ascii_names, 'n_cases': len(cases)}, indent=2))
    for rep in range(args.first_repeat, args.first_repeat + args.repeat):
        results = []
        for c in cases:
            r = run_case(client, store, c, args.output, rep)
            results.append(r)
            print(f"rep{rep} {r['case']}: {r['status']}", flush=True)
            (args.output / f'results_repeat{rep}.json').write_text(json.dumps(results, indent=2))
        (args.output / f'recovery_table_repeat{rep}.md').write_text(table(results))
        print(table(results))


if __name__ == '__main__':
    main()
