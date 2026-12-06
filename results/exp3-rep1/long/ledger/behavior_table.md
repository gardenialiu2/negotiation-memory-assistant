| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units a month [partially_addressed]; Price around 8 dollars per unit [partially_addressed]; Need 10 dollars per unit [partially_addressed]; Consider 10 dollars if volume increases [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Discuss shipping cost later [addressed]; Net 30 payment terms [unaddressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Free shipping condition [addressed] / agreements: 100 units on Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: One year warranty [unaddressed]; $11 per unit [addressed]; Delivery on Monday [addressed]; Payment within 30 days [unaddressed] / agreements: Price set at $11 per unit (current); Delivery on Monday (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Pay 600 per unit [partially_addressed]; Pay 700 per unit [unaddressed] / agreements: none | PASS |  | pending |

**5/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
