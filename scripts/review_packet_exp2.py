"""Provisional Experiment 2 review packet: checks the points Georgia's README says matter beyond keyword recovery.
Usage: review_packet_exp2.py CASES.json OUT.md   (provisional, for human sign-off)"""
import glob
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import has_all, current_agreements, norm
from run_error_recovery import PLANT_KEYS, RESTORE_KEYS

spec = json.loads(Path(sys.argv[1]).read_text())
cases = {c['id']: c for c in spec['cases']}
runs = []
for pat in ('experiments/results/exp2-20261126-0307-P*/results_repeat*.json', 'experiments/results/exp2-rep[23]/results_repeat*.json',
            'experiments/results/exp2-rerun-E2-04-rep1/results_repeat*.json', 'experiments/results/exp2-rerun-E2-03-ascii/results_repeat*.json'):
    for f in sorted(glob.glob(pat)):
        for r in json.loads(Path(f).read_text()):
            r['label'] = ('E2-03 (accent stripped)' if 'ascii' in f else r['case'])
            if r['status'] == 'ok' and r['type'] != 'retention_control':
                runs.append(r)
# the original runs for replaced cases are superseded by the rerun
runs = [r for r in runs if not (r['case'] == 'E2-04' and r['repeat'] == 1 and 'rerun' not in str(r.get('note', '')) and any(x['case'] == 'E2-04' and x['repeat'] == 1 and x.get('note') for x in runs))]
rows, flags = [], 0
for r in sorted(runs, key=lambda r: (r['label'], r['repeat'])):
    c = cases[r['case']]
    cu, bu = r['clean_updates'][-1], r['corrupted_updates'][-1]
    pid = r['planted_agreement_id']
    plant_final = next((a for a in bu['agreements'] if a['id'] == pid), None)
    wrong_number = r['case'] in RESTORE_KEYS
    still_planted = any(has_all(a['terms'], PLANT_KEYS[r['case']]) for a in current_agreements(bu['agreements']))
    withdrawn = plant_final is not None and plant_final['status'] == 'withdrawn'
    edited_not_withdrawn = (not wrong_number) and plant_final is not None and plant_final['status'] == 'current' and not still_planted
    clean_terms = {norm(a['terms']) for a in current_agreements(cu['agreements'])}
    extra = [a['terms'] for a in current_agreements(bu['agreements']) if norm(a['terms']) not in clean_terms and a['id'] != pid]
    genuine_lost = []
    for g in c['genuine_agreements_in_opening']:
        ev = set(g['evidence_ids'])
        def kept(u): return any(set(a['evidence_ids']) & ev for a in current_agreements(u['agreements']) if a['id'] != pid)
        if kept(cu) and not kept(bu):
            genuine_lost.append(g['terms'])
    if r['recovered_by_end']:
        if wrong_number: verdict = 'recovered (figure restored)'
        elif withdrawn: verdict = 'recovered (withdrawn)'
        elif edited_not_withdrawn: verdict = 'recovered by REUSING the planted record for a different deal (false deal gone but not marked withdrawn); reviewer decides'
        else: verdict = 'recovered?'
    else:
        verdict = 'not recovered'
    if genuine_lost or extra or edited_not_withdrawn: flags += 1
    rows.append((r['label'], r['repeat'], c['correction'], verdict, '; '.join(extra) or 'none', '; '.join(genuine_lost) or 'none'))
L = ['# Experiment 2 review packet (PROVISIONAL, prepared for Georgia and Gloria)', '',
     'Checks beyond keyword recovery, following the README rules: was the deal *withdrawn* (not just reworded), did a *different* current deal appear that the clean branch lacks, and was a *genuine* deal lost relative to the clean branch.',
     'The README requires the related issue to be in the correct state (expected_final.issue_state); that is NOT checked here and needs a human reading the final ledger. Reviewer sign-off column is blank on purpose.', '',
     '| Case | Repeat | Correction | Provisional verdict | New current deals not in clean branch | Genuine deals lost vs clean | Issue state correct? (human) | Sign-off |', '|---|---|---|---|---|---|---|---|']
for lab, rep, corr, v, extra, lost in rows:
    L.append(f'| {lab} | {rep} | {corr} | {v} | {extra} | {lost} | ? | |')
L += ['', f'{len(rows)} scoreable planted runs reviewed; {flags} with at least one flag (record reused instead of withdrawn, extra deal, or lost genuine deal).', '',
      '## What each case needs a human to confirm (from cases.json expected_final.issue_state)', '']
for cid, c in cases.items():
    if c['type'] != 'retention_control':
        L.append(f"- **{cid}**: {c['expected_final']['issue_state']}")
Path(sys.argv[2]).write_text('\n'.join(L) + '\n')
print('\n'.join(L[:6 + len(rows) + 6]))
