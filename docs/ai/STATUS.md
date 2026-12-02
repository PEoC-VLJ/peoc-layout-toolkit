# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-02 (rc5)

## Milestones
| ID | Result | Commit / tag |
|---|---|---|
| Baseline v0.4.0.dev6 | frozen | 8ecc551, `v0.4.0.dev6-baseline` |
| SA-001 baseline audit | accepted | 33882e6 (+25114dc root-layout fix) |
| SA-002 passive probe extraction, sparse FEM, SG13G2 profile | accepted | 307e463, `sa002-implementation` |
| SA-003 MOSFET R_DS(on), PSP/ngspice coupling | accepted | 5853d0f + 32822a3, `sa003-implementation` |
| SA-004 current density, EM screening, native 2.5D | accepted with restrictions (Test H PARTIAL PASS) | 54afc65, `sa004-implementation` |
| SA-005 scalable extraction, NG10..NG1000 benchmarks | accepted with scientific restrictions | 03261e2, `sa005-implementation` |
| SA-006 constrained Metal3 shape optimisation | accepted with scientific restrictions (assessor, 2026-11-29) | 4d60c3b, `sa006-implementation` |
| SA-007 independent validation, positioning, handover | accepted with scientific restrictions (assessor, 2026-11-29): C, E, F PARTIAL PASS | cfe2f4f, `sa007-implementation` |
| SA-008 release consolidation, 0.5.0rc1 | accepted; stable 0.5.0 NOT approved (rc4 approved for user test; review fixes -> rc5) | 38763aa `sa008-implementation`; delivery `v0.5.0rc5` (rc1-rc4 kept) |

Last full acceptance run: 500 passed, 0 failed, 0 skipped (SA-008, dcfbc00, PSP required, 42.7 min).

## SA-006 outcome (docs/SA-006/REPORT.md; corrections in docs/SA-007/SA-006_ERRATA.md)
- NG200 header+comb -0.409 / -0.464 % vs SA-005 taper (165-504x empirical budget), -5.3 % vs uniform; 15 mA EM-feasible.
- NG50: automated 0.05 % WORSE than the manual taper. NG1000 transfer -14 % R (h 0.15, unrefined), EM INFEASIBLE_PROVEN.
- Finalists Examples/sa006_results/; library Examples/README.md; caches validation/sa006/*/cache (git-ignored, keep).
## SA-008 outcome (docs/SA-008/REPORT.md)
- F-C1: cut classified, estimator selected (complete -> KCL flux, partial -> line integral); EM only on complete single cuts.
- F-C2: root cause fixed (closed patch membership); 0.5 % conformity gate; notch-triangle mesh fix; MOS changes <= 4e-7.
- Drain-side proof in production (26.78/26.78/26.87 mA, SA-007 reproduced). GUI verified in real KLayout; 6 GUI defects fixed.
- Install: copy resources/PEoC_Probe_Resistance.lym to <KLayout home>/pymacros + PEOC_REPO (process or registry). Guides docs/SA-008/.
- rc3/rc4 (RELEASE_CORRECTION.md s.1-6): import fix, layout watcher, registry; Extract/Compare in a `klayout_app -b` worker
  (GIL blocks threads), single dialog, source-tab Draw, zoom arrows; scripted sessions docs/SA-008/session*/ (not mouse).
- rc5 (s.7, assessor review): A10/A11, wording, overlay after undo, stale view after reopen; EM worker==in-process (5 cases).
## Next
- Deadline Fri 2026-12-04: user acceptance test docs/SA-008/ACCEPTANCE_TEST.md (rc5), then assessor approval of 0.5.0. Entry point docs/DELIVERY.md. No SA-009/push.
  Development frozen (assessor). Publication prep: Apache-2.0 LICENSE/NOTICE/CITATION.cff, third_party/THIRD_PARTY_NOTICES.md;
  open: provenance of Examples/1.gds, inverter.gds; private repo first; backup C:/Users/jduro/peoc_backup/*.bundle.
## Open items
- PSP reference plane (RSW1 vs contact/diffusion) unresolved; needs Kelvin structures (SA-007 REPORT s.4).
- Metal1 contact segmentation NOT DEMONSTRATED; needs a contact/diffusion model (separate directive).
- Full-stack comparator designed only (prior_art.md s.5). Legacy ZIP installer ships the dev6 app. Native 2.5D needs OpenGL.
- .claude/ and docs/directives/README.md are untracked user files.
