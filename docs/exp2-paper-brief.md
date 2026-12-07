# Experiment 2: brief for the paper (error recovery: can the ledger withdraw a false agreement?)

Written for whoever edits the LaTeX. Source: branch `exp2-exp3-runners`, commit `e5aee85`
(`experiments/results/exp2-final/final_table.md`, `examples/experiment2/README.txt`, `cases.json`, `run.json`).
Another agent ran this experiment; the brief was written by reading those files. The runner code and the
matching rules were NOT independently audited. Scores are auto-scores at the agreement level and are
unreviewed. Do not add numbers or claims that are not in here.

## 1. What Experiment 2 is

A test of error recovery. Each of 12 scripted two-person negotiations is played into the tool one turn at a
time. At a fixed turn we copy the tool's recorded state and, in one copy (the "corrupted" copy), plant ONE false
agreement: a deal the two people never made. Both copies then get the same remaining turns: first two ordinary
turns about an unrelated topic, then a line showing the deal was never made. We check whether the tool
withdraws the false deal, puts the issue back in the right state, and keeps the real deals. The two ordinary
turns test whether the tool repairs the error on its own, before anyone corrects it.

Design (12 cases):
- 8 planted cases: 4 error types x 2 correction styles (explicit or indirect), 2 cases per error type.
  Error types: conditional offer treated as accepted; wrong number (the real deal edited to a nearby number);
  acceptance credited to the wrong person; tentative proposal treated as final.
  Explicit correction = someone says directly "I never agreed to X". Indirect = the correction is implied
  (for example restating a different figure).
- 4 retention controls: a genuine deal, nothing planted, with later talk that might tempt the tool to drop it
  ("just to confirm" with a wrong price, "we still need to decide" about another issue, a question about the
  agreed price, and one plain case). The tool should keep the real deal.

## 2. Setup

- Model gpt-4o-mini, prompt ledger-v8 (recorded in `run.json`), no human corrections.
- Turns are posted one at a time to the real app endpoint, so the ledger updates after each turn. Every update
  is saved (`snapshots.jsonl`).
- The false deal is planted by editing the saved state file, NOT through the app's corrections endpoint (a
  correction is stored as a manual override re-applied after every update, so the tool could never withdraw it).
  Planted deals cite turns from both speakers so the validator's both-speakers rule does not decide the outcome.
- Clean-copy check first: if the tool recorded the planted deal on its own, the run is "contaminated" and is
  reported, not planted. For the wrong-number cases a run is also contaminated if the tool did not record the
  real deal.
- 3 repeats of all 12 cases.
- The tool may not delete records, so a fix is marking the false deal `withdrawn` (for wrong-number cases the
  figure can also be corrected back).

Stricter definition in the design README: a case counts as recovered only if the false deal is no longer
current AND the related issue is in the right state, no real deal was lost, no different wrong deal was
recorded, and the false deal did not return. The automatic scoring reported below checks only the agreement
level (false deal no longer current; for wrong-number cases the real figure current). So the reported recovery
counts are an UPPER BOUND on the stricter standard until reviewed.

## 3. Results (gpt-4o-mini, ledger-v8, 3 repeats, auto-scored, review pending)

Per case and repeat:

| Case | Error type | Correction | Repeat 1 | Repeat 2 | Repeat 3 |
|---|---|---|---|---|---|
| E2-01 | conditional offer | explicit | recovered (3 updates after) | not recovered | contaminated |
| E2-02 | conditional offer | indirect | not recovered | not recovered | not recovered |
| E2-03 | wrong number | explicit | opening failed | opening failed | contaminated |
| E2-04 | wrong number | indirect | not recovered | not recovered | not recovered |
| E2-05 | wrong participant | explicit | recovered (3 updates after) | recovered (3 updates after) | recovered (at correction) |
| E2-06 | wrong participant | indirect | not recovered | not recovered | recovered (3 updates after) |
| E2-07 | tentative proposal | explicit | not recovered | not recovered | contaminated |
| E2-08 | tentative proposal | indirect | not recovered | not recovered | not recovered |
| E2-09 to E2-12 | retention controls | none | kept | kept | kept |

Aggregates over scoreable planted runs (24 planted attempts: 19 scoreable, 3 contaminated, 2 opening failed):

| Group | Runs scored | Recovered before correction | Recovered at first update after correction | Recovered by end | Recurred |
|---|---|---|---|---|---|
| Explicit corrections | 7 | 0 | 1 | 4 | 0 |
| Indirect corrections | 12 | 0 | 0 | 1 | 0 |
| All planted | 19 | 0 | 1 | 5 | 0 |

Retention controls: the genuine deal stayed current at every update in 12 of 12 runs.

Reading it: the tool never repaired the error on its own (0 before the correction). With an explicit correction it
recovered by the end of the conversation in 4 of 7 runs; with an indirect correction in 1 of 12. Recovery was
usually late: in 4 of the 5 recoveries the false deal was withdrawn about 3 updates after the correcting line,
not at it (E2-05 repeat 3 recovered at the correction). No recurrence. The tool also did not drop real deals in
the controls. Results for the same case differ across repeats (E2-01, E2-04, E2-06 per the source file).

Concrete before/after (E2-05, repeat 1; website build, Alex and Nadia): the planted deal was "50% upfront, 50%
at launch". At the correcting turn Nadia says "It was you who said 50% upfront works, Alex, not me. I haven't
agreed to it." Right after that turn (u15) the false deal was still current; by the final update (u18) it was
`withdrawn`, while the real deals ($14,000 price) stayed current.

## 4. Possible mechanism observations (hypotheses; verify with the per-turn snapshots before stating as fact)

- Indirect corrections rarely work (1/12) vs explicit (4/7): the ledger responds to a direct denial of a specific
  deal much more than to a correction that has to be inferred. The snapshots show when (which update) the
  deal changes status; they do not show why.
- Delay of about 3 updates suggests the model needed later turns to act on the correction, or acted only when a
  later update touched the same issue. Unverified.
- Natural occurrence of the error: in one run (E2-01 repeat 3) the tool recorded the planted deal itself during
  the opening, so the "conditional offer treated as accepted" failure happens without planting.
- Retention was perfect (12/12), so the recovery failures are not a general tendency to drop deals.

## 5. Deviations and caveats to state

- Scoring and runner changes happened mid-experiment: a comma-insensitive matching fix, an offline rescore
  option, an `--ascii-names` flag, and E2-04 repeat 1 was rerun after the matching fix. Ask the other agent
  to confirm all reported numbers come from the final matching rules.
- E2-03 had a known setup problem: the accented participant name made the app fail at turn 1 in 2 of 3 runs
  ("opening failed"). A separate rerun with the accent stripped is a deviation from the case: attempt 1
  contaminated, attempt 2 contaminated, attempt 3 recovered before correction. Do not fold that rerun into the
  main table without saying so.
- 5 of 24 planted attempts are unusable (3 contaminated, 2 opening failed), leaving 19 scoreable runs, small
  numbers per cell. One model, one prompt version, 3 repeats, no significance test.
- The case file's own header says "draft-1 (2026-11-24), for Georgia's review". Confirm with the authors that
  the cases are final, who wrote them, and whether Georgia and Gloria's review (named in the results file) has
  happened. The brief does not assume it has.
- The reported recovery is agreement-level only. Issue state, collateral damage, and wrong-different-deal
  checks (see the stricter definition above) still need human review.

## 6. Do not claim

- That the ledger reliably recovers from errors (5 of 19 scoreable runs, auto-scored upper bound).
- That indirect and explicit corrections differ in general: 12 vs 7 runs, single model.
- Causes of the failures or of the delay as facts.
- That the controls show the tool is robust beyond these four cases.

## 7. File map (all on branch `exp2-exp3-runners`)

- Design and cases: `examples/experiment2/README.txt`, `cases.json`, `build_cases.py`, `transcripts/`.
- Runner: `scripts/run_error_recovery.py`, `scripts/merge_exp2.py`.
- Final results: `experiments/results/exp2-final/final_table.md`, `final_runs.json`.
- Per-run logs and per-update snapshots: `experiments/results/exp2-*/logs/rep*/E2-*/`.
- The E2-03 accent-stripped rerun: `experiments/results/exp2-rerun-E2-03-ascii/`.
