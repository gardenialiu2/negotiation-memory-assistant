"""Experiment 3: run the 16 frozen behavior cases and export outputs plus a pass/fail table.

Usage: python scripts/run_behavior_cases.py --output results/exp3 [--system ledger|baseline|both] [--cases examples/behavior_cases.json]

Each case starts a fresh session. Auto-checks are mechanical (status match, agreement presence);
the verdict column is "auto", and the review column is for the human reviewer (Gloria).
"""
import argparse
import asyncio
import copy
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import validate_prediction, recover_response_citations, drop_invalid_links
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
    if 'max_points' in exp and len(state['points']) > exp['max_points']:
        fails.append(f"{len(state['points'])} points > allowed {exp['max_points']} (duplicates or invented points)")
    for want_pt in exp.get('points', []):
        kws = want_pt['description'].lower().split()
        match = [p for p in state['points'] if has_all(p['description'], kws[:1])]
        if not match:
            fails.append(f"no point matching '{want_pt['description']}'")
        elif not any(p['status'] == want_pt['status'] for p in match):
            fails.append(f"'{want_pt['description']}' status {[p['status'] for p in match]} != {want_pt['status']}")
    return fails


def baseline_state(provider, case, names):
    """One-shot baseline: the whole transcript and an empty ledger in a single model call (same prompt,
    model and validation as the ledger, no incremental memory). Mirrors run_comparison.py's baseline."""
    utterances = [{'id': f'u{i}', 'speaker': t['speaker'], 'text': t['text'],
                   'start_ms': i * 1000, 'end_ms': i * 1000 + 900} for i, t in enumerate(case['turns'], 1)]
    state = dict(context=case.get('context', ''), participants=names, utterances=utterances, points=[], agreements=[])
    request = dict(copy.deepcopy(state), context_utterances=copy.deepcopy(utterances), final_review=False)
    try:
        raw = asyncio.run(provider.analyze(copy.deepcopy(request)))
        try:
            output = validate_prediction(raw, state)
        except ValueError as invalid:
            # Same single repair retry the ledger gets in app.main.analyze(), so both systems face equal plumbing.
            repair = dict(copy.deepcopy(request), validation_feedback={
                'error': str(invalid), 'rejected_output': raw,
                'instruction': 'Return a complete corrected ledger. Use only actual supporting utterances; keep unsupported points unaddressed.'})
            raw = asyncio.run(provider.analyze(repair))
            conservative = recover_response_citations(raw, state)
            drop_invalid_links(conservative)
            output = validate_prediction(conservative, state)
        state.update(output)
        state['errors'] = []
    except Exception as exc:  # recorded as a failure, not hidden
        state['errors'] = [f'{type(exc).__name__}: {exc}']
    return state


def table(rows):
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
    return '\n'.join(lines) + '\n', passed


def run_system(system, cases, out, client, provider, store, final_review):
    out.mkdir(parents=True, exist_ok=True)  # main() already refuses an existing --output
    rows = []
    for case in cases:
        names = list(dict.fromkeys(t['speaker'] for t in case['turns']))
        if len(names) < 2:
            names.append('Jordan' if 'Jordan' not in names else 'Alex')
        if system == 'baseline':
            state, sid, updates = baseline_state(provider, case, names), None, []
            errors = state['errors']
        else:
            sid = new_session(client, names, case.get('context', ''))
            updates = run_turns(client, sid, case['turns'])
            if final_review:
                client.post(f'/api/sessions/{sid}/review').raise_for_status()
            state = read_state(store, sid)
            errors = [u['last_error'] for u in updates if u['last_error']]
        fails = score(case, state) + [f'processing error: {e}' for e in errors]
        (out / f"{case['id']}.json").write_text(json.dumps(
            {'system': system, 'case': case, 'session_id': sid, 'updates': updates, 'final_points': state['points'],
             'final_agreements': state['agreements'], 'auto_fails': fails}, indent=2))
        rows.append((case, state, fails))
    text, passed = table(rows)
    (out / 'behavior_table.md').write_text(text)
    return rows, text, passed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cases', type=Path, default=Path('examples/behavior_cases.json'))
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--system', choices=['ledger', 'baseline', 'both'], default='ledger',
                    help='ledger = incremental ledger (default); baseline = one-shot prompt on the whole case; '
                         'both = run each into <output>/ledger and <output>/baseline plus comparison.md')
    ap.add_argument('--final-review', action='store_true', help='also call /review after the last turn (ledger only)')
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
            'system': args.system, 'final_review': args.final_review and args.system != 'baseline'}
    (args.output / 'run.json').write_text(json.dumps(meta, indent=2))
    systems = ['ledger', 'baseline'] if args.system == 'both' else [args.system]
    results = {}
    for system in systems:
        out = args.output / system if args.system == 'both' else args.output
        rows, text, passed = run_system(system, cases, out, client, provider, store, args.final_review)
        results[system] = (rows, passed)
        print(f'## {system}\n{text}')
    if args.system == 'both':
        lines = ['| Case | Ledger | Baseline |', '|---|---|---|']
        for (case, _, lf), (_, _, bf) in zip(results['ledger'][0], results['baseline'][0]):
            lines.append(f"| {case['id']} | {'FAIL' if lf else 'PASS'} | {'FAIL' if bf else 'PASS'} |")
        n = len(cases)
        lines.append(f"\n**Ledger {results['ledger'][1]}/{n}, baseline {results['baseline'][1]}/{n}** "
                     '(mechanical auto-checks, one run each; not a significance test).')
        (args.output / 'comparison.md').write_text('\n'.join(lines) + '\n')
        print('\n'.join(lines))


if __name__ == '__main__':
    main()
