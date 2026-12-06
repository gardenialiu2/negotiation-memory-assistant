| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | unanswered | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 2 | hedge | status=partially_addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 3 | rejection | status=addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 4 | counterproposal | status=partially_addressed; agreement=None | points: Delivery by Friday [unaddressed]; Delivery by Monday [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 5 | explicit_acceptance | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 6 | conditional | status=partially_addressed; agreement=None | points: 100 units Friday [partially_addressed]; Shipping is free [unaddressed] / agreements: none | PASS |  | pending |
| 7 | clarification_question | status=partially_addressed; agreement=None | points: Delivery by Friday [unaddressed]; Clarification on Friday delivery [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 8 | topic_overlap | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 9 | split_requests | status=see note; agreement=None | points: Friday delivery [partially_addressed]; Price reduction [unaddressed] / agreements: none | FAIL | 'Friday delivery' status ['partially_addressed'] != addressed; no point matching 'Reduce price' | pending |
| 10 | repetition | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 11 | accept_wrong_terms | status=partially_addressed; agreement=None | points: 100 units Friday [partially_addressed]; 50 units Monday [unaddressed] / agreements: none | PASS |  | pending |
| 12 | withdrawal | status=unaddressed or partially_addressed; agreement=None | points: 100 units Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 13 | new_concern | status=addressed; agreement=None | points: Need for guards [unaddressed]; Concern about intimidating visitors [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected addressed | pending |
| 14 | package | status=partially_addressed; agreement=None | points: 100 units delivery on Friday [addressed]; Free shipping [unaddressed] / agreements: Delivery on Friday for 100 units (current) | FAIL | original point status addressed != expected partially_addressed; unexpected current agreement: Delivery on Friday for 100 units | pending |
| 15 | factual_answer | status=addressed; agreement=None | points: Warehouse closing time [addressed] / agreements: none | PASS |  | pending |

**9/15 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
