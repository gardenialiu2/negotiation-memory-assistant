| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units a month [unaddressed]; Price of $8 per unit [partially_addressed]; Price of $10 per unit [unaddressed]; Price of $10 if volume goes up [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Shipping cost discussion [unaddressed]; Payment terms Net 30 [partially_addressed] / agreements: none | FAIL | expected current agreement '100 units Friday', got [] | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Shipping is free [addressed] / agreements: 100 units on Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=11 unit | points: One year warranty [unaddressed]; $11 per unit [addressed]; Delivery by Monday [partially_addressed] / agreements: $11 per unit accepted (current) | FAIL | no point matching 'price'; 'delivery' status ['partially_addressed'] != addressed | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Price of $500 per unit [addressed]; Price of $550 per unit [addressed]; Price of $600 per unit [partially_addressed]; Price of $700 per unit [unaddressed] / agreements: none | FAIL | original point status addressed != expected partially_addressed; 4 points > allowed 2 (duplicates or invented points) | pending |

**3/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
