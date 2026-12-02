# User guide: power-transistor resistance extractor 0.5.0rc5 (IHP SG13G2)

This guide supersedes `docs/SA-007/USER_GUIDE.md` for this release. The SA-007 guide is kept unchanged as historical
evidence.
- **Catalogue.** Every example layout, marker and configuration: `Examples/README.md`.
- **Scope.** The button **Model scope / help** in the dialog lists what the model does and does not cover. Read it before
  you use a number.

**What the tool is not.**
- Not silicon-validated (SILICON_VALIDATION_NOT_ESTABLISHED).
- Not a sign-off tool.
- Its EM results are screening against published reference limits, not lifetime predictions.
- No example layout is fabrication-ready.

## 0. Set up and start

| Step | Command / action |
|---|---|
| Python environment (solver worker, tests) | CPython 3.13 with `pip install numpy scipy "klayout>=0.30.12,<0.31" pytest` |
| PSP runtime check | `python tools/runtime/verify_psp_runtime.py` (must end with AVAILABLE; set-up: `docs/runtime/BOOTSTRAP.md`) |
| KLayout | 0.30.x; the dialog runs in KLayout's embedded Python, the optimiser in the CPython above |
| Install (one file) | copy `resources/PEoC_Probe_Resistance.lym` to `%USERPROFILE%\KLayout\pymacros\`; set the user variable `PEOC_REPO` to this repository folder; restart KLayout. The macro also reads `PEOC_REPO` from the Windows registry, so KLayout started before the variable was set still finds it; an old package copy elsewhere (e.g. `KLayout\python`) is ignored |
| Uninstall / roll back | delete that `.lym` file (and `PEOC_REPO`); to use an earlier code state, check out its tag (e.g. `sa007-implementation`) in a separate worktree and point `PEOC_REPO` to it |
| Try without installing | `powershell -ExecutionPolicy Bypass -File tools\sa008\fresh_launch.ps1 -Interactive` (KLayout with an empty, temporary configuration) |
| Open the tool | KLayout: open a layout, then `Tools > Power-transistor resistance extractor (passive R, MOSFET R_DS(on), fields, Metal3 optimisation)` |

- **One dialog per KLayout session.** Closing it only hides it; the Tools entry brings the same dialog back with its
  settings and results. It opens on the right, about 40 % of the screen wide, so the layout stays usable.
- **Three tabs:** **Extraction**, **Field analysis**, **Metal3 optimisation**.
- **Result line.** The bold line under the buttons is the result. Under it, **Operating point** states the excitation of
  the current settings (physical current, normalised 1 V, or MOSFET bias) and whether the shown result belongs to them.
- **Background runs.** **Extract** runs in a separate KLayout process (same code and Python): KLayout stays usable, the
  result line shows the stage and elapsed time, **Cancel run** stops it. A result is discarded if the layout, its geometry
  or the settings changed while it was running. The bottleneck report (used only by **Export EM**) is computed after the
  result in the same process; the details say *Bottleneck report ready* when it is there (PS_NG50: about 2 minutes).
- **Large layouts.** When a large result arrives, drawing the field map pauses the window for a few seconds (PS_NG50:
  about 5 s); the result line says so.
- **Collapsed sections.** *What this technology profile supports*, *How to place terminal markers*, *Advanced solver
  options* and *Details* open with their arrow buttons.
- **Details.** The text box below it holds the details, diagnostics and conservation checks.

**Never work on an original.** Use `File > Save As` with a new name. The tool reads layouts and never writes the source;
exports go only to a path you choose.

## 1. Terminals (markers)

A terminal is a box on a marker layer drawn over the metal: select the marker layer (e.g. `9000/0`) in the **Layers**
panel, choose **Box** in the toolbar (or `Edit > Mode > Box`), and drag the box over the terminal metal. If the marker layer does not exist yet, add
it with `Edit > Layer > New Layer`.

| Marker layer | Role |
|---|---|
| 9000/0 | probe A (passive, V = 1 V) / drain (MOSFET) |
| 9001/0 | probe B (passive, V = 0 V) / source (MOSFET) |
| 9002/0 | gate (MOSFET, marker -> LVS net) |
| 9003/0 | body (MOSFET, marker -> LVS net) |

**Layout check (live).** The dialog follows the layout of the current KLayout view; keep it open while you work.
- **New layout.** When you open another layout or switch views or cells, the *Layout* line updates and results that
  belonged to the previous layout are cleared. With no layout open, the dialog says so and waits.
- **Edits.** If you change shapes or markers after an extraction (also unsaved edits), the results and the field overlay
  are cleared with `[!] The layout changed after the extraction ...`.
- **Analysis views.** The native 2.5D view and the optimiser's Compare open their own layouts. They never replace your
  source layout; the *Layout* line says *an analysis view is shown; the source layout is unchanged*.
- **Marker status.** Under the markers, the *Layout check* shows for every marker whether it has shapes and which
  conductors lie under it. It updates while you draw or move markers.

**Choosing the conductor.**
- A marker over exactly one metal: that conductor is selected and reported (*selected*).
- A marker over several metals: the check says so in orange, frames that marker's *conductor* box and outlines each
  candidate in the layout in its named colour (e.g. *Metal1 (red outline), Metal2 (blue outline)*). Choose the
  conductor; the tool never guesses, and **Check inputs** and **Extract** refuse until you do.
- A chosen conductor that is not under the marker is reported too.

**Recognised examples.** When the opened file is one of the delivered examples (unchanged, identified by its SHA-256),
the Task box shows its title, the verified settings and the expected result. Nothing is applied until you press
**Load verified settings**; the loaded settings stay editable and are checked against the markers like any other.

**Check inputs.** Press **Check inputs** before **Extract**. It checks:
- that every marker layer has shapes in the cell;
- in MOSFET mode, that the layout is saved, because the official LVS reads the file on disk.

**Terminal shape.** Each terminal's meshed equipotential patch is compared with the drawn footprint.
- **Refusal.** If they differ by more than 0.5 % (symmetric difference), or the pieces are not represented one-to-one, the
  result is `FOOTPRINT_MISMATCH` / `FOOTPRINT_TOPOLOGY`, with no number. The details show the drawn and meshed areas.
- **Prevention.** Prefer one axis-aligned box per terminal (slanted and multi-piece footprints are supported and checked). A finer mesh
  does not always help.

## 2. Passive probe-to-probe resistance

**Steps.**
1. Open a copy of `Examples/sa002_demo/drain_bus_probes.gds`.
2. **Extraction**, mode *Passive*.
3. Set the markers:
   - probe A: 9000/0 on Metal2;
   - probe B: 9001/0 on Metal1.
4. Set the mesh: h = 0.1 µm.
5. Optional: physical current I_A = 1 mA, for fields.
6. Press **Extract**.

**Expected.** `Passive resistance R = 8.171 Ω`.
- Terminal footprints conforming.
- KCL and power balance about 1e-10.

**Modify and re-analyse.**
1. On a saved copy, widen Metal2 by 0.1 µm per side.
2. Save and extract again.
3. Expected: R = 8.116 Ω.

The wider bus has a lower resistance per unit length (R per length = R_sheet / width); the material sheet resistance
of Metal2 is unchanged. The source file stays byte-identical.

## 3. MOSFET R_DS(on)

**Steps.**
1. Open `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`.
2. **Extraction**, mode *MOSFET*, with these settings (from `Examples/library/configs/mos_extraction_PS_benchmarks.json`):
   - drain 9000/0, source 9001/0;
   - gate 9002/0, body 9003/0;
   - mos_tt, 27 °C;
   - width segments *contacts*;
   - mesh 0.15 µm.
3. Set V_DS = 0.1 V and V_GS = 1.2 V.
4. Press **Extract**.

**Expected.** `R_DS(on) = 141.5 Ω at V_DS 100.0 mV, V_GS 1.2 V, I_D 706.5 µA`.
- This is the static V_DS/I_D, not a differential resistance.

**Details.** The details show:
- the loss split P_k / I_D²: metals, vias, devices, and Metal1/Metal2 separately;
- the identity with the gate/body term, because the parts sum to R_DS(on) only together with that term;
- KCL about 2e-9;
- 28 finger contact groups conforming.

**Invalid marker.** Try gate marker 9999/0. The result is `[!] INPUT: gate marker layer 9999/0 has no shapes ...`, and no
run starts.

## 4. Fields, cross-sections and native 2.5D

**Display.** In **Field analysis**, choose a quantity:
- potential (V);
- voltage drop relative to a terminal (V);
- sheet current |K| (mA/µm), the default;
- thickness-averaged |J| (MA/cm²);
- Joule power density (µW/µm²);
- EM utilisation (dimensionless, limit = 1).

**Layer.** The *Layer* box lists each conductor with its share of the Joule power. By default, the layer with the most
power is shown alone: the original layout layers are hidden and the markers drawn as outlines. *All layers* stacks them
(an upper metal covers a lower one). **Clear (restore layout)** removes the overlay and restores the layer display.

**Range.** Automatic (raw maximum of the shown layer), a user range, or **Lock range** (one colour scale for comparing
layouts or operating points). **Log scale** is available for unsigned quantities; exactly zero is then shown in light
grey, not as a small value.

**Legend.** Under the map, and in **Export image with legend...**:
- quantity, unit and layer, with a numeric colour bar;
- the range, its mode and linear or log scale;
- the operating point;
- for the shown layer: elements above or below range (magenta frame), and model-constrained or unknown regions (grey
  hatched; these are not zero);
- the field id: maps, vectors and the extracted value come from the same solution.

**Current vectors** (on by default, one layer at a time):
- white arrows in the direction of conventional current (electrons flow the opposite way);
- element aware: the view is divided into cells (automatic size = 1/40 of the view); each cell that contains resolved
  metal of the layer gets ONE arrow = the area-weighted mean K of the elements in it, placed on an element inside the metal.
  Narrow conductors therefore keep their arrows at full-layout zoom;
- they follow the zoom: about half a second after zooming or panning they are re-sampled (the solution is not recomputed);
- never on ideal terminal or via patches, not where |K| < 2 % of the layer maximum; an arrow that would leave the metal
  is shortened (counted in the legend);
- scale: an arrow 0.85 × cell size long equals the reference |K| given in the legend and drawn in exported images
  (independent: 95th percentile of the view; with **Lock range**: SHARED and fixed, e.g. for baseline vs optimised);
  linear below the reference, stronger arrows capped (counted).

**Cross-section along last ruler.** Draw a ruler (ruler tool).
- **Both ends outside the metal: complete cross-section.**
  - Current = consistent (KCL) flux.
  - EM check against the width rule.
- **One end inside the metal: partial cut.**
  - Current = line integral of K over the segment only.
  - No EM check.
- **Ruler through a terminal or via landing patch:** no current; the patch is equipotential by model.
- **Ruler across two separate polygons:** AMBIGUOUS_CUT.
- **Advanced line.** Both raw estimators. The consistent one is marked *not applicable* for partial cuts.

**Region average.** Enter `x0, y0, x1, y1` in µm, or use **Region from last ruler**. It gives:
- mean |K|;
- |mean K|;
- the raw maximum;
- power in the region;
- the flagged area.

**Native 2.5D** needs a KLayout build with OpenGL.
- **Open.** Press **Open native 2.5D view**.
- **What it is.** It extrudes the 2-D sheet fields into binned layers; it is not a 3-D solution.
- **Camera.** Select the `fit_*` camera presets by name, and label any exaggerated Z scale.

**Peaks.** Raw peaks at corners and terminal rims are mesh-dependent, and are flagged SINGULARITY_NEIGHBOURHOOD.

## 5. Metal3 optimisation (PS_NG family only)

**Steps.**
1. Open a copy of `Examples/sa005_benchmarks/PS_NG50.gds`.
2. In **Metal3 optimisation**, press **Validate layout**.
   - Supported layouts show the family parameters and the **capacity proof** for both currents. At 30 mA: *EM
     infeasibility PROVEN* (capacity 26.78 mA, stage 2). At 3.75 mA: *not decided by the bound*.
   - Other layouts are refused: UNSUPPORTED_LAYOUT, with guidance. A generated candidate (with its `.json` sidecar) is
     recognised as such.
3. Choose the settings. Configuration `Examples/library/configs/optimiser_PS_NG50_stage1_R.json`:
   - stage 1;
   - Problem R (minimise V_DS/I at fixed current; EM reported, not constrained);
   - 30 / 3.75 mA;
   - budget 8;
   - h 0.15 µm.
4. Press **Start optimisation**. The run is a separate process, so KLayout stays responsive.

**Progress display.** The tab shows:
- new, cached, rejected and duplicate proposals;
- best V_DS/I so far;
- best EM-feasible result (in scope);
- minimum EM violation;
- the history plot.

**Cancel.** **Cancel** stops after the current evaluation and keeps the best incumbent.

**Finish.** The status line gives a plain-language classification. Examples:
- *local improvement within the budget (not a global optimum)*;
- *EM infeasible for every shape of the family (drain-side capacity proof)*;
- *no EM-feasible candidate among those evaluated (NOT a proof of infeasibility)*.

**Export final GDS...** writes the candidate and its provenance `.json` to a new path only.

**Compare baseline / optimised** solves both at the same fixed current (in the background process, about 3 minutes for
PS_NG50; the status line shows the stage) and draws them with the same locked range and arrow scale.

**Command line:**
`python -m klayout_power_switch_extractor.optimisation.workflow Examples/library/configs/optimiser_PS_NG50_stage1_R.json`.

## 6. Reading results correctly

- **Numerical vs physical uncertainty.** Numerical uncertainty (mesh, solver, setpoint) is reported. Physical model
  uncertainty is not quantified and does not cancel exactly between layouts. Its sources:
  - the contact/diffusion reference plane;
  - Metal1 contact segmentation;
  - the PSP card.
- **"EM_PASS_IN_DECLARED_SCOPE".** Screening at the stated current against the published limits at 105 °C / 11 years /
  DC. "UNKNOWN" is never PASS. Contact EM is NOT_MODELLED.
- **SA-006 comparison percentages.** These compare layouts within one model and one family; they are not absolute
  accuracy statements. Numbers shown from SA-006 are frozen evidence with SA-007 errata.

## 7. Troubleshooting

| Message | Meaning | What to do |
|---|---|---|
| `[!] INPUT: ... marker layer ... has no shapes` | marker not drawn, or wrong layer typed | draw the box on the marker layer; check the layer/datatype |
| `AMBIGUOUS_LAYER` | marker overlaps several metals | choose the conductor explicitly |
| `EMPTY_INTERSECTION` | marker not over the chosen conductor | move the marker or choose the right conductor |
| `MULTIPLE_ISLANDS` | marker touches unconnected metal pieces | split the marker, or tick *Allow one probe to join several islands* if intended |
| `OPEN` / `OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH` | no metal path / only through diffusion or poly | check the routing; use MOSFET mode for a transistor |
| `SHORT` | both terminals joined by one ideal patch | move a marker off the shared via/landing |
| `FOOTPRINT_MISMATCH` / `FOOTPRINT_TOPOLOGY` | meshed terminal patch does not match the drawn footprint | one axis-aligned box per terminal; do not draw pieces closer than the mesh resolves; try a finer mesh |
| `MESH_RESOURCE_LIMIT` / `RESOURCE_LIMIT` / `UNSUPPORTED_DEVICE_TYPE` | mesh or memory budget exceeded / a device other than sg13_lv_nmos | coarser mesh, per-layer mesh sizes, or a smaller region / remove or exclude the device |
| `LVS_FAILED` / `BACKEND_UNAVAILABLE` | official LVS or the PSP runtime did not run | run `python tools/runtime/verify_psp_runtime.py`; save the layout first |
| `TARGET_UNREACHABLE` (optimiser) | fixed current not reachable at the given V_GS | lower the current or raise V_GS |
| Cross-section `AMBIGUOUS_CUT`, `NO_METAL`, `ZERO_LENGTH` | ruler crosses two conductors / no metal / zero length | redraw the ruler across one conductor |
| Cross-section `COMPLETE_UNRESOLVED` / `PARTIAL_UNRESOLVED` | ruler crosses a terminal or via landing patch | move the ruler off the patch |
| `STALE overlay refused` | layout or inputs changed after the run | press Extract again |
| *Operating point: ... NORMALISED* (orange) | passive run with I_A = 0: 1 V between the probes | R does not depend on the excitation (linear passive model); its accuracy is limited by the mesh discretisation and the profile values, not by the normalisation. Set I_A > 0 for physical fields and EM |
| `[!] The layout changed while the extraction was running ...` / `Settings were changed ...` | the background result belonged to another state | press Extract again |
| `[i] ...: X is not under marker ... conductor set back to auto` | a conductor chosen for another layout does not fit this one | check the Layout check; choose a conductor if it asks |
| The main window shows `field_analysis.gds` | the 2.5D analysis layout's tab was clicked | press Draw (it switches back to the source layout) or click your layout's tab |
| Optimiser `UNSUPPORTED_LAYOUT` | not the PS_NG comb/header family (or a generated candidate) | general extraction still works; open the source layout to optimise |
| Optimiser *stopped / failed* | the worker process ended without a result | see `workflow.log` in the work directory; check the Python path in the tab |

## 8. Quick reference: units and supported operations

- **Units:**
  - lengths µm;
  - R Ω;
  - V, A (engineering prefixes in the result line, full precision in the JSON);
  - K A/µm (shown as mA/µm);
  - J A/µm² (shown as MA/cm²);
  - power density W/µm² (shown as µW/µm²);
  - EM utilisation = |I| / limit (dimensionless).
- **Supported:**
  - IHP SG13G2 Metal1–TopMetal2 sheets with lumped vias (Rev. 1.2 values);
  - passive two-terminal resistance;
  - MOSFET sg13_lv_nmos only (official LVS + PSP) at fixed V_DS in the dialog, or fixed I_D in the optimiser and Python API
    (other devices: UNSUPPORTED_DEVICE_TYPE);
  - fields and EM screening;
  - Metal3 optimisation of the PS_NG family.
- **Not supported:**
  - other technologies (GF180 entry is illustrative only);
  - contact/diffusion resistance models;
  - electrothermal coupling;
  - 3-D fields;
  - arbitrary-geometry optimisation.
