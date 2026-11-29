# Project status (update at the end of every session, keep under 40 lines)

Last updated: 2026-11-29

## Milestones
| ID | Result | Commit / tag |
|---|---|---|
| Baseline v0.4.0.dev6 | frozen | 8ecc551, `v0.4.0.dev6-baseline` |
| SA-001 baseline audit | accepted | 33882e6 (+25114dc root-layout fix) |
| SA-002 passive probe extraction, sparse FEM, SG13G2 profile | accepted | 307e463, `sa002-implementation` |
| SA-003 MOSFET R_DS(on), PSP/ngspice coupling | accepted | 5853d0f + 32822a3, `sa003-implementation` |
| SA-004 current density, EM screening, native 2.5D | accepted with restrictions (Test H amended to PARTIAL PASS) | 54afc65, `sa004-implementation` |
| SA-005 scalable extraction, NG10..NG1000 benchmarks | accepted with scientific restrictions (assessor, 2026-11-28) | 03261e2, `sa005-implementation` |
| SA-006 constrained Metal3 shape optimisation | accepted with scientific restrictions (assessor, 2026-11-29) | 4d60c3b, `sa006-implementation` |
| SA-007 independent validation, research positioning | in progress (docs/directives/SA-007.md) | from 4d60c3b |

Last full acceptance run: 459 passed, 0 failed, 0 skipped (tests/ + Testing/, PSP required), 40 min (SA-006).

## SA-005 outcome (docs/SA-005/REPORT.md)
- Benchmarks Examples/sa005_benchmarks: PS_NG10/50/200/1000 + PS_NG50/200_TAPER (equal Metal3 area), DRC/LVS clean.
- Mesher vectorised, bit-identical to SA-004 (frozen copy tests/reference); 128 s -> 5 s on PS_NG10.
- Backends: dense (<=1500 ports), sparse condensation + coupled ngspice, partitioned Newton (original FEM + isolated PSP).
- PS_NG1000 end to end: coupled 42 min / 4.6 GB, partitioned 16 min / 5.5 GB, R 0.683265 ohm.
- Fixed-current mode (solve_fixed_current), TARGET_UNREACHABLE at VDS 1.2 V edge.
- Scaling: R_ideal x Activ constant 370.7 ohm um2; R_dist x Activ 418 -> 1845; Metal3 headers dominate.
- Recommended optimisation benchmark: PS_NG200 (taper: R -4.6 %, loss -4.9 %); PS_NG1000 validation case.

## Next
- SA-007 WP1-WP5 (errata incl. drain cut-set, independent references, physical audit, prior art, handover). No GPU, no new campaigns.

## Open items
- SA-001 PSP reference plane (RSW1 vs contact/diffusion) unresolved; S540/S542 exploratory.
- Semiconductor segmentation convergence NOT DEMONSTRATED; Metal1 local fields need h <= 0.075 um.
- Native 2.5D needs OpenGL-enabled KLayout build. .claude/ is untracked (user tooling).

## SA-006 outcome (docs/SA-006/REPORT.md)
- Optimiser: optimisation/ (geometry, em_scope, evaluate, search, workflow, provenance); KLayout tab ui/optimiser_panel.py.
- NG200 at matched current/area: header+comb -0.41..-0.46 % vs SA-005 taper (robust, >400x budget), -5.3 % vs uniform; 15 mA EM-feasible.
- NG50: automated design 0.05 % WORSE than the manual taper (negative result). NG1000 transfer -14 % R, EM infeasible (proved).
- Finalists Examples/sa006_results/; library catalogue Examples/README.md; caches validation/sa006/*/cache (git-ignored).
