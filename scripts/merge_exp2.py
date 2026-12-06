"""Merge parallel Experiment 2 group runs into one recovery table: merge_exp2.py OUT_DIR GROUP_DIR..."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from run_error_recovery import table

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for rep in (1, 2, 3):
    rows = []
    for d in sys.argv[2:]:
        f = Path(d) / f'results_repeat{rep}.json'
        if f.exists():
            rows += json.loads(f.read_text())
    if rows:
        rows.sort(key=lambda r: r['case'])
        (out / f'results_repeat{rep}.json').write_text(json.dumps(rows, indent=2))
        (out / f'recovery_table_repeat{rep}.md').write_text(table(rows))
        print(table(rows))
