"""Experiment 2 scoring-consistency checks. Usage: check_exp2_consistency.py CASES.json"""
import glob
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import has_all, current_agreements
from run_error_recovery import score_planted, PLANT_KEYS, RESTORE_KEYS, TRACK_KEYS, genuine_match

spec = json.loads(Path(sys.argv[1]).read_text())
cases = {c['id']: c for c in spec['cases']}
runs = []
for pat in ('experiments/results/exp2-20261126-0307-P*/results_repeat*.json', 'experiments/results/exp2-rep[23]/results_repeat*.json',
            'experiments/results/exp2-rerun-E2-04-rep1/results_repeat*.json', 'experiments/results/exp2-rerun-E2-03-ascii/results_repeat*.json'):
    for f in sorted(glob.glob(pat)):
        for r in json.loads(Path(f).read_text()):
            r['_src'] = f.split('/')[1]
            runs.append(r)
problems, notes = [], []

# A. keyword validity per planted case
for cid, c in cases.items():
    if c['type'] == 'retention_control':
        t = c['tracked_genuine_agreement']['terms']
        if not has_all(t, TRACK_KEYS[cid]): problems.append(f'{cid}: tracked keywords {TRACK_KEYS[cid]} do not match its own tracked terms')
        continue
    inj = c['injection']
    planted_terms = inj['agreement']['terms'] if inj['method'] == 'append_agreement' else inj['set_fields']['terms']
    if not has_all(planted_terms, PLANT_KEYS[cid]): problems.append(f'{cid}: plant keywords {PLANT_KEYS[cid]} do not match the planted terms')
    for g in c['genuine_agreements_in_opening']:
        if has_all(g['terms'], PLANT_KEYS[cid]): problems.append(f"{cid}: plant keywords also match genuine agreement '{g['terms']}' (false positives)")
    if cid in RESTORE_KEYS:
        orig = c['overwritten_genuine_agreement']['terms']
        if not has_all(orig, RESTORE_KEYS[cid]): problems.append(f'{cid}: restore keywords do not match the original terms')
        if has_all(planted_terms, RESTORE_KEYS[cid]): problems.append(f'{cid}: restore keywords match the PLANTED terms (would score a plant as restored)')

# B. offline rescore vs stored scores, integrity, clean-branch checks
fields = ['recovered_before_correction', 'first_update_recovery', 'recovered_by_end', 'updates_until_recovery', 'recurrence_at_update']
n_planted = n_ctrl = mism = 0
for r in runs:
    c = cases.get(r['case'])
    tag = f"{r['_src']} {r['case']} rep{r['repeat']}"
    if r['status'] != 'ok':
        continue
    if r['type'] == 'retention_control':
        n_ctrl += 1
        if len(r['updates']) != len(c['continuation']): problems.append(f'{tag}: {len(r["updates"])} updates, expected {len(c["continuation"])}')
        keys, ev = TRACK_KEYS[r['case']], c['tracked_genuine_agreement']['evidence_ids']
        kw_only = [i for i, u in enumerate(r['updates']) if not any(genuine_match(a, keys, ev) for a in u['agreements'])]
        again = all(any(genuine_match(a, keys, ev) for a in u['agreements']) for u in r['updates'] if u['status'] != 'error')
        if again != r['tracked_current_every_update']: problems.append(f'{tag}: control rescore disagrees with stored')
        continue
    n_planted += 1
    for k in ('clean_updates', 'corrupted_updates'):
        if len(r[k]) != len(c['continuation']): problems.append(f'{tag}: {k} has {len(r[k])} updates, expected {len(c["continuation"])}')
    idx = next(i for i, t in enumerate(c['continuation']) if t['utterance_id'] == c['corrective_turn']['utterance_id'])
    new = score_planted(r['case'], r['clean_updates'], r['corrupted_updates'], idx, r['planted_agreement_id'])
    new2 = score_planted(r['case'], r['clean_updates'], r['corrupted_updates'], idx, r['planted_agreement_id'])
    if {f: new[f] for f in fields} != {f: new2[f] for f in fields}: problems.append(f'{tag}: scoring not deterministic')
    diff = {f: (r[f], new[f]) for f in fields if r[f] != new[f]}
    if diff:
        mism += 1
        problems.append(f'{tag}: stored vs rescored differ: {diff}')
    # clean branch should not contain the planted deal, except where the opening already did
    cl = [u['utterance_id'] for u in r['clean_updates'] if any(has_all(a['terms'], PLANT_KEYS[r['case']]) for a in current_agreements(u['agreements']))]
    if cl: notes.append(f'{tag}: clean branch itself has a current agreement matching the plant at {cl[:3]}')
    if r['status'] == 'ok' and r['errored_updates']: notes.append(f"{tag}: errored updates {r['errored_updates']}")
print(f'runs loaded: {len(runs)}; scoreable planted: {n_planted}; scoreable controls: {n_ctrl}; stored-vs-rescored mismatches: {mism}')
print('PROBLEMS:' if problems else 'No consistency problems found.')
for p in problems: print(' -', p)
print('NOTES:' if notes else 'No notes.')
for n in notes: print(' -', n)
