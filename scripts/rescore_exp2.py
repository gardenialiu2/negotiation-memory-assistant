"""Re-score saved Experiment 2 results from their stored per-update states (no model calls).
Usage: rescore_exp2.py CASES.json OUT_DIR RESULTS_JSON..."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from run_error_recovery import score_planted, table

spec = json.loads(Path(sys.argv[1]).read_text())
cases = {c['id']: c for c in spec['cases']}
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
by_rep = {}
for f in sys.argv[3:]:
    for r in json.loads(Path(f).read_text()):
        if r['status'] == 'ok' and r['type'] != 'retention_control':
            c = cases[r['case']]
            idx = next(i for i, t in enumerate(c['continuation']) if t['utterance_id'] == c['corrective_turn']['utterance_id'])
            r.update(score_planted(r['case'], r['clean_updates'], r['corrupted_updates'], idx, r['planted_agreement_id']))
        by_rep.setdefault(r['repeat'], []).append(r)
for rep, rows in sorted(by_rep.items()):
    rows.sort(key=lambda r: r['case'])
    (out / f'results_repeat{rep}.json').write_text(json.dumps(rows, indent=2))
    (out / f'recovery_table_repeat{rep}.md').write_text(table(rows))
    print(f'repeat {rep}: {len(rows)} cases rescored')
