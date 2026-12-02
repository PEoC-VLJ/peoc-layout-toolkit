# Urgent release correction: 0.5.0rc3 and 0.5.0rc4 (user experience and scientific visualisation)

**rc4 / rc5.** Section 6 covers the corrections after the rc3 user acceptance failure (tag `v0.5.0rc4`). Section 7
covers the Scientific Assessor's review of rc4 (tag `v0.5.0rc5`). Sections 1–5 are the rc3 record and are kept
unchanged.

**Status.** Release candidate 0.5.0rc3 (tag `v0.5.0rc3`). It is not a stable release: 0.5.0 still needs the
Scientific Assessor's approval and the user acceptance test (`ACCEPTANCE_TEST.md`).

**Scope.** User interface, visualisation and installation only. No solver, PSP, mesh or physical-model change.
- The extracted values are identical to rc2: 8.171 Ω, 8.116 Ω, 141.5 Ω, and 3.3415 / 3.2794 Ω for PS_NG50.
- Tags, evidence, caches and the original layouts are unchanged (SHA-256 checked in the session, below).

## 1. Root-cause analysis

### 1.1 The tool did not follow newly opened layouts (user test U5)

| Cause | Detail |
|---|---|
| Rewrite without porting | The SA-002+ extractor dialog (`probe_tool.py`) was written from scratch and bound to the view current at construction. The legacy toolkit (`src/peoc_toolkit_app.py`) polled the current view with a `QTimer`; that pattern was never carried over. |
| rc2 watcher incomplete | rc2 followed view changes, but it did not detect geometry edits, did not handle analysis views (2.5D, Compare), and did not recognise examples. |
| Installation (found during this correction) | The installed macro located the repository via `__file__`. KLayout autorun macros share one Python namespace, so `__file__` named another package's macro (`salt/gf180mcu/pymacros`). In addition, `PEOC_REPO` was missing from KLayout's process environment, and an old package copy in `KLayout\python` shadowed the repository. Earlier "verified install" runs had injected `PEOC_REPO`, so they did not represent the user's start. |

### 1.2 The yellow field screenshot (user test U7)

Reproduction: `tools/sa008/repro_visual.py`, with evidence in `evidence/visual_root_cause/`
(`repro.json`, `u7_default_mode_all_layers.png`, `u7_sheet_current_all_layers.png`).

| Finding | Effect |
|---|---|
| The default quantity was **Potential**, not current density | In this passive example, 91.8 % of the elements fall in the top two colour bins: the Metal2 bus is almost equipotential (7.96–8.17 mV), so the map is nearly uniform yellow. |
| All layers were drawn stacked | Metal2 covered Metal1, so the only current-carrying Metal1 finger was hidden. |
| The original hatched layer display stayed visible underneath | The overlay was unreadable. |
| The colour bar had no numbers; the operating point was printed as raw floats | Values could not be read. |
| No vectors by default | The current direction was invisible. |

The physics was correct: only the probe-B Metal1 finger carries significant current (|K| up to 6.458 mA/µm;
Metal2 median 0.43 mA/µm).

`repro.json` labels its per-layer statistics "mA/um", but they are in A/m (= µA/µm). The `_scale` entry
(6.458 mA/µm) is correct. The file is kept unchanged as historical evidence.

## 2. Corrections

| Directive section | Change |
|---|---|
| 3. Layout awareness | A watcher (800 ms) follows new, closed and switched layouts and cells. With no layout open, it shows a safe state. A geometry or marker edit clears stale results and overlays. Analysis views (2.5D, Compare) are registered and never replace the source layout. A running optimisation keeps its own status. Compatible settings are kept. |
| 4. Guided configuration | Examples are recognised by SHA-256 and shown with their verified settings and expected result. Nothing is loaded until the user presses **Load verified settings**; the settings stay editable and are re-checked against the markers. On other layouts, the conductors under each marker are detected and a unique one is selected and reported. An ambiguous marker gets an orange frame, coloured candidate outlines in the layout and an explanation. "Inputs ready" is impossible while a choice is open. |
| 5. Visualisation | <ul><li>Six scalar quantities, each with unit, numeric colour bar, layer, operating point, range mode (automatic / locked / user), linear or log scale (zero marked separately), clipped counts, and the counts of zero, model-constrained and floating elements.</li><li>Default: \|K\| on the layer with the most Joule power.</li><li>Single-layer display that dims the original layout, plus **Clear (restore layout)**.</li><li>Field vectors (on by default) and **Export image with legend**.</li></ul> |
| 5. Vectors | <ul><li>Sampled on a regular grid inside resolved elements of one layer, in the direction of conventional current (stated, with electrons opposite).</li><li>None below 2 % of the layer maximum, and none on ideal terminal or via patches.</li><li>Length is linear in \|K\|, referenced to the 95th percentile of the drawn samples. Arrows above it are capped at full length, and their count is reported with the layer maximum.</li></ul> |
| 5. 2.5D | Kept as "native 2.5D" (never 3-D); µm units in the legend; the analysis layout does not replace the source. |
| 6. UI | Persistent layout line; the example and conductor guidance appear only when relevant; headline result; version in the title (no fixed technology label). Checked at the PC's 175 % scaling. |
| Legend counts (found during this correction) | The above/below-range, zero and hatched counts covered all layers, even when one layer was shown. For example, the NMOS Metal2 map reported 324 above-range elements that were Metal1 elements. The counts now cover the shown layer only (`counts_by_layer`, tested). |
| 7. Technology | The Task box shows what the **selected** profile supports (see §3). |
| Installation | The macro finds the repository via `PEOC_REPO` in the process, else the stored Windows user variable (registry). It checks that the folder contains the extractor and purges a stale package copy before importing. |

## 3. Technology audit (section 7)

| Layer of the tool | Technology dependence | What exists |
|---|---|---|
| FEM / network solver, mesher, field post-processing | independent | any planar metal stack |
| Passive profile (sheet R, via R, thickness) | profile | IHP SG13G2 spec Rev. 1.2 (canonical; target, min, max); GF180MCU illustrative (workflow test only, not physical) |
| Semiconductor model | PDK model card | sg13_lv_nmos only (official IHP LVS + PSP103, pinned runtime) |
| EM limits | profile | SG13G2: published limits for 7 metals and 6 vias at 105 °C (screening only); illustrative profiles: none |
| Optimisation family | layout family | PS_NG Metal3 comb/header family only |

Layer roles are never inferred from GDS layer numbers: they come from the selected profile. For a canonical SG13G2
profile the Task box reads: "Profile ihp_sg13g2_spec_rev1p2 (CANONICAL, target values). The numerical solvers are
technology independent; the parameters and models are not. Supported here: …". The educational and reference JSON
files in `profiles/data/` are not offered in the dialog.

## 4. Verification

### 4.1 Reference cases for the vectors (`tests/test_sa008_current_vectors.py`, 7 tests)

| Case | Measured | Verdict |
|---|---|---|
| Straight conductor | all arrows +x; \|K\| = I/W within 1e-6; none in the ideal patches | PASS |
| Reversed excitation | every arrow reversed | PASS |
| Width transition | wide section I/4, narrow I/2 (each within 2 %); complete cuts carry I (1e-9); p95 length rule: linear below the reference, capped above it, K unchanged | PASS |
| Unloaded branch | no arrow beyond one stub width; net stub current ≈ 0 | PASS |
| Multilayer via | layer-specific fields; via current sum −I (lower→upper sign convention); no field in the via landing | PASS |
| Passive demo reproduction | all Metal1 arrows on the probe-B finger; Metal1 maximum 6.46 mA/µm | PASS |
| Log scale with zero | zero values marked separately, not clipped | PASS |

**Same solution.** Every legend prints the field id of the extraction it belongs to (e.g. `38fc1c85e9f2a46f`).
Vectors and maps are evaluated from that same `FieldSolution`, with no re-solve.

### 4.2 Continuous GUI session (section 9)

`tools/sa008/gui_session.py` runs one KLayout session with the user's normal configuration. It opens the extractor
once, from the installed **Tools** entry, and drives every step through the dialog's own widgets.
Results are in `session/session.json` and the `session/*.png` files.

**The session is scripted, not mouse-driven.** No independent manual usability verification is claimed; that is
`ACCEPTANCE_TEST.md`, run by the user.

| Step | Result | Verdict |
|---|---|---|
| 1 Open passive example, then the tool | example recognised; ambiguous A marker framed, candidates outlined (`01_…png`) | PASS |
| 2 Load verified settings | A Metal2, B Metal1; layout check green | PASS |
| 3 Extract | R = 8.1711 Ω | PASS |
| 4 Clean map | \|K\| on Metal1 (96 % of the Joule power) with a numeric bar (`04_K_map_metal1.png`) | PASS |
| 5 Vectors | 24 arrows on the finger when zoomed; full view (`05_…png`, `05b_…png`) | PASS |
| 6 Layers and restore | Metal1, Metal2, all; layout display restored (`06_*.png`) | PASS |
| 7 Modified layout | followed automatically, old results cleared, recognised; R = 8.1165 Ω | PASS |
| 9 Geometry edit (unsaved Metal2 box) | results and overlay cleared, with a message | PASS |
| 10 NMOS | R_DS(on) = 141.54 Ω | PASS |
| 11 NMOS vectors | Metal2, 85 arrows (`11_nmos_K_vectors.png`) | PASS |
| 12 Native 2.5D | rendered; source line unchanged; results kept | PASS |
| 13 PS_NG50 | SUPPORTED; capacity proof shown | PASS |
| 14 Compare | baseline 3.3415 Ω, optimised 3.2794 Ω, identical locked range 0–17.56 mA/µm; source kept | PASS |
| 15 Close all, reopen | "No layout open", results cleared, comparison closed; reopened file recognised | PASS |
| Sources | SHA-256 of all four original GDS unchanged | PASS |

Step 8 (directive: ambiguous configuration) is covered by steps 1–2. The optimiser result in step 14 comes from a
stored 8-evaluation search (`validation/sa008/demo_ng50`); the comparison itself is solved live (about 200 s).

### 4.3 Targeted regression

- First run, 11 GUI, field, delivery and SA-008 test files (88 tests): 86 passed. `test_reproducible_delivery` and
  `test_windows_delivery` failed only because the scripted KLayout session was running at the same time (the installer
  test refuses while KLayout is open).
- After the last code change (rc3 version, per-layer legend counts, comparison reset), with KLayout closed:
  - delivery, windows-delivery, vector and field tests: 49 passed;
  - GUI-logic, MOS GUI state, UI and field-energy tests: 12 passed.
- The full 500-test regression was not re-run for rc3: the code changes are confined to the UI, field display and macro.

## 5. Limitations

- **Arrows.**
  - They show element-constant K (piecewise constant per triangle) at grid points.
  - Near singular corners and terminal edges, the peaks are mesh-dependent. Such arrows are capped and counted, never
    extrapolated.
  - On "All layers" no arrows are drawn: one layer must be chosen.
- **Singular peaks.** The automatic range is the raw maximum of the shown layer, so corner peaks can compress the
  colours of the rest. Use the user range or the log scale; the raw peak stays reported.
- **Examples.** Recognition requires the unmodified file (SHA-256) with no unsaved edits. Copies are recognised; edited
  layouts are guided only through marker detection.
- **Not verified.** Neither mouse-driven nor by a person other than the developer. High-DPI checked at 175 % only.
- **Physics.** Unchanged; all scientific limitations of `REPORT.md` and `ERRATA.md` apply.

## 6. 0.5.0rc4: corrections after the rc3 user acceptance failure

**Status.** Release candidate 0.5.0rc4 (tag `v0.5.0rc4`). Stable 0.5.0 is not declared. The baseline is reproduced
unchanged (passive 8.17107 Ω; NMOS NG1 141.537 Ω; PS_NG50 3.34072 Ω). Equations, FEM, PSP and the evidence are
untouched. The installed Tools macro is unchanged, so restarting KLayout is enough.

### 6.1 Root causes (user screenshots and the PS_NG50 freeze)

| Observation | Root cause | Correction |
|---|---|---|
| PS_NG50 *Not Responding* | The extraction (about 75 s) plus the bottleneck report (133 s, measured) ran in the GUI thread. A Python thread cannot help: KLayout's embedded Python keeps the interpreter lock while its Qt event loop is idle (0.16 M vs 45 M loop iterations in 4 s, measured). | **Extract** runs `klayout_app -b` as a separate process with the same Python and package; the result comes back by pickle (field id identical). It shows the stage and elapsed time, has **Cancel run**, runs one job at a time, and discards stale results. The bottleneck report follows the result in the same process. **Compare** also runs there. |
| Overlay drawn but invisible (screenshot 5) | The front tab was `field_analysis.gds` (the 2.5D analysis layout). Draw went to the hidden source tab. | Draw first brings the source layout's tab to the front. |
| h 0.2 / 1 V normalised after reopening (screenshots 6–7) | Each Tools call created a new dialog with default settings (I_A = 0, i.e. normalised). | One dialog per session (closing hides it). The *Operating point* line says physical / NORMALISED / bias and whether the result belongs to the settings. |
| "Load verified settings" headline over a valid result (screenshot 4) | The headline always asked for Extract. | If the inputs are unchanged, the result is kept and the headline says so. |
| NMOS conductor Metal2 carried over (screenshot 11) | Conductor choices persisted across layouts. | They are reset to auto with an `[i]` note when the conductor is not under the marker. |
| 0 arrows at full view (screenshot 3) | The fixed grid (pitch 0.83 µm) missed the 0.8 µm finger. | Element-aware cells: one area-weighted mean per cell, placed on an element inside the metal. Re-sampled after zoom (400 ms debounce, no re-solve). Reference arrow and scale shown. |
| Image export killed KLayout (found in the rc4 session) | `QPen(QColor, 2)` raised a TypeError. The QPainter was left active and the next Qt event crashed (access violation, located with faulthandler). | Valid constructor; `pa.end()` in a `finally` block. |
| Optimised Compare image not drawn (found in the rc4 session) | The new source-tab activation also redirected Compare's deliberate draw on the optimised view. | Compare's draw is exempt. |
| A9 used `Edit > Box` | Wrong instruction. | Layers panel + toolbar **Box** (or `Edit > Mode > Box`). `Edit > Layer > New Layer` and `Edit > Mode > Box` were checked in the installed KLayout's menu. |

### 6.2 Architecture audit (directive section 2)

| Category | Where | Restriction (documented) |
|---|---|---|
| Generic extraction | `probe_extraction`, `sparse_fem`, field analysis, EM screening: no benchmark or file-name logic | Any layout with two marker boxes over conductors of the selected profile |
| Profile-dependent parameters | `profiles/canonical` (SG13G2 Rev. 1.2 target/min/max); technology labels and EM-limit naming now read from the profile | GF180 is an illustrative, unverified workflow profile |
| Device-model-dependent | `mos_extraction` (official LVS + PSP) | `sg13_lv_nmos` only (`SUPPORTED_MODELS`); no PMOS |
| Recognition / presets | `probe_tool` only (SHA-256 registry, **Load verified settings**) | Optional: unrecognised layouts use marker detection |
| Restricted optimisation | `optimisation/` | PS_NG comb/header family, Metal3 only |

**Unrecognised layout.** The session draws a new L-shaped bus (not in the registry): a Metal1 lead 0.8 µm wide, a 3 × 2
Via1 array and a Metal2 strap, with A on Metal1 only and B on Metal2 only.
- Both conductors are selected automatically. R = 5.020 Ω; 50 arrows on Metal1.
- Plausibility (hand estimate from the profile, not a validation): 2.1 Ω (Metal1) + 0.63 Ω (Metal2) + 1.5 Ω (6 cuts at
  9 Ω, uniform sharing) ≈ 4.3 Ω. The FEM value is higher, as expected with current crowding in the via array.

### 6.3 Verification: continuous GUI session (`tools/sa008/gui_session_rc4.py`)

One KLayout session with the user's configuration, driven through the dialog's own widgets and the installed Tools
entry. Evidence: `docs/SA-008/session_rc4/session.json` (schema `peoc.gui_session/2`) and the PNG files beside it.
The values below are those of the final run on the rc5 code (dialog title *0.5.0rc5*); the session was re-run after
every code change.
**The session is scripted, not mouse-driven** (`mouse_driven: false`). The Box-tool invalidation is exercised by
inserting a shape through the API, which raises the same layout-change signal as a mouse-drawn box. The user's acceptance
test (`ACCEPTANCE_TEST.md`) is the manual check.

"Max GUI gap" is the longest interval between 100 ms timer ticks in the GUI while the job ran (event-loop
responsiveness).

| Step | Measured | Verdict |
|---|---|---|
| 1 Compact dialog | 672 × 921 px on a 1680 × 979 screen, on the right; operating-point line present (`01_*.png`) | PASS |
| 2 Close / reopen | same dialog instance, settings kept | PASS |
| 3 Passive extract (background) | R = 8.171074 Ω; 4.5 s; max GUI gap 0.48 s; bottleneck report delivered 3.7 s after the result (same field id) | PASS |
| 4 Load verified settings again | result kept, consistent headline | PASS |
| 5 Full-view arrows | 70 arrows on the 0.8 µm Metal1 finger (cells 0.272 µm) (`05_*.png`) | PASS |
| 6 Zoom without Draw | 70 → 54 arrows (cells 0.15 µm), back to 70 after zoom-fit; no re-solve | PASS |
| 7 Draw / layer / tab switching ×2, Clear | each draw on the chosen layer, same field id; layer display restored exactly (0 differences) | PASS |
| 8 2.5D, then Draw from the analysis tab | 2.5D opened; front tab back to the source; Draw from `field_analysis.gds` switched to the source | PASS |
| 9 Export after Clear | redrawn and written (`09_export_after_clear.png`) | PASS |
| 10 Unrecognised layout | not recognised; conductors auto-selected; R = 5.020 Ω; 50 arrows | PASS |
| 11 Modified example | R = 8.116464 Ω; max GUI gap 0.49 s | PASS |
| 12 Geometry edit after extraction | results and overlay cleared, with a message (API edit, see above) | PASS |
| 13 NMOS | R_DS(on) = 141.537 Ω; LOSS SPLIT table with Metal1 / Metal2 rows; vectors; 2.5D | PASS |
| 14 PS_NG50 Cancel, then full run | cancel: worker process gone. Run: R_DS(on) = 3.34072 Ω in 48.3 s; max GUI gap 5.3 s = field-map draw (5.1 s) when the result arrives | PASS (5 s draw pause remains) |
| 15 Validate layout | SUPPORTED: PS_NG50 | PASS |
| 16 Compare (background) | 3.34148 → 3.27939 Ω in 144 s; max GUI gap 5.5 s (the draw); shared colour range 0–17.56 mA/µm and shared arrow scale | PASS |
| 17 Close all, reopen | "No layout open"; results cleared; reopened file recognised | PASS |
| Sources | SHA-256 of the four original GDS unchanged | PASS |

### 6.4 Tests

- `tests/test_rc4_extraction_job.py` (4): the worker equals the in-process extraction (R and field id); the worker writes
  the result and the status; a failure is reported, not raised; the deferred bottleneck report equals the in-process
  report; a normalised run has none pending.
- `tests/test_sa008_current_vectors.py` (+2): cell sampling on a uniform field with a fixed reference; full view of the
  passive demo with arrows on the finger and inside the metal.
- `tests/test_sa008_gui_logic.py`: the LOSS SPLIT assertion follows the new table (presentation only).
- Targeted regression (11 files: delivery, GUI logic, MOS GUI states, UI, vectors, fields, SA-008 proofs, rc4 worker):
  **92 passed, 1 failed.** The failure is `test_windows_delivery`: the installer test refuses while a KLayout window is open,
  and the user's own KLayout was running. It must be re-run with KLayout closed before the user acceptance test.
- After the last worker change (parent-process check): `test_rc4_extraction_job.py` 4 passed. The session step 3 records
  the deferred bottleneck report reaching the dialog after the result, with the same field id.
- The full 500-test regression was not re-run for rc4: the changes are confined to the UI, the worker, the display and
  the presentation. The extraction calls are the same functions with the same arguments.

### 6.5 Limitations (rc4)

- **Remaining pause.** Drawing a large field map runs in the GUI thread (one marker per element). PS_NG50 takes about 5 s;
  the result line says so.
- **Orphan worker.** If KLayout is closed during a run, the worker finishes the current extraction (it cannot be
  interrupted inside a solve) and then exits; it skips the bottleneck report when the KLayout window is gone.
- **Not mouse-driven.** Scripted session only. High-DPI is not re-checked for rc4 (rc3: 175 %).
- **2.5D camera.** The initial framing is still KLayout's default (not addressed in rc4). The legend names the layers,
  bins, ideal patches and lumped vias, and states that it is a thin-sheet, not a volumetric, representation.
- **Vectors.** Cell means of element-constant K; capped and shortened arrows are counted, never extrapolated. Still none
  on "All layers".
- **Bottleneck report.** Ready about 2 minutes after the PS_NG50 result. An earlier Export EM writes the EM screening
  with `bottlenecks.status = PENDING`.
- **Physics.** Unchanged; the limitations of `REPORT.md` and `ERRATA.md` apply.

## 7. 0.5.0rc5: Scientific Assessor review of rc4 (evidence and final corrections)

**Status.** 0.5.0rc5 (tag `v0.5.0rc5`; `v0.5.0rc4` is kept unchanged). This is a correction release, not a new feature
release. The code changed after the rc4 tag (7.1), so the build under test needs its own identifier. The numbers are
unchanged: 8.171074 / 8.116464 / 141.537 / 3.34072 Ω.

### 7.1 Corrections

- **ACCEPTANCE_TEST A10–A11.** After the Box edit invalidates the result, the user now undoes the edit, presses Extract
  again (8.116 Ω) and only then draws fields and opens 2.5D (A11).
- **Defect found while verifying that path: an overlay was refused after an undo.**
  - Cause: an overlay was declared stale whenever the layout had unsaved edits. After an undo, KLayout keeps the layout
    marked as edited, so Draw after a valid new extraction showed *STALE overlay refused: layout has unsaved edits*.
  - Fix (`probe_tool.current_context`): unsaved edits make an overlay stale only if the geometry differs from the
    geometry the result was computed from. MOSFET results are unaffected, because MOSFET extraction refuses unsaved
    layouts.
  - The geometry fingerprint now also contains each layer's shape count. A second shape added inside an existing bounding
    box is therefore detected (`stability.json`, A10 check).
- **Defect found by the EM equivalence run: stale view reference after reopening the same file.**
  - Symptom (intermittent, 2 of 12 runs): Extract answered *[!] INPUT: Object has been destroyed already in
    LayoutViewBase.active_cellview*.
  - Cause: the dialog identifies a layout by (view index, cellview, file, cell). If the same file is closed and reopened
    at the same view index between two watcher ticks, the key is unchanged and the dialog keeps the destroyed view.
  - Fix (`probe_tool.watch_layout`, `run`): a destroyed view counts as a layout change, and Extract re-checks the current
    view first.
  - Deterministic check (stability, reopen with no event processing, ×5): 5 / 5 extracted with the fix; 0 / 5 without it
    (control run with the fix removed: `validation/sa008/stability/stability_control_without_fix.json`, git-ignored).
- **USER_GUIDE wording.**
  - Widening Metal2 lowers its resistance per unit length (R_sheet / width); the material sheet resistance is unchanged.
  - "R is exact" is replaced, in the guide and in the dialog's operating-point line, by: R does not depend on the
    excitation (linear passive model); its accuracy is limited by the mesh discretisation and the profile values.

### 7.2 Worker versus in-process EM equivalence (`session_rc4/em_equivalence.json.gz`, `tools/sa008/em_equivalence_rc4.py`)

One KLayout session; the same dialog extracts each case twice on the same layout and settings:
1. in process (`background = False`, the rc3 code path in the GUI thread);
2. in the rc4 background worker.

Compared item by item: R, field id, overall EM status, status counts, every cross-section (layer, net, end points,
status, utilisation), every via (cut id, net, status, utilisation), every via array, contacts, and the bottleneck
rankings. The JSON contains both full classification lists.

| Case | R (both paths) | EM status | Classifications compared | Max \|Δ utilisation\| | Identical |
|---|---|---|---|---|---|
| Passive, I_A = 1 mA | 8.171074 Ω | FAIL (446 PASS, 82 FAIL, 3 UNRESOLVED) | 497 sections, 34 vias, 6 arrays | 0.0 | yes (incl. bottlenecks) |
| Passive, normalised (I_A = 0) | 8.171074 Ω | NOT_APPLICABLE (both) | none (no physical excitation) | — | yes |
| Passive modified, I_A = 1 mA | 8.116464 Ω | FAIL (906 / 82 / 3) | 952 sections, 39 vias, 11 arrays | 0.0 | yes |
| NMOS NG1 | 141.5373 Ω | FAIL (174 / 4 / 52) | 220 sections, 10 vias, 2 arrays | 0.0 | yes |
| PS_NG50 | 3.340720 Ω | FAIL (1652 / 799 / 1618) | 3494 sections, 575 vias, 65 arrays | 0.0 | yes |

Same field id in every case. **PASS: the worker reproduces the in-process EM screening exactly.** The EM statuses are
existing scientific results of the published-limit screening, not a change.

**The earlier EM-status discrepancy (rc3 user screenshots 6–7).**
- The user saw EM NOT_APPLICABLE and much larger current densities in a second run of the same layout.
- That run used I_A = 0, i.e. a normalised 1 V between the probes. Reopening the dialog had reset the excitation to its
  default, and the mesh to h 0.2.
- 1 V across 8.17 Ω drives about 122 mA, so |K| is about 122 times the 1 mA values. A normalised excitation is not a
  physical operating point, so EM is NOT_APPLICABLE by design.
- The cause was the excitation, not the execution path: rc3 had no worker, and the table's normalised case gives
  NOT_APPLICABLE on both paths.
- rc4 removed the reset (one dialog per session) and states the excitation in the *Operating point* line.

### 7.3 Stability after the QPainter correction (`session_rc4/stability.json`, `tools/sa008/stability_rc4.py`)

One scripted KLayout session (not mouse-driven). faulthandler was enabled; `finished: true` means KLayout survived every
check.

| Check | Result | Verdict |
|---|---|---|
| Export ×12: drawn, right after Clear, after layer changes | 12 PNG files written | PASS |
| Zoom / pan ×20, in bursts and settled, export every 5th | arrows re-placed only after settling (400 ms debounce): 0 / 128 / 115 arrows depending on whether current-carrying metal is in view; 181 after zoom-fit; no crash | PASS |
| Layout switching ×8 (two layouts) with Draw and Export each time | the dialog follows the front layout and clears results that belong to the other one; Draw and Export answer *run Extract first*; no crash | PASS |
| View closure: 2.5D window + analysis view ×3; source view closed with overlay and arrows; all views closed | Draw, Export and Clear after closing return messages; *No layout open* with no views; no crash | PASS |
| A10 path: Box edit → invalidated → undo → Extract → Draw → 2.5D; second edit inside the bounding box | invalidated both times; 8.116464 Ω after each undo + Extract; Draw and 2.5D work | PASS (after the 7.1 fix) |
| Same file closed and reopened with no event processing, Extract at once (×5) | 5 / 5 extracted (8.171074 Ω); control without the fix 0 / 5 | PASS (after the 7.1 fix) |
| Sources | SHA-256 unchanged | PASS |

**Which crash was fixed.**
- The export crash reproduced in rc4 development was introduced by rc4 code: the reference arrow added to the image
  export used `QPen(QColor, 2)`.
- That code is absent from rc1, rc2 and rc3 (checked in the tagged sources), so it cannot explain any crash a user saw
  with rc1–rc3.
- The user problems on record are the PS_NG50 *Not Responding* freeze (a blocking 75–200 s extraction, corrected by the
  worker, 7.2 and 6.1) and the display issues of section 6.1.
- No equivalence between the reproduced crash and the user's reports is claimed. If the user saw a separate KLayout
  crash, it is not reproduced here and stays open until reported with its steps.

### 7.4 Windows delivery test

`tests/test_windows_delivery.py` was re-run with every KLayout window closed (the earlier refusal was caused by an open
KLayout window): PASS, as part of the final targeted regression on the rc5 code: **93 passed, 0 failed, 0 skipped**
(11 files: Windows and reproducible delivery, rc4 worker, GUI logic, MOS GUI states, UI, vectors, fields, SA-008
capacity proof, cross-section, footprint; `targeted_regression_junit.xml`). The full 500-test regression was not re-run
for rc5; the changes are confined to the dialog state handling and the documentation.

### 7.5 Review records

| Item | Path |
|---|---|
| Continuous GUI session on the rc5 code (17 steps) | `docs/SA-008/session_rc4/session.json` and its `*.png` screenshots |
| EM equivalence (both full classification lists per case; gzip) | `docs/SA-008/session_rc4/em_equivalence.json.gz` |
| Stability | `docs/SA-008/session_rc4/stability.json` |
| Final targeted regression | `docs/SA-008/session_rc4/targeted_regression_junit.xml` |
| Changed files rc3 → rc5 | `docs/SA-008/session_rc4/changed_files_rc3_to_rc5.txt` (`git diff --stat v0.5.0rc3 v0.5.0rc5`) |

The folder keeps its rc4 name; it is the evidence of the rc4/rc5 correction cycle. Section 6.3 gives the values of the
final run.

### 7.6 Limitations (rc5)

- **Edit detection.** Adding or deleting a shape, or a change of a layer's bounding box, invalidates a result. A move or
  resize entirely inside a layer's bounding box, made while the layout already has unsaved edits, is not detected. Save
  or press Extract again after such edits.
- **Scripted evidence.** The session, stability and equivalence runs drive the dialog's widgets from a script. No
  mouse-driven or independent manual verification is claimed; that is the user's acceptance test.
- **Crash reports.** Only the export crash introduced during rc4 development was reproduced and fixed. No other crash
  has been reproduced.
