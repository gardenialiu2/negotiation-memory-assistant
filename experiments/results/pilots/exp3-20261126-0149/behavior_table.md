| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | unanswered | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 2 | hedge | status=partially_addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 3 | rejection | status=addressed; agreement=None | points: Delivery by Friday [addressed] / agreements: none | PASS |  | pending |
| 4 | counterproposal | status=addressed; agreement=None | points: Delivery by Friday [partially_addressed]; Delivery by Monday [unaddressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 5 | explicit_acceptance | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 6 | conditional | status=partially_addressed; agreement=None | points: 100 units delivery Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 7 | clarification_question | status=partially_addressed; agreement=None | points: Delivery on Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 8 | topic_overlap | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 9 | split_requests | status=see note; agreement=None | points: Delivery by Friday and reduced price [partially_addressed] / agreements: none | FAIL | 'Friday delivery' status ['partially_addressed'] != addressed | pending |
| 10 | repetition | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 11 | accept_wrong_terms | status=addressed; agreement=None | points: 100 units Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 12 | withdrawal | status=unaddressed; agreement=None | points: 100 units Friday [partially_addressed] / agreements: Delivery of 100 units on Friday (withdrawn) | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 13 | new_concern | status=addressed; agreement=None | points: Need for guards [unaddressed]; Concern about intimidation for visitors [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected addressed | pending |
| 14 | package | status=partially_addressed; agreement=None | points: 100 units Friday with free shipping [addressed] / agreements: Delivery on Friday but no free shipping (current) | FAIL | original point status addressed != expected partially_addressed; unexpected current agreement: Delivery on Friday but no free shipping | pending |
| 15 | factual_answer | status=addressed; agreement=None | points: Warehouse closing time inquiry [addressed] / agreements: none | PASS |  | pending |
| 16 | prior_agreement_changed | status=unaddressed; agreement=None | points: 100 units Friday [partially_addressed] / agreements: Delivery of 100 units on Friday (withdrawn) | FAIL | original point status partially_addressed != expected unaddressed | pending |

**8/16 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
