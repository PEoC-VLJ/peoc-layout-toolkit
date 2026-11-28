# SA-004: Quantitative current-density visualisation and electromigration screening

Start: `32822a3` (`sa003-implementation`). Result: tag `sa004-implementation`.
Scope: field recovery on the original FEM, element current density and Joule loss, per-via
currents, EM screening against the published SG13G2 limits, KLayout 2D and native 2.5D
visualisation, convergence evidence, bottleneck ranking. No layout optimisation, no model
fitting, no lifetime prediction.

## Amendment (SA-005 §2, assessor correction)

The SA-004 verdict for Test H is corrected to **PARTIAL PASS**: mesh convergence **PASS**; semiconductor segmentation convergence **NOT DEMONSTRATED**. The contact-row representation (`width_segments='contacts'`) is accepted as a geometrically motivated approximation (one ideal patch per Contact row, uniform PSP channel per segment), not as proof of physical contact-current accuracy. It remains the default quantitative field-analysis representation. Contact segmentation, mesh size and unresolved field regions are reported separately (§3, §4). Contact-level EM remains NOT_MODELLED, and no EM report with unresolved applicable checks is a complete compliance statement (INCOMPLETE_NO_FAILURE_FOUND is not PASS).

## Verdicts

| Test | Verdict | Evidence (achieved) |
|---|---|---|
| A SA-003 regression, full suite | PASS | `tools/sa004/acceptance.py` with `PEOC_REQUIRE_PSP=1`, runtime AVAILABLE: 393 passed, 0 failed, 0 errors, 0 skipped, 0 deselected (+ 8 subtests passed), 27 min; `evidence/test_a_suite.json`, JUnit XML |
| B Uniform sheet | PASS | 3 geometries / 3 excitations: R, \|K\| = I/W, \|J\| = I/(W t), q = R_s(I/W)², ∫P = I²R all ≤ 5.5e-13 relative; direction along -x, K_y ≤ 1e-9 I/W |
| C Straight-conductor EM rules | PASS | M1 0.15/0.16/0.30/0.35/0.36/0.37/1.0 µm, M2 0.19/0.20/0.29/0.30/0.31/2.0 µm × currents 0.9/1.0/1.1 × limit: 0.9 and 1.0 PASS, 1.1 FAIL, widths below the published ranges UNKNOWN (never PASS); rule kind narrow (mA) vs wide (mA/µm) checked |
| D Via-array sharing | PASS | equal-potential 3×3 array: every cut = V/R to 1e-12; asymmetric landing ladder vs independent circuit: every cut ≤ 1.9e-11; utilisations 1.25 / 0.76 / 0.47 / 0.30 / 0.20 / 0.16: mean 0.52 < 1 but one cut over the limit → array FAIL |
| E Cross-section conservation | PASS | rectangle and distributed via strip (known injections between cuts): consistent flux ≤ 1e-9, line integral exact on uniform strips; tapered conductor: consistent flux ≤ 9e-11 (algebraic), line-integral discretisation error 0.80 % (h 0.4) → 0.29 % → 0.047 % → 0.019 % (h 0.05), reported separately |
| F Sharp corner | PASS | L-shape h = 0.2…0.025: R 0.60740 → 0.61119 Ω (last step 0.065 %), raw peak \|K\| 1.95 → 2.45 → 3.09 → 3.89 mA/µm (×2^(1/3) per halving = r^(-1/3) singularity, flagged), far region 1.00001 mA/µm fixed, corner window 1.0870 → 1.0901 → 1.0914; rounded r = 0.25 µm (separate geometric case): peak 2.09 / 2.13 / 2.11 mA/µm |
| G Schur recovery and power | PASS | 4-port M1/M2/Via1 plate with hole: recovered vs unreduced direct solve ≤ 1e-10 V/V, port currents ≤ 1e-9, field-integrated power = v_pᵀK_red v_p ≤ 1e-9, field vs original matrix energy ≤ 1e-12; NG10: independent recovery ≤ 7e-14 V, unreduced-system port currents ≤ 9e-11, energy ≤ 9e-12 |
| H Mesh and segmentation convergence (NG10) | **PARTIAL PASS** (amended by SA-005 §2) | mesh convergence: **PASS** (§4, all targets met between h = 0.075 and 0.05 µm); semiconductor (contact) segmentation convergence: **NOT DEMONSTRATED** (§3: Metal1 loss doubles from k = 7 to 14 and k = 14 is the finest level without splitting cuts); unresolved field regions: reported separately (§4 exclusions) |
| I Excitation scaling | PASS | passive: K ∝ V (1e-12 vs an independent direct solve at 0.4 V), P ∝ V² (1e-12), current excitation; normalised 1 V solution → EM NOT_APPLICABLE; MOSFET: new coupled solution per point (different circuit hash), current-normalised map changes shape (nonlinear), `scaled()` raises `NonlinearScalingError` |
| J GUI and native 2.5D | PASS | six modes on NG10, inspections of an M1 segment, an M2 bus and a via array; inspected values vs raw export 2.8e-10 (M1, export rounded to 1e-9 µm) and 8e-14 (M2); fixed-scale comparison of two operating points; stale overlay refused; native 2.5D rendered with OpenGL via the official z() script; GDS SHA-256 unchanged |
| K Robustness | PASS | missing thickness (J UNKNOWN), missing limits / unsupported width (UNKNOWN), unresolved contacts (NOT_MODELLED), ambiguous layer (no field), floating structure (FLOATING, sections UNRESOLVED), zero excitation (ZERO_EXCITATION), failed operating point (no field), mesh-dependent hotspot (flagged, not ranked as resolved), stale overlay (refused); no case yields PASS |

Pytest: `tests/test_sa004_fields.py` (32), `tests/test_sa004_mos.py` (8). Achieved numbers:
`evidence/analytic_metrics.json`, `evidence/test_h_convergence.json`.

## 1. Field recovery on the original FEM (s.2)

After the coupled PSP/BEOL solve, every eliminated node is reconstructed from the solved
port voltages with the ORIGINAL assembled matrix, v_I = −K_II⁻¹K_IR v_R
(`MosOnResistanceExtraction.field_solution`). The reconstruction is repeated with an
independent factorisation (SuperLU COLAMD + partial pivoting): max difference 7e-14 V at
h = 0.05 µm. Interior KCL of the original matrix ≤ 3e-15 A. Schur branches are never used as
geometry: every field quantity is computed on the physical triangles.

Schur diagonal policy (SA-003), audited (`mos_coupled.reduce_passive`, `REDUCTION_BUDGET`):
- The raw symmetrised reduced matrix and the corrected matrix are both kept (`k_red_raw`, `k_red`).
- The correction of each diagonal entry is bounded relative to the magnitude of the terms
  that cancel in it, |K_RR,ii| + Σ|K_RI,ij X_ji| (dimensionless, scale-aware; budget 1e-10);
  observed ≤ 7.3e-13. Globally ≤ 1e-6 of the operator scale.
- Symmetry (≤ 1e-9), gauge invariance (row sums after correction ≈ 1e-16), passivity
  (smallest eigenvalue ≥ −tolerance, zero modes = number of networks) are checked.
- The reduction is compared with the UNREDUCED system for representative port vectors
  (antisymmetric D/S, unit vectors, 6 random, the gauge vector), interior solved with an
  independent factorisation: port currents ≤ 1e-9 and energy ≤ 1e-9 are required or the
  reduction is refused. Energies use the gauge-invariant pairwise form
  Σ_{i<j} −K_ij (v_i − v_j)²; the naive vᵀ(Kv) loses ~1e-9 to cancellation of the absolute
  potential level at fine meshes (this falsely failed the first h = 0.075 run and was fixed
  in the check, not by loosening it).
- No M-matrix assumption: at h = 0.15 µm the NG10 FEM operator has 638 positive off-diagonal
  couplings out of 11 720 (obtuse triangles), counted and kept; signed reduced couplings remain VCCS.
  (5 448 independent nodes for 44 784 triangles: about two thirds of the triangles lie inside
  contracted ideal patches and carry no field.)

## 2. Field quantities (s.3)

`resistance/field_analysis.py`, per physical triangle, µm-based units:
E = −∇φ [V/µm], K = E/R_s [A/µm], J = K/t [A/µm²] (t = published TMETx; 1 A/µm² = 100 MA/cm²),
q = R_s|K|² [W/µm²], P_e = A_e q (exact for P1). Gradients are formed from potential
differences inside each element (no cancellation of the absolute level). Σ P_e + Σ P_via
equals the original-matrix energy to 2e-16. Vias: geometry, layer pair, ΔV, signed current
(lower → upper), I²R, net; documented as lumped resistors, not 3-D fields. The raw export
(`FieldSolution.export_raw`) holds the piecewise-constant element values; the potential
shown in maps is the P1 nodal field evaluated at the centroid and labelled as a display
evaluation.

Flags per triangle: IDEAL_PATCH (all nodes one contracted ideal node: contact, via landing,
probe), EQUIPOTENTIAL_CONSTRAINED (inside the hull of a multi-patch ideal electrode),
SINGULARITY_NEIGHBOURHOOD (within 0.1 µm, physical, of a re-entrant corner or an ideal-patch
corner), FLOATING.

Cross-sections: I_line = ∫K·n dl from the raw elements (mesh dependent) and I_consistent
from element nodal currents of the elements meeting the cut (equal by algebraic KCL to the
net injection on one side). The two are reported separately; EM uses I_consistent. A bug
found by Test B/C/E (elements touching the cut only at a node were omitted, giving exactly
half the current when nodes lie on the cut) was fixed before acceptance.

## 3. Finger terminal idealisation (s.4)

`MosSetup.width_segments` now accepts an integer or `'contacts'` (one segment per Contact row,
the finest level that neither invents contacts nor splits a cut; the NG10 PCell has 14 rows
per terminal). Contact cuts are assigned to equal width bins by their centre. The
equipotential hull of each segment's contact union is flagged EQUIPOTENTIAL_CONSTRAINED.

NG10, h = 0.15 µm, VDS = 100 mV, VGS = 1.2 V (`evidence/test_h_convergence.json`):

| k | ports | R_DS(on) [Ω] | P_Metal1 [µW] | P_Metal2 [µW] | P_vias [µW] | constrained M1 area [µm²] | M1 cut x2.70 y2.85 [mA] |
|---|---|---|---|---|---|---|---|
| 1 | 13 | 15.1148 | 0.000 | 33.738 | 29.903 | 8.79 | 0.000 (inside hull) |
| 2 | 24 | 15.1226 | 0.354 | 33.703 | 29.872 | 8.40 | 0.002 (inside hull) |
| 4 | 46 | 15.1280 | 0.599 | 33.679 | 29.852 | 7.67 | 0.002 (inside hull) |
| 7 | 79 | 15.1340 | 0.870 | 33.652 | 29.828 | 6.60 | 0.753 |
| 14 = contacts | 156 | 15.1531 | 1.736 | 33.567 | 29.756 | 0.00 | 0.752 |

Total R, finger currents (0.67 mA each, ≤ 0.2 % change), Metal2, via power and Metal2
sections are insensitive to k (≤ 0.3 %). Metal1 is not: below k = 14 the stripe between
contacts is forced equipotential and its loss and local currents are artificially
suppressed (zero at k = 1). Where a cut is unconstrained at both levels (k = 7, 14) it agrees
to 0.13 %. Metal1 loss doubles from k = 7 to 14; k = 14 is the physical limit of this
representation (no finer level exists without splitting cuts), so Metal1 loss is NOT
segmentation-converged (segmentation convergence NOT DEMONSTRATED; SA-005 amendment). It is the value of the contact-resolved model, with each contact an ideal
patch and a uniform PSP channel per segment (m = 1/14).

Default: `'contacts'` in the API and the GUI (special value 0), because it is the only
level with no equipotential-constrained Metal1 region. A matching PSP total current at lower
k is not evidence of local accuracy.

## 4. Mesh convergence (s.7, Test H)

k = contacts, VDS = 100 mV, VGS = 1.2 V; h = 0.3 / 0.15 / 0.075 / 0.05 µm (25k → 316k triangles).

| Quantity | h 0.3 | 0.15 | 0.075 | 0.05 | last change | target |
|---|---|---|---|---|---|---|
| R_DS(on) [Ω] | 15.1379 | 15.1531 | 15.1580 | 15.1590 | 0.0065 % | 0.5 % |
| P Metal1 [µW] | 1.196 | 1.736 | 1.857 | 1.869 | 0.67 % | 2 % |
| P Metal2 [µW] | 33.489 | 33.567 | 33.644 | 33.671 | 0.08 % | 2 % |
| P vias [µW] | 29.813 | 29.756 | 29.738 | 29.734 | 0.013 % | 2 % |
| M1 drain stripe cut y = 2.85 [mA] | 0.75238 | 0.75161 | 0.75136 | 0.75131 | 0.007 % | 5 % |
| M2 drain bus cut x = 6.0 [mA] | 6.60593 | 6.59929 | 6.59717 | 6.59674 | 0.006 % | 5 % |
| M1 window y 2.76–2.94, mean \|K\| [mA/µm] | 2.074 | 2.754 | 2.901 | 2.906 | 0.18 % | 5 % |
| M1 window y 1.32–1.50 | 1.063 | 1.472 | 1.500 | 1.507 | 0.46 % | 5 % |
| M1 source window y 2.40–2.58 | 2.247 | 2.462 | 2.636 | 2.644 | 0.28 % | 5 % |
| M2 bus window x 6–8 | 2.811 | 2.808 | 2.807 | 2.807 | 0.006 % | 5 % |
| max via \|I\| [mA] | 0.2695 | 0.2722 | 0.2727 | 0.2727 | 0.02 % | 5 % |
| raw max \|K\| Metal1 [mA/µm] | 3.46 | 2.98 | 3.12 | 3.48 | 11.5 % | none (singular) |

Floors: 1 µW, 10 µA, 0.01 mA/µm. All targets are met between the final levels. Metal1 fixed
windows are 5–7 % between 0.15 and 0.075 µm (would fail at those levels); they need h ≤ 0.075 µm.
The raw element maxima of both metals sit in SINGULARITY_NEIGHBOURHOOD triangles (re-entrant bus
corners, ideal-patch corners) and do not converge; they are reported, not used for
claims. Line-integral vs consistent flux on Metal1 cuts: 44 % at h = 0.3, ≤ 0.6 % at
h ≤ 0.075 (discretisation error, separate from algebraic KCL). Global convergence of R
(0.1 % already at h = 0.3) does not imply local convergence.

Excluded from quantitative claims: raw pointwise maxima; Metal1 local quantities at k < 14 or
h > 0.075 µm; anything inside ideal patches (contacts, via landings, probe footprints);
contact-level currents.

## 5. EM screening (s.5)

`resistance/em_screening.py`, limits from the canonical profile (Spec Rev. 1.2 s.2.15):
A current_per_width (JMAX × drawn width, wide lines), B current_per_line (IMAX, narrow
lines: M1 0.16–0.36 µm, M2–5 0.20–0.30 µm), C current_per_cut (vias). Applicability text is
parsed literally; the published 11 years / 105 °C / < 0.01 % / DC conditions are carried in
every result. Cross-sections are generated automatically on identifiable straight pieces
(exact trapezoid decompositions, aspect ≥ 2, global 0.1 µm grid, kept only if the polygon
chord equals the piece width); other regions (bends, junctions, pads) are UNKNOWN. Cuts that
cross an ideal patch are UNRESOLVED. Overall status: FAIL / PASS (complete) /
INCOMPLETE_NO_FAILURE_FOUND (not a PASS) / UNKNOWN / NOT_APPLICABLE / ZERO_EXCITATION.
Contacts: NOT_MODELLED; an optional uniform-sharing approximation per ideal contact group is
labelled as such and never classified.

NG10 (h = 0.15, contacts):
- VDS 50 mV, VGS 1.0 V (I_D 2.60 mA): INCOMPLETE_NO_FAILURE_FOUND; max section utilisation
  0.83 (Metal1 stripes, IMAXM1), max via 0.27.
- VDS 100 mV, VGS 1.2 V (I_D 6.60 mA): FAIL. Metal1 drain/source stripes carry up to 0.758 mA at
  0.25 µm drawn width against IMAXM1 = 0.36 mA (utilisation 2.11); Metal2 buses carry 6.6 mA
  across 2.35 µm against 4.7 mA (JMAXM2, 1.40). Vias: max 0.68 (0.272 mA vs 0.4 mA), arrays of
  5 cuts with max/mean 1.026.

This is screening against reference limits for this test cell at these DC points, not a
reliability verdict.

## 6. Excitation and temperature (s.6)

Passive: the 1 V solution is labelled `normalised`; absolute maps and EM require a voltage or
current, applied by linear scaling (linear operator, fixed material values). MOSFET: every
operating point is a new coupled solve; linear scaling raises `NonlinearScalingError`.
Simulation temperature (PSP and optionally BEOL) is distinct from the EM reference (105 °C).
`MosSetup.beol_temperature_model`: `'reference'` (default, published 27 °C values, recorded) or
`'tc1'` (R_s(T) = R_s(27 °C)(1 + TC1 ΔT) within −40…125 °C, via resistances unchanged because
no coefficient is published). Test: at 105 °C the metal share rises by the TC1 factor
(Metal2 × 1.273), and R_DS(on) increases. No acceleration law or lifetime is applied.

## 7. Visualisation (s.8, s.9)

Dialog tab "Field analysis (SA-004)" (`ui/field_panel.py`): potential, voltage relative to a
named terminal, |K|, |J|, q, EM utilisation; viridis for magnitudes, centred diverging map
for signed quantities; deterministic bins (4–64) with a colour bar; automatic / user range /
locked range (one scale across simulations); clipped elements framed magenta and counted;
EM utilisation on a fixed 0–1 scale with over-limit elements filled magenta; grey hatched for
model-constrained or unknown; layer filter; sheet-current arrows on a fixed physical grid;
region averages (typed box or last ruler), cross-section along the last ruler with the EM
rule, point inspection, via list with per-cut inspection; raw and EM/bottleneck exports. Every
overlay is tied to the field id, GDS hash and dialog inputs; a stale overlay is refused.
Markers only: the layout is never modified.

Native 2.5D (`resistance/field_layout_export.py`): a separate analysis GDS (one layer per
metal × colour bin, unresolved and clipped layers, vias by utilisation) plus a `.lyd25` script
using the official `z(input(..), zstart:, zstop:, color:, name:)` DSL, executed through
`pya.Macro` and rendered by KLayout's 2.5D view (OpenGL confirmed: 98 distinct sampled
colours; screenshots 13–15). Elevations are the profile's DERIVED planar stack (cumulative
published target thicknesses), labelled as derived; none unresolved for M1/M2/Via1. Display
simplifications are recorded in the mapping: 0.01 nm display grid, optional clipping to
the view box. Test: exports with 8 and 32 bins leave the field data byte-identical; bin areas
sum to the mesh area. The 2.5D view extrudes 2-D sheet fields; it is not a volumetric solver.
Screenshot 15 uses a ×5 vertical display exaggeration, labelled.

## 8. Bottlenecks (s.11)

`resistance/bottlenecks.py`, five separate rankings, never one combined score:
power, P_k/I_D², EM utilisation, resolved region-averaged |K| on fixed 0.5 µm tiles, and via
overload. Region-averaged |K| excludes tiles touching an equipotential-constrained region
and marks singular neighbourhoods. NG10 at VDS 100 mV / VGS 1.2 V
(`evidence/bottlenecks_vds100m_vgs1p2.json`):
1. Power: the Metal2 drain bus (0.36 Ω equivalent, 24 % of interconnect loss) and source bus (0.35 Ω, 24 %).
2. EM: the Metal1 stripes just below the via rows (utilisation 2.1).
3. Highest resolved mean |K| (3.07 mA/µm): at the re-entrant bus-to-pad corners, marked singular neighbourhood.
4. Vias: all within the limit (max 0.68).

Dissipation (long buses) and current density (stripes, bus corners) are not co-located.

## 9. Reproducibility (s.12)

`runtime/psp_ngspice_runtime_manifest.json` (tracked) pins ngspice-47, the PSP103 OSDI, its
build (OpenVAF 23.5.0, flags, source hashes, PDK commit) and the runtime DLLs; licence notes
explain why no binary is committed. `docs/runtime/BOOTSTRAP.md` gives the operator steps;
`tools/runtime/verify_psp_runtime.py` returns AVAILABLE / UNAVAILABLE (exit 2). In the dedicated
acceptance run (`tools/sa004/acceptance.py`, `PEOC_REQUIRE_PSP=1`) a missing runtime or KLayout
fails the dependent tests with RUNTIME_UNAVAILABLE / KLAYOUT_UNAVAILABLE instead of skipping.

## 10. Limitations

- Contact/diffusion plane: ideal Contact patches, no contact resistance, no current split
  inside a contact; contact-level EM is NOT_MODELLED. Per-segment channel uniformity (m = 1/k)
  is a model approximation.
- Metal1 loss and local currents depend on the contact representation (§3); they are
  mesh-converged only at k = contacts and h ≤ 0.075 µm.
- Raw maxima at singular corners are not physical maxima; rounded-corner results are a
  geometric sensitivity case only (radius not from technology data).
- EM width rules are applied only on identified straight pieces; bends, junctions and pads
  are UNKNOWN. Non-standard via cut sizes are outside the published per-cut limit.
- BEOL temperature scaling is optional (TC1 only; via TC not published).
- Elevations for 2.5D are derived, not measured.
- The NG10 cell is a test structure; no silicon claim and no layout optimisation.
- ngspice KCL residual grows with port count and mesh (1.4e-7 at h = 0.05, limit 1e-6).

## Files

New: `resistance/field_analysis.py`, `em_screening.py`, `field_display.py`, `bottlenecks.py`,
`field_layout_export.py`, `ui/field_panel.py`, `tests/sa004_fixtures.py`,
`tests/test_sa004_fields.py`, `tests/test_sa004_mos.py`, `tools/sa004/*`, `tools/runtime/*`,
`runtime/`, `docs/runtime/BOOTSTRAP.md`.
Changed: `mos_coupled.py` (reduction audit), `mos_extraction.py` (field solution, contacts
segmentation default, BEOL temperature model), `probe_extraction.py` (field solution),
`physical_network.py` (domain/electrode records), `profiles/canonical.py` (EM limits, TC1,
elevations), `ui/probe_tool.py` (tabs, field analysis), `tests/sa003_fixtures.py`
(require-runtime mode).
Evidence: `docs/SA-004/evidence/` (JSON; raw element fields as `fields_raw_*.json.gz`; 2.5D layout/script/mapping),
`docs/SA-004/screenshots/` (18 images).
