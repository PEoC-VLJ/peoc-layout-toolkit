# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-06 (rc6 closeout: v0.5.0rc6 released privately; SA-011 Checkpoint 1 plan submitted)

## Milestones
| ID | Result | Commit / tag |
|---|---|---|
| Baseline v0.4.0.dev6 / SA-001 audit | frozen / accepted | 8ecc551 `v0.4.0.dev6-baseline` / 33882e6 (+25114dc) |
| SA-002 passive probe extraction, sparse FEM, SG13G2 profile | accepted | 307e463, `sa002-implementation` |
| SA-003 MOSFET R_DS(on), PSP/ngspice coupling | accepted | 5853d0f + 32822a3, `sa003-implementation` |
| SA-004 current density, EM screening, native 2.5D | accepted with restrictions (Test H PARTIAL PASS) | 54afc65, `sa004-implementation` |
| SA-005 scalable extraction, NG10..NG1000 benchmarks | accepted with scientific restrictions | 03261e2, `sa005-implementation` |
| SA-006 constrained Metal3 shape optimisation | accepted with scientific restrictions | 4d60c3b, `sa006-implementation` |
| SA-007 independent validation, positioning, handover | accepted with restrictions: C, E, F PARTIAL PASS | cfe2f4f, `sa007-implementation` |
| SA-008 release consolidation | accepted; rc1-rc5 | 38763aa `sa008-implementation`; `v0.5.0rc5` |
| SA-009 multi-profile passive extraction (GF180, user profiles) | accepted with C1 | `sa009-implementation` + `sa009-c1` (6959fc6) |
| SA-010 physics-guided / local-ML Metal3 optimisation | closeout ACCEPTED as bounded one-seed pilot; experimental, develop only | `sa010-pilot-closeout` (f944257) |
| rc6 config + GUI hardening, 0.5.0rc6 | ACCEPTED as academic release candidate (not production, not silicon-validated; no manual group acceptance) | `v0.5.0rc6` on main 15332ca |

Last full regression: a705418 (rc6), 698 passed + 8 subtests, 0 failures/errors/skips, PSP AVAILABLE (55 min).
develop after rc6 merge (1f32f73): targeted 142 passed (rc6 GUI + SA-010 + SA-006 + version); no full run on develop.
## Branches and remote (private org repo github.com/PEoC-VLJ/peoc-layout-toolkit; clone C:\GitHub\peoc-layout-toolkit, autocrlf=false)
- `main` 15332ca = --no-ff merge of rc6; tag `v0.5.0rc6` (17 tags). Never merge develop into main.
- `develop` 1f32f73+ = SA-009-C1 + SA-010 + rc6 (--no-ff); integration branch for SA-011.
- `rc6-config-hardening` ab977af pushed; retirement deferred until the assessor reviews the closeout evidence.
- Private GitHub release v0.5.0rc6 prepared as a DRAFT pre-release with 4 verified assets (owner publishes).
## rc6 evidence: docs/rc6_hardening/ (RELEASE_VERIFICATION.md, RC6_CLOSEOUT_AND_SA-011_READINESS.md, release/, integration/)
- Package peoc-layout-toolkit-0.5.0rc6.zip sha256 da087889...3481; built by tools/rc6/build_release_rc6.py
  (git-ignored output validation/rc6/release/); install/rollback verified by tools/rc6/verify_release_install_rc6.py.
- 1.gds, inverter.gds (+3 derived layouts incl. sa002_demo/drain_bus_probes.gds) rights UNCONFIRMED: excluded from
  packages, kept in the repository. Repository stays private.
## Essentials: install resources/PEoC_Probe_Resistance.lym in <KLayout home>/pymacros + PEOC_REPO (process or registry);
extraction in a `klayout_app -b` worker; GF180/user profiles: EM, 2.5D, MOSFET, optimisation NOT_AVAILABLE.
## Next
- SA-011 Resistance Explorer: Checkpoint 1 plan docs/SA-011/CHECKPOINT1_PLAN.md awaits review. Original SA-011
  directive text NOT FOUND locally: obtain it as docs/directives/SA-011.md and reconcile before implementing.
  Branch sa011-resistance-explorer from develop after approval. No optimisation campaign.
- SA-012 on hold. Manual GUI acceptance no longer a gate (policy change, documented, not performed).
## Open items
- Science: PSP reference plane unresolved; Metal1 contact segmentation NOT DEMONSTRATED; 2.5D needs OpenGL.
- Stale ~/KLayout copy and OneDrive archive kept (retirement not authorised). Method C stays experimental.
