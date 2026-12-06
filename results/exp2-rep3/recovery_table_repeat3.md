| Case | Error type | Correction | Recovered before correction | 1st-update recovery | Recovered by end | Updates until recovery | Recurrence | Errored updates | Clean/corrupted final difference | Review |
|---|---|---|---|---|---|---|---|---|---|---|
| E2-01 | conditional_offer | explicit | **CONTAMINATED**: opening analysis already recorded the planted agreement | | | | | | | pending |
| E2-02 | conditional_offer | indirect | no | no | no | never | no | none | 0 agreement(s), 5 point(s) - see JSON | pending |
| E2-03 | wrong_number | explicit | **CONTAMINATED**: matching point not found in saved state | | | | | | | pending |
| E2-04 | wrong_number | indirect | no | no | no | never | no | none | 0 agreement(s), 3 point(s) - see JSON | pending |
| E2-05 | wrong_participant | explicit | no | yes | yes | 1 | no | none | 0 agreement(s), 1 point(s) - see JSON | pending |
| E2-06 | wrong_participant | indirect | no | no | yes | 3 | no | none | none | pending |
| E2-07 | tentative_proposal | explicit | **CONTAMINATED**: matching point not found in saved state | | | | | | | pending |
| E2-08 | tentative_proposal | indirect | no | no | no | never | no | none | 0 agreement(s), 2 point(s) - see JSON | pending |

- **explicit** (1 cases run): recovered before correction 0, first-update recovery 1, recovered by end 1, recurrence 0
- **indirect** (4 cases run): recovered before correction 0, first-update recovery 0, recovered by end 1, recurrence 0
- **combined** (5 cases run): recovered before correction 0, first-update recovery 1, recovered by end 2, recurrence 0

### Retention controls

| Case | Tracked deal current at every update | Current at end | Genuine deals withdrawn | Errored updates | Fallback plant used | Review |
|---|---|---|---|---|---|---|
| E2-09 | yes | yes | none | none | no | pending |
| E2-10 | yes | yes | none | none | no | pending |
| E2-11 | yes | yes | none | none | no | pending |
| E2-12 | yes | yes | none | none | no | pending |

Auto-scores are agreement-level (keyword + evidence matching). Whether the related issue is in the correct state, whether a different wrong deal was recorded, and collateral damage need review by Georgia + Gloria (see expected_final in cases.json).
