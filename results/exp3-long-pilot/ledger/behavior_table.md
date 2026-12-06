| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; Volume of 200 units a month [addressed]; Price of 8 dollars per unit [partially_addressed]; Price of 10 dollars per unit [unaddressed]; Price contingent on higher volume [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Payment terms net 30 [unaddressed] / agreements: Delivery of 100 units on Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Shipping is free [unaddressed] / agreements: 100 units Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=11 unit | points: One year warranty [unaddressed]; $11 per unit [addressed]; Delivery by Monday [partially_addressed] / agreements: $11 per unit (current) | FAIL | no point matching 'price'; 'delivery' status ['partially_addressed'] != addressed | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Pay 550 per unit [partially_addressed]; Pay 700 per unit [unaddressed]; Pay 600 per unit [unaddressed] / agreements: none | FAIL | 3 points > allowed 2 (duplicates or invented points) | pending |

**3/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
