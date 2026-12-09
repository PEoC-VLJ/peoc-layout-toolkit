# Legacy OneDrive workspace: retirement report

Date: 2026-12-09. Decisions: `docs/directives/LEGACY_workspace_retirement_authorisation.md` and
`docs/directives/LEGACY_workspace_quarantine_authorisation.md`. Authoritative workspace: `C:\GitHub\peoc-layout-toolkit`
(develop). Legacy workspace: `%USERPROFILE%\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project`, renamed on 2026-12-09
19:56 to **`Project_LEGACY_BACKUP`** (quarantine). Nothing was deleted, pushed or merged. Evidence:
`docs/migration/evidence/legacy_retirement/`.

## 1. Summary

| # | Check | Verdict | Measured / evidence |
|---|---|---|---|
| 1 | Historical `tools/validation/*.py` recovered and versioned | **PASS** | 6 scripts, byte-identical to the copies in the dev5 and dev6 release ZIPs (whose hashes are frozen in `docs/SA-001/BASELINE.md`); commit b0a3a7b |
| 2 | `.gitignore` corrected | **PASS** | `validation/` → `/validation/` (root outputs only); `validation/dev4/backend.json` still ignored, `tools/validation/*.py` tracked |
| 3 | Release builder compatibility | **PASS** (after one invalid run) | first run: 37 passed, 1 FAIL (`test_deterministic_build…`: a directive file was written by this session between the two builds, so build two contained one more file; the builds otherwise differed only in `release-manifest.json`); rerun with the repository quiet: **1 passed** (147 s). Both builds contain the six scripts. `smoke/release_tests_*` |
| 4 | Evidence manifest (counts, sizes, SHA-256, categories) | **PASS** | 104,058 files, 14,850,505,013 bytes, all hashed (873 s); `legacy_evidence_manifest.tsv.gz` (sha256 681c46fe…1e22), `summary.json` |
| 5 | Conservative classification review | **PASS (nothing discarded)** | regenerability could not be shown for every SA-003–SA-005 run folder (s.4), so **all** non-duplicate data is preserved; only 34,721 byte-identical copies of 6 tracked PDK model files are not stored |
| 6 | Unreadable `operating_point.raw` | **RESOLVED** | readable after quarantine (OneDrive placeholder now local), 550,192 bytes, sha256 bfa49f08…9d60, archived; its run result is in the tracked SA-006 candidate record `b00a3376e695485c` |
| 7 | Dropped stash `a9959a8` and all other legacy-only Git objects | **PASS** | archival refs `refs/archive/legacy-onedrive/*` (local, not pushed); 2 verified bundles + 1 verified pack (422 objects); every one of the 3,423 legacy objects is now in this repository or the pack |
| 8 | Release ZIPs, checksums, SA-008 archive | **PASS** | copied and byte-verified; dev5/dev6 hashes equal the SA-001 baseline |
| 9 | Environment independence (gp_env wrappers) | **PASS (documented alternative)** | `gp_env\Scripts\python.exe -m pip` and `-m numpy.f2py` work; `pip.exe` fails (exit 1) after the rename, as expected; no project code uses the wrappers |
| 10 | Quarantine rename | **PASS** | legacy session closed (`live: false`), no process referencing the folder, KLayout closed; rename at 19:56 |
| 11 | Independence smoke tests after the rename | **PASS, one environmental FAIL** | s.6 |
| 12 | Restore drill without OneDrive | **PASS** | every manifest path covered; all ZIP members re-verified; 51 files physically restored byte-identical; 12/12 bundles verify in the drill, the orphaned-commit bundle (made afterwards) separately; `restore_check.json` |

## 2. Recovered files (`tools/validation/`, commit b0a3a7b)
`cases.py`, `study.py` (multifinger PSP pilot and DC study), `drc.py` (DRC preflight), `native.py` (native KLayout check),
`deliver.py` (build, deploy, re-test a release), `publish.py` (dev5 figures). Dated 2026-10-30, never versioned because
`validation/` also matched `tools/validation/`. Provenance: SHA-256 equal in the legacy folder and in both release ZIPs.
No absolute user path (KLayout from `PEOC_KLAYOUT_EXE`, else `%APPDATA%`); every import resolves and every called
function exists with a compatible signature in the current package. Kept unmodified as historical utilities; not
executed (they start dev5 studies). `docs/DEV5_INSTALL.md` and `tools/packaging/build_dist.py` (which already packaged
`tools/validation`) are consistent again. `tools/validation/README.md` records purpose and provenance.

## 3. Evidence manifest (`tools/maintenance/legacy_evidence_manifest.py`)
Scope: every git-ignored file of the legacy workspace (`validation/`, `dist/`, `docs/SA-008.zip`, the PDK ZIP, the PCell
downloads, `tools/validation/`, `.claude/`). Each row: category, bytes, SHA-256, whether an identical copy exists at the
same path in this workspace, relative path (no user path). Categories (rules in `summary.json`):

| Category | Legacy-only files | Legacy-only bytes | Preserved as |
|---|---|---|---|
| Irreplaceable raw evidence (logs, JUnit/XML, JSON records and results, reports, CSV, renders) | 7,619 | 178.8 MB | `legacy_raw_evidence.zip` (by path) |
| Reproducible intermediate (generated netlists `.cir`, compiled model copies, SPICE `.lib`, LVS, GDS exports, field exports, review ZIPs) | 63,956 | 6,387.5 MB | `legacy_regenerable_dedup.zip` (by content hash), except 34,721 copies of tracked PDK files |
| Regenerable solver scratch (`operating_point.raw`, per-point `ngspice_stderr/stdout.log`, `opvars_show.txt`) | 23,461 | 7,402.4 MB | `legacy_regenerable_dedup.zip` (by content hash) |
| Historical release archives (dev5, dev6 ZIPs + `.sha256`, `docs/SA-008.zip`) | 5 | 65.8 MB | backup copies |
| Third-party resources (PDK ZIP, 2 PCell downloads) | 3 | 378.8 MB | PDK ZIP restored into this workspace; PCell ZIPs copied |
| Source never versioned (old `.claude/` files) | 2 | 5 kB | raw-evidence ZIP (superseded by the current `.claude/`) |
| Already identical in this workspace (dev4 runtime, gp_env, SA-006 PS_NG50/200, …) | 9,012 | 437 MB | this workspace |

## 4. Conservative classification review
- **Copies of pinned inputs.** 34,721 of the 34,722 `.lib` files in the solver folders are byte-identical copies of the
  six tracked SG13G2 model files (`third_party/ihp_sg13g2/ngspice/models/*.lib`, `excluded_pinned_pdk_copies.txt`);
  5,809 `.osdi` files are copies of the pinned PSP103 build (3d00d8fa…, also in `validation/dev4/compile/`). These are the
  only bytes not stored again (the `.osdi` content is stored once).
- **ngspice logs and opvars.** 11,843 per-point logs (3.3 GB) hold only 52 MB of distinct content; the outputs are the
  ngspice record of a deck that is kept next to them. For SA-006 and SA-008, every operating-point folder has a run record
  (`archive.json`, `result.json`, candidate records) in raw evidence or in this workspace. For SA-003, SA-004 and SA-005
  run folders **no per-folder record could be matched** to tracked evidence by name; many results are summarised in the
  milestone reports, but completeness could not be proven. Regenerability is therefore **not claimed**; these files are
  preserved in full (deduplicated, compressed).
- **Intermediates cited by reports** (optimised GDS exports of SA-006/SA-008, `.lyd25` field files, the SA-007 and SA-008
  review ZIPs, SA-009 session layouts; 9 paths) are in the deduplicated archive and were restored byte-identical in the
  drill.
- **Result:** no legacy-only content is discarded. Not preserved: OneDrive metadata, the legacy reflogs, and the legacy
  `.git/index`; the legacy `.git` has no custom hooks and only `core.autocrlf=false` in its config.

## 5. Git history
All 6 legacy branch tips are reachable from `origin/develop`; all 14 legacy tags are identical locally and remotely
(audit, 2026-12-09). Objects present only in the legacy repository, now preserved (no merge into production code):

| Item | Archive | Restore test |
|---|---|---|
| Dropped stash a9959a8 (WIP `field_analysis.py`, 2026-12-01) + its index commit | `archive_stash_a9959a8_sa008_field_analysis_wip.bundle` (53.7 MB, 5eace068…c4f), ref `refs/archive/legacy-onedrive/stash-a9959a8-sa008-field-analysis-wip` | fetched into an empty repository |
| 5 further orphaned commits (amended SA-008 / delivery commits 1265ecd, 2e05546, 3e2e76c; stash 71f598e and index 1f72503) | `archive_legacy_dangling_commits.bundle` (60.5 MB, 0963a169…9b9), refs `refs/archive/legacy-onedrive/dangling-*` | `git bundle verify` |
| 421 loose blobs (staged then replaced field exports, 66.7 MB raw) + 1 superseded `v0.5.0rc1` tag object (pointing at the amended 2e05546) | `git_loose_objects/legacy-only-objects-5693aa09….pack` (8.4 MB) + `.idx` + `object_ids.txt` | loaded into an empty repository: 422/422 present |

## 6. Independence smoke tests (legacy folder renamed; evidence `smoke/`)
| Check | Verdict | Measured |
|---|---|---|
| KLayout Tools-menu launch (native GUI, `PEOC_REPO` unset, scripted) | PASS | KLayout 0.30.12; menu entry present; repository resolved from the registry to the GitHub workspace; modules from the workspace; user KLayout home byte-unchanged; 66 s |
| SG13G2 passive extraction + field analysis (GUI worker) | PASS | R = 8.171074335595675 Ω vs historical 8.171074335544676 Ω (6.2e-12) |
| PSP MOSFET extraction + field analysis (GUI worker, LVS + PSP) | PASS | R_DS(on) = 181.6473448113323 Ω vs 181.64727795917787 Ω (3.7e-7, the known SA-008 offset) |
| Headless S1 / S2 (same references) | PASS | 6.2e-12 / 3.7e-7 |
| GF180 passive, profile discovery and validation (`test_sa009_gf180_profile`, `_worker_profiles`, `_profile_validation`) | PASS | in 127 passed |
| Field analysis and export (`test_sa004_fields`, `test_published_field_energy`) | PASS | in 127 passed |
| SA-010 (`test_sa010_methods`, gp_env probe) | PASS | lock file matched, package files in the workspace, GP round trip OK |
| SA-011 (`test_sa011_discovery`, `_layer_domain`) | PASS | in 127 passed |
| SA-012 (`test_sa012_closeout`, `_exact_area`) | **FAIL (environmental)** | 1 of 128: `test_operational_evaluation_not_refused_by_exhausted_campaign` returned `REFUSED_RESOURCES`: the SA-012 resource preflight requires 3 GB free disk and C: had 2.8 GB. The safeguard behaved as designed; no legacy path involved. Expected to pass once C: has ≥ 3 GB free |
| Runtime discovery (`tools/runtime/verify_psp_runtime.py`) | PASS | AVAILABLE, no problems, backend in `validation/dev4` |
| Git integrity (`git fsck --full`) | PASS | exit 0, dangling objects only; 19 tags unchanged |
| Harness note | — | the first targeted run errored (63 × missing `--basetemp` parent, a runner defect); rerun as reported |

## 7. Archives and restore drill (`~/peoc_backup/legacy_onedrive/`, `SHA256SUMS` copied as `backup_SHA256SUMS.txt`)
| Archive | Bytes | SHA-256 |
|---|---|---|
| `legacy_raw_evidence.zip` (7,621 members, 178.8 MB uncompressed) | 24,103,572 | be49c323…4c04 |
| `legacy_regenerable_dedup.zip` (14,064 distinct contents covering 52,696 files, 12.94 GB logical) | 911,876,627 | 31b2b765…b09d |
| `archive_stash_a9959a8_…bundle` | 53,743,694 | 5eace068…5c4f |
| `archive_legacy_dangling_commits.bundle` | 60,460,386 | 0963a169…e9b9 |
| `git_loose_objects/` (pack, idx, ids) | 8,460,078 | pack a0ea4833…f2e |
| `dist/` dev5, dev6 ZIPs + `.sha256` | 60,395,336 | 70ef8495…abaf, 11db89e1…5658 |
| `docs/SA-008.zip` | 5,402,635 | 74fde418…c7d6 |
| `pycell_downloads/` | 454,972 | 666fdd05…5263 (= SOURCES.json), 4825e27c…02fd |
| `tools_validation/` | 21,829 | = tracked files |
| **Total in the backup folder** | **1,124,919,129** | |
| PDK ZIP restored to `IHP-Open-PDK-main/IHP-Open-PDK-main.zip` (git-ignored; read by tools/sa001, sa002, sa003, sa007, backend) | 378,341,743 | c6a452d4…8da5 = SA-001 baseline; ZIP test OK, comment 5e6d592e… |

Restore drill (`verify_restore.py`, backup folder and repository only): 7,621/7,621 and 14,064/14,064 members
re-hashed; coverage of all 104,058 manifest paths: raw ZIP 7,621, deduplicated ZIP 52,696, tracked PDK file 34,721,
identical in workspace 9,012, backup copy 7, restored PDK ZIP 1, **not covered 0**; 51 files (three complete solver
folders chosen at random, the nine cited files) restored byte-identical; 12/12 bundles verify (the orphaned-commit
bundle, created after the drill, verified separately).

## 8. Disk space
- Legacy folder on the local disk: about **14.76 GB** (validation 13.97 GB, rest 0.79 GB incl. `.git` 0.10 GB).
- Newly preserved on C:: **1.125 GB** backup + **0.378 GB** PDK ZIP + 2.4 MB repository evidence = **1.50 GB**.
- **Net recoverable on C: by deleting the quarantined folder: about 13.3 GB** (14.76 − 1.50).
- Free on C: at the end of this task: 1.87 GB (of 953 GB). Not related to the legacy folder but notable: 3.9 GB of pytest
  work folders under `C:\peoc_pytest` (results already committed) and 14 GB in `%TEMP%`.

## 9. Remaining dependencies and limitations
- **No operational dependency** on the legacy folder (code, registry, KLayout macro, runtime, Python packages, gp_env
  interpreter, profiles). The gp_env command wrappers (`pip.exe`, `f2py.exe`, `activate*`) still name the old path; use
  `validation\sa010\gp_env\Scripts\python.exe -m pip` (verified). The venv was left byte-identical on purpose.
- **Single disk.** All new archives and the PDK ZIP are on C: only. Until the folder is deleted, the OneDrive cloud copy
  is the only off-machine copy of this data.
- Regenerability of SA-003–SA-005 solver data is not demonstrated (preserved instead, s.4).
- The six recovered scripts were not executed.
- The OneDrive client's sync state of the renamed folder was not inspected.
- Out of scope, untouched: the sibling folder `1.3 PEC\Project - trash`, the legacy session transcripts in
  `~/.claude/projects/` (outside the folder), the stale `~/KLayout/python` copy.
- The SA-012 resource-preflight test needs ≥ 3 GB free disk (s.6).

## 10. Recommended final procedure (needs the deletion authorisation)
1. Copy `~/peoc_backup/legacy_onedrive/` (1.13 GB) and `IHP-Open-PDK-main/IHP-Open-PDK-main.zip` (0.38 GB) to an
   off-machine location outside the legacy folder (external disk, institutional storage, or a separate OneDrive archive
   folder) and check `SHA256SUMS` there.
2. Confirm in the OneDrive client that the rename has synchronised and nothing is pending.
3. Delete exactly `%USERPROFILE%\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project_LEGACY_BACKUP` (entire tree). This removes
   it locally and from OneDrive; it stays in the OneDrive recycle bin for the retention period, then is gone.
4. Afterwards: rerun `test_sa012_closeout.py` once C: has ≥ 3 GB free; keep `refs/archive/legacy-onedrive/*` local (not
   pushed) or push them only with explicit approval.
