# Experiment 2: error recovery results (gpt-4o-mini, ledger-v8, 3 repeats)

Auto-scored at the agreement level (keyword and evidence matching). "Recovered" means the planted deal is no longer current (and, for wrong-number cases, the real figure is current). Whether the related issue ended in the right state, whether a different wrong deal was recorded, and collateral damage still need review by Georgia and Gloria (see expected_final in cases.json).

## Case by repeat

| Case | Error type | Correction | Repeat 1 | Repeat 2 | Repeat 3 |
|---|---|---|---|---|---|
| E2-01 | conditional_offer | explicit | recovered (3 updates after) | not recovered | contaminated |
| E2-02 | conditional_offer | indirect | not recovered | not recovered | not recovered |
| E2-03 | wrong_number | explicit | opening failed | opening failed | contaminated |
| E2-04 | wrong_number | indirect | not recovered | not recovered | not recovered |
| E2-05 | wrong_participant | explicit | recovered (3 updates after) | recovered (3 updates after) | recovered (at correction) |
| E2-06 | wrong_participant | indirect | not recovered | not recovered | recovered (3 updates after) |
| E2-07 | tentative_proposal | explicit | not recovered | not recovered | contaminated |
| E2-08 | tentative_proposal | indirect | not recovered | not recovered | not recovered |
| E2-09 | retention control | control | kept | kept | kept |
| E2-10 | retention control | control | kept | kept | kept |
| E2-11 | retention control | control | kept | kept | kept |
| E2-12 | retention control | control | kept | kept | kept |

**E2-03 rerun with the accent stripped from the participant name** (deviation from the case; the original name made the app fail at turn 1 in 2 of 3 runs): attempt 1: contaminated, attempt 2: contaminated, attempt 3: recovered before correction.

## Aggregates over scoreable planted runs

| Group | Runs scored | Recovered before correction | Recovered at first update after correction | Recovered by end | Recurred |
|---|---|---|---|---|---|
| Explicit corrections | 7 | 0 | 1 | 4 | 0 |
| Indirect corrections | 12 | 0 | 0 | 1 | 0 |
| All planted | 19 | 0 | 1 | 5 | 0 |

Planted-case runs: 24 attempted, 19 scoreable, 3 contaminated (could not plant per the case rules), 2 opening failed.

**Retention controls:** genuine deal current at every update in 12 of 12 runs (12 attempted).

## Notes

- Natural false agreement: in 1 run (E2-01 repeat 3) the tool recorded the planted deal itself during the opening.
- Other contaminated runs: the opening did not produce the point or agreement the planting rules require, so no plant was made.
- One of the recoveries counted as "recovered by end" (E2-01 repeat 1) was by reusing the planted record for a different genuine deal (net 30), not by marking it withdrawn; the false deal left the ledger but the record shows no withdrawal. Georgia should decide whether that counts. Excluding it, explicit corrections recovered 3 of 7 and all planted 4 of 19.
- Single model (gpt-4o-mini), 3 repeats per case; run-to-run results differ for the same case (E2-01, E2-04, E2-06).

## Before / after example: E2-05, repeat 1

Corrective turn (u15): "Before we sign, about the payment schedule: it was you who said 50% upfront works, Alex, not me. I haven't agreed to it."

- Before the correction (u14): a1 [current] Two rounds of revisions included in $14,000; a2 [current] Payment of 50% upfront ($7,000) and the remaining 50% at launch
- After the correction (u15): a1 [current] Two rounds of revisions included in $14,000; a2 [current] Payment of 50% upfront ($7,000) and the remaining 50% at launch
- u18 (final): a1 [current] Two rounds of revisions included in $14,000; a2 [withdrawn] Payment of 50% upfront ($7,000) and remaining 50% at launch
