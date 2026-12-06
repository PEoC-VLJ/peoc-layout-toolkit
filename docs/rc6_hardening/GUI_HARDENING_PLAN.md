# rc6 GUI hardening: focused implementation plan (for review, NOT implemented)

Date: 2026-12-06. Branch `rc6-config-hardening`, baseline `0b4017fafc8d2f037f290371ba9437513676ba2c` (verified = origin) +
local documentation commit `a299294` (byte-identical copy of `docs/directives/SA-009_final_acceptance.md`, not pushed).
Scope: the extractor dialog (`ui/probe_tool.py` `ProbeResistanceDialog`, Tools menu entry) and its Field analysis tab
(`ui/field_panel.py` `FieldPanel`). Out of scope: extraction physics, solvers, profiles, PSP coupling, optimiser, worker,
evidence, the legacy `src/peoc_toolkit_*` toolkit.

## 0. Sources and method

* **No written record of GUI-01..06 exists in the repository** (all branches, history and docs searched). The issue texts are
  those of the assessor message of 2026-12-06. Where the original report is ambiguous, this is stated as a hypothesis.
* Code inspection plus one **scripted diagnostic session** in KLayout 0.30.12 / Qt 5.15.11 (`klayout_app -e -t -rm`, `-t`:
  no configuration written), on a copy of `Examples/sa002_demo/drain_bus_probes.gds` (source SHA-256 unchanged).
  **No extraction or solve was run.** Analysis-view layer hiding was triggered with the same call `draw()` uses
  (`FieldPanel._layout_layers(shown='8/0')`); buttons were triggered with `QPushButton.click()`. Script and result:
  `C:\Users\jduro\peoc_work\rc6_gui_probe\probe.py`, `probe_result.json` (outside the repository).
  This is not manual GUI acceptance.

| ID | Status | Key evidence |
|---|---|---|
| GUI-01 layer visibility not restored | **CONFIRMED** | bottom "Clear overlay", Close (title bar X) and Esc leave 5 of 9 layers hidden; only the Field tab's "Clear (restore layout)" restores |
| GUI-02 Close button / lifecycle | **CONFIRMED** | Close button click raises `TypeError: bool close() [0 argument(s) expected, but 1 given]`, window stays visible; X/Esc hide without releasing anything; layout-watch timer keeps running while hidden |
| GUI-03 Help button | **PARTLY CONFIRMED** | "Model scope / help" works (opens a *modal* message box). Title-bar "?" button present (`WindowContextHelpButtonHint`) with no What's This text anywhere: nonfunctional. That the report means "?" is a hypothesis |
| GUI-04 modeless analysis window | **HYPOTHESIS** (requirement unclear) | dialog is already non-modal (`NonModal`, `isModal()` False) but owned by the KLayout main window; help box is modal |
| GUI-05 minimise / maximise | **CONFIRMED** | window flags `0x8013003`: Dialog, title, system menu, context help, close; no minimise/maximise hints. `showMinimized()`/`showMaximized()` work programmatically |
| GUI-06 persistent geometry | **CONFIRMED (feature absent)** | no `QSettings`, `saveGeometry`, `set_config` in `ui/`; every KLayout session starts at `fit_to_screen()` (here x 653, y 34, 620 x 697); within one session the same object is re-shown, so geometry survives close/reopen |

## 1. Root causes and proposed changes

### GUI-01 (confirmed)
Root causes:
1. `probe_tool.py:1413` `clear_overlay()` calls `self.fields.clear()` **without** `restore=True`: markers go, the hidden
   layers stay hidden and `_saved_layers` stays pending.
2. No close/hide hook (§GUI-02): closing never restores layers or removes markers; after re-opening, layers are still hidden.
3. `field_panel.py:241-251` restores by **list index** (4 properties) and swallows every exception silently. If the layer
   list changes between hide and restore (layer added/deleted, properties file loaded), properties go to the wrong layers.
   *Hypothesis, not reproduced.*

Proposed:
* New pure-Python helper `ui/layer_state.py` (no `pya` import): snapshot = list of (source layer/datatype, list path index,
  visible, dither, width, transparent); `restore()` matches by identity, restores matched entries, returns unmatched ones.
  `FieldPanel._layout_layers/_restore_layers` use it. Unmatched or failed restores are reported in the Details panel
  (no silent `pass`).
* One release method `FieldPanel.release(restore=True)` and `ProbeResistanceDialog.release_view_state()`: field markers,
  arrow markers, candidate highlights (`_clear_highlights`), layer restore. Called by both Clear buttons and by close.
* Bottom button: `clear_overlay()` -> `self.fields.clear(restore=True)` (+ highlights).

### GUI-02 (confirmed)
Root causes:
1. `probe_tool.py:162` `close.clicked = self.close`: a **native** Qt slot bound directly. pya passes the `clicked(bool)`
   argument; `QWidget.close()` accepts none -> TypeError. Python-method handlers are not affected (pya trims arguments for
   them; e.g. `clear_overlay` works), and this is the only native slot bound this way in `ui/` and `src/`.
2. Closing (X, Esc, `close()`) only hides the dialog (by design: `show_dialog()` keeps one instance with its settings and
   results). Nothing is released: hidden layers, markers, the 800 ms layout-watch timer, and a running job's poll timer.

Proposed:
* `close.clicked = lambda *_: self.close()`.
* One close path: override `reject()` (Qt's `QDialog.closeEvent` calls `reject()`, so X, Esc, `close()` and the button all
  pass through it) -> `release_view_state()`, stop `_watch`, store geometry (GUI-06), then `super().reject()`.
  `show_dialog()` restarts `_watch` and calls `watch_layout()` (already does the latter). First implementation step:
  confirm in KLayout that the pya override of `reject` is called for X/Esc; fallback: `finished` signal.
* **Decision needed (D1), running background job on close:** (a) keep it running, keep polling, show the result on
  reopen (recommended: no lost work, matches the single-instance design), or (b) ask "Cancel the running extraction?".
  The job itself is unchanged either way.
* **Decision needed (D2), Esc:** currently hides the dialog. Recommended: Esc does nothing in this tool window (an
  accidental Esc closes a long-configured analysis); Close button and X remain.

### GUI-03 (partly confirmed)
Root causes: (1) Qt 5 on Windows adds the title-bar "?" to every `QDialog`; the extractor sets no What's This texts, so the
button only switches the cursor. (2) The working "Model scope / help" opens a modal `QMessageBox.exec_()`, which blocks
the layout window (relevant to GUI-04).
Proposed: remove `WindowContextHelpButtonHint`; the help button opens a **non-modal**, single-instance help window
(read-only `QTextBrowser`) with the existing `pres.SCOPE_TEXT`, the selected-profile summary already shown today and the path
of `docs/SA-008/USER_GUIDE.md`. No new scientific wording. Button label "Help / model scope".

### GUI-04 (hypothesis; requirement to be clarified)
Facts: extraction runs in a separate process and the dialog is non-modal. The dialog is a child window of the KLayout main
window: on Windows it always stays above KLayout, cannot be sent behind it, has no taskbar entry and is minimised/hidden
together with KLayout. The help box and the profile/settings file dialogs are modal.
Options (**decision D3**):
1. *Recommended:* keep the parent (lifetime and screen tied to KLayout), change the window type from `Dialog` to `Window`
   with title, minimise, maximise and close hints (also solves GUI-05); help becomes non-modal (GUI-03).
2. No parent: independent top-level window with taskbar entry that can go behind KLayout; needs explicit clean-up when
   KLayout exits (risk: orphan window, timers on a dead view).
3. Dock widget inside KLayout: larger change, not proposed for rc6.
File dialogs stay modal: the rc6 export freshness re-check after the dialog (HARDENING #4) depends on it.

### GUI-05 (confirmed)
Root cause: default `QDialog` flags (`0x8013003`) carry no minimise/maximise hints. Proposed: set the flags of GUI-04
option 1 (or add `WindowMinimizeButtonHint | WindowMaximizeButtonHint`) in `__init__`, before the first `show()`
(changing flags on a visible widget hides it). Note: on Windows a minimised owned window collapses to a small bar on the
desktop, not to the taskbar (taskbar only with option 2).

### GUI-06 (confirmed: feature absent)
Proposed:
* Pure helper `ui/window_state.py`: `encode(geometry, maximised, splitter_sizes)` -> versioned JSON;
  `safe_restore(saved, screens, default)` -> geometry or `None`. Rules: validated finite integers (same checks as
  `settings_validation`; e.g. 10**400 refused without exception), size clamped to the available area, at least the title
  bar (100 x 30 px) on a current screen, otherwise the `fit_to_screen()` default; maximised flag restored after placement.
* Storage: KLayout configuration (`Application.set_config('peoc-extractor-window', json)`, persisted in KLayout home with
  KLayout's own settings) - **decision D4**, alternative `QSettings` (registry). Saved on close; restored once on creation.
  Recommended because isolated test homes (`KLAYOUT_HOME`) and `-t` sessions keep it out of the user's real configuration.
* Check before merge: installer/uninstall tests (`test_windows_delivery`, `test_legacy_migration_windows`) must not
  depend on `klayoutrc` content (read-only check, not expected).

## 2. Files

| File | Change |
|---|---|
| `klayout_power_switch_extractor/ui/probe_tool.py` | window flags; Close binding; `reject()`/close path; timers stop/restart; non-modal help window; geometry save/restore; `clear_overlay` restore |
| `klayout_power_switch_extractor/ui/field_panel.py` | identity-based layer restore via `layer_state`; `release()`; reported restore failures |
| `klayout_power_switch_extractor/ui/layer_state.py` (new) | pure snapshot/restore logic |
| `klayout_power_switch_extractor/ui/window_state.py` (new) | pure geometry encoding and safe restoration |
| `tests/test_rc6_gui_state.py` (new) | headless tests of the two pure modules + source guard |
| `tools/rc6/gui_session_rc6_gui.py` (new) | scripted KLayout session (copies only, no solve; output `docs/rc6_hardening/gui_session/`) |
| `docs/rc6_hardening/HARDENING.md` (+ user-guide note) | results, restrictions |

Unchanged: `resistance/`, `profiles/`, `optimisation/`, `ui/extraction_job.py`, worker, PSP runtime, `resources/*.lym`,
all evidence, `third_party/`, PDK.

## 3. Regression tests

Headless (`tests/test_rc6_gui_state.py`, fake view/iterator objects, no `pya`):
* layer snapshot -> hide -> restore = original; restore idempotent; layer list grown/shrunk/reordered between hide and
  restore -> matched entries restored, unmatched reported; restore on a dead view -> reported, no exception.
* geometry: on-screen kept; off-screen (monitor removed) -> default; partly off-screen -> moved in; larger than screen ->
  clamped; malformed JSON, wrong schema, non-finite or 10**400 values -> default, no exception; maximised flag round trip.
* source guard: no native Qt slot bound directly to a signal in `ui/` (`.clicked = self.close`-type pattern).

Scripted KLayout session (`-t`, isolated `KLAYOUT_HOME`, copies, **no extraction**; extends the rc6 session pattern):
1. flags: no context-help bit; minimise and maximise bits; `NonModal`.
2. GUI-01: analysis view on -> bottom Clear / Field-tab Clear / Close button / X / Esc (per D2) -> visibility, dither and
   width of all layers = baseline; no PEoC markers left in the view.
3. GUI-02: Close button: no exception, hidden; watch timer inactive while hidden, active after `show_dialog()`; same
   object with settings preserved; running-job behaviour per D1 tested with a stubbed job object (no solve).
4. GUI-03: help opens a visible non-modal window; the layout window can be activated while it is open; second click reuses it.
5. GUI-05: minimise / maximise / normal round trip; geometry after normal = before.
6. GUI-06: move/resize, close, destroy the instance, `show_dialog()` -> same geometry; stored off-screen geometry ->
   default placement.
Plus: `tests/test_rc6_settings_validation.py`, `test_sa008_gui_logic.py`, `test_mos_gui_states.py`, `test_source_layout.py`
and the SA-009 profile/worker/geometry-snapshot tests (the 108-test rc6 set), `verify_psp_runtime.py`. The full suite runs
once before any rc6 release candidate (as HARDENING already requires).

The overlay *drawing* after a real solve (markers from a field) is not covered without an extraction. **Decision D5:**
allow one passive S1-configuration extraction (drain_bus, ~3 s, no PSP) in the scripted session to cover a real overlay,
or accept this gap.

## 4. Remaining open (not part of this plan's acceptance)

* **Manual GUI acceptance** by the team (MIGRATION_REPORT s.B3 procedure + a GUI-01..06 checklist: Clear, Close, X, Esc,
  Help, minimise, maximise, restart KLayout for geometry, second monitor if available). Scripted results will not be
  reported as manual acceptance.
* Full rc6 release regression and hands-on group acceptance; legacy GDS provenance; stale KLayout copy and OneDrive archive
  untouched.

## 5. Decisions requested

D1 running job on close (recommend keep running) · D2 Esc (recommend ignored) · D3 window type (recommend option 1) ·
D4 geometry storage (recommend KLayout config) · D5 one passive extraction in the scripted session (recommend yes).
Also: whether this plan and the probe outputs should be committed on rc6 (currently uncommitted), and whether `a299294`
may be pushed.
