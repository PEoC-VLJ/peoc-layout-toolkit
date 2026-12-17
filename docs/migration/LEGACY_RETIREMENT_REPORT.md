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

## 11. Final storage cleanup (directive `LEGACY_storage_cleanup_closeout.md`)

Status 2026-12-09 23:15: WP2 regenerable deletions executed with user approval (s.11.4); WP1 copy and the deletion of
the legacy folder verified on the user NAS; legacy folder deleted with user approval (s.11.4, s.11.5).
Free on C: during the audit fell to **0.16 GB**. Part of the fall: reading `1.3 PEC\Project.zip` during the audit made
OneDrive download the 372 MB cloud-only file. It was set back to online-only (`attrib +U -P`, cloud copy unchanged).

### 11.1 WP1: off-machine backup set (`tools/maintenance/offmachine_backup.py`)
| Destination folder | Source | Content |
|---|---|---|
| `legacy_onedrive/` | `~/peoc_backup/legacy_onedrive` (21 files) | raw-evidence ZIP, deduplicated ZIP, stash and orphaned-commit bundles, loose-object pack + idx + ids, dev5/dev6 release ZIPs + `.sha256`, `SA-008.zip`, PCell downloads, `tools_validation/`, `SHA256SUMS` |
| `repo_files/` | this repository | pinned PDK ZIP (`IHP-Open-PDK-main.zip`, c6a452d4…), `docs/migration/evidence/legacy_retirement/` (manifest, summaries, archive indexes, `verify_restore.py`, smoke evidence), this report, `legacy_evidence_manifest.py`, `offmachine_backup.py` |
| `repo/` | `git bundle create --all` at copy time | every branch, tag and `refs/archive/legacy-onedrive/*`, including local commits not yet pushed |
| `peoc_backup/` (optional, `--with-repo-bundles`) | the 9 dated repository bundles and `sa012/` | earlier pre-integration backups; every head is already contained in this repository |

Size: 53 files, 1,505,729,118 bytes + repository bundle (≈0.1 GB); 2.25 GB with the optional bundles. The tool hashes
every source file, copies, re-reads the destination and writes `OFFMACHINE_SHA256SUMS` and `OFFMACHINE_BACKUP.json`;
`--verify-only` re-checks later (tested: intact copy ALL_OK, altered byte FAIL, exit 1). **Not yet run:** this machine
has no external disk; the network drive Z: is disconnected; C: lacks space for a OneDrive staging copy.

### 11.2 WP2: project-related storage audit
Class: 1 essential operational dependency, 2 unique scientific evidence, 3 required archival material, 4 redundant copy,
5 regenerable temporary data, 6 unrelated user or application data.

| Path | Bytes | Class | Reason | Proposed action |
|---|---|---|---|---|
| `C:\peoc_pytest\` (8 run folders: SA-012 closeout ×2, integration a558c97, legacy-retirement release ×2, smoke ×3) | 4,033,370,904 | 5 | pytest `--basetemp` scratch of completed runs; JUnit and console records are committed in the reports' evidence | **delete** contents (keep the empty folder) |
| `%TEMP%\pytest-of-<user>\` (pytest-225, -251…-253) | 1,053,427,951 | 5 | default pytest temp of earlier project test runs | **delete** |
| `%TEMP%\tmpsctg2rji\` | 25,387,071 | 5 | SA-010 test temp (cache, candidates, runs), 2026-12-07 | **delete** |
| `~\peoc_work\migration\gitattr_check_1796480109`, `integration_trial_1796480424`, `integration_trial_1796480468` | 1,448,340,411 | 4/5 | throwaway clones; `MIGRATION_REPORT.md` already records that they hold no repository refs and can be deleted | **delete** |
| `~\peoc_work\migration\{s4, smoke, …}` | 2.9 MB | 3 | unredacted originals of committed migration evidence | keep |
| `~\peoc_work\sa010\` | 42,692,222 | 1/2 | `PEOC_SA010_WORK`; NG200 candidate GDS cited by the SA-010 closeout | keep |
| `~\peoc_work\legacy_retirement`, `consolidation`, `publication`, `rc6_gui_probe` | 22,182,184 | 3 | unredacted originals of committed evidence; local `.claude` backups | keep |
| `~\peoc_backup\legacy_onedrive\` | 1,124,919,129 | 3 | legacy archives (s.7) | keep; copy off-machine (WP1) |
| `~\peoc_backup\*.bundle` (9) + `sa012\` | 748,375,161 | 3/4 | dated pre-operation backups cited by reports; all heads contained in this repository | keep (include in off-machine copy optionally) |
| `C:\GitHub\peoc-layout-toolkit\validation\dev4` | 103.4 MB | 1 | pinned ngspice + PSP103 runtime | keep |
| `validation\sa010\gp_env` (253 MB), `validation\sa012\pcell_audit\venv` | ≈ 0.26 GB | 1 | project virtual environments in use (SA-010 GP, SA-012 PCell audit) | keep |
| `validation\{sa006, sa011, sa012, rc6, sa007}` | ≈ 0.41 GB | 2/3 | evidence and caches cited by SA-006…SA-012 reports | keep |
| `IHP-Open-PDK-main\IHP-Open-PDK-main.zip` | 378,341,743 | 1/3 | pinned PDK archive read by SA-001/2/3/7 tools | keep |
| `~\KLayout\python\klayout_power_switch_extractor` + 23 `peoc_toolkit_*.py` | 971,040 | 4 | stale pre-migration copy on KLayout's `sys.path` (MIGRATION_REPORT §B) | **move** to `~\peoc_backup\klayout_python_retired_20261209` (reversible), then rerun the GUI smoke test |
| `~\KLayout\{pymacros, peoc_profiles, salt, klayoutrc*}`, `%APPDATA%\KLayout` (1.07 GB) | — | 1/6 | KLayout installation and user configuration, prototype macros | keep, not touched |
| `OneDrive …\1.3 PEC\Project - trash\` (17 files) | 2,043,950 | 3 | pre-baseline briefs (dev1…dev4), early probe prototypes and v0.3.x ZIPs; not in Git | keep (cloud copy); outside the deletion scope |
| `OneDrive …\1.3 PEC\Project.zip` | 371,763,707 | 3 | archive of the pre-Git project, SHA-256 recorded in `docs/SA-001/BASELINE.md` | keep, online-only |
| `OneDrive …\1.3 PEC\Project_LEGACY_BACKUP\` | ≈ 14.76 GB | 4 | fully covered by s.7 archives (restore drill: 0 paths uncovered) | **delete** after the verified off-machine copy |
| `%TEMP%` Visual Studio / MAUI installer payloads (`qhqzu343`, `jgmmq5k0`, `noeghb1h`, 11 × 182 MB folders, `VS`) | ≈ 9.70 GB | 6 | Visual Studio Installer leftovers | not touched; can be removed with Windows Disk Cleanup by the user |
| `%TEMP%\DiagOutputDir`, `Diagnostics` | ≈ 2.42 GB | 6 | Windows diagnostics | not touched |
| `%TEMP%\claude`, `~\.claude\projects` (incl. legacy-session transcripts) | ≈ 1.61 GB | 6 | Claude application data | not touched |
| `~\Downloads\PIC_Lab_*\.venv` (16), other Downloads | — | 6 | another project | not touched |

No other project virtual environment or distribution archive exists on C: (search for `pyvenv.cfg` in the home,
AppData and repository trees; the repository has no `dist/`).

Proposed deletions, total: **6,560,526,337 bytes (6.56 GB)** of regenerable or redundant data, then the legacy folder
(≈ 14.76 GB) after WP1. With the off-machine copy and the PDK ZIP already counted (s.8), the expected net recovery is
about **19.8 GB**.

### 11.3 Executed actions (user approval "Yes, free space", 2026-12-09)
| Action | Result |
|---|---|
| Deleted the 8 run folders in `C:\peoc_pytest\`, `%TEMP%\pytest-of-<user>`, `%TEMP%\tmpsctg2rji`, `peoc_work\migration\gitattr_check_1796480109`, `integration_trial_1796480424`, `integration_trial_1796480468` | 13/13 removed, no failure. Free on C: 0.11 GB → 6.13 GB: **6,579,572,736 bytes recovered** (audit estimate 6,560,526,337; the difference is cluster rounding) |
| Moved `~\KLayout\python\klayout_power_switch_extractor` and 23 `peoc_toolkit_*.py` to `~\peoc_backup\klayout_python_retired_20261209` | 24 items moved; left in place: `peoc_profiles`, `peoc_gf180_default.json`, `__pycache__`. Rollback: move the items back |

### 11.4 WP3: verification after the cleanup (evidence `cleanup/`)
| Check | Verdict | Measured |
|---|---|---|
| SA-012 test blocked by the 3 GB reserve (`test_operational_evaluation_not_refused_by_exhausted_campaign`) | **PASS** | `tests/test_sa012_closeout.py`: 27 passed, 0 failed (13.3 s), empty KLAYOUT_HOME; `sa012_after_cleanup_junit.xml` |
| KLayout GUI after the stale copy was removed (`PEOC_REPO` unset) | **PASS** | repository resolved from the registry; modules from the GitHub workspace; passive R = 8.171074335595675 Ω, R_DS(on) = 181.6473448113323 Ω, identical to s.6; layout hashes unchanged; `s4_gui_session_after_cleanup.json` |
| Workspace clean | **PASS** | `git status` clean apart from this evidence before commit |
| No operational dependency on OneDrive | **PASS** | no project variable in `HKCU\Environment` points to OneDrive (only the Windows `OneDrive*` variables); code mentions are guards refusing OneDrive run roots; the only path to the legacy folder left is the inert record `~\KLayout\peoc-install-manifest.json` of the dev5 installer (read only by install/uninstall) |
| Git integrity | **PASS** | `git fsck --full` exit 0 (dangling objects only); 19 tags unchanged; 6 `refs/archive/legacy-onedrive/*` refs |
| Scientific archive integrity | **PASS** (unchanged since s.7) | `~/peoc_backup/legacy_onedrive` untouched by the cleanup; re-checked by `SHA256SUMS` at the off-machine copy |
| Off-machine copy (WP1) | **PASS** | user NAS share, new folder `PEoC_legacy_backup_20261209` (`--with-repo-bundles`): 167 files, 2,345,998,851 bytes, 118 s; every file re-read at the destination: ALL_OK; independent re-check `--verify-only` ALL_OK; `legacy_onedrive/SHA256SUMS` re-checked on the NAS: ALL_OK; repository bundle `peoc_repo_all_refs_2026-12-09_d4d3a80667c0.bundle` verifies, 30 refs incl. 6 `refs/archive/*`; `cleanup/offmachine_backup_record.json`, `offmachine_SHA256SUMS.txt` (sha256 00d87e41…db85) |
| Deletion of `Project_LEGACY_BACKUP` | **DONE** | user approval "Yes, delete it"; `rd /s /q` of exactly that folder, 179 s; folder no longer exists; siblings in `1.3 PEC` (`Project.zip`, `Project - trash`, course material) untouched. Free on C: 7.08 → 21.99 GB: **14,907,432,960 bytes recovered**. OneDrive keeps the folder in its online recycle bin for its retention period |

### 11.5 Final outcome
| Item | Result |
|---|---|
| Disk space recovered on C: (measured) | 6,579,572,736 (regenerable data) + 14,907,432,960 (legacy folder) = **21,487,005,696 bytes (21.5 GB)**; free 0.11 GB → 21.99 GB |
| Workspace after deletion | `git status` clean; `git fsck --full` exit 0; 19 tags unchanged; 6 `refs/archive/legacy-onedrive/*`; `verify_psp_runtime.py` AVAILABLE |
| Local archives after deletion | `~/peoc_backup/legacy_onedrive/SHA256SUMS`: ALL_OK |
| Off-machine archives after deletion | **NOT RE-CHECKED**: the NAS went offline after the deletion (share and host unreachable, 2026-12-09). It was verified twice before the deletion (copy-time re-read and `--verify-only`, both ALL_OK). Re-check when it is back: `python tools/maintenance/offmachine_backup.py --dest \\HOMENAS\storage\PEoC_legacy_backup_20261209 --verify-only` |
| Copies of the legacy evidence now | 2: `~/peoc_backup/legacy_onedrive` + PDK ZIP in this workspace (C:), and the NAS folder; the OneDrive recycle bin holds a third, temporary one |
| Remaining dependencies | none on OneDrive; inert installer record `~/KLayout/peoc-install-manifest.json` still names the deleted path |
| Not done (outside this task) | Visual Studio installer and Windows diagnostics in `%TEMP%` (≈ 12 GB, user data, Disk Cleanup); push of develop and of `refs/archive/*` (needs approval) |

The legacy workspace migration is closed. The authoritative workspace is `C:\GitHub\peoc-layout-toolkit`.
