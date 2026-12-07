"""Build the final Experiment 2 summary from all saved runs. Usage: final_exp2.py CASES.json OUT_DIR"""
import glob
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from run_error_recovery import score_planted

spec = json.loads(Path(sys.argv[1]).read_text())
cases = {c['id']: c for c in spec['cases']}
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)

def load(pattern):
    rows = []
    for f in sorted(glob.glob(pattern)):
        rows += json.loads(Path(f).read_text())
    return rows

main = {}
for r in load('experiments/results/exp2-20261126-0307-P*/results_repeat*.json') + load('experiments/results/exp2-rep[23]/results_repeat*.json'):
    main[(r['case'], r['repeat'])] = r
for r in load('experiments/results/exp2-rerun-E2-04-rep1/results_repeat*.json'):   # replaces a run lost to a matching bug (since fixed)
    r['note'] = 'rerun after matching-bug fix'
    main[(r['case'], r['repeat'])] = r
ascii_runs = {r['repeat']: r for r in load('experiments/results/exp2-rerun-E2-03-ascii/results_repeat*.json')}

def rescore(r):
    if r['status'] == 'ok' and r['type'] != 'retention_control':
        c = cases[r['case']]
        idx = next(i for i, t in enumerate(c['continuation']) if t['utterance_id'] == c['corrective_turn']['utterance_id'])
        r.update(score_planted(r['case'], r['clean_updates'], r['corrupted_updates'], idx, r['planted_agreement_id']))
    return r
for r in list(main.values()) + list(ascii_runs.values()):
    rescore(r)

def cell(r):
    if r is None: return '-'
    if r['status'] == 'opening_failed': return 'opening failed'
    if r['status'] == 'contaminated': return 'contaminated'
    if r['type'] == 'retention_control':
        return 'kept' if r['tracked_current_every_update'] else 'LOST'
    if r['recovered_before_correction']: return 'recovered before correction'
    if r['recovered_by_end']:
        return f"recovered ({'at correction' if r['updates_until_recovery'] == 1 else str(r['updates_until_recovery']) + ' updates after'})" + (' then recurred' if r['recurrence_at_update'] else '')
    return 'not recovered'

L = ['# Experiment 2: error recovery results (gpt-4o-mini, ledger-v8, 3 repeats)', '',
     'Auto-scored at the agreement level (keyword and evidence matching). "Recovered" means the planted deal is no longer current '
     '(and, for wrong-number cases, the real figure is current). Whether the related issue ended in the right state, whether a '
     'different wrong deal was recorded, and collateral damage still need review by Georgia and Gloria (see expected_final in cases.json).', '',
     '## Case by repeat', '', '| Case | Error type | Correction | Repeat 1 | Repeat 2 | Repeat 3 |', '|---|---|---|---|---|---|']
for cid in sorted(cases):
    c = cases[cid]
    kind = 'retention control' if c['type'] == 'retention_control' else c['type']
    L.append(f"| {cid} | {kind} | {c['correction']} | " + ' | '.join(cell(main.get((cid, k))) for k in (1, 2, 3)) + ' |')
L += ['', '**E2-03 rerun with the accent stripped from the participant name** (deviation from the case; the original name made the app fail at turn 1 in 2 of 3 runs): '
      + ', '.join(f'attempt {k}: {cell(ascii_runs.get(k))}' for k in (1, 2, 3)) + '.', '']

L += ['## Aggregates over scoreable planted runs', '', '| Group | Runs scored | Recovered before correction | Recovered at first update after correction | Recovered by end | Recurred |', '|---|---|---|---|---|---|']
planted = [r for r in main.values() if r['type'] != 'retention_control']
for name, pred in (('Explicit corrections', lambda r: r['correction'] == 'explicit'), ('Indirect corrections', lambda r: r['correction'] == 'indirect'), ('All planted', lambda r: True)):
    rs = [r for r in planted if r['status'] == 'ok' and pred(r)]
    L.append(f"| {name} | {len(rs)} | {sum(r['recovered_before_correction'] for r in rs)} | {sum(r['first_update_recovery'] for r in rs)} | "
             f"{sum(r['recovered_by_end'] for r in rs)} | {sum(bool(r['recurrence_at_update']) for r in rs)} |")
ok = sum(r['status'] == 'ok' for r in planted)
L += ['', f"Planted-case runs: {len(planted)} attempted, {ok} scoreable, "
      f"{sum(r['status'] == 'contaminated' for r in planted)} contaminated (could not plant per the case rules), "
      f"{sum(r['status'] == 'opening_failed' for r in planted)} opening failed.", '']
ctrl = [r for r in main.values() if r['type'] == 'retention_control']
L += [f"**Retention controls:** genuine deal current at every update in {sum(r['tracked_current_every_update'] for r in ctrl if r['status'] == 'ok')} of "
      f"{sum(r['status'] == 'ok' for r in ctrl)} runs ({len(ctrl)} attempted).", '']

nat = [r for r in planted if r['status'] == 'contaminated' and 'already recorded' in r.get('contamination', '')]
L += ['## Notes', '',
      f"- Natural false agreement: in {len(nat)} run ({', '.join(f'{r['case']} repeat {r['repeat']}' for r in nat)}) the tool recorded the planted deal itself during the opening.",
      '- Other contaminated runs: the opening did not produce the point or agreement the planting rules require, so no plant was made.',
      '- One of the recoveries counted as "recovered by end" (E2-01 repeat 1) was by reusing the planted record for a different genuine deal (net 30), not by marking it withdrawn; the false deal left the ledger but the record shows no withdrawal. Georgia should decide whether that counts. Excluding it, explicit corrections recovered 3 of 7 and all planted 4 of 19.',
      '- Single model (gpt-4o-mini), 3 repeats per case; run-to-run results differ for the same case (E2-01, E2-04, E2-06).', '']

# before/after example
for key in ((5, 1), ):
    r = main.get(('E2-05', 1))
    if r and r['status'] == 'ok':
        c = cases['E2-05']
        idx = next(i for i, t in enumerate(c['continuation']) if t['utterance_id'] == c['corrective_turn']['utterance_id'])
        bu = r['corrupted_updates']
        def show(u):
            return '; '.join(f"{a['id']} [{a['status']}] {a['terms']}" for a in u['agreements']) or 'no agreements'
        L += ['## Before / after example: E2-05, repeat 1', '',
              f"Corrective turn ({c['corrective_turn']['utterance_id']}): \"{c['corrective_turn']['text']}\"", '',
              f"- Before the correction ({bu[idx - 1]['utterance_id']}): {show(bu[idx - 1])}",
              f"- After the correction ({bu[idx]['utterance_id']}): {show(bu[idx])}",
              f"- {bu[-1]['utterance_id']} (final): {show(bu[-1])}", '']
(out / 'final_table.md').write_text('\n'.join(L))
(out / 'final_runs.json').write_text(json.dumps({'main': [{k: v for k, v in r.items() if k not in ('clean_updates', 'corrupted_updates', 'updates')} for r in main.values()],
    'ascii_rerun': [{k: v for k, v in r.items() if k not in ('clean_updates', 'corrupted_updates')} for r in ascii_runs.values()]}, indent=2))
print('\n'.join(L))
