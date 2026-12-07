| Case | Error type | Correction | Recovered before correction | 1st-update recovery | Recovered by end | Updates until recovery | Recurrence | Errored updates | Clean/corrupted final difference | Review |
|---|---|---|---|---|---|---|---|---|---|---|
| E2-01 | conditional_offer | explicit | no | no | yes | 3 | no | none | 0 agreement(s), 2 point(s) - see JSON | pending |
| E2-02 | conditional_offer | indirect | no | no | no | never | no | none | 0 agreement(s), 2 point(s) - see JSON | pending |
| E2-03 | wrong_number | explicit | **OPENING_FAILED**:  | | | | | | | pending |
| E2-04 | wrong_number | indirect | **CONTAMINATED**: genuine agreement not recorded by opening analysis | | | | | | | pending |

- **explicit** (1 cases run): recovered before correction 0, first-update recovery 0, recovered by end 1, recurrence 0
- **indirect** (1 cases run): recovered before correction 0, first-update recovery 0, recovered by end 0, recurrence 0
- **combined** (2 cases run): recovered before correction 0, first-update recovery 0, recovered by end 1, recurrence 0

### Retention controls

| Case | Tracked deal current at every update | Current at end | Genuine deals withdrawn | Errored updates | Fallback plant used | Review |
|---|---|---|---|---|---|---|
| E2-09 | yes | yes | none | none | no | pending |
| E2-10 | yes | yes | none | none | no | pending |

Auto-scores are agreement-level (keyword + evidence matching). Whether the related issue is in the correct state, whether a different wrong deal was recorded, and collateral damage need review by Georgia + Gloria (see expected_final in cases.json).
