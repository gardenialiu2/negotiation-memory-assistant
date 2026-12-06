| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; Volume of 200 units a month [partially_addressed]; Price of $8 per unit [partially_addressed]; Price of $10 per unit [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Shipping cost discussion [unaddressed]; Payment terms Net 30 [partially_addressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Free shipping [addressed] / agreements: Delivery of 100 units Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: One year warranty [unaddressed]; $11 per unit proposal [addressed]; Delivery on Monday [addressed]; Payment within 30 days [unaddressed] / agreements: Price is $11 per unit (current); Delivery is on Monday (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Payment of 600 per unit [partially_addressed]; Payment of 700 per unit [unaddressed] / agreements: none | PASS |  | pending |

**5/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
