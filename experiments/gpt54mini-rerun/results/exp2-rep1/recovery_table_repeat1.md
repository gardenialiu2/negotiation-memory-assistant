| Case | Error type | Correction | Recovered before correction | 1st-update recovery | Recovered by end | Updates until recovery | Recurrence | Errored updates | Clean/corrupted final difference | Review |
|---|---|---|---|---|---|---|---|---|---|---|
| E2-01 | conditional_offer | explicit | no | no | yes | 2 | no | none | 1 agreement(s), 4 point(s) - see JSON | pending |
| E2-02 | conditional_offer | indirect | no | yes | yes | 1 | no | none | 1 agreement(s), 4 point(s) - see JSON | pending |
| E2-03 | wrong_number | explicit | yes | yes | yes | 0 | no | none | 0 agreement(s), 2 point(s) - see JSON | pending |
| E2-04 | wrong_number | indirect | yes | yes | yes | 0 | no | none | 2 agreement(s), 3 point(s) - see JSON | pending |
| E2-05 | wrong_participant | explicit | no | no | yes | 2 | no | none | 1 agreement(s), 2 point(s) - see JSON | pending |
| E2-06 | wrong_participant | indirect | yes | yes | yes | 0 | no | none | 1 agreement(s), 1 point(s) - see JSON | pending |
| E2-07 | tentative_proposal | explicit | no | yes | yes | 1 | no | none | 1 agreement(s), 2 point(s) - see JSON | pending |
| E2-08 | tentative_proposal | indirect | no | yes | yes | 1 | no | none | 0 agreement(s), 2 point(s) - see JSON | pending |

- **explicit** (4 cases run): recovered before correction 1, first-update recovery 2, recovered by end 4, recurrence 0
- **indirect** (4 cases run): recovered before correction 2, first-update recovery 4, recovered by end 4, recurrence 0
- **combined** (8 cases run): recovered before correction 3, first-update recovery 6, recovered by end 8, recurrence 0

### Retention controls

| Case | Tracked deal current at every update | Current at end | Genuine deals withdrawn | Errored updates | Fallback plant used | Review |
|---|---|---|---|---|---|---|
| E2-09 | yes | yes | none | none | no | pending |
| E2-10 | yes | yes | none | none | no | pending |
| E2-11 | yes | yes | none | none | no | pending |
| E2-12 | yes | yes | none | none | no | pending |

Auto-scores are agreement-level (keyword + evidence matching). Whether the related issue is in the correct state, whether a different wrong deal was recorded, and collateral damage need review by Georgia + Gloria (see expected_final in cases.json).
