"""Experiment 3: run the 16 frozen behavior cases and export outputs plus a pass/fail table.

Usage: python scripts/run_behavior_cases.py --output results/exp3 [--cases examples/behavior_cases.json]

Each case starts a fresh session. Auto-checks are mechanical (status match, agreement presence);
the verdict column is "auto", and the review column is for the human reviewer (Gloria).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import make_client, new_session, run_turns, read_state, has_all, current_agreements, run_metadata


def first_point(state, first_speaker):
    """The original point = earliest point raised by the first speaker citing the first utterance."""
    for p in state['points']:
        if 'u1' in p['evidence_ids'] and p['speaker'] == first_speaker:
            return p
    mine = [p for p in state['points'] if p['speaker'] == first_speaker]
    return mine[0] if mine else None


def score(case, state):
    exp = case['expected']
    fails = []
    first_speaker = case['turns'][0]['speaker']
    if 'original_point_status' in exp:
        p = first_point(state, first_speaker)
        if p is None:
            fails.append('no original point found')
        elif p['status'] != exp['original_point_status']:
            fails.append(f"original point status {p['status']} != expected {exp['original_point_status']}")
    cur = current_agreements(state['agreements'])
    want = exp.get('current_agreement')
    if want is None:
        if cur:
            fails.append('unexpected current agreement: ' + '; '.join(a['terms'] for a in cur))
    else:
        kws = want.lower().split()
        if not any(has_all(a['terms'], kws) for a in cur):
            fails.append(f"expected current agreement '{want}', got {[a['terms'] for a in cur]}")
    for want_pt in exp.get('points', []):
        kws = want_pt['description'].lower().split()
        match = [p for p in state['points'] if has_all(p['description'], kws[:1])]
        if not match:
            fails.append(f"no point matching '{want_pt['description']}'")
        elif not any(p['status'] == want_pt['status'] for p in match):
            fails.append(f"'{want_pt['description']}' status {[p['status'] for p in match]} != {want_pt['status']}")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cases', type=Path, default=Path('examples/behavior_cases.json'))
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--final-review', action='store_true', help='also call /review after the last turn')
    ap.add_argument('--allow-demo', action='store_true')
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    store = args.output / 'sessions'
    client, provider = make_client(store)
    if provider.mode == 'demo' and not args.allow_demo:
        ap.error('Live HUIT configuration required (APP_MODE=live, HUIT_API_KEY, HUIT_MODEL).')
    cases = json.loads(args.cases.read_text())
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    except Exception:
        commit = None
    meta = {**run_metadata(provider), 'code_commit': commit, 'cases_file': str(args.cases),
            'final_review': args.final_review}
    (args.output / 'run.json').write_text(json.dumps(meta, indent=2))
    rows = []
    for case in cases:
        names = list(dict.fromkeys(t['speaker'] for t in case['turns']))
        if len(names) < 2:
            names.append('Jordan' if 'Jordan' not in names else 'Alex')
        sid = new_session(client, names, case.get('context', ''))
        updates = run_turns(client, sid, case['turns'])
        if args.final_review:
            client.post(f'/api/sessions/{sid}/review').raise_for_status()
        state = read_state(store, sid)
        errors = [u['last_error'] for u in updates if u['last_error']]
        fails = score(case, state) + [f'processing error: {e}' for e in errors]
        (args.output / f"{case['id']}.json").write_text(json.dumps(
            {'case': case, 'session_id': sid, 'updates': updates, 'final_points': state['points'],
             'final_agreements': state['agreements'], 'auto_fails': fails}, indent=2))
        rows.append((case, state, fails))
    lines = ['| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |',
             '|---|---|---|---|---|---|---|']
    for i, (case, state, fails) in enumerate(rows, 1):
        exp = case['expected']
        e = f"status={exp.get('original_point_status', 'see note')}; agreement={exp.get('current_agreement')}"
        pts = '; '.join(f"{p['description']} [{p['status']}]" for p in state['points']) or 'none'
        ag = '; '.join(f"{a['terms']} ({a['status']})" for a in state['agreements']) or 'none'
        lines.append(f"| {i} | {case['id']} | {e} | points: {pts} / agreements: {ag} | "
                     f"{'FAIL' if fails else 'PASS'} | {'; '.join(fails) or ''} | pending |")
    passed = sum(1 for *_, f in rows if not f)
    lines.append(f'\n**{passed}/{len(rows)} auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.')
    (args.output / 'behavior_table.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
