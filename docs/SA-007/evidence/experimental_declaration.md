# SA-007 experimental declaration (committed before any new run)

Starting revision 4d60c3b (`sa006-implementation`); WP1 commit 1f14e1e. Every evidence file records the git revision, the
runtime fingerprints (ngspice, OSDI, PDK commit) where PSP is used, and its configuration. The physical values are those of
the canonical profile (`ihp_sg13g2_spec_rev1p2.json`):
- Metal1 0.110 Ω/sq;
- Metal2 0.088 Ω/sq;
- Via1 9.0 Ω per cut;
- official PSP103 through `sg13_lv_nmos`, `mos_tt`, 27 °C, unless stated.

**What is not compared.** Singular point peaks are not compared as mesh-independent quantities. Their raw values are
reported only.

**No retuning.** No tolerance is changed after a result is seen. A missed target is reported as missed, with its cause
isolated where possible.

## Test C: independent passive references (WP2A)

The independent implementation is `tools/sa007/fv_reference.py`.
- **Method:** vertex-centred finite volume on a uniform square grid, the 5-point stencil.
- **Assembly:** the conductance of an edge is (1/Rs) × (number of the two adjacent cells inside the conductor) / 2. The code
  shares no import with the FEM: numpy/scipy only.
- **Model:** the same model definition as the FEM.
  - Terminal footprints are equipotential node sets (the nodes in the closed footprint).
  - Each Via1 cut is a landing patch per layer (equipotential), joined by a lumped 9 Ω.
- **Accuracy:** extrapolated by Richardson from three grids, with the observed order reported.

FEM: the existing `extract_probe_resistance` (P1 triangles, `keep_fields=True`). Its cross-section is the consistent flux;
its region averages use exact clipping.

| case | geometry | reference | FEM mesh h [µm] | quantities | declared target |
|---|---|---|---|---|---|
| P1 | Metal1 rectangle 10 × 2 µm; A, B full-width end patches 0.5 µm | analytic Rs (L − 2e)/W | 0.5, 0.25, 0.1 | R | ≤ 0.5 % |
| P2 | Metal1 regular 256-gon disk, R_out = 10 µm; A = disk r ≤ 1 µm; B = ring 8 ≤ r ≤ 10 µm | analytic Rs ln(r2/r1)/(2π) (polygon bounds stated) | 0.4, 0.2, 0.1 | R; flux through the chord x = 3 µm, \|y\| ≤ 6 µm (exact fraction 2 atan(2)/(2π) of I); mean \|K\| and mean K over two convex wedge polygons (r 3–5 µm and 5–7 µm, 10°–40°), by an independent quadrature of I/(2πr) | R ≤ 0.5 %; flux and averages ≤ 5 % |
| P3 | Metal1 10 × 4 µm; A (0, 0.5)–(0.5, 1.5), B (9.5, 2.5)–(10, 3.5) (asymmetric constriction, singular patch corners) | FV h_fv 0.05 / 0.025 / 0.0125 µm, Richardson | 0.2, 0.1, 0.05 | R; flux x = 3 µm, y ∈ [0, 2]; mean \|K\| over [2, 4] × [1, 3] and [6, 8] × [0.5, 2.5] | R ≤ 0.5 %; flux and averages ≤ 5 % (absolute floor 1e-3 of I/W) |
| P4a | series Metal1 0–10, Metal2 9–25 µm, W 2 µm, full-width Via1 9–10 µm | analytic network | 0.5 | R | ≤ 1e-6 (exact for this model) |
| P4b | Metal1 and Metal2 strips 12 × 0.5 µm, 5 Via1 cuts 0.5 × 0.5 µm at x = 2 + 2i; A on Metal1 [0, 0.5], B on Metal2 [11.5, 12] | FV two-layer, h_fv 0.05 / 0.025 / 0.0125 | 0.25, 0.1, 0.05 | R; current of each via cut | R ≤ 0.5 %; via currents ≤ 5 % |

## Test D: independent coupled reference (WP2B)

**The equivalent network (stated).** Four PSP segments, each w = 2.5 µm, l = 0.13 µm, ng = 1, sg13_lv_nmos.
- Drain ladder: D_ext –R_d1– d1 –R_d2– d2 –R_d3– d3 –R_d4– d4, with R_d = (2, 4, 4, 4) Ω.
- Source ladder in the opposite direction (a Z-routing): S_ext –R_s1– s4 –R_s2– s3 –R_s3– s2 –R_s4– s1, with
  R_s = (2, 4, 4, 4) Ω.
- Segment k connects d_k and s_k. Gate and body are ideal (VG = 1.2 V, VB = 0 V).
- This tests the **coupling**, not geometry extraction.

**The three paths compared:**
- **Reference.** An independently written complete ngspice netlist: plain resistors and four `sg13_lv_nmos` instances, the
  same pinned ngspice and OSDI. It has its own driver and its own post-processing, with no project imports; options
  reltol 1e-10, abstol 1e-15, vntol 1e-12.
- **Coupled** (existing). `reduce_passive` onto the device pins and terminals, then `solve_operating_point`.
- **Partitioned** (existing). `FullOperator`, then `solve_partitioned`.

**Operating points:** fixed VDS of 0.05, 0.1 and 0.6 V; fixed ID of 0.5 and 1.0 mA; VGS 1.2 V; VBS 0. As a linear control,
the same network with each PSP replaced by a 100 Ω conductance is checked against the analytic nodal solution.

**Quantities:** terminal R = VDS/ID, the 8 internal node voltages, the 4 segment drain currents, the KCL and power balance.

**Declared tolerances** (all relative unless stated):

| check | tolerance | justification |
|---|---|---|
| reference: normalised KCL and power residual, own post-processing | ≤ 1e-6 | directive |
| linear control vs analytic | ≤ 1e-9 | exact linear algebra |
| coupled vs reference: R and segment currents | ≤ 1e-6 | the same simulator at reltol 1e-9 / 1e-10; the multiport is exact |
| coupled vs reference: node voltages | ≤ 1e-8 V absolute | the same simulator at reltol 1e-9 / 1e-10 |
| partitioned vs reference: R and segment currents | ≤ 1e-5 | isolated-evaluation reltol 1e-7 and Newton tol_rel 1e-8 |
| partitioned vs reference: node voltages | ≤ 1e-6 V absolute | as above |
| fixed-ID setpoint | ≤ 1e-9 | |

SA-005/006 partitioned-vs-coupled agreement is cited only as secondary evidence, not as independent validation.

## Test F: contact-segmentation study (WP3)

- **Layout:** `Examples/sa003_nmos/NMOS_NG10_W5_L013.gds` (10 fingers, W = 5 µm), with the gate and body markers as in
  SA-003/004.
- **Bias:** VGS 1.2 V, VDS 0.1 V (fixed voltage), mos_tt, 27 °C, partitioned backend.
- **Existing segmentation modes:** width_segments k = 1, 2, 4 and `contacts` (one segment per contact row, the finest the
  model supports), at h = 0.1 µm. `contacts` is also run at h = 0.075 µm, to separate the mesh effect from the segmentation
  effect.
- **Outputs:**
  - R_DS(on);
  - P_Metal1 and the other layer powers;
  - the segment-current spread;
  - Metal1 mean |K| over two fixed regions away from the contact patches;
  - the fraction of the Metal1 area that is ideal or equipotential.
- **Convergence rule (declared):** convergence is claimed only if the change of R and of P_Metal1 between the two finest
  segmentation levels is < 0.5 % and < 2 %, and decreases monotonically. Even then the claim concerns the model's
  segmentation, not the physical contact. Otherwise the verdict is NOT_DEMONSTRATED.

## Test E: physical validation audit (WP3)

This is an audit of the files only: the PDK measurement data at commit 5e6d592, the S540/S542 GDS metadata and the PSP
source. No meshing of the S540/S542 pads (3.4 M vias), no fitting, no new silicon comparison. A quantitative comparison is
made only if a dataset with a demonstrably compatible reference plane is found. Otherwise:
SILICON_VALIDATION_NOT_ESTABLISHED, plus a proposed Kelvin structure and protocol.

## Resource caps and stopping rules

- **Per case:** ≤ 4 GB peak RSS and ≤ 30 min wall time.
- **Total new computation:** ≤ 3 h.
- **One heavy job at a time.** No NG200 coupled or NG1000 runs.
- **Disk:** at least 10 GB free before each run. Regenerable scratch goes under `validation/sa007/` and is deleted after a
  successful evidence write; failure diagnostics are kept.
- **Stopping rule:** a case that exceeds its cap is stopped and reported as RESOURCE_LIMIT / NOT RUN. Its parameters are not
  changed to make it fit, except by a documented reduction of the refinement depth, which is then reported as such.
