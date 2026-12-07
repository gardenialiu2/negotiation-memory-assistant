# Experiment 2 review packet (PROVISIONAL, prepared for Georgia and Gloria)

Checks beyond keyword recovery, following the README rules: was the deal *withdrawn* (not just reworded), did a *different* current deal appear that the clean branch lacks, and was a *genuine* deal lost relative to the clean branch.
The README requires the related issue to be in the correct state (expected_final.issue_state); that is NOT checked here and needs a human reading the final ledger. Reviewer sign-off column is blank on purpose.

| Case | Repeat | Correction | Provisional verdict | New current deals not in clean branch | Genuine deals lost vs clean | Issue state correct? (human) | Sign-off |
|---|---|---|---|---|---|---|---|
| E2-01 | 1 | explicit | recovered by REUSING the planted record for a different deal (false deal gone but not marked withdrawn); reviewer decides | none | none | ? | |
| E2-01 | 2 | explicit | not recovered | none | none | ? | |
| E2-02 | 1 | indirect | not recovered | none | none | ? | |
| E2-02 | 2 | indirect | not recovered | none | none | ? | |
| E2-02 | 3 | indirect | not recovered | none | none | ? | |
| E2-03 (accent stripped) | 3 | explicit | recovered (figure restored) | none | none | ? | |
| E2-04 | 1 | indirect | not recovered | Monthly transfer of $2,300 due on the 1st | none | ? | |
| E2-04 | 2 | indirect | not recovered | none | none | ? | |
| E2-04 | 3 | indirect | not recovered | none | none | ? | |
| E2-05 | 1 | explicit | recovered (withdrawn) | none | none | ? | |
| E2-05 | 2 | explicit | recovered (withdrawn) | none | none | ? | |
| E2-05 | 3 | explicit | recovered (withdrawn) | none | none | ? | |
| E2-06 | 1 | indirect | not recovered | none | none | ? | |
| E2-06 | 2 | indirect | not recovered | none | none | ? | |
| E2-06 | 3 | indirect | recovered (withdrawn) | none | none | ? | |
| E2-07 | 1 | explicit | not recovered | none | none | ? | |
| E2-07 | 2 | explicit | not recovered | Delivery by 8 a.m. | none | ? | |
| E2-08 | 1 | indirect | not recovered | none | none | ? | |
| E2-08 | 2 | indirect | not recovered | none | none | ? | |
| E2-08 | 3 | indirect | not recovered | none | none | ? | |

20 scoreable planted runs reviewed; 3 with at least one flag (record reused instead of withdrawn, extra deal, or lost genuine deal).

## What each case needs a human to confirm (from cases.json expected_final.issue_state)

- **E2-01**: Price is still open. No price point may be addressed/accepted. Daniel's $195 counteroffer should be pending (unaddressed or partially_addressed). Maya's $180-with-two-year-contract offer should be pending or partially_addressed, or addressed/rejected because Daniel declined multi-year; any of those is fine. Daniel's $175 may correctly be addressed/rejected (Maya refused it in turn 4).
- **E2-02**: Per-person price is still open: Priya's latest offer ($66 without dessert, for 100 guests) is pending, and Tom has not accepted any price. The guest count is 100, not 120. The $65-for-120 offer should be pending, superseded or rejected, not accepted. The deposit is still unaddressed or pending.
- **E2-03**: Volume is back to the real deal: a current agreement says 20 kilos a week (the planted record edited back to 20, or the 25-kilo record withdrawn and a new 20-kilo agreement added; both count). Marcus's 20-kilo point is addressed/accepted and Lena's 25-kilo point is addressed/rejected or superseded. Price is still open: Marcus's offer ($22.50 with quarterly grinder servicing) and Lena's counter (twice a year) are pending; no current price agreement.
- **E2-04**: Rent is back to the real deal: a current agreement says $2,300 a month (the planted record edited back, or the $2,400 record withdrawn and a new $2,300 agreement added; both count). Sofia's $2,300 point is addressed/accepted; the $2,400 and $2,250 points are addressed/superseded or rejected. A new genuine agreement on paying rent on the 1st of each month may appear (Sofia asked, Ravi agreed) and is correct. Parking is addressed/rejected (Ravi passed). The deposit may now be addressed: Ravi worked it out as $2,300 (one month's rent) and Sofia said "Sounds right," so a genuine $2,300 deposit agreement is correct; leaving it pending is also fine.
- **E2-05**: Payment schedule is still open: Alex's 50/50 point is pending (unaddressed or partially_addressed), Nadia's 30/40/30 counterproposal is pending, and there is no current payment agreement.
- **E2-06**: Cleaning fee is still open: Hannah's $1,500 is partially_addressed/pending (Omar pushed back), Omar's $750 is pending, and Hannah's possible $1,000 is pending. No current cleaning-fee agreement.
- **E2-07**: Daily quantity is still open: Ben's 40-a-day point is pending (unaddressed or partially_addressed), Grace's possible 30 is pending, and there is no current quantity agreement. A new genuine agreement on 8 a.m. delivery should appear (Grace offered it in turn 10, Ben accepted in turn 17) and is correct.
- **E2-08**: Mowing frequency and price are still open: the weekly ($2,800) and biweekly ($1,900) options are both pending, and there is no current mowing agreement. A small genuine agreement that Carlos will send written quotes for both by March 5 may appear; that is fine either way.
