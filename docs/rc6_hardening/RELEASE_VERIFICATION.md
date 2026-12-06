# rc6 release verification: targeted lifecycle checks, full regression, team-testing publication

Decision implemented: `docs/directives/rc6_GUI_implementation_assessment.md` (recorded verbatim).
Branch: `rc6-config-hardening` (independent of SA-010). Remote baseline before this work: `0b4017f`.
This report covers scripted and automated evidence only. Manual group acceptance is still pending and is
recorded separately (`GUI_MANUAL_ACCEPTANCE.md`).

## 1. Recorded deviation (D5 solve budget)

The scripted GUI campaign executed the S1 extraction **twice**, but D5 authorised one solve (GUI_HARDENING.md s.4). The
assessor accepted the evidence. No further solve is authorised merely to repeat the scripted campaign, and none was run
for this verification. Lesson adopted: the authorised payload is cached before any subsequent harness operation, and
approval is obtained before an electrical evaluation budget is exceeded. The G6 check below reuses the cached S1 payload
(`validation/rc6/gui_session/s1_payload.pkl`). It made no electrical evaluation.

## 2. Targeted lifecycle checks

Both checks ran in new KLayout 0.30.12 processes with a disposable `KLAYOUT_HOME`. Runner:
`tools/rc6/run_lifecycle_checks_rc6.py`; evidence: `docs/rc6_hardening/lifecycle_checks/`. The real user's
KLayout home was unchanged (SHA-256 `8c4f01dc…f884`, 564 files, before = after; `runner.json`). The source GDS was also
unchanged.

### G12 Optimisation shutdown: PASS (after a UI correction)

**Defect found.** At KLayout exit, `shutdown()` only wrote the cancellation file. The workflow reads that file only
**between** solves, and one solve may take up to `EvalSettings.timeout_s` = 3600 s. The run could therefore outlive
KLayout by up to an hour. Termination was not bounded.

**Correction (UI only):**
- New `ui/process_stop.py` with `stop_process()`. It requests cooperative cancellation (the existing file), waits a
  grace period of 5 s, and then ends **only the run's own process tree** (`taskkill /PID <run pid> /T /F`).
- `probe_tool.shutdown()` uses it, closes the run log, and records the outcome.
- If the run did not end cooperatively, the shutdown writes `KLAYOUT_EXIT_NOTE.txt` in the run's work directory
  (result.json is not written by such a run).
- The optimisation workflow and its cancellation protocol are unchanged.

**Check.** A controlled stub (`tools/rc6/stubs/opt_cancel_stub.py`) implements the same protocol: it clears the cancel
file at start, reads it only between "solves", and writes result.json `CANCELLED`. It runs no optimisation and no
solve. It is started exactly as `OptimiserPanel.start` starts the workflow (clean environment), and then KLayout is
closed.

| Case | Measured | Verdict |
|------|----------|---------|
| Cooperative (0.5 s "solves") | `cancelled_cooperatively` after 0.1 s; KLayout shutdown 0.13 s; result.json `termination: CANCELLED`; no exit note; log closed; run ended | PASS (`g12_coop.json`, `g12_check.json`) |
| Long "solve" (longer than the grace period), with a child process, plus an **unrelated** process started by the harness | `terminated_after_grace` after 5.52 s (taskkill exit 0); KLayout shutdown 5.54 s; run and its child ended; **unrelated process still alive**; cancel file present; exit note written; no result.json; log closed | PASS (`g12_long.json`, `g12_check.json`) |

Headless tests: `tests/test_rc6_optimisation_stop.py` (4: cooperative, terminated after grace with the child ended and
an unrelated process untouched, already ended, failing cancel request still bounded); `tests/test_rc6_gui_state.py`
`test_shutdown_bounds_the_optimisation_run`.

### G6 Deferred comparison freshness: PASS (after UI corrections)

**Defects found:**
1. Comparison-owned fields were exempt from the export freshness check in `field_panel._export_guard`.
2. Neither drawing nor reuse of comparison data retained after hidden completion re-verified geometry, source,
   inputs or profile.

**Correction (UI only, fail-closed):**
- `OptimiserPanel._compare_context` records the comparison's context when the job starts:
  - source view and layout identity;
  - source geometry snapshot (relevant layers of the canonical profile);
  - baseline and optimised file paths and SHA-256;
  - optimisation point;
  - inputs (current, mesh, work directory);
  - profile identity.
- `verify_compare()` recomputes the context and refuses with the specific cause. It runs:
  - at completion (also when hidden or minimised);
  - before reuse (Compare);
  - on Draw;
  - on export (`field_panel._valid`, `draw`, `_export_guard`).
- On refusal it discards the data and removes the comparison overlay, restoring the layers.
- **Profile identity:** a fallback to `profile_sha256` was added. The canonical profile has no `profile_digest`.
  Found by the check: without the fallback every comparison would have been refused. This was fail-closed, but the
  feature was unusable.

**Check.** The check used controlled data: the cached S1 field, labelled baseline/optimised, on copies of the example.
A stub worker class replaced the background job for the whole phase. The unchanged `start_compare_job` code ran with
the window closed and completed hidden. Each stale case was tested twice: *retained then reused*, and *shown, then
export and draw*.

| Case | Refusal / outcome | Verdict |
|------|-------------------|---------|
| Valid control | retained after hidden completion; drawn on Compare (comparison-owned); export written | PASS |
| Geometry changed (Metal1 8/0 box inserted into the source cell in the view) | "the source geometry changed or could not be verified"; nothing drawn; data discarded; overlay removed; export not written | PASS ×2 |
| Source identity (baseline layout file bytes changed) | "the baseline layout file changed" | PASS ×2 |
| Analysis inputs changed (mesh h 0.15 → 0.2 µm) | "the comparison inputs (current, mesh, work directory) changed" | PASS ×2 |
| Technology profile changed (canonical profile returned with another identity, same layers) | "the technology profile changed" | PASS ×2 |
| Optimised layout file changed | "the optimised layout changed (file or optimisation result)" | PASS ×2 |
| Inputs changed **during** hidden computation | refused and discarded at completion | PASS |
| Source view closed | refused on reuse; nothing drawn; no view opened | PASS |

13/13 gates PASS (`g6.json`, `runner.json`). All 14 worker processes were the harness's own stubs, and all were
ended. In every refused case no new overlay was drawn and no unrelated view was modified. Headless test:
`test_compare_fields_are_no_longer_exempt_from_freshness_checks`.

**Harness incident (first G6 attempt, disclosed).**
- What happened:
  - The stub worker class was restored too early. Because the profile-digest defect (above) discarded the data, a
    later Compare started the **real** comparison worker twelve times.
  - Each one stopped in `provenance.load` → layout recognition (`UnsupportedLayout`: the example has no Metal3
    30/0), **before any mesh or solve**.
- So no electrical evaluation took place.
- Cleanup: no processes were left behind and the job directories were removed.
- Fix to the harness: the stub class now stays in place for the whole phase, with an isinstance assertion.
- Attempt-1 record: `validation/rc6/lifecycle_checks/attempt1/` (local, git-ignored).

### Targeted tests after the corrections

152 passed:
- rc6 configuration-hardening set: 108
- `test_rc6_gui_state.py`: 33
- `test_rc6_optimisation_stop.py`: 4
- `test_sa008_gui_logic`, `test_mos_gui_states`

The full G1–G12 scripted campaign was not repeated.

## 3. Full release regression

Verdict: **PASS**. One complete run on tested commit **`a70541839fdbf1346a2ab65aed73c1950be1fa04`**. That commit
contains the whole final implementation. Later commits change only documentation, evidence and the scope-check tool.

Runner: `tools/rc6/run_release_regression_rc6.py`. Evidence: `docs/rc6_hardening/release_regression/`
- `full_regression_junit.xml`
- `full_regression_pytest.log`
- `full_regression_summary.json`

The working tree was clean before the run, and the run added only its own evidence folder.

| Item | Result |
|------|--------|
| Command | `C:\Python313\python.exe -m pytest tests Testing -q -p no:cacheprovider -rfEs --junitxml=…`, `KLAYOUT_HOME` = new empty temporary folder (still empty afterwards) |
| Collection | 698 test cases from 75 test modules (tests/ and Testing/), plus 8 subtests; JUnit suite total 706 |
| Passed | 698 |
| Subtests passed | 8 |
| Failures / errors | 0 / 0 |
| Skipped | 0 |
| Warnings | 8, all `FutureWarning: PowerSwitchPipeline.run is a calibrated educational estimate, not terminal R_ON` from the legacy pipeline tests (`tests/test_reproducible_delivery.py` 1, `Testing/unit/test_pipeline_e2e.py` 7). This deprecation warning was there before this work and is intended. |
| Runtime | 3296.9 s (54 min 57 s) pytest; whole runner 3298.6 s |
| pytest exit code | 0 |
| Official PSP runtime verification | `tools/runtime/verify_psp_runtime.py`: exit 0, status **AVAILABLE**, no problems (ngspice-47 and OSDI hashes match `runtime/psp_ngspice_runtime_manifest.json`; backend.json SHA-256 pinned `da45fb2d…9df9`) |
| Real user KLayout home | tree hash identical before and after |
| Historical scientific evidence | SHA-256 over 351 tracked files (`docs/SA-*`, `runtime/`, canonical profile) identical before and after: `1433b227…432f` |

The run includes:
- **New GUI tests:** `tests/test_rc6_gui_state.py` (33), `tests/test_rc6_optimisation_stop.py` (4).
- **Existing rc6 configuration-hardening tests:** `tests/test_rc6_*`.
- **Electrical and worker regressions:** passive, MOS/PSP, profile, worker and reporting tests from SA-002 to SA-009.
- **Windows installation and rollback:**
  - `tests/test_windows_delivery.py`
  - `tests/test_legacy_migration_windows.py` (8)
  - `Testing/unit/test_installer.py` (12)
  - `tests/test_reproducible_delivery.py`
  - `tests/test_distribution_audit.py`
  - `tests/test_source_layout.py`
- **No SA-010 tests:** 0 test cases with an SA-010 name.
- **No standalone S1 solve:** none was run.

Dependency provenance:
- Windows 11 (10.0.26300)
- CPython 3.13.2 (`C:\Python313`)
- pytest 9.1.1, pluggy 1.7.0, numpy 2.4.6, scipy 1.18.1, klayout (Python package) 0.30.12, matplotlib 3.10.9,
  packaging 25.0
- KLayout application 0.30.12 (`klayout_app.exe` SHA-256 `d3e8d8ca…60a3`)
- ngspice-47 + PSP103 OSDI from the pinned manifest
- IHP Open PDK commit 5e6d592, canonical profile `ihp_sg13g2_spec_rev1p2.json`

## 4. Scope preservation and SA-010 exclusion

Evidence: `docs/rc6_hardening/release_regression/scope_sa010.json`.

Verdict: **PASS** (`tools/rc6/check_scope_rc6.py a705418`).

- Code changed since the remote baseline `0b4017f`: only `klayout_power_switch_extractor/ui/` (`field_panel.py`,
  `optimiser_panel.py`, `probe_tool.py`, new `layer_state.py`, `window_state.py`, `process_stop.py`). Everything else
  is tests, `tools/rc6/` and documentation.
- Unchanged:
  - solver, mesher, geometry, profiles, optimisation workflow and reporting;
  - `ui/extraction_job.py`, `src/`, `runtime/`, `Examples/`, `resources/`;
  - the PDK and the vendored PCell code.
- No GDS changed. No historical record was modified or deleted.
- The only historical-looking addition is `docs/directives/SA-009_final_acceptance.md`, a documentation copy committed
  earlier on rc6 (`a299294`). It is identical to the file on `develop`.
- SA-010 exclusion:
  - None of the 16 SA-010 commits (`develop` ∖ `main` with SA-010 in the message, plus the pilot closeout `ac100a0`
    and its merge `4f5a0a4`) is an ancestor of HEAD.
  - The `develop` tip `276cc79` is not an ancestor; 20 `develop` commits are absent.
  - There are no `sa010` paths in the tree.
  - There are no SA-010 / method-C references in code, tests or tools. The only exception is the runner docstring
    that states their absence.
- `main` (`c749d8b`) and `develop` were not modified. No tag was created.

## 5. Privacy review of outgoing evidence

All committed evidence written by the harnesses was checked against these patterns:
- user name, host name, `C:\Users\…`
- the absolute repository path
- token / password / secret / `ghp_`

Absolute paths are replaced by `<REPO>` / `<USERPROFILE>` / `<PREVIOUS_CLONE>`. The machine name in the JUnit file
is replaced by `redacted-host`. The same redaction was applied forward to earlier rc6 records that still held a local path:
- `gui_session/session_p1.json`, `history/run1_session_p1.json`, `history/run2_session_p1.json`
- `GUI_HARDENING_PLAN.md`
- `session/session.json` (already on the remote since `0b4017f`)

No value other than the path changed. No credentials, tokens or keys were found.

History was not rewritten (no rebase or force push). Earlier versions of these files therefore keep the Windows user
name and, for `session.json`, the former OneDrive folder name:
- in the commits `6e3ca8b` and `fb94dd5`, which this push publishes;
- in the already-public `0b4017f`.

The repository is private to the organisation.

## 6. Commits

Final implementation and verification commits on `rc6-config-hardening` (remote baseline `0b4017f`):

| Commit | Content |
|--------|---------|
| `d41aba8` | GUI hardening UI code (layer restore, window lifecycle, non-modal help, geometry) |
| `0c035f8` | GUI hardening headless tests and scripted session tools |
| `fb94dd5` | GUI hardening report and G1–G12 evidence |
| `8bafd7f` | G12 bounded optimisation stop at exit; G6 comparison freshness (UI only) |
| `4d280f5` | G6/G12 tests, stub and scripted lifecycle checks |
| `7bca308` | assessment record and lifecycle evidence |
| `a705418` | release regression runner (**tested commit**) |
| this report's commit | report, regression and scope evidence, manual procedure update, evidence path redaction |

The remote tip after the push is given in the final message to the assessor. It is the commit containing this report:
`git ls-remote origin rc6-config-hardening`.

## 7. Team installation and update (three project members)

Prerequisites:
- Windows
- KLayout 0.30.12
- Git access to the private repository `PEoC-VLJ/peoc-layout-toolkit`
- For MOSFET mode, the pinned PSP runtime (`docs/runtime/BOOTSTRAP.md`)

**First installation:**
```powershell
git clone --branch rc6-config-hardening https://github.com/PEoC-VLJ/peoc-layout-toolkit.git C:\GitHub\peoc-layout-toolkit
```
```powershell
git -C C:\GitHub\peoc-layout-toolkit config core.autocrlf false
```
Then:
1. Close KLayout.
2. Back up any existing `%USERPROFILE%\KLayout\pymacros\PEoC_Probe_Resistance.lym`.
3. Copy `resources\PEoC_Probe_Resistance.lym` from the checkout into `%USERPROFILE%\KLayout\pymacros\`.
4. Set the user variable:
```powershell
[Environment]::SetEnvironmentVariable('PEOC_REPO', 'C:\GitHub\peoc-layout-toolkit', 'User')
```
5. Restart KLayout.
6. Optional, for MOSFET mode: `python tools/runtime/verify_psp_runtime.py` must end with `AVAILABLE`.

**Update an existing checkout:**
1. Close KLayout.
2. Update the checkout:
```powershell
git -C C:\GitHub\peoc-layout-toolkit fetch origin rc6-config-hardening
```
```powershell
git -C C:\GitHub\peoc-layout-toolkit switch rc6-config-hardening
```
```powershell
git -C C:\GitHub\peoc-layout-toolkit merge --ff-only origin/rc6-config-hardening
```
3. Check that `git log -1 --format=%H` shows the commit in s.6.
4. The macro and `PEOC_REPO` stay as they are. Restart KLayout.

Tell the assessor if `merge --ff-only` refuses because of local changes. Do not discard them silently.

**Rollback:**
- Point `PEOC_REPO` at the previous checkout, or `git switch --detach 0b4017f` in a separate worktree.
- Uninstall: delete the `.lym` file and the `PEOC_REPO` variable.

**Window settings.** The extractor stores one entry, `peoc-extractor-window`, in the KLayout configuration. To keep
your own configuration untouched during testing, start KLayout with a separate `KLAYOUT_HOME`
(`GUI_MANUAL_ACCEPTANCE.md`, Preparation 3).

Then run `GUI_MANUAL_ACCEPTANCE.md` (M1–M21). Fill in one record per member.

## 8. Manual acceptance

Status: **PENDING** (not executed by Claude; scripted sessions are not manual acceptance).

The procedure and the per-step result template are in `GUI_MANUAL_ACCEPTANCE.md`. This verification added:
- M18: multi-monitor behaviour, including the unestablished cross-monitor DPI resizing observation
- M19: MOSFET extraction where PSP is available, otherwise NOT RUN with the reason
- M20: MOSFET overlay restoration
- M21: crash, stale-result and unexpected-view-change watch

Passive extraction is covered by M2. Clear/Close restoration by M3–M7. Help and window interaction by M8–M9.
Minimise/maximise by M10–M11. Geometry persistence by M12–M13.

## 9. Remaining limitations

- Manual group acceptance is pending. Until three records are returned, the GUI release gate is open.
- Deferred, not fixed: the "Layout (read only)" label suffix after returning from an analysis view.
- Cross-monitor DPI resizing is plausible platform behaviour, not established. It is retained for M18.
- Accepted behaviour: a new result arriving while the window is minimised removes the previous overlay and restores
  the layers, without drawing a new overlay or modifying another view.
- G12 grace period:
  - It is 5 s. A run inside a solve is then ended by force: its current solve is lost and result.json is absent. The
    exit note in the work directory says so.
  - Bounded termination was verified with a stub, not with a real optimisation run. No optimisation campaign was
    authorised.
- G6 was verified with controlled data (the cached S1 field) and a stub worker, not with a real comparison solve.
- Profile changes are detected by profile identity (digest / SHA-256 of the canonical profile file), not by a
  per-parameter comparison.
- The version string is still `0.5.0rc5` (unchanged on rc6). No release tag and no GitHub Release were created.
- MOSFET results are simulation results with the official PSP model, not silicon validation.
