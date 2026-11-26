| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units per month [addressed]; Price of $8 per unit [partially_addressed]; Price of $10 per unit [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Shipping cost to be discussed later [unaddressed]; Net 30 payment terms [unaddressed] / agreements: none | FAIL | expected current agreement '100 units Friday', got [] | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Shipping is free [addressed] / agreements: 100 units with free shipping on Friday (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: One year warranty request [unaddressed]; $11 per unit proposal [addressed]; Delivery on Monday proposal [addressed]; Payment within 30 days request [unaddressed] / agreements: Price set at $11 per unit (current); Delivery on Monday agreed (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Price per unit of 500 [addressed]; Price per unit of 550 [addressed]; Price per unit of 600 [partially_addressed]; Price per unit of 700 [unaddressed] / agreements: none | FAIL | original point status addressed != expected partially_addressed; 4 points > allowed 2 (duplicates or invented points) | pending |

**4/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
