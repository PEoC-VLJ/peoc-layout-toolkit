# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-06 (repository migration and consolidation ACCEPTED; rc6 next)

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
| SA-008 release consolidation | accepted; stable 0.5.0 NOT approved | 38763aa `sa008-implementation`; `v0.5.0rc5` |
| SA-009 multi-profile passive extraction (GF180, user profiles) | accepted with C1 | `sa009-implementation` + `sa009-c1` (6959fc6) |
| SA-010 physics-guided / local-ML Metal3 optimisation | closeout ACCEPTED (2026-12-06) as bounded nominal one-seed pilot; not production, not reliability acceptance | `sa010-pilot-closeout` (f944257), ac100a0 historical tip; merged into develop |

Last integrated regression: ece818c, 654 passed + 8 subtests, 0 failures/skips (53 min); rc6 targeted: 108 passed, PSP AVAILABLE. See docs/migration/REPOSITORY_INTEGRATION_REPORT.md; runtime increase unresolved.
## Branches and remote (REPOSITORY_publication_and_retirement_decision.md)
- origin = private org repo github.com/PEoC-VLJ/peoc-layout-toolkit. Clone C:\GitHub\peoc-layout-toolkit, core.autocrlf=false.
- Consolidation ACCEPTED: published `develop` (641b1d8 before this status update), tracks origin/develop; sole integrated development baseline.
- `rc6-config-hardening` published (0b4017f), independent SA-009-C1 + rc6 hardening + byte protection; no SA-010 ancestry; not merged into develop.
- `main` unchanged (c749d8b), default reviewed release branch; no release or merge to main approved.
- Four historical branches retired after ancestry checks; their exact tips remain reachable in develop. 14 original tags preserved + `sa009-c1` and `sa010-pilot-closeout` published (16 total, as reported by SE).
- Migration ACCEPTED (MIGRATION_REPORT.md: S1 6.2e-12, S2 3.7e-7, S3 89/89, S4 scripted, S5); process env correct: PEOC_REPO = clone, PEOC_SA010_WORK = C:\Users\jduro\peoc_work\sa010.
- Postintegration bundle SHA-256 verified independently; remote retirement checks reported by SE. Keep OneDrive evidence and all backups intact.
## SA-010 (docs/SA-010/pilot/PILOT_REPORT.md + errata docs/SA-010/closeout/CLOSEOUT.md)
- A pattern search, B separable reallocation, C B + GP. Fine h 0.075 vs start: C -4.48 / -6.30 mOhm (NG50/NG200), B -1.96 / -4.13.
- Method C stays EXPERIMENTAL, never the production default. Metal3-only campaign closed; no new optimisation,
  headroom or replication campaign authorised.
## Essentials: install resources/PEoC_Probe_Resistance.lym in <KLayout home>/pymacros + PEOC_REPO (process or registry);
extraction in a `klayout_app -b` worker; GF180/user profiles: EM, 2.5D, MOSFET, optimisation NOT_AVAILABLE; S2 needs width_segments=4.
## Open gates (release, merges, push, tags, retirement need explicit approval)
- Manual KLayout GUI acceptance (MIGRATION_REPORT s.B3), then separately authorised retirement of stale ~/KLayout copy (s.B6).
- Next priority rc6: GUI hardening, full release regression, hands-on group acceptance; separate reviewed integration into develop and main.
- Provenance/redistribution rights of 1.gds / inverter.gds before any public redistribution. Repository stays private.
- SA-011 and SA-012 ON HOLD until explicit start authorisation (earlier SA-011 Checkpoint 1 permission paused).
- Science: PSP reference plane unresolved; Metal1 contact segmentation NOT DEMONSTRATED; 2.5D needs OpenGL.
