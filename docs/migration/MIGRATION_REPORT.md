# Workspace migration report: OneDrive → `C:\GitHub\peoc-layout-toolkit`

Date: 2026-12-05. Part A = local technical migration (provisionally accepted by the assessor). Part B = final
verification per `docs/directives/MIGRATION_final_verification_decision.md`, run from a new Claude Code session rooted in
the clone. No commit, tag, push, merge or branch deletion. Raw outputs: `docs/migration/evidence/`.

## Part C: acceptance follow-up (`docs/directives/MIGRATION_acceptance_and_SA-010_closeout_decision.md`)

| Item | Verdict | Measured / state | Evidence |
|---|---|---|---|
| C1 S3 suite (89 tests, 9 files) | **PASS** | **89 passed, 0 failed, 0 skipped, 0 errors**; pytest 1,078.5 s (wall 1,080.4 s). Run after the user approved it directly in this session (the auto-mode classifier had refused it twice before). Child environment: `PEOC_REPO` = clone, `PEOC_SA010_WORK` = `C:\Users\jduro\peoc_work\sa010`, `KLAYOUT_HOME` = empty folder (still empty afterwards). Real `~/KLayout`: 411 files hashed before and after, **unchanged**. Provenance: Python 3.13.2, numpy 2.4.6, scipy 1.18.1, package `C:\GitHub\peoc-layout-toolkit\klayout_power_switch_extractor`, klayout module `%APPDATA%\Python\Python313\site-packages\klayout`; ngspice-47 `validation\dev4\…\ngspice_con.exe` `22d5cae2…8233ab`, PSP103 OSDI `3d00d8fa…46bf14`, OSDI manifest `a47e0f95…97c5`; `klayout_app.exe` 0.30.12 `d3e8d8ca…60a3` (= the hash recorded in the SA-003 LVS evidence) | `evidence/s3_pytest.txt`, `s3_junit.xml`, `s3_provenance.json` |
| C1 `test_legacy_migration_windows` scope | CHECKED | Every installer call passes `-Destination <pytest tmp>/home`; backups go to `<tmp>/PEoC-migration-backups`. `tools/install/install_windows.ps1:47-48` falls back to `KLAYOUT_HOME`, then `%USERPROFILE%\KLayout`, **only** when `-Destination` is empty, which no test does. The runner also sets `KLAYOUT_HOME` to an empty folder | — |
| C1 Session environment | **NOT CONFIRMED** (worked around per run) | S3 was run with the clone set explicitly in the child environment. This session's process still has `PEOC_REPO=C:\Users\jduro\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project` and no `PEOC_SA010_WORK`. Registry: `PEOC_REPO=C:\GitHub\peoc-layout-toolkit`, `PEOC_SA010_WORK=C:\Users\jduro\peoc_work\sa010`. cwd = the clone. The desktop app has not been restarted since the registry change | §B0 |
| C2 `.gitattributes` | **PASS, committed `b36e0df`** | Root `.gitattributes` (`* -text`; binary types; `-merge` for evidence, `third_party`, `*.lib`) + `tests/test_source_layout.py` allow-list (6 passed). Fresh clones with `core.autocrlf=true`: baseline 76593fa without the policy → 670 files differ, renormalise would rewrite 782; with the policy → 1,808/1,809 byte-identical (the 1 difference is the intended test edit), real `git add --renormalize` → 0 changes. Local commit refused by the permission classifier | `evidence/gitattributes_verify.{sh,txt}` |
| C3 SA-010 closeout | **DONE, committed `f944257`** | Six assessment points answered as errata in `docs/SA-010/closeout/CLOSEOUT.md`; the pilot report and all committed pilot records are byte-unchanged. The 180 records were reconstructed from retained raw records (86 + 94, 0 invariant failures) and packed (3.9 MB tar.gz). SA-010 tests 23 passed. Separate review package `docs/SA-010/SA-010_closeout_review.zip` (28 files, manifest verified); the reviewed `SA-010_pilot_review.zip` is unchanged. No solve made. SA-011 not started (the migration decision says no SA-011 yet, although the assessment's roadmap authorises Checkpoint 1) | `docs/SA-010/closeout/` |
| C4 Integration plan | **PASS (trial only)** | All trial merges clean (§C4) | `evidence/integration_trial.{sh,txt}` |
| C5 Evidence for version control | committed with this report (§C5) | §C5 | — |

### C1. S3 per file (JUnit seconds; history = SA-009 full suite, OneDrive workspace)

| File | Tests | All passed | Now (s) | SA-009 (s) |
|---|---|---|---|---|
| test_ihp_backend | 9 | yes | 1.8 | 0.7 |
| test_legacy_migration_windows | 8 | yes | 37.8 | 19.3 |
| test_mos_gui_states | 2 | yes | 0.0 | 0.0 |
| test_multifinger_physics | 9 | yes | 12.7 | 18.8 |
| test_rc4_extraction_job | 4 | yes | 13.9 | 23.5 |
| test_sa003_layout | 14 | yes | 407.1 | 345.8 |
| test_sa003_mos | 28 | yes | 70.4 | 34.1 |
| test_sa004_mos | 8 | yes | 358.6 | 326.3 |
| test_sa005_mos | 7 | yes | 171.9 | 58.5 |
| **Total** | **89** | **yes** | **1,074.4** | **827.0** |

No regression: every test passed with its existing assertions. Run time is 30 % above the historical record. The
largest increases are `test_sa005_mos` (+113 s; `test_k_excessive_ports_and_mesh_limit` 44.5 s vs 7.2 s) and
`test_sa003_mos` (+36 s). Two files became faster. The two deliberate timeout tests take 301.7 s and 300.1 s, as before.
The cause of the slower files was not investigated. Likely candidates are machine load (other sessions active) and the
first-run Python import cache in the new clone (`PYTHONDONTWRITEBYTECODE=1`). Timing is not an acceptance criterion
of these tests.

### C4. Concrete integration plan (from the commit graph; trial in a throwaway clone, discarded afterwards)

| Step | Operation | Trial result |
|---|---|---|
| 1 | `git branch develop origin/sa009-corrections` (6959fc6, SA-009-C1 accepted) | — |
| 2 | `git merge --no-ff origin/main` (keeps main's README edit c749d8b) | CLEAN; README.md equals main's |
| 3 | byte-integrity commit made **directly on develop**: `.gitattributes` + `tests/test_source_layout.py` (identical at 6959fc6 and 76593fa) | CLEAN. Do not also commit it on the SA-010 branch, or it would exist twice |
| 4 | release line: `git switch -c release/0.5 develop; git merge --no-ff origin/rc6-config-hardening` | CLEAN; contains no SA-010 commit (76593fa not an ancestor; 0 SA-010 files). `main` is an ancestor, so main can later advance with `--no-ff` |
| 5 | after the SA-010 closeout is accepted: `git merge --no-ff sa010-physics-ml-optimisation` into develop (the assessment forbids "silently" merging SA-010 or rc6) | CLEAN in both orders (rc6 then SA-010, SA-010 then rc6); identical final trees |
| 6 | migration docs commit (this report, decision files, evidence) on develop | no overlap with any branch |

Regression gates: after step 2, the full suite `tests/` + `Testing/` (SA-009-C1: 631 passed, PSP AVAILABLE) plus
`verify_psp_runtime.py`. After step 4, the full suite + `tests/test_rc6_settings_validation.py` + rc6 hands-on group
acceptance (open). After step 5, the full suite + `tests/test_sa010_*.py` + the S1/S2 reproduction
(`evidence/smoke_s1_s2.py`, 1e-5) + the S3 electrical suite. Before any merge into `main`: assessor approval and the manual
GUI acceptance (§B3).
History: merges only (`--no-ff`), no rebase or squash, so every commit hash is preserved. All 14 tags were reachable from
the trial's final develop, with object ids unchanged.
Retirable after integration (all fully contained in the trial develop): `sa008-release`, `sa009-multiprofile`,
`sa009-corrections`, `rc6-config-hardening`, `sa010-physics-ml-optimisation`. Before deleting the untagged tips, tag
`sa009-corrections` (6959fc6), and SA-010 only after its closeout decision. Remote deletion only by explicit decision.
Throwaway work folders `C:\Users\jduro\peoc_work\migration\gitattr_check_*` and `integration_trial_*` hold no
repository refs and can be deleted.

### C5. Files for version control

Commit together (migration documentation commit, separate from C2): `docs/migration/MIGRATION_REPORT.md`,
`docs/directives/MIGRATION_final_verification_decision.md`,
`docs/directives/MIGRATION_acceptance_and_SA-010_closeout_decision.md`, and all of `docs/migration/evidence/`
(about 1.1 MB in total: scripts `*.py`/`*.sh`, small JSON/TXT records, `s4/session.json` + 8 PNG screenshots of
50–150 kB). `docs/directives/SA-010_pilot_assessment.md` belongs to the SA-010 closeout commit.

Local commits on `sa010-physics-ml-optimisation`, made after the user's direct approval in this session. Each was staged
by explicit path; no tag, no push, no merge:

| # | Commit | Paths |
|---|---|---|
| 1 | `b36e0df` byte-integrity policy | `.gitattributes`, `tests/test_source_layout.py`, `docs/migration/evidence/gitattributes_verify.{sh,txt}` |
| 2 | `f944257` SA-010 closeout | `docs/directives/SA-010_pilot_assessment.md`, `docs/SA-010/closeout/` (all), `docs/SA-010/SA-010_closeout_review.zip`, `tools/sa010/make_review_zip_pilot.py`, `docs/ai/STATUS.md` |
| 3 | this commit: migration documentation | `docs/migration/MIGRATION_REPORT.md`, the rest of `docs/migration/evidence/`, `docs/directives/MIGRATION_final_verification_decision.md`, `docs/directives/MIGRATION_acceptance_and_SA-010_closeout_decision.md` |

The closeout ZIP was built immediately before commit 2. Its manifest records `revision_at_packaging` = `b36e0df` and
lists the closeout paths as uncommitted, because they are the content of commit 2 itself. The manifest's per-file SHA-256
values equal the committed files. Avoiding this note would need a further ZIP-only commit, which was not made, to keep
three commits.

The commits sit on the SA-010 branch. In the integration plan (§C4), `b36e0df` is cherry-picked onto `develop`. This
produces a second commit with the same change, unless `develop` is created first and the commit is taken from there.
An alternative is to cherry-pick it before SA-010 is merged and accept the duplicate commit. Either way, `.gitattributes`
then reaches `main` without SA-010.
None contain credentials (keyword scan). They contain only local absolute paths, as all historical evidence does.
Excluded (stay outside Git): the copied GDS files and the remaining 14 field PNGs in
`C:\Users\jduro\peoc_work\migration\s4`, `smoke\s2_work` (LVS/ngspice scratch), the throwaway clones, `.claude/`,
`validation/`, and the OneDrive archive (kept intact). The stale KLayout copy stays in place. Its retirement procedure
(§B6) applies only after manual GUI acceptance.

## Summary of the final verification (Part B)

| Item | Verdict | Measured | Evidence |
|---|---|---|---|
| B0 Session root | PASS | `pwd` = `/c/GitHub/peoc-layout-toolkit`; HEAD `76593fa8a4ee8e465bb005c4b1b63cbefb48facd` on `sa010-physics-ml-optimisation`; `core.autocrlf` (local) = `false`; untracked only `docs/migration/`, the directive file | §B0 |
| S1 Passive, headless | **PASS** | R = 8.171074335595675 Ω vs 8.171074335544676 Ω; rel. diff **6.2e-12** (tol. 1e-5); 0.79 s | `evidence/s1_passive.json` |
| S2 MOSFET, headless | **PASS** | R_DS(on) = 181.6473448113323 Ω vs 181.64727795917787 Ω; rel. diff **3.7e-7** (tol. 1e-5); 9.8 s | `evidence/s2_mosfet.json` |
| S4 Native KLayout GUI (scripted) | **PASS** (scripted). Manual acceptance **NOT RUN** | same values as S1/S2 to the last digit, through the installed Tools-menu entry and the background worker; potential and \|K\| drawn on every layer of both layouts | `evidence/s4/` |
| S5 ML environment | **PASS** | interpreter, prefixes, package files all in the clone; lock file identical; `-I` active; round trip OK; `tests/test_sa010_methods.py` 7 passed (7.7 s) | `evidence/s5_gp_env.json`, `evidence/s5_pytest_sa010_methods.txt` |
| C1 `PEOC_SA010_WORK` | PASS | registry `HKCU\Environment` REG_SZ `C:\Users\jduro\peoc_work\sa010`. It was already set when this session started, so nothing was written | §B6 |
| C2 Stale KLayout copy | KEPT | retirement procedure written, not executed | §B6 |
| C3 `.gitattributes` | PROPOSAL | not committed | §B7 |
| S3 Excluded electrical suite | NOT RUN in Part B (not authorised then); **PASS in Part C**, 89/89 | 89 tests in 9 files; ≈ 14 min historically, 18 min now | §B8, §C1 |
| Branch consolidation | PROPOSAL | linear history, all trial merges clean | §B9 |

Original GDS files are unchanged. Their SHA-256 was the same before and after every run and matched the historical record:
drain_bus_probes `92583719…e2fb4fb`, NMOS_NG1_W5_L013 `8bec3946…c58d47f`.

## B0. Session root

`pwd`, `git rev-parse HEAD`, `git branch --show-current` and `git config --local core.autocrlf` were checked as listed
above. All scripts resolve the repository from their own location (`Path(__file__).parents[3]`).

**Finding: stale process environment.** The Claude desktop app, and every process it starts, still carries
`PEOC_REPO=C:\Users\jduro\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project`, and it has no `PEOC_SA010_WORK`. Both are
inherited from before the registry was updated. The registry holds the correct values. The installed KLayout macro
checks the **process** `PEOC_REPO` before the registry, so a KLayout started from this app's terminal would load the
OneDrive code. For every run in this verification, `PEOC_REPO` was removed from the child environment, and the
KLayout run recorded `process_env_PEOC_REPO = null`, `repo_resolution.source = registry`. **Action for the user:**
restart the Claude desktop app, or sign out and back in. This also applies to any terminal opened before the change.

## B1. S1: passive smoke test

* Configuration: exactly that of `tools/sa002/klayout_demo.py`, which produced `docs/SA-002/evidence/demo_drain_bus.json`.
  Canonical `ihp_sg13g2_spec_rev1p2`, value set `target`; A = 9000/0 on Metal2, B = 9001/0 on Metal1 (explicit);
  h = 0.1 µm; `direct`; excitation 10 mA; cell TOP. The demo script itself was **not** run, because it overwrites
  SA-002 evidence. `evidence/smoke_s1_s2.py` calls the same `extract_probe_resistance`.
* Result: status OK; mesh 3996 nodes / 18166 triangles / 34 vias, the same as the historical record; residual 2.7e-15.
* Module: `C:\GitHub\peoc-layout-toolkit\klayout_power_switch_extractor\resistance\probe_extraction.py`.
  Interpreter: `C:\Python313\python.exe` 3.13.2, numpy 2.4.6, scipy 1.18.1. Historical run: KLayout Python 3.11.6,
  numpy 1.26.1, scipy 1.11.3. The GUI run (S4, Python 3.11.6) gives the identical value.
* The value 8.171074335595675 Ω equals the one already recorded after SA-008 (`tests/test_sa008_gui_logic.py`). The
  6.2e-12 offset from the SA-002 record predates the migration.

## B2. S2: MOSFET smoke test

* Configuration: exactly that of `tools/sa003/run_evidence.py test_j`, which produced
  `docs/SA-003/evidence/test_j_realistic_layout.json`. Gate marker 9002/0, body marker 9003/0, h = 0.3 µm,
  **`width_segments=4`**, canonical target, `mos_tt`, 27 °C, spice options reltol 1e-9 / abstol 1e-15 / vntol 1e-12;
  VDS 0.05 V, VGS 1.0 V, VBS 0.
* **Provenance note.** Since SA-004 the default is `width_segments='contacts'`, so the current defaults are not the
  historical configuration. The script passes 4 explicitly. The 141.537 Ω quoted in SA-007/SA-008 is a different
  operating point of the same layout (VDS 0.1 V, VGS 1.2 V), not a change of this result.
* Result: status OK, on-state check OK. Loss split: devices 177.3 Ω, vias 3.60 Ω, metals 0.716 Ω (historical: 177.33 /
  3.60 / 0.716). ngspice wall time 0.54 s; total 9.8 s, of which 9.2 s is prepare (LVS + mesh).
* The 3.7e-7 relative offset is within tolerance. It is of the order recorded in STATUS for the SA-008 F-C2 patch/mesh
  fixes ("MOS changes <= 4e-7"). This attribution was **not** proven by an old-tag run. A run from the old OneDrive
  workspace was not needed and was not made.
* Runtime (from `validation/dev4/backend.json`, verified by `PspRuntime.verify()`):
  ngspice-47 `C:\GitHub\peoc-layout-toolkit\validation\dev4\tools\ngspice47\Spice64\bin\ngspice_con.exe`
  sha256 `22d5cae2…8233ab`; PSP103 OSDI `…\validation\dev4\compile\psp103.osdi` sha256 `3d00d8fa…46bf14`
  (openvaf 23.5.0, source sha `9bab5086…95cd50`); build manifest `…\validation\dev4\osdi_build.json` `a47e0f95…97c5`;
  PDK commit 5e6d592. Module: `…\klayout_power_switch_extractor\resistance\mos_extraction.py`.

## B3. S4: native KLayout GUI

Script `evidence/s4_gui_session.py`, run as `klayout_app.exe -e -t -rm …`. KLayout 0.30.12, Python 3.11.6, the user's
normal KLayout home (`-t`: the configuration is not written on exit), with no `PEOC_REPO` in the process. Outputs were
written to `C:\Users\jduro\peoc_work\migration\s4`; a subset is in `evidence/s4/`. Layouts were opened from copies.
KLayout ran for 98 s in total.

| Check | Result |
|---|---|
| Repository resolution | registry → `C:/GitHub/peoc-layout-toolkit` |
| Tools menu entry (installed autorun macro, equal to `resources/PEoC_Probe_Resistance.lym`) | present; dialog "Power-transistor resistance extractor 0.5.0rc5" |
| Imported modules | `__init__`, `ui/probe_tool.py`, `ui/field_panel.py`, `resistance/probe_extraction.py`: all from `C:\GitHub\peoc-layout-toolkit`. (`all_from_clone=false` in session.json only because `ui/extraction_job` is imported lazily and was not loaded yet; the worker receives `PEOC_REPO_ROOT` = the imported package's root.) |
| Passive (S1 configuration, background worker) | R = 8.171074335595675 Ω, rel. 6.2e-12, **PASS**; extraction 9.8 s; field id `8abb250721aef6b0`; potential and \|K\| on Metal1, Metal2 and all layers; raw peak \|K\| Metal1 64.58 mA/µm, Metal2 30.19 mA/µm (equal to the history), flagged SINGULARITY_NEIGHBOURHOOD |
| MOSFET (S2 configuration, background worker, LVS + PSP) | R_DS(on) = 181.6473448113323 Ω, rel. 3.7e-7, **PASS**; extraction 11.6 s; field id `249ff1ba2cb117c5`; potential and \|K\| on Metal1, Metal2 and all layers; terminal patches CONFORMING |
| Source GDS | unchanged (SHA-256 before = after) |

The session is **scripted** through the dialog's own widgets (`extract_btn.click()`, combo boxes, `FieldPanel.draw`); it is
not mouse driven. **Manual GUI acceptance was not performed.** Manual procedure:

1. Close every KLayout window. Start KLayout from the Start menu (not from a terminal opened before the registry change).
2. File → Open `C:\GitHub\peoc-layout-toolkit\Examples\sa002_demo\drain_bus_probes.gds`.
3. Tools → "Power-transistor resistance extractor …". Mode: Passive. Technology: "IHP SG13G2 … Rev. 1.2, target".
   Probe A `9000/0` → Metal2, Probe B `9001/0` → Metal1, mesh 0.1 µm, current 10 mA. Press Extract.
   Expected headline: R = 8.171 Ω. Details: R_eff = 8.17107 Ω, 3996 nodes, 18166 triangles.
4. Field tab: Quantity "Sheet current density |K|", Layer Metal1 → Draw. Expected range 0 to 64.58 mA/µm.
5. File → Open `Examples\sa003_nmos\NMOS_NG1_W5_L013.gds` (new view). In the dialog: Mode MOSFET; gate marker `9002/0`,
   body marker `9003/0`; V_DS 0.05, V_GS 1.0, V_BS 0; 27 °C; `mos_tt`; width segments **4**; terminal layers
   automatic; mesh 0.3 µm. Press Extract. Expected: R_DS(on) = 181.647 Ω, I_D = 275.3 µA.
6. Field tab: |K| Metal1 → Draw. Expected range 0 to 0.5641 mA/µm.
7. Help → About Python / Macro development console: `import klayout_power_switch_extractor as p; p.__file__` must start
   with `C:\GitHub\peoc-layout-toolkit`. Record screenshots of steps 3–7.

## B4. S5: ML environment portability

| Check | Measured |
|---|---|
| Client resolution `sa010_methods.gp_python()` (`PEOC_GP_PYTHON` unset) | `C:\GitHub\peoc-layout-toolkit\validation\sa010\gp_env\Scripts\python.exe` |
| `sys.prefix` / `base_prefix` | `…\validation\sa010\gp_env` / `C:\Python313` (3.13.2) |
| Launch (`gp_subprocess`) | `[gp_python, '-I', optimisation/gp_service.py, <tmp>/in.json, <tmp>/out.json]`; env OMP/OPENBLAS/MKL_NUM_THREADS = 1; `tempfile.TemporaryDirectory(prefix='peoc_gp_')` in %TEMP%. In the child: `sys.flags.isolated = 1`, `ignore_environment = 1`, so a PYTHONHOME/PYTHONPATH leaked from KLayout cannot act |
| `sys.path` of the child | only `C:\Python313` stdlib + the clone's venv + its `site-packages` |
| `__file__` | numpy, scipy, sklearn, joblib, threadpoolctl all in `…\gp_env\Lib\site-packages` |
| Versions vs `tools/sa010/gp_env/requirements.lock.txt` | identical (cloudpickle 3.1.3, joblib 1.6.0, narwhals 2.30.0, numpy 2.4.6, scikit-learn 1.9.1, scipy 1.18.1, threadpoolctl 3.8.0) |
| Round trip (3-point fit) | status OK, sklearn 1.9.1 / numpy 2.4.6 |
| `pytest tests/test_sa010_methods.py -q` | 7 passed, 7.71 s |
| Old-workspace references | `pyvenv.cfg` `command =` line and `Scripts/activate*` (informational; not used by the launcher). Use `python -m pip`, never `pip.exe` |

## B6. Configuration decisions

**`PEOC_SA010_WORK`.** `HKCU\Environment\PEOC_SA010_WORK` = `C:\Users\jduro\peoc_work\sa010` (REG_SZ), verified with
`Get-ItemProperty`. It was already present at the start of this session, so it was not rewritten. The folder exists and
holds `PS_NG200/` and `PS_NG200.log` (untouched). It is read by `tools/sa010/pilot.py:334`. It takes effect only in
processes started after an app restart (§B0).

**Stale KLayout extractor copy: reversible retirement (proposed, NOT executed).** S4 passed with the macro evicting the
stale copy. The copy is still importable by other macros, because `C:\Users\jduro\KLayout\python` is on KLayout's
`sys.path`.

```powershell
# 1. KLayout must be closed
if (Get-Process klayout_app -ErrorAction SilentlyContinue) { throw 'Close KLayout first' }
# 2. move (not delete) into a dated backup folder
$dst = "C:\Users\jduro\peoc_backup\klayout_python_retired_$(Get-Date -Format yyyyMMdd)"
New-Item -ItemType Directory -Force $dst | Out-Null
Move-Item C:\Users\jduro\KLayout\python\klayout_power_switch_extractor $dst
Get-ChildItem C:\Users\jduro\KLayout\python -Filter 'peoc_toolkit_*.py' | Move-Item -Destination $dst
# 3. verify: rerun docs/migration/evidence/s4_gui_session.py (PEOC_REPO unset) -> both steps PASS, modules from the clone
# Rollback: Move-Item "$dst\*" C:\Users\jduro\KLayout\python\
```

Leave `peoc_profiles`, the legacy non-autorun macros in `pymacros`, and `peoc-install-manifest.json` in place. Retire them
only in a separate step, after the user confirms they are not in use.

## B7. Proposed `.gitattributes` policy (proposal only, not committed)

Facts: the index holds 777 CRLF, 670 LF, 5 mixed-EOL, 42 empty and 315 binary files (`git ls-files --eol`). The CRLF
files include `docs/**/evidence` (json, log, csv, cir, raw), `third_party` (5) and code. Any `text`/`eol=` rule, or
`* text=auto`, would mark them modified and invite renormalisation. The intent is the opposite: freeze the bytes.

```gitattributes
# Exact-byte policy: Git never converts line endings, whatever core.autocrlf says on a machine.
*            -text
# Binary data: no conversion, no textual diff/merge
*.gds        binary
*.oas        binary
*.png        binary
*.zip        binary
*.gz         binary
*.npz        binary
*.pkl        binary
*.osdi       binary
*.dll        binary
*.exe        binary
*.raw        binary
*.pdf        binary
# Scientific evidence, vendored PDK and model cards: never merged textually
docs/**/evidence/**   -text -merge
docs/*_evidence/**    -text -merge
third_party/**        -text -merge
*.lib                 -text -merge
```

Notes: (1) `* -text` changes nothing in the repository or in existing checkouts, and needs no renormalisation. It only
stops a fresh clone on a machine with `core.autocrlf=true` from rewriting 670 files, the defect found in Part A.
(2) **A root `.gitattributes` would fail `tests/test_source_layout.py:12`.** That test allows only README.md,
pyproject.toml, .gitignore, LICENSE, NOTICE and CITATION.cff. Adopting the policy therefore needs an authorised change
of that test and of the CLAUDE.md root rule, which lists only three of the six files. Until then, use the same content
per clone in `.git/info/attributes` (unversioned) together with `core.autocrlf=false`.
(3) The `.raw` rule overlaps `docs/**/evidence` (ngspice raw output, 39 CRLF files): `binary` keeps their bytes as well.

## B8. S3: excluded electrical suite (NOT RUN; scope and cost only)

`pytest --collect-only` (`evidence/s3_collect_only.txt`): **89 tests**. Historical durations come from
`docs/SA-009/evidence/full_suite_junit.xml`, all passed, run in the OneDrive workspace (`evidence/s3_durations.json`).

| File | Tests | Time (s) | Scope |
|---|---|---|---|
| test_ihp_backend | 9 | 0.7 | official LVS DB + SPICE protocol; does not execute PSP |
| test_legacy_migration_windows | 8 | 19.3 | PowerShell installer migration. Its docstring says isolated homes; it was excluded on instruction anyway |
| test_mos_gui_states | 2 | 0.0 | MOS GUI state logic |
| test_multifinger_physics | 9 | 18.8 | 10-finger binding, energy certificate |
| test_rc4_extraction_job | 4 | 23.5 | background worker = in-process (drain_bus_probes) |
| test_sa003_layout | 14 | 345.8 | PCell layouts, LVS, MOS extraction; includes a 301 s convergence-failure (timeout) test |
| test_sa003_mos | 28 | 34.1 | SA-003 MOSFET tests A–F (PSP/ngspice) |
| test_sa004_mos | 8 | 326.3 | EM/2.5D/tc1 on MOS; includes a 300 s failed-operating-point (timeout) test |
| test_sa005_mos | 7 | 58.5 | dense/sparse/partitioned backends, fixed current, PS_NG10 |
| **Total** | **89** | **≈ 827 s (13.8 min)** | 601 s are the two deliberate 300 s timeout tests |

Requirements: PSP runtime (`validation/dev4`, AVAILABLE), KLayout 0.30.12 for LVS, `third_party` PDK, a few hundred MB
of %TEMP%. Expect less time in the clone (no OneDrive sync). Proposed command once authorised (background):
`python -m pytest <the 9 files> -q --junitxml docs/migration/evidence/s3_junit.xml`.

## B9. Branch-consolidation proposal (proposal only)

Data: `evidence/branch_ancestry.txt` (script `branch_ancestry.sh`). Remote-tracking refs as of the clone; no fetch.
Local branches: `main`, `sa010-physics-ml-optimisation` only.

```
d30580c origin/sa008-release (publication metadata; contains v0.5.0rc1..rc5, sa002..sa008 tags)
 ├─ c749d8b origin/main               (+1: GitHub web edit of README.md)
 └─ +10 origin/sa009-multiprofile  f3164ed (tag sa009-implementation)
     └─ +10 origin/sa009-corrections 6959fc6 (SA-009-C1, accepted)
         ├─ +12 origin/sa010-physics-ml-optimisation 76593fa (checkpoint 1 + pilot; awaiting review)
         └─ +1  origin/rc6-config-hardening 5752b26 (not merged; awaiting user acceptance)
```

* The history is strictly linear apart from two leaves. `sa009-corrections` is an ancestor of both SA-010 and rc6. rc6
  and SA-010 touch **disjoint files**, and `main`'s only own commit touches README.md, which no branch changes. In-memory
  trial merges (`git merge-tree --write-tree`) are clean for rc6→SA-010, SA-010→main and SA-009-C1→main.
  (merge-tree adds unreferenced objects to `.git`; no ref changed.)
* `main` does not contain SA-009 or SA-010. 13 of the 14 tags are on `main`. `sa009-implementation` is only on the SA-009+
  branches. `v0.5.0rc4`/`rc5` are lightweight tags; the others are annotated.

Proposal:
1. Create **`develop`** at `origin/sa009-corrections` (6959fc6, assessor-accepted SA-009-C1), then merge `main`
   (fast-forward is impossible because of the README commit; a merge commit is clean). Result: develop = everything
   accepted.
2. Merge `sa010-physics-ml-optimisation` into `develop` with `--no-ff`, only after the assessor accepts the pilot
   (Checkpoint 1 is approved; the pilot is under review). Until then, SA-010 continues on its branch, based on develop.
3. Merge `rc6-config-hardening` into `develop` with `--no-ff` after its user acceptance. It merges cleanly with or without
   SA-010.
4. **`main` = reviewed publication/release branch.** It advances only by `--no-ff` merges from `develop` (or a
   `release/x.y` branch cut from it) after assessor approval, each followed by a release tag (e.g. `v0.5.0` when
   approved). Protect `main` on GitHub (PR + review required, no force push, no deletion). README-only web edits go to
   `develop` first.
5. Milestone branches (`saNNN-*`) start from `develop` and return to it by `--no-ff` merge with the
   `saNNN-implementation` tag on the branch tip. Never move existing tags.
6. After 1–3, the branches `sa008-release`, `sa009-multiprofile` and `sa009-corrections` are fully contained in
   develop/main. They may be deleted on the remote only by explicit decision. All their tips stay reachable through tags
   or merges; `sa009-corrections` has no tag, so tag it `sa009-c1` first if it is deleted.

None of these steps was performed.

## B10. Remaining OneDrive dependencies

**Operational:**
* The stale process environment of the running Claude desktop app (`PEOC_REPO` → OneDrive; §B0). Restart the app.
  Nothing else found: the extractor, the installed KLayout macro (registry), the PSP runtime, the GP environment and the
  SA-010 tools all resolve inside the clone.

**Non-operational (records only; leave as they are):** `validation/dev4/compile_result.json` (build record),
`gp_env/pyvenv.cfg` and `Scripts/activate*`, `KLayout/peoc-install-manifest.json`, `KLayout/klayoutrc` (recent-files
list), `KLayout/_peoc_backups/*/operation.json`, and absolute paths inside historical evidence JSON (layout paths
recorded at the time). Data that lives only in OneDrive: the PDK ZIP (378 MB), about 14 GB of raw `validation/` evidence,
`dist/` (60 MB). Keep these; do not copy them into the clone.

**Archival exception (recorded as directed).**
`validation/sa006/PS_NG200/Eref2/runs/b00a3376e695485c/op_001/eval/it02_03_c0/operating_point.raw` in the OneDrive
workspace: 550,192 bytes, attributes A O P (archive, offline, pinned), reading fails with "Permission denied". This is
ngspice scratch of a superseded SA-006 run; its results are kept in the SA-006 cache records. It was not copied. Any
archive of OneDrive `validation/` must list it as unreadable at archival time.

## Limitations

* S4 is a scripted session in the real GUI, not manual mouse interaction. Manual acceptance stays open (procedure in §B3).
* The S2 3.7e-7 offset is attributed to the SA-008 fixes from the STATUS record only. It was not isolated with an
  old-tag run.
* `PEOC_SA010_WORK` was verified, not written, because it was already present. Who set it is not recorded.
* The branch analysis uses the remote-tracking refs present in the clone; no `git fetch` was made.
* S3 cost estimates are from the OneDrive-era JUnit record.

---

# Part A: local technical migration (summary of the provisionally accepted report)

* **Line endings.** The clone was made with the system default `core.autocrlf=true`, which had rewritten 670 tracked
  files to CRLF on disk (231 in `third_party`). Fixed with `git config --local core.autocrlf false` and a re-checkout.
  Afterwards 1,809/1,809 tracked files are byte-identical to OneDrive. Committed objects were never affected.
* **Copied (hash-verified, git-ignored):** `validation/dev4` (852 files, PSP runtime AVAILABLE,
  `evidence/psp_runtime_check.json`), `validation/sa010/gp_env` (7,058 files), `validation/sa006/PS_NG50` + `PS_NG200`
  (1 unreadable file, see B10), `S540_S565.gds` (sha `40192ffa…09be4`), `.claude/` (3 files).
* **KLayout loading** (batch, registry resolution): `evidence/klayout_import_check.json`.
* **Non-electrical regression:** 564 passed, 8 subtests, 0 failed, 2,343 s (`evidence/nonelectrical_pytest.txt`).
* Backups: `C:\Users\jduro\peoc_backup` (5 Git bundles, 0.33 GB). Free space on C: about 24 GB.
