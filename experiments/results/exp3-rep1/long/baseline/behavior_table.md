| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units a month [unaddressed]; Price per unit $8 [partially_addressed]; Price per unit $10 [unaddressed]; Consider price if volume goes up [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Shipping cost discussion [unaddressed]; Payment terms Net 30 [unaddressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Shipping is free [unaddressed] / agreements: Delivery of 100 units on Friday with free shipping. (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: One year warranty [unaddressed]; $11 per unit [addressed]; Delivery on Monday [addressed]; Payment within 30 days [unaddressed] / agreements: Price of $11 per unit accepted (current); Delivery on Monday accepted (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Price per unit of 500 [partially_addressed]; Price per unit of 550 [partially_addressed]; Price per unit of 600 [partially_addressed]; Price per unit of 700 [unaddressed] / agreements: none | FAIL | 4 points > allowed 2 (duplicates or invented points) | pending |

**4/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
