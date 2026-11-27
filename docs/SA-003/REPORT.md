# SA-003 — Distributed semiconductor–interconnect resistance extraction

Starting revision `307e463` (`sa002-implementation`). Report date 2026-11-28.
Classification: numerical and workflow verification. **No silicon accuracy is claimed.**
Section 10 (measurements) is exploratory.

## 1. Outcome

The marker-probe workflow now has two explicit modes:

* **Passive interconnect resistance**: SA-002, unchanged.
* **MOSFET on-resistance R_DS(on)**: bias-dependent.

In MOSFET mode, Drain and Source are the 9000/0 and 9001/0 probes. Gate and Body must be configured explicitly. Fingers come from the pinned official IHP LVS deck. Every finger is an unmodified `sg13_lv_nmos` PSP instance at its own local nodes, coupled to the extracted metal/via network. ngspice-47 + PSP103 OSDI solve the complete nonlinear circuit. Every operating point is then checked independently.

On a routed 10-finger NMOS built from the official PCell (DRC clean, LVS match), at VDS = 50 mV, VGS = 1.0 V, VBS = 0, 27 °C, mos_tt, h = 0.3 µm, 4 width segments:

* R_DS(on) = **19.177 Ω**.
* I_D = 2.6073 mA.
* Energy-equivalent split: devices 17.715 Ω, Metal2 0.767 Ω, vias 0.683 Ω, Metal1 0.011 Ω.
* Finger current spread: 1.33 %.
* KCL 2e-10; power balance 3e-14.

| Test | Subject | Result | Key number |
|---|---|---|---|
| A | Passive regression (SA-002 suite + full suite) | **PASS** | see §4.A |
| B | Single finger vs standalone ngspice/PSP (12 points) | **PASS** | max \|ΔI_D\|/I_D = 2.5e-14 (target 1e-3) |
| C | Official ng = N vs N fingers (N = 1, 2, 10) | **PASS** | max 4.0e-9 (target 5e-3) |
| D | Analytic distributed conductance ladder, sym./asym. | **PASS** | R, node V, branch I, bus power to ≤ 3e-14 |
| E | Nonlinear de-biasing vs hand-written ngspice netlist | **PASS** | I_D 4e-15, fingers 3e-14, local V 3e-17 V |
| F | Conservation (KCL, ΣI = 0, power) | **PASS** | worst 3.6e-8 (h = 0.075); target 1e-6 |
| G | Mesh convergence, realistic layout | **PASS** | last-step ΔR = 0.012 % (k = 1), 0.016 % (k = 4) |
| H | Bias matrix 3 VGS × 4 VDS | **PASS** | all 12 points on-state, verified |
| I | Constructed 10-finger fixture vs SA-002 | **PASS** | −0.035 %; fully explained (§4.I) |
| J | Realistic official-PCell layout, DRC/LVS, extraction | **PASS** | DRC device/routing clean, LVS match |
| K | Robustness and diagnostics (13 cases) | **PASS** | explicit status, never a finite R |

## 2. What was built

| File | Content |
|---|---|
| `resistance/mos_coupled.py` | Schur reduction of the assembled operator onto ports (checked, field recoverable); exact multiport SPICE export (R for g > 0, self-controlled VCCS for g < 0, no clipping, parsed back); `PspRuntime` (hash-pinned ngspice/OSDI/cards); `solve_operating_point` with KCL/power verification, R_DS(on), R_eq,k, finger statistics |
| `resistance/mos_extraction.py` | Marker workflow: probes, official LVS, Gate/Body binding, connectivity roles, meshing, width segmentation, supported-domain checks, status codes |
| `resistance/sparse_fem.py` | `factorize_spd` (no-pivot LU verified by residual, COLAMD/partial-pivot fallback), `check_pcg_applicable` |
| `resistance/physical_network.py` | Isolated terminal-rounding fix (commit `5853d0f`) |
| `ui/probe_tool.py`, `resources/PEoC_Probe_Resistance.lym` | Mode selector and MOSFET controls in the KLayout dialog |
| `tools/sa003/` | PCell runtime, layout generator, DRC/LVS runner, evidence runs, reference metrics, S540 investigation, GUI demo |
| `third_party/ihp_sg13g2_pycell/` | Official PCell library plus pinned `cni`/`pypreprocessor` submodules; `SOURCES.json` |
| `Examples/sa003_nmos/`, `Examples/sa003_fixture/` | Layouts, reference `.cdl`, marker fixture |
| `tests/test_sa003_*.py` | 2 rounding + 28 circuit-level + 14 layout-level tests |

## 3. Model and assumptions

**Production model.**
* The official PSP model, unmodified (RSW1 unchanged, no refit).
* Extracted metal layers plus inter-metal vias from the canonical SG13G2 profile.
* Contact and diffusion resistance between the Metal1 landing and the PSP terminals are **not** added. This follows the SA-001 amendment: the reference plane is unresolved. It is a documented model-boundary approximation, and no sensitivity variant is mixed into results.

**Device identification.**
* Devices come only from the official LVS deck (recognition run, no simplification).
* Each finger record carries W, L, AS/AD/PS/PD and its G/D/S/B nets. Shared diffusions are split by the extractor; the split is audited against the physical regions (`SHARED_JUNCTION_PARTITION_MATCHES_PHYSICAL_REGIONS`).
* The drain-side or source-side role of each finger's LVS D/S pin comes from metal connectivity to the external probes, never from position. In the realistic layout the LVS D/S labels alternate between fingers.

**Wrapper semantics** (verified in `third_party/ihp_sg13g2/ngspice/models/sg13g2_moslv_mod.lib`):
* `w` is the total width; `ng` → PSP `nf`, which divides W.
* `m` → PSP `mult`, which is real-valued.
* Explicit `as/ad/ps/pd` are used unchanged; if absent (`as = 0`), the wrapper computes them from `z1`, `z2` and `ng`.

**Gate and body.**
* They are ideal equipotential bias nodes on the bound LVS net. Binding is by marker → net, by net name, or by `all_recognised`, which is an explicit, reported assumption.
* The report lists the location, net and number of fingers reached.
* A body-to-source tie is never inferred. If the layout ties them, VBS ≠ 0 is refused.

**Terminal idealisation.**
* Each finger's D/S terminal is the union of its Contact landings on Metal1, treated as ideal.
* With width segmentation k, each finger becomes k instances with full W, L and AS…PD and m = 1/k. Each instance connects to the landings in its 1/k of the width. This is exact under equal bias (Test C); it resolves the Metal1 stripe resistance that k = 1 short-circuits.

**Supported domain** (outside it, status `UNSUPPORTED_*`):
* Device: `sg13_lv_nmos` only.
* Bias: 0 < VDS ≤ 1.2 V, 0 < VGS ≤ 1.2 V, −1.2 ≤ VBS ≤ 0.
* Temperature: −40 to 125 °C.
* Corners: mos_tt/ss/ff/sf/fs.
* Geometry: W and L inside the card validity.
* On-state: every finger must satisfy PSP `vgt` ≥ 0.2 V, and |I_D| ≥ 1 nA.
* Sources: spec Rev 1.2 §1, §2.1 and A.b1; IHP model measurements at 233–398 K.

**Signs and definitions.**
* All currents are positive into the network (external) or into the device pin.
* R_DS(on) = (V_D − V_S)/I_D.
* Normalisations: KCL relative = max \|residual\| / max(\|external currents\|, \|finger I_D\|, 1 pA). Power relative = \|P_ext − (P_metals + P_vias + ΣP_dev)\| / max(\|P_ext\|, Σ\|parts\|, 1 fW).
* R_eq,k = P_k / I_D². Their sum equals R_DS(on) only after subtracting (V_G I_G + V_B I_B)/I_D². That identity is reported, with residual ≤ 1e-14 Ω.

**ngspice settings.** `reltol = 1e-9`, `abstol = 1e-15`, `vntol = 1e-12`, with default gmin and source stepping.

## 4. Results

**A — passive regression.** The SA-002 tests pass unchanged (38). The full suite result is in `evidence/pytest_full.xml` (§9). The rounding fix changes the archived SA-001/SA-002 numbers slightly (§4.I).

**B.** The LVS record of the official single-finger PCell (W = 5 µm, L = 0.13 µm, AS = AD = 1.7 pm²) was compared with a hand-written netlist run by a separate runner. The grid was VGS ∈ {0.8, 1.0, 1.2} V × VDS ∈ {10, 50, 100, 200} mV (12 points). Max relative I_D error: 2.5e-14. Gate current also agrees.

**C.** The official `w = 5N µm, ng = N` instance was compared with N instances (`w = 5 µm, ng = 1`), with AS…PD equal to 1/N of the wrapper totals. Grid: VGS ∈ {0.8, 1.2}, VDS ∈ {0.01, 0.1, 1.0}. Max difference: 4.0e-9. The wrapper's own per-finger defaults, which double-count shared diffusion, also give 4e-9 in I_D. Junction geometry only affects the body current, which is reported in `reference_metrics.json`. Two further checks on the realistic layout pass at < 5e-3: LVS per-finger values against one `ng = 10` instance with the LVS totals, and k = 4 segmentation against plain fingers (< 1e-6).

**D.** Two Metal1 buses (1 µm wide, 0.110 Ω/□) carry full-width finger patches; fingers are fixed conductances.
* Symmetric case: D and S at opposite ends, equal spacing and g.
* Asymmetric case: D and S at the same end, unequal spacing and g.

The analytic segment resistances (Rs·gap/width) were solved by hand nodal analysis and by a literal ngspice resistor netlist. Agreement:
* Node voltages: ≤ 1e-16 V.
* Branch currents, R and bus dissipation: ≤ 3e-14.

The symmetric case reproduces the mirror symmetry of the finger currents.

**E.** Hand-written ngspice references with literal resistors and PSP instances:

* **E1 (graph).** 4 PSP fingers; source bus 2–8 Ω with interior nodes, drain bus 2.5–9 Ω; D and S at opposite ends.
  * Bias points: (VGS, VDS) = (1.0, 0.05), (1.2, 0.1), (0.8, 0.025).
  * Finger currents differ by up to 7 %: 0.171–0.182 mA at 1.0 V. Local VGS ranges 0.987–0.994 V.
  * Agreement with the reference: I_D ≤ 4e-15, fingers ≤ 3e-14, local voltages ≤ 3e-17 V.
* **E2 (GDS ladder).** Mesh → Schur → netlist path with PSP fingers, against analytic resistors. Agreement: I_D 4e-15, fingers 2e-13.

**F.** All points meet KCL < 1e-6, |ΣI| < 1e-6 and power balance < 1e-6.
* Realistic layout: KCL 7e-11 to 4e-8, power 1e-15 to 1e-12.
* KCL is checked with the PSP sense currents at every circuit node. It is also checked on the field recovered from the **original** assembled matrix.

**G.** NMOS_NG10, VDS = 50 mV, VGS = 1 V, h = 0.6 / 0.3 / 0.15 / 0.075 µm (643 → 18 478 nodes):

| k | R (Ω) at h = 0.6 → 0.075 | Last-step ΔR | Max Δ finger I | ΔP Metal2 | ΔP vias | ΔP Metal1 |
|---|---|---|---|---|---|---|
| 1 | 19.1626 → 19.1716 | 0.012 % | 0.013 % | 0.27 % | 0.02 % | — (0) |
| 4 | 19.1661 → 19.1859 | 0.016 % | 0.017 % | 0.26 % | 0.03 % | 5.2 % |

* Metal1 loss (k = 4) is not converged at 5 %. Its share of R is 0.01 Ω out of 19.2 Ω.
* k = 1 vs k = 4 at h = 0.075 differs by 0.074 %.
* Width-segment study at h = 0.3: R is 19.1661 / 19.1733 / 19.1768 / 19.1793 Ω for k = 1 / 2 / 4 / 7.

**H.** h = 0.15, k = 4; one preparation reused for all 12 points (≈ 0.3 s per point).

| VGS \ VDS | 10 mV | 25 mV | 50 mV | 100 mV |
|---|---|---|---|---|
| 0.8 V | 29.710 | 30.678 | 32.562 | 37.332 |
| 1.0 V | 18.255 | 18.571 | 19.183 | 20.729 |
| 1.2 V | 13.982 | 14.127 | 14.409 | 15.128 |

R_DS(on) is in Ω. Interconnect R_eq is bias-independent: metals 0.7845 Ω, vias 0.683 Ω. The device part carries the bias dependence. Finger spread grows with VGS: 0.78–0.83 % at 0.8 V, 1.71–1.81 % at 1.2 V. Minimum PSP vgt is 0.36 V, and no finger saturates. These trends were checked against PSP: they come from PSP, and no monotonicity was imposed.

**I.** The constructed fixture was run through the marker workflow (Metal2 D/S markers on the archived footprints, gate `all_recognised`, body LVS net `$1`, k = 1). R = 10.6857 Ω at h = 0.2, against the SA-002 corrected 10.6894 Ω (−0.035 %); at h = 0.1 the difference is −0.024 %.
* **Investigation.** The archived SA-002 pipeline (full-mesh SPICE export) was re-run on today's code and gave 10.685666 Ω, matching the new workflow to **3.5e-11**.
* **Cause.** The whole shift comes from the terminal-rounding fix: footprint/landing edge nodes that were previously missed now carry current. Metal loss drops 1.9 %; via loss is unchanged within 0.07 %.
* The fixture keeps its "not fabrication-ready" status.

**J.**
* **Layouts.** `NMOS_NG10_W5_L013`: official `nmos` PCell (w = 50 µm, l = 0.13 µm, ng = 10) and official `ptap1`. Routing added: Metal1 stripes widened to 0.25 µm, Via1 columns, Metal2 drain/source buses to 4 × 4 µm pads, poly gate bar with contacts to a gate pad, and a tap to the body pad. A single-finger cell was built the same way.
* **DRC** (pinned deck, PDK rule values): main table 560 rules and antenna 31 rules, **0 violations**. The density deck reports the global minimum-density rules (AFil.g, GFil.g, M1–M5.j, TM1/TM2.c), which cannot be met by an isolated test cell; they are listed as a separately scoped category, not hidden.
* **LVS** (pinned deck, flat, `disable_tap_extraction`): **match** for both cells. One labelling error in the single-finger cell (`sub!` label off the tap) was caught by LVS and fixed.
* **Extraction.** NG10 gives 19.177 Ω. NG1 gives 181.65 Ω, of which 4.32 Ω is BEOL.

**K.** Each case below returns an explicit status and R = None:

| Case | Status |
|---|---|
| Gate or body not configured | `MISSING_GATE_CONFIG` / `MISSING_BODY_CONFIG` |
| Unknown gate net | `GATE_NOT_CONNECTED` |
| Drain marker moved to the gate pad | `CONFLICTING_TERMINALS` |
| Drain marker moved to the body pad | `OPEN` |
| Source bus cut | `OPEN`, message names the Source side |
| Via column removed | `FINGER_UNCONNECTED` (2 fingers); with explicit allow: 8 fingers, warning, OK |
| Official PMOS present | `UNSUPPORTED_DEVICE_TYPE` |
| PMOS model requested | `UNSUPPORTED_DEVICE_TYPE` |
| Bad corner | `UNSUPPORTED_CORNER` |
| 200 °C | `UNSUPPORTED_TEMPERATURE` |
| Finger width outside validity | `UNSUPPORTED_GEOMETRY` |
| VDS ≤ 0, VGS 1.5, VBS + 0.2 | `UNSUPPORTED_BIAS` |
| VGS = 0.45 V | `NOT_ON_STATE` |
| Forced nonlinear failure | `NOT_CONVERGED` |

Further cases, each handled correctly:
* Bus resistances from 1 mΩ to 100 kΩ: the reduction checks pass and the result matches dense algebra to 1e-6.
* Floating components are excluded without any artificial ground, and reported.
* A layout translated by (1234.567, −765.433) µm changes R by < 1e-6.
* The SA-003 rounding regression passes.

## 5. Numerical maintenance (§11)

* **Sparse direct solve.** The no-pivot symmetric LU is accepted only if the probe-solve residual is < 1e-10. Otherwise it falls back to COLAMD with partial pivoting, and the fallback is recorded and tested.
* **PCG.** Refused unless the matrix is symmetric with a positive diagonal; Jacobi is SPD only under those conditions.
* **Reduced operator.** Checked for symmetry, a PSD spectrum and its zero modes.
  * The diagonal of K_RR − K_RI·X suffers cancellation. At h = 0.075 the row sums reached 1.3e-9.
  * Each diagonal is therefore reset to minus the sum of its off-diagonals. The netlist uses only off-diagonals; the correction is recorded and refused above 1e-6.
  * Results are verified against the original matrix.
* **Netlist equivalence.** The netlist is parsed back and compared with K_red; the difference is ≤ 2e-11 relative.
* **Bias sweeps.** They never re-mesh: one preparation serves all points.
* **Mesher.** Unchanged.

## 6. Silicon investigation (§10): exploratory

* **Structures.** S540 (5 single-finger NMOS, W = 10 µm, L = 0.12/0.13/0.14/0.15/0.18 µm) and S542 (W = 5 or 2 µm).
* **Device check.** The official LVS of cell S540 gives AS = AD = 3.4 pm² and PS = PD = 20.68 µm, identical to the MDM headers.
* **Reference plane.** **Two-wire.** The pad table gives one pad per terminal, and the MDM header lists one force SMU per terminal with no sense lines. No de-embedding is documented. Whether these data entered the PSP fit is not stated: the PDK presents them as model-vs-measurement comparisons.
* **Offsets.** I_D at VDS = 0 is 68 nA (an offset floor).
* **M0** (PSP alone at the pad voltages), S540_2 (L = 0.13 µm): measured R exceeds M0 by 2.6 % to 9.4 % at VGS 0.69–1.13 V. That is about 6 Ω at VGS ≥ 0.9 V.
* **S542_1** (W = 5 µm): −9 % to +4 %.
* **S540_1** (L = 0.12 µm) is outside the card's validity and refused (`UNSUPPORTED_GEOMETRY`).
* **M1.** The access straps are full Metal1–TopMetal2 stacks with about 3.4 million cuts, beyond the present mesher. M1 is therefore bounded, not solved:
  * Upper bound: Metal1-only FEM of both straps, 1.24 Ω.
  * Lower bound: all layers in parallel, 0.056 Ω.
  * The bounds cover 0.02–1.8 % of R and explain at most about 20 % of the ~6 Ω gap.
* **Fitting.** No series resistance was fitted.
* **Classification.** Exploratory; the reference plane is not established.

## 7. Demonstration

`tools/sa003/klayout_demo.py` drives KLayout 0.30.12. Screenshots are in `docs/SA-003/screenshots/`:
1. Layout with the D/S/G/B markers, and a detail of the fingers and routing.
2. The dialog configured in MOSFET mode.
3. R_DS(on), I_D, status and the finger table with local biases.
4. Potential and sheet-current overlays.
5. A second operating point using the same prepared network.
6. Passive mode on the same terminals: the two quantities stay separate.
7. A gate-marker diagnostic.

JSON exports are in `evidence/demo_*.json`. The GDS SHA-256 is unchanged before and after the demo.

## 8. Limitations

1. **Contact and diffusion reference plane.** Unresolved. Ideal Contact-landing patches are used; ideal gate and body nodes model no poly or substrate resistance.
2. **Body current.** Taken from PSP's junction model only; no substrate network.
3. **Domain.** Isothermal DC only, LV NMOS only, positive VDS only.
4. **No surrogate.** No accelerated backend (§7); each point costs one ngspice run of about 0.3 s.
5. **Meshing scalability.** Structures with millions of cuts, such as IHP pads and test structures, cannot be meshed. The S540 M1 comparison is bounded, not solved.
6. **Metal1 loss convergence.** 5 % at k = 4 (negligible share of R). Width segmentation is a model discretisation and should be reported with k.
7. **Isolated test cells.** DRC density rules cannot be satisfied in an isolated cell. The routed layouts are test cells, not a reviewed tape-out block.
8. **Backend availability.** The pinned ngspice/OSDI binaries live in the untracked `validation/dev4`. Tests that need them skip when they are absent.

## 9. Reproduce

```powershell
python -m pytest tests/test_sa003_rounding.py tests/test_sa003_mos.py tests/test_sa003_layout.py -q
```
```powershell
python tools/sa003/make_layouts.py
```
```powershell
python tools/sa003/run_evidence.py j g h i
```
```powershell
python tools/sa003/reference_metrics.py
```
```powershell
python tools/sa003/s540_investigation.py
```
```powershell
& "$env:APPDATA\KLayout\klayout_app.exe" -e -rm tools/sa003/klayout_demo.py
```
