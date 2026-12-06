# Project status (update at the end of every session, keep under 40 lines)
Last updated: 2026-12-05 (migration S3 passed; SA-010 closeout committed)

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
| SA-009 multi-profile passive extraction (GF180, user profiles) | accepted with C1 | `sa009-implementation` + `sa009-corrections` (6959fc6) |
| SA-010 physics-guided / local-ML Metal3 optimisation | pilot ACCEPTED as bounded one-seed experiment; closeout f944257, awaiting review | branch `sa010-physics-ml-optimisation` (no tag) |

Last full acceptance run: 631 passed + 8 subtests, 0 failed (SA-009-C1, 8b683ee, PSP AVAILABLE, 24 min).
## Workspace (docs/migration/MIGRATION_REPORT.md)
- Repo now C:\GitHub\peoc-layout-toolkit (remote PEoC-VLJ). .gitattributes (`* -text`) committed b36e0df; keep core.autocrlf=false.
- Migration accepted (S1 6.2e-12, S2 3.7e-7, S4 scripted, S5). S3: 89/89 passed, 1078 s (SA-009: 827 s), real ~/KLayout unchanged.
- Restart the Claude app if its process still has the OneDrive PEOC_REPO (the KLayout macro prefers the process value).
- Branch plan (proposal, trials clean): develop from 6959fc6 + main README + .gitattributes; release line + rc6; SA-010 later.
## SA-010 (docs/SA-010/pilot/PILOT_REPORT.md + errata docs/SA-010/closeout/CLOSEOUT.md)
- A pattern search, B separable reallocation, C B + GP. Fine h 0.075 vs start: C -4.48 / -6.30 mOhm (NG50/NG200), B -1.96 / -4.13; A new worse.
- Closeout: NG200 fine EM raw EM_UNKNOWN (104 unknown; Metal3 C 6.07); NG50 1.92 is Metal1 (Metal3 1.565); I_low = coarse scope only.
- 180 records reconstructed (86 + 94, 0 invariant failures); 60 evaluations x 2 operating points per case. Raw records packed (tar.gz).
- Closed: no 12-seed campaign, no headroom experiment, no new solves; C not production default; not released.
- Assessor roadmap authorises SA-011 Checkpoint 1 on its own branch; migration decision still says no SA-011 yet: wait.
## SA-008 / SA-009 essentials
- Install: resources/PEoC_Probe_Resistance.lym in <KLayout home>/pymacros + PEOC_REPO (process or registry).
- Extract runs in a `klayout_app -b` worker. GF180/user profiles: EM, 2.5D, MOSFET, optimisation NOT_AVAILABLE.
- F-C2 fixes changed MOS results by <= 4e-7 (consistent with S2 3.7e-7 vs SA-003, not isolated). S2 needs width_segments=4 (default 'contacts' since SA-004).
## Next
- Assessor review of migration Part C + SA-010 closeout (local commits b36e0df, f944257, + migration docs). No tag, no push.
- Manual GUI acceptance (MIGRATION_REPORT s.B3) by the team; then retire stale ~/KLayout/python copy (s.B6).
- rc5/rc6 user acceptance; assessor approval of 0.5.0. Open: 1.gds/inverter.gds provenance.
## Open items
- PSP reference plane unresolved; Metal1 contact segmentation NOT DEMONSTRATED; comparator design only; 2.5D needs OpenGL.
