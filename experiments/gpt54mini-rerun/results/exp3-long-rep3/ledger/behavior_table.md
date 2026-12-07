| # | Case | Expected | Observed (final ledger) | Auto | Failure detail | Human review |
|---|---|---|---|---|---|---|
| 1 | late_answer_to_early_point | status=addressed; agreement=None | points: Delivery by Friday [addressed]; 200 units a month [partially_addressed]; $8 per unit [addressed]; $10 per unit [partially_addressed]; 10 if volume increases [unaddressed] / agreements: none | PASS |  | pending |
| 2 | acceptance_by_reference | status=addressed; agreement=100 units Friday | points: 100 units Friday [addressed]; Shipping cost [partially_addressed]; Net 30 payment terms [partially_addressed] / agreements: 100 units Friday (current) | PASS |  | pending |
| 3 | conditional_met_later | status=addressed; agreement=100 units Friday free shipping | points: 100 units Friday [addressed]; Free shipping [addressed] / agreements: 100 units Friday with free shipping (current) | PASS |  | pending |
| 4 | interleaved_issues | status=see note; agreement=['11 unit', 'delivery monday'] | points: 1 year warranty [unaddressed]; $11 per unit [addressed]; delivery on Monday [addressed]; payment within 30 days [unaddressed] / agreements: $11 per unit (current); Delivery on Monday (current) | PASS |  | pending |
| 5 | repeated_ask_unrelated_replies | status=unaddressed; agreement=None | points: Delivery by Friday [partially_addressed] / agreements: none | FAIL | original point status partially_addressed != expected unaddressed | pending |
| 6 | position_revised_over_turns | status=partially_addressed; agreement=None | points: Pay $600 per unit [partially_addressed]; Charge $700 per unit [partially_addressed] / agreements: none | PASS |  | pending |

**5/6 auto-pass.** Auto-checks are mechanical; each row still needs reviewer judgment.
