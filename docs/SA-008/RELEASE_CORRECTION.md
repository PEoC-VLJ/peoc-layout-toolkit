# Urgent release correction: 0.5.0rc3 (user experience and scientific visualisation)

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
