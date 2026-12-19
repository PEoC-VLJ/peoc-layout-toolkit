# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-17 (v0.5.0rc7 RELEASED as pre-release; website deployed)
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
| rc6 config + GUI hardening, 0.5.0rc6 | ACCEPTED as academic release candidate (not production, not silicon-validated) | `v0.5.0rc6` on main 15332ca |
| v0.5.0rc7 integrated release (5 workflows) | RELEASED 2026-12-17, GitHub pre-release; docs/release/rc7/RELEASE_RECORD.md | `v0.5.0rc7` on main 04ef470 |
| SA-011 passive Resistance Explorer (backend M) | ACCEPTED (final passive acceptance); G PARTIAL PASS, I/J DEFERRED | `sa011-passive-implementation` (98bfc9e), develop merge 3fe316a |
| SA-012 joint device-metallisation (NG50) + WP5 co-design GUI | ACCEPTED (CM_O25_taper -7.75 % vs B); closeout F1-F4 done | `sa012-joint-codesign`, develop --no-ff merge |
| SA-013 multilayer & via co-design + WP6 GUI | ACCEPTED; integrated (develop 52d85e6, pushed) | `sa013-multilayer-codesign` (d52083f) |

Last full regression: 4b1bf2c, 956/956 + 8 subtests, PSP AVAILABLE (tools/maintenance/run_full_regression.py; keep machine awake).
## Branches and remote (private org repo github.com/PEoC-VLJ/peoc-layout-toolkit; clone C:\GitHub\peoc-layout-toolkit, autocrlf=false)
- `main` 04ef470 = --no-ff release merge of develop (approved); tags `v0.5.0rc6`, `v0.5.0rc7`. Main changes only by approved release merge.
- `develop` 056cdfe = SA-009-C1 + SA-010 + rc6 + SA-011..013 + rc7 prep (--no-ff); 21 tags; ancestor of main.
- GitHub releases: v0.5.0rc6 private DRAFT (owner decision); v0.5.0rc7 published pre-release (private repo).
## SA-011 evidence: docs/SA-011/ (REPORT.md, ERRATA.md, USER_GUIDE.md, SA-011_review.zip sha256 ae0fb9c0...9e62)
- Restrictions: PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL; contact NOT_MODELLED; no semiconductor conduction; no Explorer EM
  signoff; no silicon/DRC/LVS claim; empirical ties and convergence; one machine; fine three-cut side pair UNRESOLVED.
## Essentials: install resources/PEoC_Probe_Resistance.lym in <KLayout home>/pymacros + PEOC_REPO (process or registry);
extraction in a `klayout_app -b` worker; GF180/user profiles: EM, 2.5D, MOSFET, optimisation NOT_AVAILABLE.
## Next
- rc7 published 2026-12-17 (tag v0.5.0rc7 -> 04ef470, preliminary package 2166e73). Final decision
  RC7_final_publication_authorisation: corrected + verified package d15e5af/evidence c2dd831 on local branch
  rc7-final-corrections; BLOCKED at the tag collision (readiness s.11). NAS PENDING. SA-014 not started.
## Open items
- Science: PSP reference plane unresolved; Metal1 contact segmentation NOT DEMONSTRATED; 2.5D needs OpenGL.
- Legacy OneDrive workspace DELETED 2026-12-09 after archive + restore drill + NAS copy (LEGACY_RETIREMENT_REPORT.md s.11);
  archives in ~/peoc_backup/legacy_onedrive and \\HOMENAS\storage\PEoC_legacy_backup_20261209. Stale KLayout copy retired.
