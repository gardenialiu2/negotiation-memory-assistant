# Results (gpt-4o-mini, ledger-v8)

The GPT-5.4-mini reruns are in `../gpt54mini-rerun/results/`, and Experiment 1 is in `../experiment1/`.

## Experiment 2: recovery from a planted false agreement

- `exp2-final/`: the reported table (`final_table.md`), per-run outcomes (`final_runs.json`) and a review summary. `scripts/final_exp2.py` builds these from the folders below.
- `exp2-20261126-0307-P1/` and `exp2-20261126-0307-P2/`: repeat 1, run as two parallel groups (P1: E2-01 to E2-04, E2-09, E2-10; P2: E2-05 to E2-08, E2-11, E2-12).
- `exp2-rep2/` and `exp2-rep3/`: repeats 2 and 3, all 12 cases.
- `exp2-rerun-E2-04-rep1/`: repeat 1 of E2-04, rerun after the comma-insensitive matching fix.
- `exp2-rerun-E2-03-ascii/`: E2-03 with the accent stripped from a participant name. This deviates from the case, so it is reported separately and excluded from the main table.

## Experiment 3: scripted behavior cases

- `exp3-rep1/`, `exp3-rep2/`, `exp3-rep3/`: the three reported repeats, each with `short/` (15 cases) and `long/` (6 cases) for the ledger and the one-shot baseline.
- `exp3-repeats-summary.json`: pass counts across the three repeats.

## Other

- `casino-unscored/`: ledger and baseline outputs on three development CaSiNo dialogues. There are no gold labels; the paper's appendix describes these qualitatively.
- `pilots/`: earlier single runs of Experiment 3 from before the case specifications were fixed. These are kept for provenance and are not reported results. `docs/exp3-paper-brief.md` explains them.
