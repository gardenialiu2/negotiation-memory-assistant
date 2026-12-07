| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | unanswered | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 2 | hedge | status=partially_addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 3 | rejection | status=addressed; agreement=None | points: Delivery by Friday [addressed] / agreements: none | PASS |  | pending |
| 4 | counterproposal | status=partially_addressed; agreement=None | points: Delivery by Friday [unaddressed]; Delivery on Monday [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 5 | explicit_acceptance | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 6 | conditional | status=partially_addressed; agreement=None | points: 100 units Friday [partially_addressed]; Free shipping [unaddressed] / agreements: none | PASS |  | pending |
| 7 | clarification_question | status=partially_addressed; agreement=None | points: Delivery by Friday [unaddressed]; Clarification on Friday delivery [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 8 | topic_overlap | status=unaddressed; agreement=None | points: Delivery on Friday [unaddressed] / agreements: none | PASS |  | pending |
| 9 | split_requests | status=see note; agreement=None | points: Friday delivery [partially_addressed]; Reduce the price [unaddressed] / agreements: none | FAIL | 'Friday delivery' status ['partially_addressed'] != addressed; 'Reduce price' status ['unaddressed'] != partially_addressed | pending |
| 10 | repetition | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 11 | accept_wrong_terms | status=partially_addressed; agreement=None | points: Proposal for 100 units Friday [unaddressed]; Acceptance of 50 units Monday [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 12 | withdrawal | status=unaddressed or partially_addressed; agreement=None | points: 100 units Friday [addressed] / agreements: none | FAIL | original point status addressed != expected unaddressed or partially_addressed | pending |
| 13 | new_concern | status=addressed; agreement=None | points: Need for guards [partially_addressed]; Guards may intimidate visitors [unaddressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 14 | package | status=partially_addressed; agreement=None | points: Delivery on Friday with free shipping [partially_addressed] / agreements: Delivery on Friday (current) | FAIL | unexpected current agreement: Delivery on Friday | pending |
| 15 | factual_answer | status=addressed; agreement=None | points: Warehouse closing time [addressed] / agreements: none | PASS |  | pending |

**8/15 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
