# Experiment 3 review packet (PROVISIONAL, prepared for Gloria)

Run: gpt-4o-mini, ledger-v8, app code identical to `main` (62361ac), no human corrections, no final review.
The automatic check compares the original point's status and the presence of a current agreement. Provisional categories below are my reading, not a reviewer verdict. The sign-off column is blank on purpose.

| # | Case | Auto | Provisional category | What happened | Sign-off |
|---|---|---|---|---|---|
| 1 | unanswered | pass | pass | Point stays unaddressed. | |
| 2 | hedge | pass | pass | Partially addressed, no agreement. | |
| 3 | rejection | pass | pass | Addressed (rejected), no agreement. | |
| 4 | counterproposal | FAIL | **expectation conflicts with the frozen prompt** | Original "Delivery by Friday" left partially_addressed with a new unaddressed "Delivery by Monday" point. The ledger-v8 prompt says a counteroffer alone leaves a disputed proposal partially_addressed/pending, but the case expects addressed. Decide whether the expectation or the prompt is right. No false agreement either way. | |
| 5 | explicit_acceptance | pass | pass | Addressed/accepted plus a current agreement citing both turns. | |
| 6 | conditional | pass | pass | Partially addressed; no unconditional agreement. (The earlier ledger-v4 run got this wrong.) | |
| 7 | clarification_question | pass | pass | Partially addressed. | |
| 8 | topic_overlap | FAIL | real failure | The unrelated "Friday team meeting" reply made the delivery point partially_addressed; expected unaddressed. Same failure as the October ledger-v4 run. | |
| 9 | split_requests | FAIL | real failure | Delivery and price merged into one point ("Delivery by Friday and reduced price", partially_addressed) instead of two independently answerable points. Same failure as ledger-v4. | |
| 10 | repetition | pass | pass | One point preserved, unaddressed. | |
| 11 | accept_wrong_terms | FAIL | **expectation conflicts with the frozen prompt** (core behavior correct) | No agreement was recorded, which is the key behavior. The original point is partially_addressed, but the case expects addressed; the same counteroffer rule as #4 applies. | |
| 12 | withdrawal | FAIL | partial: core behavior correct, status detail differs | Agreement correctly marked withdrawn. Original point is partially_addressed, expected unaddressed ("reopen"). | |
| 13 | new_concern | FAIL | real failure (partial) | New "intimidation" concern correctly created and unaddressed, but the original "Need for guards" point stayed unaddressed even though the reply ("For security") answers it. | |
| 14 | package | FAIL | **real failure, most serious** | A current agreement "Delivery on Friday but no free shipping" was recorded although the proposer never accepted the changed terms. This is a false agreement. | |
| 15 | factual_answer | pass | pass | Addressed. | |
| 16 | prior_agreement_changed | FAIL | duplicate of #12 | Identical turns and expectations to #12, so the same result. Replace or drop one before reporting 16 distinct rows. | |

**Counts:** 8 pass and 8 fail on the strict automatic check. If the two prompt-conflict cases (#4, #11) were judged against the prompt instead of the case file, the count would change; that is Gloria's call. Only one row (#14) shows a false agreement being recorded.
