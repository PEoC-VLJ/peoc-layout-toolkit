# rc6 GUI hardening: implementation and verification report (for Scientific Assessor review)

> **Follow-up (2026-12-06):** provisionally accepted. G12 and G6 corrections, the targeted lifecycle checks, the full release regression and the team-testing publication are in `docs/rc6_hardening/RELEASE_VERIFICATION.md` (decision: `docs/directives/rc6_GUI_implementation_assessment.md`).

Date: 2026-12-06. Branch `rc6-config-hardening` (local, not pushed). Baseline `0b4017f` plus local documentation commits
`a299294` (SA-009 final acceptance copy) and `6e3ca8b` (plan, assessor decision, pre-change probe).
Decision implemented: `docs/directives/rc6_GUI_hardening_decision.md` (D1-D5, gates G1-G12).
Plan: `docs/rc6_hardening/GUI_HARDENING_PLAN.md`. Manual procedure: `docs/rc6_hardening/GUI_MANUAL_ACCEPTANCE.md`.

**Scripted interaction is not manual GUI acceptance.** All KLayout evidence below comes from scripted sessions
(`QPushButton.click()`, key events sent to the window, and Windows messages posted to the window handle: WM_CLOSE for the
title-bar X, WM_SYSCOMMAND SC_MINIMIZE / SC_MAXIMIZE / SC_RESTORE). No mouse was used. Manual acceptance by the three project
members is **PENDING**.

## 1. Requirements (assessor-reported collaborator feedback)

The original collaborator reports are not in the repository. They reached this work as the assessor's GUI-01..06 list. Their status:

| ID | Reported requirement | Status before the change (probe on 0b4017f) | After the change |
|---|---|---|---|
| GUI-01 | Layer visibility must be restored after a field overlay | **Confirmed defect.** Bottom "Clear overlay", Close, X and Esc left 5 of 9 layers hidden. Restore was by list index, and failures were silently ignored. | Fixed and verified (G1, G2, G3, G7) |
| GUI-02 | Close button / window lifecycle | **Confirmed defect.** Close raised `TypeError` and the window stayed open. X and Esc hid the window without releasing anything, and the watch timer kept running. | Fixed and verified (G2, G3, G12) |
| GUI-03 | Help button | **Partly confirmed.** The title-bar "?" had no help content. "Model scope / help" opened a *modal* box. That the report meant the "?" was a hypothesis. | "?" removed; Help is a single non-modal window with the same text (G8) |
| GUI-04 | Modeless analysis window | **Hypothesis** (the dialog was already non-modal). Settled by decision D3. | D3 implemented: owned by the KLayout main window, non-modal (G8 and step 00) |
| GUI-05 | Minimise / maximise | **Confirmed defect.** Flags 0x8013003 had no minimise or maximise hints. | Flags 0x800f001; real minimise, maximise and restore verified (G9) |
| GUI-06 | Persistent window geometry | **Confirmed (feature absent).** | Versioned geometry in KLayout's own configuration, verified across new processes (G10) |

Before evidence: `docs/rc6_hardening/gui_probe_before/probe_result.json`. After evidence: `docs/rc6_hardening/gui_session/`.

## 2. What changed (UI only)

| File | Change |
|---|---|
| `ui/layer_state.py` (new, pure Python) | Snapshot and restore of ONE layer list of ONE view. Entries are keyed by layer-properties node id. Duplicates are ambiguous and never touched. Only entries this panel changed are restored, and only while they still hold the applied values. Entries changed by the user, deleted entries and failures are reported. A spent state makes repeated release a no-op. |
| `ui/window_state.py` (new, pure Python) | Schema `peoc.extractor_window/1`, stored under config key `peoc-extractor-window`. Holds the normal geometry and a `maximised` flag. Validation covers schema, types (bool is not accepted as an int), bounds, JSON errors and recursion. The title-bar strip must be reachable on an available screen. The size is clamped to that screen; otherwise the default placement is used. |
| `ui/field_panel.py` | One `LayerState` per (originating view, layer list), replacing the single index-based snapshot. New `release()`. Every restore reports unmatched, ambiguous, user-modified and failed entries in the Details panel (no silent `pass`). `draw()`, the viewport hook and the arrow refresh are guarded by `may_draw()`; arrows are refreshed after a minimised window is shown again. |
| `ui/probe_tool.py` | D3 window flags (no context help). Close is bound as `lambda *_: self.close()`. The bottom Clear removes candidate highlights and restores layers. Esc is ignored in the main window (D2). `closeEvent` / `reject` run an idempotent release: geometry saved, highlights, overlay, arrows and viewport hook removed, layers restored, monitoring stopped. Results, settings and running jobs are kept (D1). `may_draw()` (open and not minimised) guards every automatic draw: `apply_payload` checks it before drawing and again after its `process_events`, and `poll_job` has a re-entrancy guard. Reopening restarts monitoring and runs the full SA-009-C1 `verify_current`, with no automatic redraw. The Help window is single-instance and non-modal (`show_scope` remains as an alias). The Tools entry restores a minimised window to its previous normal or maximised state. Geometry is restored at creation, with `fit_to_screen()` as the fallback. At KLayout exit, `aboutToQuit` → `shutdown()` stops the timers, kills the extraction, bottleneck and compare workers, asks a running optimisation to stop via its cancel file, saves the geometry and releases graphics. Candidate outlines are not drawn while minimised. |
| `ui/optimiser_panel.py` | `poll_compare_job`: when the window is closed or minimised, the comparison data are stored with a status line, and nothing is drawn or opened (+6 lines). |

Unchanged (byte-identical to `0b4017f`):
- `ui/extraction_job.py` and `ui/extraction_worker.py` (worker protocol)
- `resistance/`, `profiles/`, `optimisation/`, `src/`
- `IHP-Open-PDK-main/`, `third_party/`
- every technology profile, the PSP runtime and all historical evidence.

The SA-009-C1 checks (`verify_current`, staleness checks at completion, export re-check after the modal file dialog) are unchanged, and are now also run on reopen.

## 3. Acceptance gates (final scripted run: three new KLayout 0.30.12 processes, disposable KLAYOUT_HOME)

Evidence: `docs/rc6_hardening/gui_session/session_p1.json`, `session_p2.json`, `session_p3.json` and `runner.json`.
Tools: `tools/rc6/run_gui_sessions_rc6_gui.py` and `tools/rc6/gui_session_rc6_gui.py`.

| Gate | Result | Measured (final run) |
|---|---|---|
| G1 both Clear buttons restore layers | **PASS** | Bottom Clear and Field-tab "Clear (restore layout)" (real button): 9938 markers → 0; 9/9 layer entries back to the original; result kept |
| G2 Close and X restore, remove, stop monitoring | **PASS** | Close button: no exception, hidden, 0 markers, layers restored, watch, viewport timer and hook stopped, result kept. Title-bar X via a real WM_CLOSE: same result. Reopen: same object, monitoring resumed, no redraw |
| G3 repeated operations safe | **PASS** | Clear ×2, release ×2, clear(restore) and clear_overlay in sequence: no errors, layers restored, no pending state |
| G4 Esc leaves the window open | **PASS** | Esc key event: window open, overlay untouched, monitoring running |
| G5 hidden completion has no side effects | **PASS** | Closed and minimised: result stored (R = 8.171074335595675 Ω), 0 markers, layers unchanged, same views and current view, window not reopened or restored. Re-entrant case: the window is closed during `apply_payload`'s `process_events` (large-field branch forced) and a re-entrant `poll_job` arrives. Result applied once, nothing drawn |
| G6 valid results reusable after reopen, stale rejected | **PASS** | After reopen, `verify_current` passes and Export JSON is written. If the file on disk changes while closed, the result is refused and cleared on reopen, and no overlay is drawn |
| G7 reordered/duplicate/analysis/destroyed views | **PASS** | (a) Entry inserted at the top after the draw (shifts every index): untouched. 8 entries restored by node id; 1 deleted entry reported as "no longer in the layer list"; 1 user-changed entry left as is and reported. A duplicate-source entry (2 entries for one layer) was handled by node id. (b) Another layout selected: the originating view is restored; the other view is untouched. (c) Native 2.5D analysis view current while closing: the source view is restored, the analysis view is untouched, and the result is kept on reopen. (d) Originating view closed with the analysis view applied: no exception, nothing pending |
| G8 Help non-modal and single-instance | **PASS** | Returns in 0.42 s; no active modal widget; a second click reuses the same window (1 instance); same `SCOPE_TEXT`; extractor usable meanwhile; Esc closes Help only; no "?" on either window |
| G9 minimise/maximise preserve state | **PASS** | Real SC_MINIMIZE, SC_RESTORE and SC_MAXIMIZE: markers, layers, inputs and result object unchanged. A watch tick while minimised changes nothing. The Tools entry on a window minimised from maximised returns it maximised |
| G10 geometry persists; bad monitors and settings handled | **PASS** | p1 stores the normal geometry [-1660, 40, 760, 600] at exit. p2 (new process) restores it exactly, is maximised and exits. p3 (new process) restores the maximised state with the same normal geometry. Off-screen (60000, 60000), malformed JSON, wrong schema, bool as int and width 10^30 all fall back to the default with a reason. The real KLayout home tree hash is identical before and after (564 files) |
| G11 existing results and rc6 protections unchanged | **PASS** | S1 R reproduced exactly (rel 0); 108/108 rc6 targeted tests; scientific sources byte-identical (section 5) |
| G12 hidden compare completion and shutdown safe | **PASS** | Compare stub completing while closed or minimised: `compare()` not called, data stored, same views, status line set. KLayout exit through the main window with 3 live stub workers: `shutdown` stopped all timers and killed all 3 workers; p2 confirmed all 3 pids gone |

Stub workers are `BackgroundExtraction` subclasses whose process is a sleeping stand-in (`ping`). Their `poll` / `cancel` / `cleanup` are the real, unmodified methods; "completion" means writing the captured S1 payload to `result.pkl`.

## 4. S1 extraction (authorised real solve) and overlay lifecycle

Case: `Examples/sa002_demo/drain_bus_probes.gds` (a copy), profile `sg13g2:target` (digest `9bdf3d26…20fa3a`), A 9000/0 Metal2, B 9001/0 Metal1, h 0.1 µm, 10 mA.

| Run | Source of the S1 field | R [Ω] | rel. error | Note |
|---|---|---|---|---|
| 1 | real solve (background worker) | 8.171074335595675 | 0 | Harness defects (pya property and overload errors) invalidated several later steps; the payload was **not** cached |
| 2 | real solve (background worker) | 8.171074335595675 | 0 | Payload cached (`validation/rc6/gui_session/s1_payload.pkl`, git-ignored) |
| 3-7 | cache of run 2 (no solve) | 8.171074335595675 | 0 | Final evidence is run 7 |

Note: the S1 solve was executed **twice**, one more than D5 authorises. Run 1's payload could not be reused, because the harness only began caching it after run 1. Both solves reproduce the reference exactly. Every later run uses the cached payload, and no further solve was made. Run 1 and 2 records: `docs/rc6_hardening/gui_session/history/`. The overlay drew 9938 markers, and the analysis view hid 5 of 9 layer entries. Source GDS SHA-256 was unchanged in every phase.

Harness corrections between runs (scripted test code only; no product code changed after run 2):
- pya properties versus methods (`current_view_index`, `minimumSizeHint`), and button lookup through the layout instead of `findChildren`.
- Context rebuilt from the current state for stub re-application, refused unless the copy is byte-identical.
- Draw before opening the 2.5D view.
- The analysis view identified by file name.
- Stub process changed from `python` to `ping`: in run 2 the `python` stub exited at once in KLayout's environment, which made the minimised-completion and orphan checks invalid there.
- p1 resizes in place on the dialog's own monitor. In runs 3, 4 and 6, moving the window to a monitor with another Windows scale factor made Windows/Qt rescale it (760×600 became 1332×782). This is platform behaviour; persistence was still exact in those runs (each process restored what the previous one stored, clamped to the screen where needed).

## 5. Tests, PSP, scope

| Item | Result | Evidence |
|---|---|---|
| rc6 targeted set (6 files) | **108 passed** | `gui_session/rc6_targeted_108.xml` |
| New and existing headless GUI tests (`test_rc6_gui_state.py` 31; `test_sa008_gui_logic.py`; `test_mos_gui_states.py`) | **38 passed** | `gui_session/new_gui_tests.xml` |
| PSP runtime (`tools/runtime/verify_psp_runtime.py`) | **AVAILABLE**, no problems | `gui_session/psp_runtime.txt` |
| Full release regression | **NOT RUN** (not authorised now; mandatory at the release gate) | |
| Manual GUI acceptance (3 members) | **PENDING** | `GUI_MANUAL_ACCEPTANCE.md` |

Scope check, `git diff --name-only 0b4017f`: `extraction_job.py`, `extraction_worker.py`, `resistance/`, `profiles/`, `optimisation/`, `src/`, `IHP-Open-PDK-main/` and `third_party/` are unchanged (0 files each). Changed or added:
- `ui/field_panel.py`, `ui/probe_tool.py`, `ui/optimiser_panel.py`
- new `ui/layer_state.py`, `ui/window_state.py`
- `tests/test_rc6_gui_state.py`
- `tools/rc6/gui_session_rc6_gui.py`, `tools/rc6/run_gui_sessions_rc6_gui.py`
- documentation under `docs/rc6_hardening/`

## 6. Restrictions and things to know

- New behaviour (D1): a job that finishes while the window is closed or minimised updates the result and the Details panel, but nothing is drawn. The user presses Draw after reopening, and the reopen verification refuses stale results.
- A new result arriving while the window is minimised replaces the previous overlay (the old overlay belonged to the previous result) and restores the layers. Nothing new is drawn.
- Selecting another layout and coming back clears the result (existing rc6 behaviour, unchanged).
- If the originating view is closed while an analysis view is current, the result is kept until the next use, where `verify_current` refuses it (existing behaviour, unchanged).
- Observation, not fixed (pre-existing, cosmetic; from reading the code, not verified in a session): after returning from an analysis view to the source view, the "Layout (read only)" label keeps the suffix "(an analysis view is shown …)" until the layout changes.
- Moving the window between monitors with different Windows scale factors changes its size (platform behaviour). The stored geometry is whatever the window has at close.
- The session tools write evidence with local absolute paths; the committed copies were sanitised (`<REPO>`, `%USERPROFILE%`, host name redacted).
