# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-07 (SA-011 CP3 COMPLETE = final passive SA-011 review gate: docs/SA-011/CHECKPOINT3.md, REPORT.md, SA-011_review.zip)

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

Last full regression: 4744f6e (SA-011 CP3), 781 passed + 8 subtests, 0 failures/errors/skips, PSP AVAILABLE (66 min).
## Branches and remote (private org repo github.com/PEoC-VLJ/peoc-layout-toolkit; clone C:\GitHub\peoc-layout-toolkit, autocrlf=false)
- `main` 15332ca = --no-ff merge of rc6; tag `v0.5.0rc6` (17 tags). Never merge develop into main.
- `develop` 1f32f73+ = SA-009-C1 + SA-010 + rc6 (--no-ff); integration branch for SA-011.
- `rc6-config-hardening` RETIRED 2026-12-07 (ab977af, in main and develop; guarded remote delete + branch -d; backup
  ~/peoc_backup/peoc_repo_2026-12-07_rc6_retirement_15332ca_a213f2d.bundle). Team: use main / tag v0.5.0rc6.
- GitHub release v0.5.0rc6 is tagged and prepared as a private DRAFT pre-release (4 verified assets); NOT published
  until the owner publishes it. Distribute the custom package, not GitHub's auto source archives (contain 1.gds).
## rc6 evidence: docs/rc6_hardening/ (RELEASE_VERIFICATION.md, RC6_CLOSEOUT_AND_SA-011_READINESS.md, release/, integration/)
- Package zip sha256 da087889...3481 (tools/rc6/build_release_rc6.py, verify_release_install_rc6.py). 1.gds, inverter.gds
  + 3 derived layouts: rights UNCONFIRMED, excluded from packages, kept in the private repository.
## Essentials: install resources/PEoC_Probe_Resistance.lym in <KLayout home>/pymacros + PEOC_REPO (process or registry);
extraction in a `klayout_app -b` worker; GF180/user profiles: EM, 2.5D, MOSFET, optimisation NOT_AVAILABLE.
## Next
- SA-011: CP1, CP2 ACCEPTED; CP3 done on local branch sa011-resistance-explorer (not pushed): Explorer GUI (backend M;
  F/S research), closeout (refined M vs FVM -0.035/-0.032 %), row H scripted sessions, WP5 proposal; docs/SA-011/
  {CHECKPOINT3,REPORT,USER_GUIDE}.md, SA-011_review.zip; CP3 ledger 12/16 assemblies, 84/300 solves, 5/12 production.
  STOP at the final passive SA-011 review gate: no push/merge/tag/release/SA-012/nonlinear/ML.
- SA-012 on hold. Manual GUI acceptance no longer a gate (policy change, documented, not performed).
## Open items
- Science: PSP reference plane unresolved; Metal1 contact segmentation NOT DEMONSTRATED; 2.5D needs OpenGL.
- Stale ~/KLayout copy and OneDrive archive kept (retirement not authorised). Method C stays experimental.
