# Educational layout library (catalogue)

Representative layouts of the project, from the first numerical fixtures to the SA-006 optimised power
switches. Files stay at their original paths (tests and reports refer to them); this page is the index.
Every layout is an isolated test cell: **none is fabrication-ready** (chip-level density/fill rules fail by
construction, see `docs/SA-005/REPORT.md`). Original files are never modified by the tools (SHA-256 checked).

## 1. Catalogue

| Path | What it is | Origin | Use it for |
|---|---|---|---|
| `constructed_dev3/rectangle_/trapezoid_/triangle_constructed.gds` | single sheets, layer 1/0 | SA-001 | analytic sheet-resistance numerics |
| `constructed_dev3/source_no_vias.gds`, `source_three_vias.gds`, `metal_bypass.gds` | 12 x 2 um Metal1/Metal2/Via1 cases | SA-001 | open / via / bypass topology |
| `inverter.gds` | GF180MCU inverter, probes 1000/0, 1001/0 | external demo | probe-layer handling (other PDK; no SG13G2 deck) |
| `1.gds` | SG13G2 10-finger NMOS, Metal2 open | SA-001 audit | OPEN detection, LVS binding (not a benchmark) |
| `constructed_dev5/constructed_five_source_vias.gds` | `1.gds` + 5 Via1 (constructed) | SA-001 | coupled MOS fixture |
| `sa002_demo/drain_bus_probes.gds` | same + probe markers 9000/9001/9002 | SA-002 | passive probe-to-probe resistance (see its README) |
| `sa003_nmos/NMOS_NG1_W5_L013.gds`, `NMOS_NG10_W5_L013.gds` (+ `.cdl`) | official `nmos`/`ptap1` PCells + routing + pads | SA-003 | MOSFET R_DS(on), fields, EM, native 2.5D (SA-004 demo) |
| `sa003_nmos/NMOS_NG10_PLUS_PMOS.gds` | NG10 + unconnected pmos | SA-003 | unsupported-device refusal |
| `sa005_benchmarks/PS_NG10/50/200/1000.gds` (+ `.cdl`) | power-switch family, uniform Metal3 headers | SA-005 | scalable extraction, optimisation baselines |
| `sa005_benchmarks/PS_NG50_TAPER.gds`, `PS_NG200_TAPER.gds` | manual 10-step header taper, equal Metal3 area | SA-005 | manual baseline |
| `sa006_results/PS_NG50_*.gds`, `PS_NG200_*.gds` (+ provenance `.json`) | automatically optimised Metal3 (R1 header only, R2 header + comb, Eref2 minimum EM violation, Elow2 best EM-feasible at the lower load) | SA-006 | optimised designs; every non-Metal3 layer identical to the source |
| `library/current_density/*` | PS_NG50 uniform vs optimised at 30 mA: \|K\| and EM utilisation analysis layouts with one shared colour scale + native 2.5D scripts | SA-006 | current-density examples (2D and 2.5D) |
| `library/configs/*.json` | extraction settings, optimiser run configurations | SA-006 | reproducing analyses |

Official PDK references (Apache-2.0, referenced in place, not copied):
* `IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_S565.gds`: IHP fabricated and measured MOS test
  structures (329 cells; S540/S542 used in SA-001/SA-003 exploratory comparisons; 3.4 M vias in the pads, too large for the
  mesher). Measured I-V: `libs.doc/meas/MOS/*.mdm` (inside the PDK zip).
* `third_party/ihp_sg13g2_pycell/`: official SG13G2 PCell library (nmos, pmos, ptap1, ...), unmodified; `SOURCES.json`
  records origin and hashes. Layer properties: `third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp`.

Generation records: `sa003_nmos/generation.json`, `sa005_benchmarks/generation.json` (commands, hashes, statistics);
SA-006 candidates: the `.json` next to each GDS (source hash, design variables, area, invariants).

## 2. Markers and layers (SG13G2 numbering)

| Layer | Meaning |
|---|---|
| 9000/0 | probe A / drain terminal footprint (MOSFET mode: drain) |
| 9001/0 | probe B / source terminal footprint |
| 9002/0 | gate binding marker (marker -> LVS net) |
| 9003/0 | body binding marker |
| 8/0, 10/0, 30/0 | Metal1, Metal2, Metal3 (19/0 Via1, 29/0 Via2, 6/0 Cont) |
| 8/25, 10/25, 30/25 | LVS labels (sub!, G, D/S) |

A marker must lie on one conductor; if it overlaps two metals the tool reports AMBIGUOUS_LAYER and asks for the layer.

## 3. Open and inspect in KLayout

1. `File > Open` the GDS; load the layer properties `third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp`
   (right-click the layer panel > Load Layer Properties).
2. Open the dialog with `Tools > Power-transistor resistance extractor (passive R, MOSFET R_DS(on), fields, Metal3 optimisation)`
   (macro `resources/PEoC_Probe_Resistance.lym`; it acts on the layout of the current view). Releases up to SA-007 named this
   entry `Probe resistance / MOSFET R_DS(on) (SA-002/SA-003)`; it is the same macro.
3. **Extraction** tab: passive mode (two markers) or MOSFET mode (settings in `library/configs/mos_extraction_PS_benchmarks.json`).
   *Check inputs* verifies the marker layers before a run; *Model scope / help* lists what the model does and does not cover.
   The bold line under the buttons is the result (R at the actual operating point); details and diagnostics follow below it.
4. **Field analysis** tab: potential, \|K\|, \|J\|, Joule power, EM utilisation; arrows; region/section/via inspection;
   *Lock range* keeps one colour scale for comparing layouts or operating points; raw export (JSON).
   *Cross-section along last ruler*: a ruler across the whole conductor (both ends outside the metal) is a complete cross-section
   (KCL-consistent current and an EM check); a ruler ending inside the metal is a partial cut (line integral of K over the
   segment, no EM check). The result always states which estimator was used.
5. **Metal3 optimisation** tab (PS_NG family only): *Validate layout* (other geometry is refused; the drain-side capacity proof
   for both currents is shown immediately), choose stage,
   objective, currents, budget, output file; *Start optimisation*; progress and history update live; *Cancel* keeps the best result;
   *Compare baseline / optimised* draws both at the same current with the same locked range.

## 4. Native 2.5D

Needs a KLayout build with OpenGL. Either press *Open native 2.5D view* in the Field analysis tab, or open a prepared example:
open `library/current_density/<name>.gds`, then `Macros > Macro Development`, open the matching `.lyd25` (D25 script,
official `z()` syntax) and run it; the 2.5D window opens. One layer per metal and colour bin; unresolved / clipped regions
on separate layers (`*_mapping.json`). Elevations are derived for display, not measured; the view extrudes 2-D sheet
fields and is not a volumetric solution. Use the `fit_*` camera presets; label any exaggerated Z scale.

## 5. Modify and re-analyse

* Never edit an original in place: `File > Save As` a copy first (the tools refuse to overwrite sources and check hashes).
* Passive fixtures can be edited freely; re-run the extraction on the copy.
* PS_NG layouts: Metal3 header/stripe edits keep the file analysable; the optimiser only accepts layouts it recognises
  (pads with D/S labels, two headers, alternating comb) and reports UNSUPPORTED_LAYOUT otherwise.
* Generated candidates keep their provenance `.json`; if you edit a candidate, delete or rename the `.json`
  (it no longer describes the file; the tool detects the hash mismatch).
* Run DRC/LVS on modified layouts: `python tools/sa003/drc_lvs.py` helpers (used by `tools/sa006/verify.py`, absolute paths).

## 6. Command-line equivalents

```
python -m klayout_power_switch_extractor.optimisation.workflow Examples/library/configs/optimiser_PS_NG50_stage1_R.json
python tools/sa006/library_examples.py          # regenerates library/current_density
python tools/sa006/verify.py PS_NG50 drc        # official DRC/LVS of baselines and finalists
```

## 7. Exercises (release 0.5.0rc1; expected results verified in SA-008)

Work on copies. The numbers are the release values at the stated settings; small differences on other machines are numerical
round-off only.

| # | Task | Expected result | What it teaches |
|---|---|---|---|
| E1 | `sa002_demo/drain_bus_probes.gds`, passive, A 9000/0 Metal2, B 9001/0 Metal1, h 0.1 µm | R = 8.171 Ω | full voltage solve; probe layer binding |
| E2 | E1 at h 0.2 and 0.05 µm | total R changes little; raw peak \|K\| changes much more | converged R does not mean converged local peaks |
| E3 | E1 on a copy with Metal2 sized +0.1 µm per side | R = 8.116 Ω | where the resistance sits; source never modified |
| E4 | E1 with I_A = 1 mA; Field analysis, ruler across the 0.16 µm Metal1 lead (both ends outside), then a ruler ending mid-width | complete: 1.000 mA, consistent flux, EM utilisation 2.78 (FAIL at this demo current); partial: 0.500 mA, line integral, no EM check | complete vs partial cross-sections |
| E5 | E1, read the line *Terminal footprints* in the details; then draw probe A as a 45-degree rotated square on a copy and extract | both conforming (worst mismatch about 0 %, limit 0.5 %); R changes with the terminal shape | the terminal patch is checked against the drawn footprint before every solve |
| E6 | `sa003_nmos/NMOS_NG1_W5_L013.gds`, MOSFET, V_DS 0.1 V, V_GS 1.2 V, h 0.15 µm, mos_tt, 27 °C | R_DS(on) = 141.5 Ω, I_D = 706.5 µA; devices dominate the loss split | metal vs device share of R_DS(on) |
| E7 | E6 at V_GS 0.8 V and at V_DS 0.05 V | R_DS(on) rises at lower V_GS; changes with V_DS (nonlinear) | R_DS(on) is a bias-dependent static ratio, never rescaled |
| E8 | `sa005_benchmarks/PS_NG50.gds`, Metal3 optimisation, Validate; switch stage 1/2 and the currents | 30 mA: infeasibility proven (capacity 23.48 mA stage 1, 26.78 mA stage 2); 3.75 mA: not decided | a necessary-condition proof vs sampled EM results |
| E9 | E8, Problem R, stage 1, budget 8, h 0.15 µm (about 15 min) | uniform 3.3415 Ω -> 3.2794 Ω, BUDGET_EXHAUSTED, local result | constrained local search at equal Metal3 area |
| E10 | Compare `sa006_results/PS_NG200_Elow2.gds` and `sa005_benchmarks/PS_NG200_TAPER.gds` (frozen SA-006 numbers in `docs/SA-007/evidence/tables.md`) | -0.464 % R at 120 mA; EM utilisation 0.769 vs 0.969 at 15 mA | judging a 0.5 % improvement against its numerical budget and the unquantified physical uncertainty |
