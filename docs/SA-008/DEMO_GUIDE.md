# Demonstration guide (7–9 minutes)

**Release.** 0.5.0rc5, KLayout power-transistor resistance extractor for IHP SG13G2.

**Requirements.**
- **Live steps** run in seconds; the slowest is the MOSFET at about 5 s. No internet is needed.
- **PRECOMPUTED** marks saved results that are only shown, never recomputed during the talk.
- **Fallback.** The figures in `docs/SA-008/figures/` (F1–F6) and the raw GUI screenshots in
  `docs/SA-008/screenshots/raw/`.

## Before the audience arrives (5 min)

1. **Check the runtime.** Run `python tools/runtime/verify_psp_runtime.py` from the project folder. It must end with
   AVAILABLE; it is needed for the MOSFET step only.
2. **Start KLayout as usual.** `Tools` must show **Power-transistor resistance extractor (passive R, MOSFET R_DS(on),
   fields, Metal3 optimisation)**. If it is missing, see `docs/DELIVERY.md`, Installation.
3. **Open the layouts.** In KLayout, `File > Open` these files, all read-only for the tool:
   - `Examples/sa002_demo/drain_bus_probes.gds`
   - `Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds`
   - `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`
   - `Examples/sa005_benchmarks/PS_NG50.gds`

   Load the layer colours once per view: right-click the layer panel > *Load Layer Properties* >
   `third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp`.
4. **Open the figures.** Have these figures open in an image viewer:
   - `docs/SA-008/figures/F2_current_density_uniform_vs_optimised.png`
   - `docs/SA-008/figures/F4_metal3_geometry_uniform_manual_automated.png`
   - `docs/SA-008/figures/F5_resistance_comparison.png`
   - `docs/SA-008/figures/F6_em_screening_ng200.png`

## Sequence

### 1. Small live resistance extraction (1 min, LIVE)

**Steps.**
1. Select the `drain_bus_probes.gds` view and open the tool (Tools menu).
2. **Extraction** tab. The Task box recognises the example and shows its verified settings and expected result. The
   *Layout check* shows that marker A lies over Metal1 and Metal2 (red and blue outlines in the layout): the tool does
   not guess.
3. Press **Load verified settings** (A 9000/0 on **Metal2**, B 9001/0 on **Metal1**, mesh 0.1 µm, I_A 1 mA; all
   editable), then **Extract**.

**Expected.** Green result line `Passive resistance R = 8.171 Ω`. In the details: terminal footprints *conforming*, KCL
about 1e-12.

**Say.** R comes from a full 2-D voltage solve of the metal sheets with lumped vias, using the IHP SG13G2 Rev. 1.2 sheet
resistances. It is not a shortest-path estimate.

### 2. Change the conductor geometry (1 min, LIVE)

**Steps.** Select the `drain_bus_probes_metal2_plus_0p1um.gds` view (the same layout with Metal2 widened by 0.1 µm per side).
The dialog follows the view by itself, clears the old result and recognises the copy; press **Load verified settings**
and **Extract**.

**Expected.** `R = 8.116 Ω`, which is 0.67 % lower.

**Say.** A wider bus means a lower resistance per length. The tool never edits a source file; the modified copy is a
separate file.

### 3. Nonlinear MOSFET resistance (1.5 min, LIVE)

**Steps.**
1. Select the `NMOS_NG1_W5_L013.gds` view and press **Load verified settings**. They are:
   - Mode *MOSFET*; drain 9000/0, source 9001/0, gate 9002/0, body 9003/0;
   - mesh 0.15 µm;
   - V_DS 0.1 V, V_GS 1.2 V, 27 °C, mos_tt;
   - width segments *contacts*.
2. Press **Extract** (about 5–15 s).
3. **Optional.** Change the gate marker to `9999/0` and press **Extract** to show the input check (`[!] INPUT: ... no
   shapes`); then set it back.

**Expected.** `R_DS(on) = 141.5 Ω at V_DS 100.0 mV, V_GS 1.2 V, I_D 706.5 µA`. The LOSS SPLIT shows that the devices
dominate.

**Say.** This is the static ratio V_DS/I_D at the bias, not a differential resistance. The official LVS devices and the
unmodified PSP model are coupled to the extracted metal. The result is nonlinear, so it is never rescaled.

### 4. Current density and native 2.5D (1.5 min, LIVE)

**Steps.**
1. Go back to the `drain_bus_probes.gds` view and press **Extract** again (I_A = 1 mA).
2. Open the **Field analysis** tab and press **Draw** (defaults):
   - *Sheet current |K|* on Metal1, the layer with 96 % of the Joule power, shown alone over a dimmed layout;
   - a numeric colour bar (0 … 6.46 mA/µm);
   - white arrows of conventional current along the probe-B finger (zoom in and press **Draw** again for detail).
   Switch the *Layer* box to Metal2 to show the nearly equipotential bus; **Clear (restore layout)** brings back the
   normal display.
3. Draw a ruler across a Metal1 lead and press **Cross-section along last ruler**:
   - Ruler with both ends outside the metal: `complete cross-section`, 1.000 mA, consistent flux, EM check.
   - Ruler ending inside the metal: `partial cut`, line integral, *not an EM check*.
4. Press **Open native 2.5D view** (OpenGL); use the `fit_*` camera presets.

**Say.**
- Colours and arrows come from the same solution as the resistance (the field id in the legend).
- Arrows are drawn only where current flows (≥ 2 % of the layer maximum), never on the ideal terminal patches.
- The ruler result always states its estimator and scope.
- The 2.5D view extrudes 2-D sheet fields; it is not a 3-D solution.

**Fallback.** `docs/SA-008/figures/F3_native_2p5d.png` and `docs/SA-008/screenshots/raw/05_field_K_locked_with_rulers.png`.

### 5. Uniform versus optimised power transistor (1.5 min, LIVE geometry + PRECOMPUTED fields)

**Steps.**
1. Select the `PS_NG50.gds` view and open the **Metal3 optimisation** tab.
2. Press **Validate layout** (LIVE, instant). The panel shows the drain-side capacity proof:
   - at 30 mA, *EM infeasibility PROVEN* (Metal3 capacity 23.48 mA, stage 1);
   - at 3.75 mA, *not decided by the bound*.
3. Show `docs/SA-008/figures/F2_current_density_uniform_vs_optimised.png` (PRECOMPUTED with this release, 8-evaluation run,
   about 15 min).
   - Uniform 3.3415 Ω -> automated 3.2794 Ω at 30 mA.
   - Same locked |K| scale.
   - Both EM_FAIL, as proven.
4. Show `docs/SA-008/figures/F4_metal3_geometry_uniform_manual_automated.png`.

**Say.**
- This is a local search in a fixed layout family at equal Metal3 area. It is not a global optimum.
- The proof uses KCL on the drain side with the prescribed current, and needs no leakage assumption.

### 6. Verified NG200 and NG1000 results (1.5 min, PRECOMPUTED, frozen SA-006 evidence)

Show `docs/SA-008/figures/F5_resistance_comparison.png` and `docs/SA-008/figures/F6_em_screening_ng200.png`.

**NG200 at 120 mA, automated Elow2 vs uniform and manual taper.**
- **−5.35 %** R vs uniform and **−0.464 %** vs the manual taper. Finest mesh 0.075 µm; 439× the empirical numerical budget.
- **EM at 15 mA:** utilisation 0.769, PASS in scope. Manual taper 0.969 PASS; uniform 1.078 FAIL.
- **EM at 120 mA:** every shape fails, as proven (capacity 26.78 mA).

**NG50.** The automated result is **0.051 % worse** than the manual taper. This is a reported negative result.

**NG1000 transfer of the NG200 rule.** −14.6 % R at 600 mA on a coarse, unrefined mesh; EM proven infeasible.

**Optional.** Open `Examples/sa006_results/PS_NG200_Elow2.gds` in KLayout to show the real automated layout.

**Say.** These numbers compare layouts within one model and one family. The physical-model uncertainty is not included.

### 7. Limitations and future research (1 min)

Press **Model scope / help** in the dialog.

**Limitations to state.**
- Silicon validation is **not established**: no compatible Kelvin measurement exists.
- The contact/diffusion reference plane is unresolved.
- Metal1 contact-segmentation convergence is not demonstrated.
- Contact EM is not modelled.
- EM is a screening at 105 °C / 11 years, not a lifetime prediction.
- Not sign-off; no fabrication-ready layout.

**Future research.**
- Kelvin test structures to fix the reference plane (protocol in `docs/SA-007/REPORT.md`).
- A contact/diffusion resistance model.
- Electrothermal coupling.
- A full-stack, thick-top-metal comparator.
- Broader layout families and global search.
- Optional GPU acceleration.

## Fallback (no KLayout, no runtime)

Show, in order:
1. `docs/SA-008/figures/F1_multifinger_layouts.png`
2. Screenshots in `docs/SA-008/screenshots/raw/`:
   - `docs/SA-008/screenshots/raw/01_passive_extraction.png`
   - `docs/SA-008/screenshots/raw/02_passive_modified_copy.png`
   - `docs/SA-008/screenshots/raw/04_mosfet_result.png`
3. `docs/SA-008/figures/F3_native_2p5d.png`
4. `docs/SA-008/figures/F2_current_density_uniform_vs_optimised.png` and
   `docs/SA-008/figures/F4_metal3_geometry_uniform_manual_automated.png`
5. `docs/SA-008/figures/F5_resistance_comparison.png` and `docs/SA-008/figures/F6_em_screening_ng200.png`

The numbers are the same as in the live sequence.

**Verification.**
- Every number above was verified: live values in `docs/SA-008/evidence/test_f_gui_extract.json` and
  `docs/SA-008/evidence/test_f_gui_fields.json`, frozen values in `docs/SA-008/evidence/test_g_showcase_numbers.json`.
- Every referenced file was checked to exist: `docs/SA-008/evidence/demo_reference_check.json`.
