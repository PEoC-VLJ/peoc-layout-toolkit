# SA-002 — Passive probe-to-probe resistance extraction: development report

**Result.** Passive probe-to-probe extraction works end-to-end in KLayout. The user
opens a GDS file, binds marker layers 9000/0 and 9001/0 (configurable) to
conductor layers, selects the canonical SG13G2 profile and extracts the
effective resistance. The tool shows R_eff, the terminal current and a
potential or sheet-current overlay, and exports JSON. All acceptance tests A–J
were run. A–G, I and J pass. H passes as a reported benchmark; it has no numeric
target. On the analytic cases the solver matches the closed form to round-off.
Conservation residuals are 1e-10 or smaller. The final mesh refinement changes R
by 0.04–0.15%. With the spec via resistance (9 Ω instead of 3.5 Ω), the 10-finger
fixture's R_on rises by 13.9%.

Starting revision `25114dc`. Implementation commit: see `git log` (tag
`sa002-implementation`). Baseline tag `v0.4.0.dev6-baseline` unchanged.

## 1. What was built

| Work package | Implementation | Reused from the baseline |
|---|---|---|
| WP1 SG13G2 profile | `klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json`, loader `profiles/canonical.py` | — |
| WP2 sparse FEM | `resistance/sparse_fem.py`; `physical_network.solve_network` now defaults to it (`solver='legacy-cg'` keeps the old path) | Mesh generator, conforming Delaunay, electrode and via-landing contraction (`build_network`) |
| WP3 probes | `resistance/probe_extraction.py`; KLayout dialog `ui/probe_tool.py`, macro `resources/PEoC_Probe_Resistance.lym` | Geometry snapshot types, Boolean footprint grid, `build_network` |
| WP4 tests | `tests/test_sa002_probe_extraction.py` (38 tests), fixtures `tests/sa002_fixtures.py`, benchmarks `tools/sa002/` | — |

### WP1: canonical technology profile

* Source: *SG13G2 Process Specification* Rev. 1.2 (PDF SHA-256 `974d5058…`) at
  IHP-Open-PDK `5e6d592`. GDS layer/datatype come from the PDK's `sg13g2.lyp`
  (drawing purpose; the file's SHA-256 is recorded in the profile).
* Every value carries the spec name, section, page, unit, measurement condition
  and min/target/max. Contents: Metal1–5 and TopMetal1–2 sheet resistance, line
  width delta and TC1; Via1–4 and TopVia1–2 resistance per cut; thicknesses;
  per-layer and per-cut EM limits with their width conditions (105 °C, 11 years);
  reference conditions (27 °C).
* Target is the nominal value. `min`/`max` load as specification bounds; the
  profile states they are not statistical distributions or correlated corners.
* The FEM uses sheet resistance directly. Thickness is used only to turn sheet
  current into volume current density (J = K/t), never to correct conductance.
* Elevations are **derived** (cumulative target thicknesses above Activ, planar
  stack) and labelled as such; the spec publishes none.
* Contact and diffusion values (RCM1NSD/PSD/NPLY/PPLY, RSNSD0/RSPSD0) are
  recorded under `semiconductor_recorded_only`. They are used only to detect
  semiconductor-mediated paths, never in the network or in PSP.
* Eight missing parameters are listed explicitly in the profile (e.g. TC2, via
  TCs, thickness bounds, via resistance of non-standard cuts).
* The old illustrative profiles stay in `profiles/data/` for baseline
  reproduction. `load_canonical` refuses them (tested). The canonical file sits
  in a separate folder, so the legacy profile manager never lists it.

### WP2: sparse FEM

* Element matrices G_e = (A_e / R_s) B_eᵀB_e are vectorised over all triangles
  and assembled as COO → CSR. Each via adds the standard ±1/R stamp.
* Terminals: the electrode node is eliminated (G_ff v_f = −G_fc v_c). Currents
  are recovered from the full operator.
* Components without a terminal are floating: reported and removed. No ground
  conductance is added. If A and B fall in different components the result is
  OPEN, not a singular solve.
* Solvers: `direct` is SuperLU, symmetric mode, minimum-degree ordering on
  AᵀA + A, no pivoting (valid for SPD); it is the reference. `pcg` is CG with a
  Jacobi preconditioner. AMG was not evaluated: pyamg is not installed, and
  Test H shows the direct solve is not the bottleneck.
* Reported: status, iterations, relative residual, matrix size, nonzeros,
  factor fill, assembly, factorisation and solve times, peak memory.
* Finding during WP2: SuperLU's default MMD_AT_PLUS_A ordering with partial
  pivoting took 46.8 s at 40k nodes. Symmetric mode without pivoting takes
  0.19 s.

### WP3: probe extraction

1. Markers are read through the hierarchy (instance transformations applied by
   KLayout's recursive iterator) and the GDS file is only read.
2. Each probe binds to exactly one conductor: an explicit layer, or the only
   conductor the marker overlaps. Several overlapped conductors give
   `AMBIGUOUS_LAYER`; they are never shorted together.
3. The terminal footprint is the exact Boolean intersection of marker and
   conductor. A footprint touching several islands gives `MULTIPLE_ISLANDS`
   unless `allow_common_terminal` is set.
4. Island connectivity through cuts is checked before meshing. A geometric
   overlap without a cut does not connect. If A and B are disconnected, the
   result is `OPEN`. If they would connect through Cont + Activ/GatPoly, it is
   `OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH`.
5. Only the islands connected to the probes are meshed. Footprint contours
   become mesh edges, and the meshed footprint area is checked against the
   Boolean area: relative difference ≤ 4e-15 in all runs.
6. V_A = 1 V, V_B = 0 V, R_eff = 1/I_A. With an optional physical excitation
   (current or voltage), the fields are scaled linearly.

Status codes: `OK`, `MISSING_MARKER`, `EMPTY_INTERSECTION`, `UNKNOWN_LAYER`,
`AMBIGUOUS_LAYER`, `MULTIPLE_ISLANDS`, `CONFLICTING_TERMINALS`, `OPEN`,
`OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH`, `SHORT`, `NOT_CONVERGED`,
`GEOMETRY_OR_SOLVER_ERROR`.

## 2. Acceptance tests

Full suite after SA-002: **308 passed, 0 failed** (270 existing + 38 new) in 824 s on 2026-11-27. All 95 SA-001 scientific tests pass with the sparse solver as default.

Tolerance definitions: free-node KCL = max |(Gv)_i| over free nodes / |I_A|;
terminal imbalance = |I_A + I_B| / |I_A|; power balance =
|P_metal + P_vias − ΔV·I_A| / (ΔV·I_A), with P_metal from element energies
v_eᵀG_e v_e and P_vias from g(v_i − v_j)².

| Test | Verdict | Measured | Evidence |
|---|---|---|---|
| A Rectangular sheet | **PASS** | L/W = 1, 5, 20 at h = 1, 0.5, 0.25 µm, SG13G2 Metal1 0.110 Ω/□: error < 1e-9 (target 0.5%). Exact because P1 reproduces a linear potential | `test_A_*` (9) |
| B Series / parallel | **PASS** | Series M1–via–M2 and parallel M1 ∥ (via–M2–via) equal the analytic network to 1e-9. Parallel R is < 0.9 × the lower single-path value: effective resistance is not shortest-path resistance | `test_B_*` |
| C Multilayer / vias | **PASS** | N = 1, 2, 5 Via1 between equipotential terminals: R = R_via/N = 9/N Ω to 1e-12. With unequal landing potentials (5 vias along a strip) R exceeds 9/5 Ω by > 5% | `test_C_*` |
| D Connectivity / markers | **PASS** | Disconnected → OPEN; overlap without via → OPEN; Cont + Activ path → OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH; ambiguous layer refused, explicit binding OK; missing marker, empty intersection, conflicting footprints, multiple islands detected; footprint size and partial-marker clipping exact; rotated + mirrored + translated child cell and 1×3 array give the flat result to 1e-9; DBU 0.5, 1, 5 nm agree to 1e-9; GDS hash unchanged | `test_D_*` (16) |
| E Solver equivalence | **PASS** | Same matrix: legacy CG vs sparse direct and PCG < 1e-6, direct vs PCG < 1e-9; element COO assembly = edge operator to 1e-12 (relative). The 66 SA-001 dev2/dev3 benchmark resistances re-solved with the new default agree with the SA-001 legacy run within 6.0e-10 | `test_E_*`, `evidence/baseline_regression.json` |
| F Mesh convergence | **PASS** | h = 0.4/0.2/0.1/0.05 µm on three geometries; last-step change 0.15% (local terminals), 0.04% (trapezoid bus), 0.06% (two-layer via array), all < 0.5%. Observed order 0.68–1.11 (corner singularities); Richardson values below, reported separately | `evidence/convergence.json` |
| G Conservation | **PASS** | All runs: KCL ≤ 2.6e-12, terminal imbalance ≤ 1.4e-10, power balance ≤ 1.5e-10 (targets 1e-8, 1e-8, 1e-6); P_metal + P_vias = ΔV·I_A | `test_G_*`, convergence and demo JSON |
| H Performance / memory | **PASS (reported)** | See §3 | `evidence/performance.json` |
| I Inverter | **PASS** (geometry/workflow test) | Markers 1000/0 and 1001/0 bind automatically to Metal1 (34/0); same island verified before the solve; R_eff = 0.1791 Ω with **ILLUSTRATIVE** GF180 Metal1 = 0.0614 Ω/□. No verified GF180 table exists; no SG13G2 value was used | `test_I_*`, `evidence/demo_inverter_illustrative.json`, screenshots 08–09 |
| J Corrected SG13G2 | **PASS** (sensitivity study) | §4 | `evidence/test_j.json` |

### Test F detail (SG13G2 target values)

| Geometry | h = 0.4 | 0.2 | 0.1 | 0.05 µm (nodes) | Last change | p | R∞ (extrapolated) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Metal1 10 × 4 µm, 0.5 × 1 µm terminals | 0.276457 | 0.278727 | 0.279456 | 0.279880 (15,821) | 0.15% | 0.78 | 0.28047 Ω |
| Metal2 trapezoid, 2 → 6 µm, 20 µm | 0.459212 | 0.460129 | 0.460405 | 0.460577 (31,327) | 0.04% | 0.68 | 0.46086 Ω |
| Metal1 strap + 6 Via1 + Metal2 bus | 2.234244 | 2.238436 | 2.241221 | 2.242510 (9,746) | 0.06% | 1.11 | 2.24362 Ω |

The solved values approach from below. With observed orders below 1, the
extrapolated values are estimates only; the remaining distance from the finest
mesh is 0.02–0.21%. A small linear residual is not used as convergence evidence.

## 3. Test H: performance and memory

Case: Metal1 40 × 10 µm, 0.5 × 2 µm end terminals, SG13G2 Metal1 target. Each mesh size ran in its own process. One network per size; all solvers ran on the same matrix (`matrix_from_edges`). Host: Intel 12th gen (family 6 model 154), 20 logical CPUs, 31.7 GiB RAM, Windows 11, Python 3.13.2, NumPy 2.4.6, SciPy 1.18.1. Times are wall-clock seconds; memory is the process peak working set.

| h [µm] | Nodes | nnz | Meshing (build_network) | COO assembly | Legacy CG total (iter.) | Direct: factorise / solve | LU fill | PCG solve (iter.) | Peak memory [MiB] |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.4 | 2,604 | 17,742 | 0.43 | 0.004 | 0.30 (164) | 0.004 / 0.0002 | 73,460 | 0.010 (273) | 121 |
| 0.2 | 10,187 | 70,343 | 2.90 | 0.020 | 3.97 (325) | 0.031 / 0.0010 | 391,300 | 0.403 (533) | 155 |
| 0.1 | 40,251 | 279,831 | 27.79 | 0.084 | 28.81 (649) | 0.169 / 0.0053 | 2,100,932 | 1.575 (1064) | 291 |
| 0.05 | 160,101 | 1,116,861 | 192.53 | 0.335 | not run | 1.544 / 0.0373 | 10,937,314 | 9.947 (2103) | 851 |
| 0.025 | ≈ 640,000 | — | refused: mesher limit of 200,000 candidate points (`conforming.py`) | — | — | — | — | — | — |

All solvers give the same R at each size (0.4805, 0.4820, 0.4826, 0.4828 Ω; the agreement criterion is Test E).

**Measured.**

* At 40k nodes the sparse direct solve takes 0.20 s, against 28.8 s for the legacy CG on the same matrix: about 140× faster. This is measured at this size only; it is not a general speedup factor.
* From 10k to 160k nodes the direct solve (factorise + solve) grows by a factor 5–9 per 4× nodes, roughly N^1.2–1.6. Jacobi-PCG iterations double per halving of h (273 → 2,103); it is 2–10× slower than the direct solve at the measured sizes.
* **Meshing dominates.** It takes 192.5 s at 160k nodes, against 1.7 s for the solve, and grows about N^1.4–1.6. The baseline mesher also refuses meshes above 200,000 candidate points, so 160k nodes is the largest system measured.
* Peak memory: 851 MiB at 160k nodes (the LU factor holds 10.9 M nonzeros). Up to h = 0.1 µm the peak also includes the legacy solver, which ran in the same process.

**Extrapolated, not measured.** Continuing the measured N^1.5 trend, a direct solve at 10⁶ nodes would take about 25–30 s and a few GiB. Reaching that size first needs a mesher without the point cap that is about 10–100× faster. That mesher, not the linear solver, is the next performance item.

## 4. Test J: 10-finger fixture with corrected SG13G2 values

The coupled PSP/PEX problem was re-solved completely: LVS, mesh, passive SPICE
export, ngspice + PSP 103 (OSDI), mos_tt, 27 °C, V_G = 1 V, V_D = 50 mV, bottom
Source pad. Only the passive layer values changed: Metal2 0.090 → 0.088 Ω/□,
Metal1 0.100 → 0.110 Ω/□, Via1 3.5 → 9 Ω (Rev. 1.2 target). PSP and its
coupling are unchanged. The fixture is constructed and not fabrication-ready.
This is a sensitivity study, not silicon validation.

| Quantity (h = 0.2 µm; h = 0.1 µm in brackets) | Archived illustrative profile | SG13G2 Rev. 1.2 target | Change |
|---|---:|---:|---:|
| Total drain current I_D | 5.3284 mA (5.3264) | 4.6775 mA (4.6760) | −12.2% |
| Effective R_on = V_DS / I_D | 9.3837 Ω (9.3872) | 10.6894 Ω (10.6928) | +13.9% |
| Metal loss (Metal2; Metal1 < 1 nW) | 5.36 µW (5.46) | 4.05 µW (4.12) | −24% |
| Via loss (39 Via1) | 23.27 µW (23.25) | 46.06 µW (46.03) | +98% |
| Device power (10 fingers) | 237.8 µW | 183.8 µW | −23% |
| Finger current, min–max of |I_D| | 526.3–543.0 µA | 458.3–481.2 µA | spread 3.1% → 4.9% |
| Local V_GS range | 0.9504–0.9959 V | 0.9507–0.9912 V | |
| Local |V_DS| range | 44.05–45.51 mV | 38.45–40.47 mV | |

The archived-profile rows reproduce the SA-001 values bit for bit (R_on
9.37917/9.38375/9.38721 Ω archive). Via resistance now dominates: the 39 Via1
cuts dissipate 92% of the interconnect loss. Each finger sees about 5 mV less
V_DS, and the finger-to-finger imbalance grows. With the spec bounds, Via1 can
lie anywhere between 5 and 20 Ω, so this fixture's R_on is sensitive to a
parameter the specification only bounds. Mesh dependence of the change
(h = 0.2 vs 0.1) is below 0.04%.

## 5. PSP reference plane (§6 of the SA-001 audit)

`docs/SA-001/PSP_BOUNDARY_AUDIT.md` was amended; superseded sentences are struck
through, and the new §6 separates three kinds of statement.

* **Confirmed from source:** RSW1 is in Ω for W_E = 1 µm (WEN = 1 µm).
  RS = RSW1·WEN/W_E·(1 + RSW2·WEN/W_E). W_E = W/NF + ΔW_OD − 2·WOT, which is
  W/NF + 20 nm for the IHP card. THER = 2·BET·RS: one RS each on S and D, giving
  2·RS = 18.68 Ω for a 10 µm finger. RS is not a node resistor: it enters the
  mobility denominator with gate and body modulation (RSG, RSB).
* **Interpretation, not proven:** what RSW1 physically represents. RSH = RSHD = 0
  does not show that contact and diffusion resistance are inside RSW1.
* **Unresolved:** where the card's reference plane lies in the layout, and
  whether IHP's DC data were de-embedded.

Model cards are unchanged and no series resistance was fitted.

## 6. Functional demonstration

Script `tools/sa002/klayout_demo.py` drives KLayout 0.30.12. Interactive use:
run `resources/PEoC_Probe_Resistance.lym` from the macro IDE, or install it as a
Tools-menu macro. Layout: `Examples/sa002_demo/drain_bus_probes.gds`, the
constructed SG13G2 fixture with markers added; the source GDS is unchanged.

| Screenshot (`screenshots/`) | Shows |
|---|---|
| 01_layout_with_probe_markers | Layout with probe A (drain Metal2 pad), B (far end of the top drain finger), C (source finger) |
| 02_dialog_configured | Technology, marker layers, explicit conductor binding, mesh, excitation |
| 03_result_dialog | R_eff = 8.171 Ω, I_A = 122.4 mA at 1 V; 10 mA excitation → 81.7 mV; 3,996 nodes, 34 vias; KCL 2.6e-12; via share 28% |
| 04_potential_overlay / 05_sheet_current_overlay | Potential and |K| overlays (view markers; the layout is not changed) |
| 06_diagnostic_semiconductor_path | Probe on a source finger → `OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH` |
| 07_automatic_binding | Automatic binding refused: marker over Metal1 and Metal2 → `AMBIGUOUS_LAYER` |
| 08 / 09 inverter | Test I in the GUI, GF180 illustrative, same island |

Exported results: `evidence/demo_drain_bus.json`,
`demo_source_finger_diagnostic.json`, `demo_inverter_illustrative.json`. Each
records the GDS path and hash, cell, DBU, marker layers, bindings, footprints,
profile and source hash, value set, mesh, solver, numerics, conservation,
timings and environment.

The 10 mA in the demonstration is an arbitrary scaling. It gives a peak Metal1
sheet current of 64.6 mA/µm, far above JMAXM1 = 1 mA/µm. Peak values sit at
re-entrant corners and depend on the mesh; no EM verdict is drawn from them.

## 7. Limitations

1. **Meshing is now the bottleneck.** The Python mesher, not the solver,
   dominates run time (demo: 4.47 s of 4.49 s); see §3. Power-device-scale
   layouts need a faster mesher.
2. **Terminals and via landings are ideal equipotentials**, as in the baseline.
   One lumped R per cut uses the standard-cut value; merged or non-standard cut
   shapes are not corrected.
3. **2D sheets.** No vertical current inside a metal layer, no line-width delta
   (drawn geometry is meshed), no temperature scaling (27 °C values).
4. **Semiconductor paths are only detected**, not solved. Contact/diffusion
   resistance is not coupled to PSP (out of scope).
5. **GF180** has no verified table: inverter results are workflow tests only.
6. **Baseline coordinate rounding.** The mesher keys nodes by coordinates
   rounded to 12 decimals, while legacy footprint coordinates were not rounded.
   A node on a footprint corner can then miss the terminal: a 9e-7 relative
   error was observed on a 40 µm strip. The probe path rounds consistently. The
   legacy path is unchanged, to keep SA-001 reproducible.
7. **EM.** Limits are recorded with their width conditions, but the tool reports
   only peak |K|, J and per-cut current; width-aware checking is not implemented.
8. AMG not evaluated; PCG uses only Jacobi.

## 8. Reproduce

```powershell
python -m pytest tests/test_sa002_probe_extraction.py -q
```

```powershell
python tools/sa002/bench.py convergence
```

```powershell
python tools/sa002/bench.py performance
```

```powershell
python tools/sa002/run_test_j.py
```

```powershell
& "$env:APPDATA\KLayout\klayout_app.exe" -e -rm tools/sa002/klayout_demo.py
```

Test J needs the untracked PSP runtime in `validation/dev4` (hashes in
SA-001 BASELINE.md).
