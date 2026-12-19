# v0.5.0rc7 release readiness (release review gate)

Decision: `docs/directives/RC7_integrated_release_preparation.md` (SA-013 closeout and integrated rc7 release preparation).
Date: 2026-12-17. Status: **prepared; stopped at the release review gate.** Not done, and not authorised by the
preparation decision: no merge into `main`, no tag, no push, no GitHub Release, no website deployment. SA-014 is not
started.

## 1. Baseline and preparation commits

| Item | Value |
|---|---|
| Baseline | `develop` = `origin/develop` = `52d85e64d4f0d0f06d73475f4cb0d13d2d9735cb` (SA-013 integration supplement); `main` = `15332ca` (unchanged); 20 remote tags = 20 local tags; clean tree; post-push verification recorded in `docs/SA-013/final/INTEGRATION.md` |
| Branch | temporary `rc7-release-preparation` from `52d85e6` (local only) |
| Preparation commits | `c8ea792` decision record + integration record; `d7d9d06` version 0.5.0rc7, release notes, README/DELIVERY/CHANGELOG, THIRD_PARTY_NOTICES, release builder; `dc25020` verification tools; `0f9e266`, `bc7f4ef` builder corrections (whole-name test matching, privacy-pattern self-match, user-document link check); `e06f6a3` licence inventory tool, README and release-note corrections; `2166e73` licence-inventory self-match fix |
| **Package source commit X** | `2166e73fa51f5a3d224098caf0b973274aac2b84` (tree `5e3825f87a4bfee8ed1c94911fe2c7fe8e729bf2`) |
| **Evidence commit Y** | the commit that adds this report. It differs from X only in documentation: `docs/release/rc7/` (this report, manifest, checksums, install verification, licence inventory, evidence), `docs/release/v0.5.0rc7_PROPOSAL.md` (status update) and `docs/ai/STATUS.md`. No packaged code, data or tool differs |

## 2. Diff classification (`52d85e6` → X)

| Class | Files | Change |
|---|---|---|
| Version metadata | `pyproject.toml`, `klayout_power_switch_extractor/__init__.py`, `src/peoc_toolkit_core.py`, `resources/PEoC_Layout_Toolkit.lym`, `resources/grain.xml`, `CITATION.cff` | `0.5.0rc6` → `0.5.0rc7` (one line each; CITATION `date-released` left at 2026-12-06, see s.10) |
| Licence notices | `third_party/THIRD_PARTY_NOTICES.md` | names the actual PCell users (SA-003/005/012 tools via `pcell_runtime.py`); "not exclusively Apache-2.0" |
| User documentation | `README.md`, `docs/DELIVERY.md`, `docs/CHANGELOG.md`, `docs/release/rc7/RELEASE_NOTES.md` | rc7 identifier (prepared, under review), five workflows, exclusions, install/upgrade/rollback/uninstall |
| Records | `docs/directives/RC7_integrated_release_preparation.md`, `docs/SA-013/final/INTEGRATION.md` | decision verbatim; post-push verification and branch retirement |
| Release tooling (new) | `tools/rc7/*.py` (5 files) | builder, closure probe, in-KLayout check, install verifier, licence inventory |
| **Solver, scientific algorithms, PSP, profiles, optimisers, vendored code** | none | **no change** (only the two version strings in code) |

No material implementation change became necessary (decision s.6).

## 3. Scope and exclusions

Five workflows: Manual probes; Metal3 optimisation (tab); Resistance Explorer (SA-011); Device + Metal3 co-design
(SA-012); Multilayer & Via co-design (SA-013). SA-010 GP / Method C code is shipped as experimental, non-default
research tooling (`optimisation/gp_service.py`, `sa010_methods.py`, `physics_reference.py`, `mlcodesign/references.py`,
listed in the manifest `sa010`); no GUI default uses it. Verified / provisional / frozen-current sensitivity categories
are kept apart (RELEASE_NOTES s.2).

Excluded from the ZIP (245 files; each listed in `release-manifest.json`):

| Reason | Count | Effect on advertised workflows |
|---|---|---|
| Redistribution rights unconfirmed (`Examples/1.gds`, `inverter.gds` and 3 derivatives, as in rc6) | 5 | README quick-start passive demo and SA-008 demo guides need the repository checkout (stated in README, DELIVERY and RELEASE_NOTES) |
| Documentation archive ZIPs (`docs/**/*.zip`) | 11 | none |
| Files with private machine information (local account paths, host name) | 229 | none: no excluded file is read by the plug-in or linked from a user document (builder check `user_doc_links_to_excluded` = {}) |

14 test files read excluded files and need the repository checkout (`tests_needing_repository_checkout`); the 8 package
tests run in step 9 are not among them.

## 4. Licence inventory (`docs/release/rc7/licence_inventory.json`, tool `tools/rc7/licence_inventory.py`) — PASS

| Check | Result |
|---|---|
| Vendored files match their pinned manifests (`ihp_sg13g2` 75, `ihp_sg13g2_drc` 147, `ihp_sg13g2_pycell` SOURCES.json) | PASS, 0 mismatches |
| Vendored folders complete in the package (pycell 104/104) | PASS |
| Licence files packaged (Apache-2.0, GPL-3.0 `pycell4klayout-api/LICENSE`, MIT `pypreprocessor/LICENSE`, gf180 LICENSE), `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md` | PASS |
| Notices name every PCell importer; no unlisted importer (`git grep` of import statements: exactly the 4 SA-003/005/012 tools) | PASS |
| Combined distribution not presented as exclusively Apache-2.0 | PASS |
| GDS: 191 packaged, 107 project-generated + 84 vendored IHP DRC test layouts, 0 unclassified; unconfirmed layouts absent | PASS |

Runtime dependencies: Python ≥ 3.10 with numpy ≥ 1.24, scipy ≥ 1.10 < 2, klayout ≥ 0.30.12 < 0.31; KLayout 0.30.x
application (not redistributed); ngspice, OpenVAF and the compiled PSP `.osdi` built locally (not redistributed).
Developer: `requirements/requirements-validation.txt` (pinned numpy 2.4.6, scipy 1.18.1, klayout 0.30.12, pytest 9.1.1),
`requirements-benchmarks.txt` (+ matplotlib). Layout generation: the IHP PCell library via `tools/sa003/pcell_runtime.py`
(GPL-3.0 `pycell4klayout-api` and 11 GPL-3.0 callbacks; 46 tracked files carry GPL text, all shipped unmodified as
source with the licence, option (a)). The plug-in itself reads only the Apache-2.0 `sg13g2_tech_mod.json`.

**Unresolved before publication (assessor decision needed):** see s.10 items 1–2.

## 5. Package inventory and checksums (built from X; `validation/rc7/release/`, git-ignored)

| File | SHA-256 | Size |
|---|---|---|
| `peoc-layout-toolkit-0.5.0rc7.zip` | `f8736b03593bcb3e22d3fde418f450266fddddbbfbebfc261ab603d794979e38` | 78 597 925 B, 2 322 entries |
| `PEoC_Probe_Resistance.lym` | `2bb8a22661d9fe14a311c3fd8b460ed98f34f31165c005d17ddcbc7ad7dd492e` | byte-identical to rc6's macro |
| `release-manifest.json` | `7cb05d603b2a2e1e3ed5e5a55deab8f09cb663b9edca83efc41acf0f32ee016d` | committed copy identical |
| `SHA256SUMS.txt` | LF line endings; committed copy identical | |

Builder result: `problems: []`, `verified: true`; every packaged file byte-identical to its git blob at X;
deterministic ZIP; credential scan clean; distribution closure 271 files, all packaged; no field archives.

## 6. Install and regression evidence

| Test | Verdict | Measured value | Evidence |
|---|---|---|---|
| Version consistency | PASS | 0.5.0rc7 in the 8 files the builder checks (manifest `version_files`); `__version__` from the extracted package reports 0.5.0rc7 | manifest `version_files`; `install_verification.json` step 3 |
| Checksums and contents | PASS | 3/3 sums, LF; 2 322 entries = manifest; 245 excluded absent | step 1–2 |
| Distribution closure, five workflows (clean CPython inside the extracted package) | PASS | 6/6 probes (package, manual, Metal3 optimisation, Explorer, device co-design 25 organisations / 15 DRC/LVS records, multilayer O50_B + O25_taper) | step 4 |
| Fresh install, disposable KLayout home, workflow launch | PASS | KLayout 0.30.12; title "… 0.5.0rc7"; modes manual/explorer/codesign/mlcodesign all switchable; tabs incl. Metal3 optimisation; multilayer identity shown | step 5 |
| Rollback to rc6 (`v0.5.0rc6` tree) | PASS | title "… 0.5.0rc6" | step 6 |
| Upgrade rc6 → rc7 | PASS | title "… 0.5.0rc7"; four workflows | step 7 |
| Uninstall | PASS | menu entry absent | step 8 |
| Package tests (inside the extracted ZIP) | PASS | 115 passed, 0 failed (8 files) | step 9 |
| Real KLayout home and stored `PEOC_REPO` unchanged | PASS | hashes before = after | `install_verification.json` |
| Targeted repository tests (source layout, delivery, distribution audit, cache-aware release, write diagnostics, distributed reference, SA-011/012/013, rc6 settings) | PASS | 118 passed + 8 subtests; 0 failed/errors/skipped; run on `e06f6a3` (X differs only in `tools/rc7/licence_inventory.py`, not exercised by these tests) | `evidence/targeted_tests_repo.xml` (host name redacted) |
| PSP runtime | PASS | `AVAILABLE`, no problems | `evidence/psp_runtime.json` |
| Full regression | NOT RUN (by decision s.6) | last: 956 passed + 8 subtests on `4b1bf2c` | `docs/SA-013/REPORT.md` |

## 7. Website (separate repository, prepared locally, not published)

`C:\GitHub\peoc-layout-toolkit-website`, local branch `rc7-sa013-update`, commit `c78c0a9` (not pushed; Pages not
deployed). 22 files: practical instructions for the five workflows (Manual), the concepts the decision lists
(Background: effective vs shortest-path, Explorer scope and common mesh, device organisation vs metallisation, fixed vs
expanded contracts, verified vs provisional sensitivity, EM_FAIL/EM_UNKNOWN/NOT_REPRESENTABLE, exact-geometry DRC/LVS),
results with the negative results (Validation), exercises (Examples), one discussion question, a Demonstration section,
references, a new Installation page (rc7 marked "prepared, under review"; no rc7 download presented as available),
nav and footer. 10 real screenshots from scripted sessions, byte copies with provenance
(`assets/rc7-screenshot-provenance.json`); no private paths or restricted layouts. Checks: 714 links/anchors resolved, no
duplicate ids or stray tags; all images load; no horizontal page overflow at 375 px; existing equations untouched (no
new equation images). The desktop nav now wraps to two lines.

## 8. Proposed main/develop sequence (each step needs explicit approval)

1. `git merge --no-ff rc7-release-preparation` into `develop`; push `develop` (explicit refspec, `--no-follow-tags`).
2. `--no-ff` merge of `develop` into `main` (main gains the rc7 tree, including SA-010 code as reviewed experimental,
   non-default tooling — CLAUDE.md requires this to be an explicit assessor-approved release merge).
3. Annotated tag `v0.5.0rc7` on the main merge commit (**proposed tag target**; its tree equals Y's tree); push `main`
   and the tag by explicit refspec.
4. GitHub Release `v0.5.0rc7` (pre-release) with the ZIP, macro, `release-manifest.json`, `SHA256SUMS.txt` from s.5.
5. Website: merge `rc7-sa013-update` in the website repository and push to deploy, after step 4.
6. Delete the temporary branch `rc7-release-preparation` (local; it was never pushed).

The package contents equal X's tree minus the exclusions; the tag tree adds only the documentation listed in s.1.

## 9. Collaborator instructions

Repository clone: `git -C <clone> status --short` (must be empty), then `git -C <clone> pull --ff-only origin develop`,
restart KLayout (RELEASE_NOTES s.5; `docs/SA-013/pilot/TEAM_ACCESS.md`). Release ZIP: RELEASE_NOTES s.5 (checksums,
extract, macro, `PEOC_REPO`, restart; rollback by pointing `PEOC_REPO` at the rc6 folder).

## 10. Limitations and open items

1. **Privacy, open:** 10 runtime provenance sidecars `Examples/sa006_results/*.json` contain a stale absolute path with
   the local account name. They are needed by the Metal3-optimisation library examples and are shipped. Proposed
   remedy (needs approval, changes committed records): redact the path fields; provenance resolves relative paths and
   checks the SHA-256.
2. **Licence, for confirmation:** redistribution of project-generated layouts made with IHP PCells (believed fine,
   Apache-2.0 PDK) and option (a) for the GPL components.
3. `CITATION.cff` `date-released` still 2026-12-06: set at publication, before step 1, with a rebuild (only CITATION
   changes), or keep.
4. KLayout did not exit by itself within 60 s after the check in steps 5 and 6; the verifier ended its own test
   instance after the record was written. Install checks are scripted, not mouse-driven; no independent manual
   usability acceptance.
5. Windows only; KLayout 0.30.12 reference. Full regression not repeated (by decision).
6. NAS backup: **PENDING** (NAS unreachable on 2026-12-17, checked once). Local copies verified: field archive
   `4eb3a4a0…`, supplement `73a0fcac…`, pilot review ZIP `7afe3212…`.
7. Scientific limits unchanged (RELEASE_NOTES s.3): no silicon validation, static operating point, two audited
   references, EM screen not a sign-off.

## 11. Final publication decision (`docs/directives/RC7_final_publication_authorisation.md`) — status 2026-12-19

The steps in s.1–s.10 above describe the **preliminary** package (source `2166e73`, published 2026-12-17 as GitHub
pre-release `v0.5.0rc7`, tag on main `04ef470`; record `RELEASE_RECORD.md`; evidence moved to `preliminary/`). The final
decision arrived after that publication. Work done under it on the temporary branch `rc7-final-corrections` (local):

| Item | Verdict | Measured value | Evidence |
|---|---|---|---|
| s.2 sidecar path correction (10 files) | PASS | only `source_gds` changed (bytes outside the value identical, CRLF kept); new repository-relative paths contained and SHA-256-identical to `source_sha256`; originals recoverable from `sa006-implementation`, `v0.5.0rc6`, `v0.5.0rc7`; dependent records (SA-008 baselines, rc6 manifest) left unchanged; registry pins only the unchanged GDS | `sidecar_correction.json`, commit `077eb06` |
| s.2 provenance and example loading | PASS | 8 passed, 0 skipped (stale-path fallback, identity, containment, traversal on synthetic copies; all ten examples load with their geometry hash) | `tests/test_provenance_moved_clone.py` |
| s.3 metadata | done | CITATION `date-released: 2026-12-19`; README/DELIVERY/CHANGELOG/RELEASE_NOTES status; release notes s.5 A–E (checkout update, ZIP install, confirm, rc6 rollback, uninstall; configurable paths); dev6 installer note; website URL `peoc-vlj.github.io` | commit `f98c950` |
| **New finding** | — | two packaged archives `docs/SA-010/closeout/raw_records_PS_NG{50,200}.tar.gz` contain private machine paths inside their members (also in the 2026-12-17 ZIP); now excluded like the other private files (documentation-only, not read by the plug-in) | commit `d15e5af` |
| **Final package** (source **`d15e5af`**, evidence **`c2dd831`**) | PASS | ZIP `9f3160a4b2910c941f0d87832b29466f3f5b6e41ee03d8dc1a024f0e35240516` (74 881 876 B, 2 332 entries); macro `2bb8a22661d9fe14a311c3fd8b460ed98f34f31165c005d17ddcbc7ad7dd492e` (unchanged); manifest `d0e541ed88e01670450d1f1a7e4d2dd1f6029e345f4bb30c1e71f0410615c294`; builder problems none; excluded 5 unconfirmed + 11 archive ZIPs + 236 private (5 overlap with the archive ZIPs) | `release-manifest.json`, `SHA256SUMS.txt` |
| Licence inventory | PASS | 9/9 checks | `licence_inventory.json` |
| Install verification | PASS | 11/11: checksums, contents, clean import, closure (5 workflows), install, rollback rc6, upgrade, uninstall, package tests **116 passed**, ZIP privacy scan (2 332 entries + 28 archive members, 0 hits), **ZIP quick start R_DS(on) 141.537 Ω** (registry 141.5 Ω, accepted operating point); real KLayout home and stored `PEOC_REPO` unchanged. KLayout test instances of steps 5–7 were ended by the verifier after their records were written | `install_verification.json` |
| s.6 pre-checks | PASS | clean tree; remote main `04ef470`, develop `056cdfe` (unchanged since the 2026-12-17 push); 2 remote branches; 21 tags = 20 accepted + `v0.5.0rc7`, all identical locally; bundle `~/peoc_backup/rc7_pre_publication_20261219/peoc-layout-toolkit_rc7_pre_publication.bundle` sha256 `ccb3f2d9…1e5d`, verified, mirror restore 3 branches / 21 tags / fsck clean | — |
| **s.6 step 6 tag collision check** | **FAIL (gate)** | `v0.5.0rc7` already exists (object `06220b8`, → `04ef470`, the preliminary package). Tags are never moved; no force operation is authorised | stopped before s.6 integration, s.7 and s.8 |

Not done: no merge, push, tag, release change or website change since 2026-12-17. The 2026-12-17 release assets (private
repository) still contain the private paths corrected above. SA-014 not started. NAS backup PENDING (not polled).

## 12. Resolution (2026-12-19)

Owner decision: the corrected package was published as **`v0.5.0rc7.post1`** (tag -> main `9a84947`, package source
`ed1a1bc`, ZIP `a25296a3...0d60`); `v0.5.0rc7` stays unmoved and is marked superseded. All s.6-s.8 steps completed and
verified; see `RELEASE_RECORD.md`, section "Final publication".
