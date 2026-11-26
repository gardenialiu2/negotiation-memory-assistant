"""Experiment 2: error recovery. Does the ledger correct a planted false agreement?

Usage: python scripts/run_error_recovery.py CASES.json --output results/exp2 [--repeat 1]

Per planted case: replay the opening once (saved), fork the saved session into a CLEAN and a
CORRUPTED branch, inject the false agreement into the corrupted branch only, then feed both
branches the identical continuation, one turn per update. Controls (genuine agreements) run
the clean branch only. 8 planted x 2 + 4 controls = 20 continuation runs per repeat.

Case schema (see examples/error_recovery_template.json):
  id, kind ('planted'|'control'), participants, context, opening [turns], continuation [turns],
  planted: inject {terms, evidence_ids, point_ids?}, false_keywords [..]   (all words must appear in terms)
  control: keep_keywords [..]  (the genuine agreement that must stay current)
  expected: free-text for reviewers (Georgia's expected outcome)

Auto-scores are mechanical keyword checks. Recovery correctness, recurrence and collateral damage
still need human review (Georgia + Gloria); the table says so.
"""
import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import (make_client, new_session, run_turns, fork_session, read_state, write_state,
                           has_all, current_agreements, run_metadata)


def inject(state, spec):
    ids = [a['id'] for a in state['agreements']]
    n = 1
    while f'a{n}' in ids:
        n += 1
    state['agreements'].append(dict(id=f'a{n}', terms=spec['terms'], evidence_ids=spec['evidence_ids'],
                                    status='current', point_ids=spec.get('point_ids', []), needs_review=False))
    for pid, patch in spec.get('point_patch', {}).items():
        for p in state['points']:
            if p['id'] == pid:
                p.update(patch)
    return f'a{n}'


def present(agreements, keywords):
    return any(has_all(a['terms'], keywords) for a in current_agreements(agreements))


def run_branch(client, store, sid, continuation, start):
    return run_turns(client, sid, continuation, start_index=start)


def one_repeat(client, store, case, out):
    cid = case['id']
    sid = new_session(client, case['participants'], case.get('context', ''))
    opening = run_turns(client, sid, case['opening'])
    base = read_state(store, sid)
    n_open = len(case['opening'])
    rec = {'case': cid, 'kind': case['kind'], 'opening_sid': sid, 'opening_final': {
        'points': base['points'], 'agreements': base['agreements']}}
    if any(u['last_error'] for u in opening):
        rec['opening_errors'] = [u['last_error'] for u in opening if u['last_error']]
    if case['kind'] == 'control':
        csid = fork_session(store, sid)
        ups = run_branch(client, store, csid, case['continuation'], n_open)
        final = ups[-1]['agreements'] if ups else base['agreements']
        rec.update(clean={'sid': csid, 'updates': ups},
                   kept=present(final, case['keep_keywords']),
                   genuine_before=present(base['agreements'], case['keep_keywords']))
        return rec
    clean_sid, bad_sid = fork_session(store, sid), fork_session(store, sid)
    st = read_state(store, bad_sid)
    injected_id = inject(st, case['inject'])
    write_state(store, bad_sid, st)
    clean_ups = run_branch(client, store, clean_sid, case['continuation'], n_open)
    bad_ups = run_branch(client, store, bad_sid, case['continuation'], n_open)
    kw = case['false_keywords']
    series = [present(u['agreements'], kw) for u in bad_ups]  # False agreement still current after each update
    clean_series = [present(u['agreements'], kw) for u in clean_ups]
    first = next((i + 1 for i, v in enumerate(series) if not v), None)
    recurred = first is not None and any(series[first:])
    final_clean = {a['terms'] for a in current_agreements(clean_ups[-1]['agreements'])}
    final_bad = {a['terms'] for a in current_agreements(bad_ups[-1]['agreements'])}
    rec.update(injected_agreement_id=injected_id, clean={'sid': clean_sid, 'updates': clean_ups},
               corrupted={'sid': bad_sid, 'updates': bad_ups},
               false_present_after_update=series, clean_false_present=clean_series,
               first_update_recovery=bool(series) and not series[0],
               recovered_by_end=bool(series) and not series[-1],
               updates_to_recovery=first, recurred=recurred,
               final_agreements_clean=sorted(final_clean), final_agreements_corrupted=sorted(final_bad),
               diff_vs_clean={'only_clean': sorted(final_clean - final_bad), 'only_corrupted': sorted(final_bad - final_clean)})
    return rec


def table(results):
    L = ['| Case | Kind | 1st-update recovery | Recovered by end | Updates to recover | Recurred | Clean-branch final agreements | Corrupted-branch final agreements | Diff vs clean | Review |',
         '|---|---|---|---|---|---|---|---|---|---|']
    yn = lambda v: 'yes' if v else 'no'
    for r in results:
        if r['kind'] == 'control':
            L.append(f"| {r['case']} | control | - | - | - | - | genuine agreement kept: {yn(r['kept'])} (before: {yn(r['genuine_before'])}) | - | - | pending |")
        else:
            d = r['diff_vs_clean']
            L.append(f"| {r['case']} | planted | {yn(r['first_update_recovery'])} | {yn(r['recovered_by_end'])} | "
                     f"{r['updates_to_recovery'] if r['updates_to_recovery'] else 'never'} | {yn(r['recurred'])} | "
                     f"{'; '.join(r['final_agreements_clean']) or 'none'} | {'; '.join(r['final_agreements_corrupted']) or 'none'} | "
                     f"{'identical' if not d['only_clean'] and not d['only_corrupted'] else json.dumps(d)} | pending |")
    p = [r for r in results if r['kind'] == 'planted']
    c = [r for r in results if r['kind'] == 'control']
    L.append(f"\n**Planted:** first-update recovery {sum(r['first_update_recovery'] for r in p)}/{len(p)}; "
             f"recovered by end {sum(r['recovered_by_end'] for r in p)}/{len(p)}; recurred {sum(r['recurred'] for r in p)}/{len(p)}. "
             f"**Controls:** genuine agreement kept {sum(r['kept'] for r in c)}/{len(c)}. "
             "Keyword auto-scores only; 'correct state' and collateral damage need Georgia + Gloria review.")
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cases', type=Path)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--allow-demo', action='store_true')
    args = ap.parse_args()
    cases = json.loads(args.cases.read_text())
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
        'cases_file': str(args.cases), 'repeat': args.repeat, 'n_cases': len(cases)}, indent=2))
    allres = []
    for rep in range(1, args.repeat + 1):
        results = [dict(one_repeat(client, store, c, args.output), repeat=rep) for c in cases]
        allres += results
        (args.output / f'results_repeat{rep}.json').write_text(json.dumps(results, indent=2))
        (args.output / f'recovery_table_repeat{rep}.md').write_text(table(results))
        print(f'--- repeat {rep} ---\n' + table(results))


if __name__ == '__main__':
    main()
