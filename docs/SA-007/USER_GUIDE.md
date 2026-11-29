# Quickstart: KLayout power-transistor resistance extractor (IHP SG13G2)

This guide takes the four basic workflows from saved examples. `Examples/README.md` is the catalogue of every layout,
marker and configuration. Each step below was reproduced headless by `tools/sa007/quickstart_demo.py`
(`docs/SA-007/evidence/test_h_quickstart.json`). The UI labels quoted here were checked against the code.

**What the tool is and is not:**
- It computes numerical model results. It is **not** silicon-validated (SILICON_VALIDATION_NOT_ESTABLISHED).
- It is **not** a sign-off tool. Its EM results are screening against published reference limits, **not** lifetime
  predictions.
- No layout in `Examples/` is fabrication-ready.

## 0. Set-up

- **Python and KLayout.** Python 3.13 with the project installed (repository root on `PYTHONPATH`), and KLayout 0.30.x.
- **Runtime.** The pinned ngspice-47 + PSP103 OSDI runtime (`docs/runtime/BOOTSTRAP.md`). Check it with
  `python tools/runtime/verify_psp_runtime.py`.
- **In KLayout:** open a layout, then `Tools > Probe resistance / MOSFET R_DS(on) (SA-002/SA-003)`. The dialog acts on the
  layout of the current view and has three tabs: **Extraction**, **Field analysis (SA-004)** and **Metal3 optimisation
  (SA-006)**.
- **Never work on an original.** Use `File > Save As` to a new name first. The tools refuse to overwrite a source and check
  hashes.

## 1. Passive probe-to-probe resistance

1. Open a copy of `Examples/sa002_demo/drain_bus_probes.gds`.
2. In **Extraction**, passive mode:
   - Probe A marker 9000/0 bound to Metal2 (V = 1 V);
   - Probe B marker 9001/0 bound to Metal1 (V = 0 V);
   - mesh 0.1 µm.
3. Press **Extract**.

Expected: R ≈ 8.17 Ω (canonical SG13G2 values), with KCL/power conservation reported.

**Modify and re-analyse.** Widen Metal2 in the copy (the demo sizes it by +0.1 µm per side), save, and extract again.
R ≈ 8.12 Ω. The original file's SHA-256 is unchanged.

## 2. Small MOSFET R_DS(on)

1. Open `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`.
2. In **Extraction**, MOSFET mode, with the settings of `Examples/library/configs/mos_extraction_PS_benchmarks.json`:
   - drain 9000/0, source 9001/0;
   - gate marker 9002/0, body marker 9003/0;
   - sg13_lv_nmos, mos_tt, 27 °C;
   - width segments = contacts;
   - mesh 0.15 µm.
3. Solve at VDS 0.1 V, VGS 1.2 V.

Expected: R_DS(on) ≈ 141.5 Ω, with KCL and power-balance checks reported.

**Mesh guidance.** h ≤ 0.075 µm is needed for quantitative Metal1 local fields. Total R converges much earlier.

## 3. Current density and native 2.5D

1. In **Field analysis (SA-004)**, choose a mode: potential, |K|, |J|, Joule power or EM utilisation.
2. Use **Lock range** to compare layouts on one colour scale.
3. Use **Region average** and **Cross-section along last ruler** for numbers.

For a cut, the reported `I_line` is the estimator to use when the ruler ends inside the metal. `I_consistent` equals the
current only for a cut from edge to edge (SA-007 finding F-C1).

**Native 2.5D** needs a KLayout build with OpenGL:
- **From the field tab:** press **Open native 2.5D view**.
- **From a prepared example:** open `Examples/library/current_density/<name>.gds`, then
  `Macros > Macro Development`, open the matching `.lyd25` script and run it.
- **Exaggerated Z.** Select a `fit_*` camera preset by name. Label any exaggerated Z scale; the view extrudes 2-D sheet
  fields and is not a 3-D solution.

## 4. Small supported optimisation (PS_NG family only)

1. Open `Examples/sa005_benchmarks/PS_NG50.gds`.
2. In **Metal3 optimisation (SA-006)**, press **Validate layout**. Other layouts are refused with UNSUPPORTED_LAYOUT.
3. Choose the stage, objective, currents, budget and an output file. The saved configuration
   `Examples/library/configs/optimiser_PS_NG50_stage1_R.json` uses stage 1, Problem R, 30 / 3.75 mA, budget 8 and
   h 0.15 µm.
4. Press **Start optimisation**. Progress and history update live; **Cancel** keeps the best incumbent.
5. Use **Export final GDS...** to write the candidate and its provenance `.json`.
6. Use **Compare baseline / optimised** to draw both at the same current with the same locked range.

**Command-line equivalent:**
`python -m klayout_power_switch_extractor.optimisation.workflow Examples/library/configs/optimiser_PS_NG50_stage1_R.json`.

**Expected.** The search stops when the budget is exhausted. The result is local, not optimal, and is not EM-feasible at
30 mA: no Metal3 shape of this family can be (drain-side cut-set proof, `docs/SA-007/SA-006_ERRATA.md` E1).

## 5. Reading results correctly

- **Numerical uncertainty** (mesh, reference backend, setpoint) is quantified. The physical model uncertainty is not: the
  contact/diffusion reference plane is unresolved, and contact segmentation is not converged for Metal1 losses.
- **Validity of the comparison.** The SA-006 percentages compare layouts in one model and one family. They are not
  absolute accuracy statements.
- **What the labels mean.** "EM_PASS_IN_DECLARED_SCOPE" is screening at the stated current and temperature against the
  reference limits. "UNKNOWN" is never PASS.
- **Terminal footprints.** Prefer Manhattan terminal footprints. A non-Manhattan footprint can be meshed with an area
  deficit (finding F-C2). Check `footprint_check` in the result JSON.
