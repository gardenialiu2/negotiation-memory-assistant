# Completed reruns and remaining review

All nine jobs completed on November 26, 2026. Model: gpt-5.4-mini; prompt: ledger-v8. Three repeats reuse the same cases; these are not independent samples of new negotiations. No new CaSiNo or Simulation 5 model calls were made.

| Experiment 3 | Ledger | One-shot baseline |
|---|---:|---:|
| 15 short cases × 3 | 25/45 | 26/45 |
| 6 long cases × 3 | 16/18 | 15/18 |
| Combined | 41/63 | 41/63 |

There is no aggregate advantage on the automatic checks. The ledger passes position_revised_over_turns in 3/3 repeats versus 0/3 for baseline; baseline passes repeated_ask_unrelated_replies in 3/3 versus 1/3 for ledger. Both pass acceptance_by_reference in 3/3. All E3 case-level processing-error lists are empty.

| Experiment 2 | Scoreable | Before correction | Newly recovered at correction | By end |
|---|---:|---:|---:|---:|
| Explicit | 12 | 3 | 7 | 12 |
| Indirect | 12 | 4 | 5 | 12 |
| All planted | 24 | 7 | 12 | 24 |

The frozen scorer's first_update_recovery flag is cumulative: 19 includes seven earlier recoveries. It must not be reported as 19 newly recovered at the correction. The other five first recover at the next conversational update. No recurrence or contaminated/opening-failed attempt was recorded. All 12 controls retain their tracked agreement at every update, without fallback injection.

E2 made 200 additional update-retry calls: 72, 56 and 72 by repeat. Each may separately invoke the app's single validation-repair call. E2-06 repeat 2's corrupted u15 still ends in error and is skipped by the agreement-level scorer; later recovery is recorded. These are not error-free single-update results.

Agreement-level recovery does not establish correct issue state. In E2-05 repeat 1, u15 retains the false payment agreement; u16 withdraws it but leaves its payment point addressed/rejected. The fixture expects that payment issue to remain pending. The point stays addressed through u18. Full-state classification, collateral damage and replacement errors require human review.

Selected E3 traces checked in the per-case updates:

- package, repeat 1: a current delivery agreement appears at turn 2 after only partial acceptance of a package.
- withdrawal, repeat 1: turn 3 withdraws the agreement but leaves its point addressed.
- factual_answer, repeat 1: turn 2 records the warehouse closing time as an agreement.
- topic_overlap, repeat 1: unrelated Friday meeting talk marks delivery partially addressed at turn 2.
- repeated_ask_unrelated_replies, repeat 1: unrelated traffic talk changes status at turn 2, persisting through turn 6.
- position_revised_over_turns, repeat 1: the price point retains its identity as it changes at turns 3 and 5; the counterproposal appears at turn 4.
- acceptance_by_reference, repeat 1: an agreement citing u1 and u8 appears at turn 8.
- conditional_met_later: the first current agreement appears at turn 5 in all three repeats.

Automatic failures are not all model errors. For example, split_requests repeat 1 has two distinct points, but the scorer fails to match “Lower price” against the expected keyword “Reduce”; status expectations also fail. Expectations, matching and all remaining case verdicts need human review. No prompt, expectations or scorer were tuned after seeing these new outcomes.

The local main.tex updates methods, model descriptions, results, case tables, mechanisms, limitations, abstract and conclusion. Earlier gpt-4o-mini outputs remain separate. E1 sections are unchanged, as requested. Their completed-annotation claims, empty results, and reserved-dialogue references remain flagged for the authors. The other Simulation 5 archive/model remains unverified. Other paper placeholders still require completion.

The new source has not been successfully compiled or synced to Overleaf: the built-in compiler returned a connection error twice, and native browser access timed out twice. The package contains the source and diff for review; do not mistake it for a verified submission-ready PDF.
