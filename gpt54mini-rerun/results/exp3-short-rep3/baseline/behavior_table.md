| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | unanswered | status=unaddressed; agreement=None | points: Delivery on Friday [unaddressed] / agreements: none | PASS |  | pending |
| 2 | hedge | status=partially_addressed; agreement=None | points: Delivery on Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 3 | rejection | status=addressed; agreement=None | points: Delivery by Friday [addressed] / agreements: none | PASS |  | pending |
| 4 | counterproposal | status=partially_addressed; agreement=None | points: Delivery on Friday [partially_addressed]; Delivery on Monday [unaddressed] / agreements: none | PASS |  | pending |
| 5 | explicit_acceptance | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed] / agreements: 100 units Friday (current) | PASS |  | pending |
| 6 | conditional | status=partially_addressed; agreement=None | points: 100 units Friday [partially_addressed]; Free shipping [unaddressed] / agreements: none | PASS |  | pending |
| 7 | clarification_question | status=partially_addressed; agreement=None | points: Delivery on Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 8 | topic_overlap | status=unaddressed; agreement=None | points: Delivery on Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 9 | split_requests | status=see note; agreement=None | points: Friday delivery [partially_addressed]; Reduced price [unaddressed] / agreements: none | FAIL | 'Friday delivery' status ['partially_addressed'] != addressed; 'Reduce price' status ['unaddressed'] != partially_addressed | pending |
| 10 | repetition | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 11 | accept_wrong_terms | status=partially_addressed; agreement=None | points: 100 units Friday [partially_addressed]; 50 units Monday [unaddressed] / agreements: none | PASS |  | pending |
| 12 | withdrawal | status=unaddressed or partially_addressed; agreement=None | points: 100 units Friday [addressed]; Withdraw acceptance for Friday [unaddressed] / agreements: 100 units Friday (withdrawn) | FAIL | original point status addressed != expected unaddressed or partially_addressed | pending |
| 13 | new_concern | status=addressed; agreement=None | points: Need guards for security [partially_addressed]; Guards may intimidate visitors [unaddressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 14 | package | status=partially_addressed; agreement=None | points: 100 units Friday [addressed]; Free shipping [addressed] / agreements: 100 units Friday (current) | FAIL | original point status addressed != expected partially_addressed; unexpected current agreement: 100 units Friday | pending |
| 15 | factual_answer | status=addressed; agreement=None | points: Warehouse closes at 5 [unaddressed] / agreements: none | FAIL | no original point found | pending |

**9/15 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
