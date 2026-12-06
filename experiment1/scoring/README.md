# E1 provisional scores: both models

All five held-out transcripts have 15 ledger and 15 baseline checkpoints per model. The primary table uses the same 14 submitted checkpoints for each original reference, excluding the unsubmitted Georgia final-599 checkpoint from both reference comparisons. Full submitted-data and draft sensitivities are retained separately.

These are explicit AI-assisted, unblinded semantic candidate matches against two unreconciled human annotation sets. They are not human-adjudicated gold accuracy. Original labels are unchanged. Do not average the two references into one headline score.

| Model | Reference | System | Point precision | Point recall | Status accuracy |
| --- | --- | --- | --- | --- | --- |
| 4o-mini | Georgia | ledger | 63.8% (37/58) | 67.3% (37/55) | 37.8% (14/37) |
| 4o-mini | Georgia | baseline | 66.0% (33/50) | 60.0% (33/55) | 60.6% (20/33) |
| 4o-mini | Gloria | ledger | 36.2% (21/58) | 48.8% (21/43) | 57.1% (12/21) |
| 4o-mini | Gloria | baseline | 38.0% (19/50) | 44.2% (19/43) | 21.1% (4/19) |
| 5.4-mini | Georgia | ledger | 65.7% (46/70) | 83.6% (46/55) | 43.5% (20/46) |
| 5.4-mini | Georgia | baseline | 63.3% (38/60) | 69.1% (38/55) | 34.2% (13/38) |
| 5.4-mini | Gloria | ledger | 31.4% (22/70) | 51.2% (22/43) | 68.2% (15/22) |
| 5.4-mini | Gloria | baseline | 35.0% (21/60) | 48.8% (21/43) | 76.2% (16/21) |

The 5.4-mini ledger has higher point recall than its baseline against both references (83.6% versus 69.1% for Georgia; 51.2% versus 48.8% for Gloria). Status accuracy favors the ledger against Georgia and the baseline against Gloria. Precision, statuses, agreement granularity and citation judgments depend on unresolved annotation and matching choices. Neither this pattern nor the earlier 4o scores establishes a controlled benefit of persistent state.

## Other primary metrics

Fractions retain numerators and denominators. Lower false closure is better; higher values are better for the other metrics. False closure is conditional on matched reference-unresolved points, not all displayed or gold points. Agreement nonmatches include wrong, ambiguous, incomplete or differently grouped terms; they are not all established fabricated agreements.

| Model | Reference | System | False closure | Response links | Agreement precision | Agreement recall |
| --- | --- | --- | --- | --- | --- | --- |
| 4o-mini | Georgia | ledger | 14/37 | 21/26 | 0/3 | 0/3 |
| 4o-mini | Georgia | baseline | 4/32 | 17/23 | 0/1 | 0/3 |
| 4o-mini | Gloria | ledger | 2/4 | 13/20 | 0/3 | 0/8 |
| 4o-mini | Gloria | baseline | 1/3 | 11/18 | 0/1 | 0/8 |
| 5.4-mini | Georgia | ledger | 20/45 | 31/33 | 1/6 | 1/3 |
| 5.4-mini | Georgia | baseline | 19/37 | 23/26 | 1/7 | 1/3 |
| 5.4-mini | Gloria | ledger | 1/4 | 17/21 | 0/6 | 0/8 |
| 5.4-mini | Gloria | baseline | 1/4 | 18/20 | 1/7 | 1/8 |

## Run and reference provenance

- Held-outs: 350, 878, 580, 599, 814. Practice 428 is excluded.
- Georgia: 14 submitted checkpoints, 55 repeated point entries, three agreement entries, one saved final-599 draft. Gloria: 15 submissions, 48 point entries, nine agreement entries. On the shared 14 checkpoints, Gloria contributes 43 point and eight agreement entries.
- Both original label folders were listed again and all ten files fetched again from Drive for this scoring pass. Their bytes match the retained originals. See current-drive-source-hashes.json.
- GPT-4o-mini uses the original complete 350/878 batch plus the completed resumed 580/599/814 batch. Its previous explicit AI matches and numeric scores are retained unchanged; score.py checks exact reproduction of the earlier summary when that adjacent package is available.
- GPT-5.4-mini has 74 sequential ledger updates, 97 ledger calls including 23 bounded repairs, and 15 single-call baseline analyses. One unrecoverable ledger update at turn 8 of 350 is recorded; the last valid state is retained and the next update at turn 9 succeeds. All 15 saved ledger checkpoints have fresh successful updates. The same original failed outputs are replayed without purchasing another request.
- The continuation adapter changes evaluation failure handling, not the ledger-v8 application prompt or validator. It is a separate runner revision and must be reported. Original failed attempts remain preserved: two additional successful response events that repeated the same failed update, plus one connection-error event, beyond the 112 response events used by the selected trajectory. A connection-error event does not establish a billed gateway request.
- Both systems use the same model within each comparison and identical prefixes. The ledger gets previous state and many more calls; the baseline gets an empty ledger and one call per checkpoint, without model repair. This is not an equal-budget persistence ablation. Neither arm runs the end-of-session final-review stage.

## Matching policy and interpretation

Use the same participant and substantive position, compatible material numbers, direction and conditions, with the visible originating turn to identify an abbreviated title. Explicitly conflicting wording is not repaired from citations. For a merged evolving reference choose its latest visible proposal; a model item matches at most one reference, and vice versa. A wrong status never disqualifies an identity match. Split/composite records and omitted conditions remain flagged instead of receiving multiple credits.

For response-link accuracy, inspect whether the cited other-participant turns substantively answer the matched point. Missing, earlier or unrelated citations fail. A valid rejection or counterproposal can count as a response without forming an agreement. Agreement matching requires the same material allocation and parties; public three-of-each totals can establish complementary retained shares when party direction and a complete allocation are already explicit. Unbound me/you or a recipient-free quantity list is not silently filled in from the transcript in the primary scores.

Local agreement sensitivities separately allow evidence-based party binding or limited component credit for a compound prediction. They do not certify extra unsupported terms, resolve all grouping uncertainty, or provide confidence intervals. Point matches have uncertainty too. Explicit mapping choices and reasons are in the two match-decisions files, the HTML audit and all scoring inputs. The scorer's reviewed flag denotes AI inspection only, never human approval. Status and system identity were visible during matching.

## Reproduce and finish

Run `python3 score.py` and `python3 build_report.py` in this folder; standard Python only, no model calls or credentials. The unchanged existing scorer validates IDs, checkpoint prefixes, future citations and one-to-one matching. scores.csv contains aggregate numerators/denominators; checkpoint-scores.csv contains every checkpoint. The LaTeX appendix contains all 112 shared-scope scoring rows.

Human reviewers still need to confirm Georgia's final submission, reconcile point/status/agreement conventions and inspect the semantic matches before replacing provisional tables with adjudicated accuracy. Preserve both original exports and any later corrected reference separately. Five dialogues and their repeated prefixes are a small correlated pilot; no significance testing or model-superiority conclusion is supplied.

Sources: [Georgia labels](https://drive.google.com/drive/folders/1K3q78WBW9bzjdFdUIf-KQ4cjB8ckLWx-), [Gloria labels](https://drive.google.com/drive/folders/1C8Nqow_5wTdN7XZcIU5eobkalOirWi9v), [current calibration rules](https://docs.google.com/spreadsheets/d/1E1AtLzkJ_DuCr-Z9FuLwHR_vLHeyw9StjZoRJQ36y7k/edit).
