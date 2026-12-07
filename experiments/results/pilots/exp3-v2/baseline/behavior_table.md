| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | unanswered | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 2 | hedge | status=partially_addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | PASS |  | pending |
| 3 | rejection | status=addressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected addressed | pending |
| 4 | counterproposal | status=partially_addressed; agreement=None | points: none / agreements: none | FAIL | no original point found; no point matching 'Monday delivery'; processing error: ValueError: Response evidence must come from the other participant after the point was raised: point p2 belongs to Jordan; response_ids=['u1']. Do not cite this participant's own acceptance as their response. | pending |
| 5 | explicit_acceptance | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 6 | conditional | status=partially_addressed; agreement=None | points: 100 units by Friday [partially_addressed]; Free shipping [unaddressed] / agreements: none | PASS |  | pending |
| 7 | clarification_question | status=partially_addressed; agreement=None | points: Delivery on Friday [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected partially_addressed | pending |
| 8 | topic_overlap | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 9 | split_requests | status=see note; agreement=None | points: Friday delivery [partially_addressed]; Price reduction [unaddressed] / agreements: none | FAIL | 'Friday delivery' status ['partially_addressed'] != addressed; no point matching 'Reduce price' | pending |
| 10 | repetition | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 11 | accept_wrong_terms | status=partially_addressed; agreement=None | points: none / agreements: none | FAIL | no original point found; processing error: ValueError: Addressed statuses require response evidence | pending |
| 12 | withdrawal | status=unaddressed; agreement=None | points: 100 units Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 13 | new_concern | status=addressed; agreement=None | points: Need for guards [unaddressed]; Worry about intimidating visitors [unaddressed] / agreements: none | FAIL | original point status unaddressed != expected addressed | pending |
| 14 | package | status=partially_addressed; agreement=None | points: 100 units Friday with free shipping [partially_addressed] / agreements: Delivery on Friday (current) | FAIL | unexpected current agreement: Delivery on Friday | pending |
| 15 | factual_answer | status=addressed; agreement=None | points: none / agreements: none | FAIL | no original point found; processing error: ValidationError: 1 validation error for Prediction
context_utterances
  Extra inputs are not permitted [type=extra_forbidden, input_value=[{'id': 'u1', 'speaker': ...: 2000, 'end_ms': 2900}], input_type=list]
    For further information visit https://errors.pydantic.dev/2.13/v/extra_forbidden | pending |

**6/15 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
