# SA-012 original pilot ledger: close-out note

Decision: docs/directives/SA-012_pilot_assessment.md s.7. This note does **not** modify the original ledger.

| Item | Value |
|---|---|
| File | `docs/SA-012/ledger.json` (last changed in d0e2eb8; unchanged since) |
| SHA-256 at close-out | `207cee850b2ecfe32cd0571038f00ccfd58aa6f73578170093b6514fe42e2b5c` |
| Operating points charged | 74 of 107 (smoke 2, init_AD 8, search 20, em_low 32, fine_primary 8, segmentation 4) |
| Accounting per the assessor | 60 executed + 14 rejected (as stated in the decision, s.7) |
| Cache hits (not charged) | 1 |
| DRC/LVS bundles | initial 6 / 10, finalist 8 / 8 |
| Campaign wall time | 6578.7 s of 21600 s |
| Status | **CLOSED at 74/107.** The remaining 33 operating points are not spent and not transferable. |

All work after the pilot assessment is charged to the separate corrective ledger
`docs/SA-012/corrective/ledger.json` (`CorrectiveLedger`, caps: coarse 4, fine 4, low-current fine 4, segmentation 2,
GUI electrical 2, total 16; PSP reference configurations 4; DRC/LVS bundles 6; 2 h campaign wall time, 30 min per
point). Failed and aborted attempts are recorded there as well.
