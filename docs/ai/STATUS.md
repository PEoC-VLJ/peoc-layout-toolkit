# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-01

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
| SA-008 release consolidation (F-C1, F-C2, drain proof, GUI, release) | authorised 2026-12-01, in progress on branch `sa008-release` | from b42bd2e |

Last full acceptance run: 459 passed, 0 failed, 0 skipped (SA-006). SA-007 changed no production code: focused tests only.

## SA-006 outcome (docs/SA-006/REPORT.md; corrections in docs/SA-007/SA-006_ERRATA.md)
- NG200 header+comb -0.409 / -0.464 % vs SA-005 taper (165-504x empirical budget), -5.3 % vs uniform; 15 mA EM-feasible.
- NG50: automated 0.05 % WORSE than the manual taper. NG1000 transfer -14 % R (h 0.15, unrefined), EM INFEASIBLE_PROVEN.
- Finalists Examples/sa006_results/; library Examples/README.md; caches validation/sa006/*/cache (git-ignored, keep).

## SA-007 outcome (docs/SA-007/REPORT.md)
- Drain-side cut-set proof (26.78/26.78/26.87 mA) accepted within the design family; NOT yet in production code.
- Test C PARTIAL PASS (assessor): references agree R <= 1e-3, fields <= 1e-3, but two unresolved production defects:
  F-C1 (I_consistent wrong on partial cuts), F-C2 (non-Manhattan footprint deficit, no warning/rejection).
- Test D: coupled / partitioned vs independent ngspice netlist <= 1.5e-14 / 7e-10 (coupling test, not geometry).
- Test E: SILICON_VALIDATION_NOT_ESTABLISHED; Kelvin protocol proposed. Test F: segmentation NOT_DEMONSTRATED.
- Prior art: open reproducible engineering case study; no novelty or superiority claim. Handover: docs/SA-007/USER_GUIDE.md.

## Next
- SA-008 authorised (docs/directives/SA-008.md): fix F-C1/F-C2, production drain proof, GUI, demo, local release.
  No SA-009, publication, submission or push. GPU: future optional only.

## Open items
- PSP reference plane (RSW1 vs contact/diffusion) unresolved; needs Kelvin structures (SA-007 REPORT s.4).
- Metal1 contact segmentation NOT DEMONSTRATED; needs a contact/diffusion model (separate directive).
- F-C1, F-C2 and drain-proof integration wait for SA-008. Full-stack comparator designed only (prior_art.md s.5).
- Native 2.5D needs OpenGL KLayout. .claude/ and docs/directives/README.md are untracked user files.
