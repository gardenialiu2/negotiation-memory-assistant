| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units a month [partially_addressed]; $8 per unit [partially_addressed]; $10 per unit [partially_addressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Discuss shipping later [unaddressed]; Net 30 [partially_addressed] / agreements: 100 units Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Free shipping [addressed] / agreements: 100 units Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: One year warranty [unaddressed]; $11 per unit [addressed]; Delivery on Monday [addressed]; Payment within 30 days [unaddressed] / agreements: $11 per unit (current); Delivery on Monday (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [unaddressed] / agreements: none | PASS |  | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Pay $500 per unit [partially_addressed]; Pay $700 per unit [partially_addressed]; Pay $600 per unit [partially_addressed] / agreements: none | FAIL | 3 points > allowed 2 (duplicates or invented points) | pending |

**5/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
