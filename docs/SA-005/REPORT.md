# SA-005: Scalable power-transistor extraction and optimisation benchmark development

Start: `54afc65` (`sa004-implementation`). Result: tag `sa005-implementation` (commit ids in §12).
Directives: `docs/directives/SA-005.md`, interim `docs/directives/SA-005-interim.md`.
Scope: official-PCell benchmark family NG10…NG1000, full-pipeline profiling, mesher and electrical-architecture
scaling, fixed-current operation, physical scaling, optimisation baselines, PDK/model sensitivity. No optimiser,
no PSP refitting, no contact-level EM, no electrothermal simulation, no silicon claims.

Machine (all measurements): Windows 11, Intel 12th-gen (20 logical CPUs), 31.7 GB RAM, Python 3.13.2, NumPy 2.4.6,
SciPy 1.18.1, pinned ngspice-47 + PSP103 OSDI (PDK 5e6d592). Mesh h = 0.15 µm and contact-row segmentation
(14 PSP segments per finger) unless stated. Default operating point: VDS = 0.1 V, VGS = 1.2 V, VBS = 0, 27 °C, mos_tt.

## Verdicts

| Test | Verdict | Achieved (evidence in `docs/SA-005/evidence/`) |
|---|---|---|
| A Full regression | PASS | `tools/sa005/acceptance.py` (tests/ + Testing/, PEOC_REQUIRE_PSP=1, runtime AVAILABLE): 419 passed, 0 failed, 0 errors, 0 skipped, 0 deselected (+8 subtests), 26.5 min; `test_a_suite.json` |
| B Mesher equivalence | PASS | new mesher bit-identical to the frozen SA-004 triangulator on all fixtures and on all 15 PS_NG10 domains (nodes, triangles, assembled operator, R: zero difference); rectangle analytic R error ≤ 2e-13 (h 0.3/0.2/0.1); cross-sections and layer power therefore identical (difference 0). Solver differences are separated: Test C. `wp3_mesher_profile_*.json`, `tests/test_sa005_mesher.py` |
| C Accelerated backend equivalence | PASS | partitioned vs coupled reference, 3 geometries x 4 bias points: R ≤ 2.9e-7, I_D ≤ 2.9e-7, finger currents ≤ 3.9e-10, layer power ≤ 3.7e-9, region fields ≤ 1.7e-9, terminal voltages ≤ 2.4e-12 V; FD-step sweep stable; sparse condensation vs dense Schur ≤ 2.4e-14; §5, `test_c_g_backends_*.json`, `test_c_verification_*.json` |
| D Repeated cells | PASS | via-cell strip vs independent ladder ≤ 1e-9, currents non-uniform (spread > 50 %); PS_NG50 / PS_NG200 unit cells: currents differ (spread 0.74 % / 6.9 %), one lumped resistor per drawn cut (575/575, 2300/2300), interface KCL ≤ 5.7e-11 / 6.3e-11 |
| E Conservation | PASS | all nominal points: normalised KCL ≤ 3.1e-7, power balance ≤ 3.6e-9 (target 1e-6); node-local KCL ≤ 3e-14 A; independent field recovery ≤ 2.4e-14 V; sparse condensation vs unreduced port currents ≤ 2.4e-12 |
| F Scalability | PASS | NG50, NG200 and NG1000 complete end to end (semiconductor solve, field recovery, EM, export) within budget, on the coupled reference and the partitioned backend; dense backend refused above 1500 ports (controlled). §3 |
| G Bias control | PASS | fixed-current vs fixed-voltage: setpoint error ≤ 1e-10 (reported) and ≤ 1.4e-7 (independent sum of segment currents), VDS ≤ 2.6e-7 V; TARGET_UNREACHABLE and INVALID_TARGET_CURRENT diagnosed. §6 |
| H Physical scaling | PASS | R_dist vs R_ideal for all four sizes, decomposition identity residual ≤ 1.6e-6 Ω; trends explained by bus drops and current sharing. §7 |
| I Mesh / segmentation limits | PASS (mesh) | PS_NG50 h 0.3 → 0.0375 µm (210k → 5.9M triangles): last step R 0.009 %, layer power ≤ 0.78 %, sections ≤ 0.34 %, windows ≤ 0.33 %; raw maxima diverge (singular, flagged). Segmentation convergence remains NOT DEMONSTRATED (SA-004). §8 |
| J DRC/LVS and benchmark suitability | PASS | all six layouts device/routing-DRC clean (560 main + 31 antenna rules, 0 violations), LVS match; chip-level density excluded and listed; uniform/taper pairs MATCHED (XOR of every non-Metal3 layer empty, Metal3 area difference 0.0 µm²). `drc_lvs_*.json`, `test_j_benchmark_constraints.json` |
| K Robustness | PASS | MESH_RESOURCE_LIMIT, EXCESSIVE_PORTS (dense and global), INVALID_BACKEND, shorted ports refused, recovery-fallback recorded, TARGET_UNREACHABLE, INVALID_TARGET_CURRENT, NOT_CONVERGED (partitioned and coupled timeout), EM UNRESOLVED/UNKNOWN counted; repeated-cell transformations and surrogate domain: NOT APPLICABLE (neither implemented). §9 |
| L Optimisation readiness | PASS | primary benchmark PS_NG200 (uniform/taper pair): Metal3 taper at equal area changes R by −4.6 % and matched-current loss by −4.9 %, 50x the numerical uncertainty (0.09 %); research question defined; no optimiser claimed | §10 |

## 1. Benchmark family (WP1)

Generator `tools/sa005/make_benchmarks.py` → `Examples/sa005_benchmarks/` (byte-reproducible, see README there).
Arrays of the unmodified official `nmos` PCell (w = 50 µm, l = 0.13 µm, ng = 10: finger width 5 µm, inside the
≤ 10 µm per-finger PCell limit) on a 6.4 × 8.0 µm pitch; one official `ptap1` strip per row.

| Benchmark | cells | fingers | PSP segments | Activ [µm²] | footprint incl. pads [µm²] | Metal1 / Metal2 / Metal3 [µm²] | Via1 / Via2 |
|---|---|---:|---:|---:|---:|---|---|
| PS_NG10 | 1×1 | 10 | 140 | 27 | 880 | 19 / 229 / 281 | 55 / 50 |
| PS_NG50 | 5×1 | 50 | 700 | 135 | 1674 | 96 / 349 / 657 | 275 / 300 |
| PS_NG200 | 5×4 | 200 | 2800 | 540 | 2970 | 407 / 786 / 1314 | 1100 / 1200 |
| PS_NG1000 | 10×10 | 1000 | 14000 | 2700 | 8858 | 1992 / 3162 / 5115 | 5500 / 6000 |

Topology: Metal1 PCell stripes (widened to 0.25 µm) → Via1 columns → Metal2 row buses (source lower half, drain
upper half) → explicit Via2 arrays → interdigitated Metal3 comb → Metal3 source header (below) and drain header
(above) → fixed 10 × 10 µm pads (D/S Metal3, G/B Metal2). Gate and body are routed (Metal1 spines, Via1, Metal2
pads) so that LVS binds them; in the electrical model they remain ideal bias nodes (SA-003). Shared diffusion is
inside each PCell only (separate active regions between cells). Top metals were not used: Metal3 is the highest
level needed to collect this comb; the resulting Metal3-header limitation is itself a finding (§7) and the natural
target for SA-006.

DRC/LVS (pinned decks, flat): device/routing clean for every file; density/fill rules (AFil.g, GFil.g, Mn.j, TMn.c)
fail as for any isolated cell and are listed separately. These are isolated extraction test cells, not
fabrication-ready chips. LVS recognises one combined sg13_lv_nmos (e.g. W = 5000 µm for PS_NG1000) and matches the
reference .cdl.

## 2. Pipeline profile (WP2) and mesher (WP3)

### 2.1 Where the time went (SA-004 code, PS_NG10, h 0.15)
cProfile of `prepare()` on the unmodified `sa004-implementation` tree (git worktree) vs this tree, same GDS and
machine (`wp3_mesher_profile_sa004_before.json`, `_sa005_after.json`):

| | SA-004 | SA-005 |
|---|---:|---:|
| prepare total [s] | 131.8 | 8.2 |
| meshing (build_network) [s] | 128.4 | 5.2 |
| triangulation self time (Python loops: interior-grid "on contour" test over every constraint) [s] | 41.9 | 3.2 |
| scalar point_in_polygon (10.07 M calls: patch-to-node lookups, seeding, triangle filtering) [s] | 22.0 + callers 12.8 | vectorised |
| triangles / mesh nodes / matrix nnz | 247,146 / 124,504 / 64,286 | identical |

The bottleneck was Python-level loops (point generation tests and polygon queries), not Delaunay, geometry
booleans or the solve. The algorithm was kept; the loops were vectorised with identical decisions and insertion
order, hence bit-identical meshes (Test B). No external mesh dependency was added (none needed; no competing
backend). Controlled resources: `MeshBudget` (per-domain points, local-refinement points, network nodes estimated
before meshing) raises `MESH_RESOURCE_LIMIT` with the stage; per-layer mesh size control is available
(`mesh_size_by_layer`, not used for the reported results).

Recovery fallback (interim §2): the SA-004 algorithm refuses the PS_NG1000 drain-pad domain ("boundary segment below
coordinate precision") because the 8 µm footprint edge is sampled from both ends, giving two seeds 1e-12 µm apart
with different 12-decimal keys. Only for a refused domain the mesher retries with seeds closer than 1e-9 µm merged
into the earlier node. Instrumented on the minimal regression fixture (kept as
`test_k_near_duplicate_seed_fallback`): 2 merges, both a feature interior seed merged onto a footprint-contour node
(distance 9.9e-13 µm); domain-boundary points moved: 0. Domain boundary samples (every polygon and hole vertex)
are inserted first and can never move; footprint and via-landing contours are constraints that must survive as
mesh edges (checked: coverage to 1e-9, every constraint bounds the right number of triangles, all footprint
vertices are nodes). A probe extraction through the fallback resolves the footprint and agrees with a no-fallback
mesh within 0.5 % (`test_k_fallback_network_connectivity`). The fallback is recorded in the mesh provenance.

### 2.2 Every attempted profiling run (interim §3)
Budget per job: process-tree memory 24 GB, wall time as listed; peak = sum of RSS of the worker and all ngspice
children, sampled every 0.5 s (`profile_*.json`).

| benchmark | backend | status | stage | wall [s] | peak RSS [GB] | triangles | mesh nodes | DOFs | ports | nnz K | reduced operator | SPICE passive elements | mesh [s] | reduction [s] | solve [s] | ngspice [s] | field+EM [s] | export [s] | R_DS(on) [ohm] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PS_NG10 | dense (budget 1200 s, 24 GB) | COMPLETED / OK | done | 57 | 1.02 | 247,146 | 124,504 | 9,740 | 156 | 64,286 | 156^2 dense, 1681 nz pairs | 1,681 | 4.9 | 0.5 | 1 | 0.5 | 0.7 | 45.5 | 15.500202 |
| PS_NG10 | sparse (budget 1200 s, 24 GB) | COMPLETED / OK | done | 57 | 1.02 | 247,146 | 124,504 | 9,740 | 156 | 64,286 | 4280 nodes, nnz 42276 | 18,998 | 4.5 | 0.7 | 1.5 | 1 | 0.7 | 45.6 | 15.500202 |
| PS_NG10 | partitioned (budget 1200 s, 24 GB) | COMPLETED / OK | done | 57 | 1 | 247,146 | 124,504 | 9,740 | 156 | 64,286 | none | - | 4.4 | 0.2 | 3.3 | - | 0.7 | 44.1 | 15.500201 |
| PS_NG50 | dense (budget 1800 s, 24 GB) | COMPLETED / OK | done | 63 | 0.86 | 439,756 | 223,422 | 37,816 | 772 | 249,826 | 772^2 dense, 23655 nz pairs | 23,655 | 12.3 | 5.6 | 3.2 | 2.1 | 2.9 | 34.5 | 3.340716 |
| PS_NG50 | sparse (budget 1800 s, 24 GB) | COMPLETED / OK | done | 69 | 0.54 | 439,756 | 223,422 | 37,816 | 772 | 249,826 | 21292 nodes, nnz 164350 | 71,529 | 12.9 | 2.5 | 10.2 | 9.1 | 3.4 | 34.8 | 3.340716 |
| PS_NG50 | partitioned (budget 1800 s, 24 GB) | COMPLETED / OK | done | 62 | 0.53 | 439,756 | 223,422 | 37,816 | 772 | 249,826 | none | - | 12.4 | 0.4 | 7.7 | - | 3.4 | 33.8 | 3.340716 |
| PS_NG200 | dense (budget 2400 s, 24 GB) | COMPLETED / EXCESSIVE_PORTS | done | 46 | 0.53 | - | - | - | - | - | - | - | 36.2 | - | - | - | 0 | 0 | - |
| PS_NG200 | dense_forced (budget 3600 s, 24 GB) | COMPLETED / OK | done | 408 | 9.92 | 1,083,416 | 554,300 | 106,860 | 3,082 | 695,080 | 3082^2 dense, 323370 nz pairs | 323,370 | 38.5 | 71.2 | 273.6 | 267.8 | 14.9 | 0 | 1.136925 |
| PS_NG200 | sparse (budget 3600 s, 24 GB) | COMPLETED / OK | done | 216 | 1.16 | 1,083,416 | 554,300 | 106,860 | 3,082 | 695,080 | 41919 nodes, nnz 449261 | 203,671 | 35.8 | 7.1 | 70.4 | 67.3 | 14.2 | 80 | 1.136925 |
| PS_NG200 | partitioned (budget 3600 s, 24 GB) | COMPLETED / OK | done | 160 | 1.15 | 1,083,416 | 554,300 | 106,860 | 3,082 | 695,080 | none | - | 36.3 | 1 | 16.1 | - | 14.1 | 83.9 | 1.136925 |
| PS_NG1000 | sparse (budget 3600 s, 24 GB) | COMPLETED / OK | done | 2539 | 4.57 | 4,535,822 | 2,328,792 | 482,762 | 15,402 | 3,121,606 | 161321 nodes, nnz 2018415 | 928,547 | 194.4 | 38.3 | 1763.4 | 1748.5 | 73.4 | 369.7 | 0.683265 |
| PS_NG1000 | partitioned (budget 14400 s, 24 GB) | COMPLETED / OK | done | 935 | 5.48 | 4,535,822 | 2,328,792 | 482,762 | 15,402 | 3,121,606 | none | - | 206.9 | 5.2 | 161 | - | 71.3 | 370.9 | 0.683265 |

Status meanings: COMPLETED/OK = full end-to-end run (prepare, PSP solve, field recovery, EM screening, raw export
and analysis-layout export). PS_NG200 dense: **refused** by the controlled port limit (3082 > 1500 ports,
EXCESSIVE_PORTS after meshing, 46 s); it is not a successful run. The earlier development log entry "NG200 dense
NOT_CONVERGED" was a run with the limit disabled whose ngspice call hit the 300 s timeout (prepare 147 s, dense Schur
91 s, peak 9.8 GB): also not successful. A separate dense run with the limit raised to 4000 ports (`profile_PS_NG200_h0.15_dense_forced.json`, budget 3600 s / 24 GB, raw/analysis export skipped) COMPLETED: 408 s, peak 9.9 GB, dense Schur 71 s, ngspice 268 s, measured recovery matrix 2.38 GiB, R_DS(on) 1.1369253805 Ω (sparse coupled 1.1369253804 Ω).

Stage costs (measured): PS_NG1000 partitioned: LVS 61 s, connectivity 35 s, meshing 207 s (triangulation 174 s),
assembly 4 s, partitioned solve 161 s (PSP evaluations 126 s, sparse LU 24 s), field post-processing + EM 71 s,
raw export (npz) 18 s, KLayout analysis-layout export 352 s, peak 5.5 GB. Coupled reference on the same case:
ngspice 1749 s of a 2539 s job.

Dense-backend memory (extrapolated, not measured): the SA-003 recovery matrix X = K_II⁻¹K_IR is dense
n_interior × n_ports: 229 MB for PS_NG50 (measured), 106,860 × 3,082 × 8 B ≈ 2.6 GB for PS_NG200 and
482,762 × 15,402 × 8 B ≈ 59 GB for PS_NG1000; the latter exceeds the machine. The dense Schur stores n² entries
but is block-sparse (23,655 nonzero pairs of 297,606 for PS_NG50: Via1 landings coincide with Contact landings, so
each Metal1 stripe reaches Metal2 only through port nodes).

## 3. Electrical architecture (WP4)

Three backends, selectable (`MosSetup.backend`), all with the unmodified PSP and the identical verification
(`_postprocess`: node KCL with the PSP pin currents, recovered-field KCL on the original matrix, power balance):

1. **dense** (SA-003 reference): global Schur onto the ports, dense multiport in ngspice. Kept for small/medium cases;
   refused above `max_dense_ports` = 1500.
2. **sparse** (option C, `sparse_reduction.py`): exact multilevel static condensation. Each level eliminates an
   independent set of low-degree interior nodes (K_EE diagonal ⇒ exact Schur, nothing dropped, signed couplings
   kept); the retained nodes keep sparse geometric connectivity; coupled ngspice. Verified against the unreduced
   operator with a separate factorisation (port currents ≤ 2.4e-12, energy ≤ 4.6e-16) and against the dense Schur
   (≤ 2.4e-14). Diagonal policy audited per row (≤ 1.2e-12 of the cancellation scale).
3. **partitioned** (option B with the reference model, `partitioned_newton.py`): Newton on the ORIGINAL FEM operator
   (no reduction); each PSP segment is evaluated by the pinned ngspice as an isolated, voltage-driven instance of
   the official wrapper (parallel chunks); Jacobian = K + 2×2 forward-difference conductance stamps. Not a surrogate:
   every current is a PSP evaluation. Interim §1 confirmations: the final residual uses the PSP terminal currents of
   a fresh evaluation at the converged voltages (no linearised currents); tolerances §5.

Why ngspice limits the coupled path (measured): for PS_NG200 (72,726 equations) ngspice's default Sparse 1.3
spent 58.6 s of 71.6 s in Markowitz reordering; KLU did not finish within 10 min on the same circuit; per-value
`print` of 11,200 PSP opvars took ~200 s (replaced by one `show` table, 6 significant digits, used only for the
on-state/saturation classification). Isolated PSP evaluation at RELTOL ≤ 1e-8 falls back to gmin/source stepping
(2171 iterations for 2800 devices); at 1e-7 it converges directly (4 iterations). Repeated-cell matrix reuse was not
implemented: every cell is assembled explicitly, so no periodicity or equal-current assumption exists.

`backend='auto'`: dense ≤ 1500 ports, sparse ≤ 6000, partitioned above.

## 4. Test E: conservation (all solved points)
Normalised current imbalance (max of node KCL, interior KCL, reduced-vs-original port currents, terminal sum, over
the largest terminal current): PS_NG10…NG1000 nominal ≤ 3.1e-7; power balance ≤ 3.6e-9. The value ~1e-7 is set by a
different term per backend, both ≈ 1.7e-10 A on PS_NG10 h 0.3: dense = reduced-vs-original port currents of the
Schur path; partitioned = pin-current closure of the isolated PSP evaluations at RELTOL 1e-7. Node-local KCL is
≤ 3e-14 A on every backend (local conservation, not only aggregate). Independent field recovery (separate SuperLU
COLAMD of K_II): ≤ 2.4e-14 V.

## 5. Test C: partitioned vs coupled reference (interim §1)
Reference: dense coupled (PS_NG10, PS_NG50), sparse coupled (PS_NG200). Four independent bias points
(VDS/VGS = 0.1/1.2, 0.05/1.0, 0.3/0.9, 0.02/1.2), h 0.15. Floors: 1 µW (power), 1 nA (finger current), 0.01 mA/µm
(fields).

| benchmark | VDS/VGS | R_ref [Ω] | R err | I_D err | max finger-current err | max layer-power err | via-power err | max region ⟨\|K\|⟩ err |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| PS_NG10 | 0.1/1.2 | 15.500202 | 1.1e-07 | 1.1e-07 | 1.4e-11 | 2e-10 | 1.2e-10 | n/a (NG10: no fixed windows) |
| PS_NG10 | 0.05/1.0 | 19.564181 | 1.3e-07 | 1.3e-07 | 2.1e-11 | 1.7e-10 | 1.7e-10 | n/a (NG10: no fixed windows) |
| PS_NG10 | 0.3/0.9 | 42.757093 | 2.9e-07 | 2.9e-07 | 4.4e-11 | 6.7e-10 | 4.4e-10 | n/a (NG10: no fixed windows) |
| PS_NG10 | 0.02/1.2 | 14.462571 | 1e-07 | 1e-07 | 3.9e-10 | 3.7e-09 | 5e-09 | n/a (NG10: no fixed windows) |
| PS_NG50 | 0.1/1.2 | 3.340716 | 2.7e-08 | 2.7e-08 | 3.6e-11 | 2e-10 | 1.6e-10 | 2.9e-10 |
| PS_NG50 | 0.05/1.0 | 4.158564 | 3.3e-08 | 3.3e-08 | 4.6e-11 | 2.9e-10 | 2.3e-10 | 3.6e-10 |
| PS_NG50 | 0.3/0.9 | 8.791758 | 7e-08 | 7e-08 | 8.7e-11 | 7.6e-10 | 6.2e-10 | 8.6e-10 |
| PS_NG50 | 0.02/1.2 | 3.140979 | 2.5e-08 | 2.5e-08 | 3.4e-11 | 1.3e-10 | 1.5e-10 | 2.7e-10 |
| PS_NG200 | 0.1/1.2 | 1.136925 | 1e-08 | 1e-08 | 7.5e-11 | 1.9e-10 | 5.3e-11 | 5.7e-10 |
| PS_NG200 | 0.05/1.0 | 1.344886 | 1.2e-08 | 1.2e-08 | 1.2e-10 | 3.7e-10 | 2e-10 | 7.6e-10 |
| PS_NG200 | 0.3/0.9 | 2.492872 | 2.2e-08 | 2.2e-08 | 1.9e-10 | 1.1e-09 | 6.7e-10 | 1.7e-09 |
| PS_NG200 | 0.02/1.2 | 1.092602 | 9.7e-09 | 9.7e-09 | 1e-10 | 1.7e-10 | 1.2e-10 | 6.1e-10 |

Targets: R, I_D < 0.5 %; finger currents < 1 %; layer power < 2 %; region fields < 5 %. Reference backend: dense (NG10, NG50), sparse coupled (NG200).

Local terminal-voltage error (every segment's D and S pin, vs coupled, PS_NG10 / PS_NG50): ≤ 1.1e-12 V / 2.4e-12 V;
local VDS ≤ 2.4e-12 V; segment drain currents ≤ 1.7e-10 relative.

Finite-difference Jacobian (perturbation δV on the D and S pins; default 1e-5 V) — sweep δV = 1e-4, 1e-5, 1e-6, 1e-7 V:
always 3 Newton iterations, R changes ≤ 2.3e-11 (PS_NG10) and ≤ 9e-11 (PS_NG50) relative between δV values, terminal voltages ≤ 2.4e-12 V, KCL unchanged; the Jacobian only affects the path,
not the converged point. Tolerances: coupled reference RELTOL 1e-9, ABSTOL 1e-15 A, VNTOL 1e-12 V; isolated PSP
evaluation RELTOL 1e-7, ABSTOL 1e-15, VNTOL 1e-12; Newton stop: residual < 1e-8 of the largest current and step
< 1e-7 V, step limit 0.2 V. All targets of Test C are met by 5–7 orders of magnitude in the tested domain; no
domain failing a target was found.

## 6. Fixed-current operation (WP5, Test G)
`solve_fixed_current(I_D, VGS, VBS)`: an ideal current source drives the external drain (0 V sense source), ngspice
(or the partitioned Newton with the drain row free) solves VDS; no rescaling. Reachability: one fixed-voltage solve
at the domain edge VDS = 1.2 V (nominal thin-oxide supply, SG13G2 spec Rev 1.2 §1 and A.b1; I_D(VDS) increases at
fixed VGS); a larger target returns TARGET_UNREACHABLE without being solved (separate from NOT_CONVERGED).
Supported domain: external VDS (0, 1.2] V, VGS (0, 1.2] V, VBS [−1.2, 0] V, −40…125 °C; local segment biases are
always inside: VDS_local ∈ [0, VDS,ext], VGS_local ≤ VGS,ext.

Matched points (fixed-voltage solve → its I_D → fixed-current solve), PS_NG10/NG50/NG200, both backends:
| benchmark | backend | VGS | matched VDS [V] | status | VDS error [V] | setpoint error | R(fixed I)/R(fixed V) − 1 |
|---|---|---|---|---|---:|---:|---:|
| PS_NG10 | reference | 1.2 | 0.1 | OK | 1.4e-13 | 0 | 1.4e-12 |
| PS_NG10 | partitioned | 1.2 | 0.1 | OK | -1.4e-08 | 2.9e-13 | 1.4e-07 |
| PS_NG10 | reference | 1.0 | 0.05 | OK | 1e-13 | 0 | 2e-12 |
| PS_NG10 | partitioned | 1.0 | 0.05 | OK | -2.3e-08 | 2.8e-11 | 4.6e-07 |
| PS_NG10 | reference | 0.9 | 0.3 | OK | 9.8e-12 | 0 | 3.3e-11 |
| PS_NG10 | partitioned | 0.9 | 0.3 | OK | -2.6e-07 | 9.7e-11 | 8.8e-07 |
| PS_NG50 | reference | 1.2 | 0.1 | OK | -4.7e-13 | 0 | 4.7e-12 |
| PS_NG50 | partitioned | 1.2 | 0.1 | OK | -5e-09 | 2.1e-12 | 5e-08 |
| PS_NG50 | reference | 1.0 | 0.05 | OK | -2.1e-13 | 0 | 4.3e-12 |
| PS_NG50 | partitioned | 1.0 | 0.05 | OK | -1.3e-08 | 5.1e-12 | 2.7e-07 |
| PS_NG50 | reference | 0.9 | 0.3 | OK | -1.9e-11 | 2e-16 | 6.5e-11 |
| PS_NG50 | partitioned | 0.9 | 0.3 | OK | -6.1e-08 | 5.2e-12 | 2e-07 |
| PS_NG200 | reference | 1.2 | 0.1 | OK | 1.2e-13 | 0 | 1.2e-12 |
| PS_NG200 | partitioned | 1.2 | 0.1 | OK | -1.6e-09 | 1.2e-12 | 1.6e-08 |
| PS_NG200 | reference | 1.0 | 0.05 | OK | 6e-13 | 0 | 1.2e-11 |
| PS_NG200 | partitioned | 1.0 | 0.05 | OK | -3.8e-09 | 4.4e-12 | 7.7e-08 |
| PS_NG200 | reference | 0.9 | 0.3 | OK | 1.6e-11 | 0 | 5.4e-11 |
| PS_NG200 | partitioned | 0.9 | 0.3 | OK | -1.7e-08 | 4.6e-12 | 5.8e-08 |

Independent setpoint check (sum of all segment drain-side pin currents vs target, interim §5): coupled ≤ 2.6e-12,
partitioned ≤ 1.4e-7 (the gate + body currents, 1.4–6.7 nA, close the difference). Diagnostics: 1.5 × I(VDS = 1.2 V)
→ TARGET_UNREACHABLE; 0, negative, NaN, ∞ → INVALID_TARGET_CURRENT.

## 7. Physical scaling (WP6, Test H)
Identical conditions for every size: fixed voltage VDS 0.1 V, VGS 1.2 V; matched current 0.6 mA per physical finger,
VGS 1.2 V; partitioned backend, h 0.15, contacts segmentation, 27 °C, mos_tt. R_ideal: all 14 × N segment instances at
the external bias (identical instances grouped with m = count × m_segment, coupled ngspice RELTOL 1e-9).

| quantity | PS_NG10 | PS_NG50 | PS_NG200 | PS_NG1000 |
|---|---:|---:|---:|---:|
| R_dist [Ω] (0.1 V / 1.2 V) | 15.50020 | 3.34072 | 1.13693 | 0.68327 |
| R_ideal equipotential PSP [Ω] | 13.72857 | 2.74571 | 0.68643 | 0.13729 |
| R_excess = R_dist − R_ideal [Ω] | 1.77163 | 0.59500 | 0.45050 | 0.54598 |
| R_eq,BEOL = R_eq,metals + R_eq,vias [Ω] | 1.85418 | 0.61964 | 0.46227 | 0.54568 |
|   of which Metal1 / Metal2 / Metal3 / vias [Ω] | 0.0399 / 0.0307 / 0.3799 / 1.4038 | 0.0080 / 0.0319 / 0.3105 / 0.2692 | 0.0020 / 0.0196 / 0.3649 / 0.0757 | 0.0004 / 0.0500 / 0.4658 / 0.0294 |
| device operating-point shift R_eq,dev − R_ideal [Ω] | -0.0825 | -0.0246 | -0.0118 | +0.0003 |
| width-normalised R_dist × W [Ω·mm] | 0.7750 | 0.8352 | 1.1369 | 3.4163 |
| R_ideal × W [Ω·mm] | 0.6864 | 0.6864 | 0.6864 | 0.6864 |
| R_dist × Activ [Ω·µm²] | 418.5 | 451.0 | 613.9 | 1844.8 |
| R_dist × array footprint [Ω·µm²] | 418.5 | 517.8 | 1022.1 | 3314.5 |
| R_dist × cell footprint incl. pads [Ω·µm²] | 13646 | 5592 | 3377 | 6052 |
| segment VDS min / mean / max [mV] | 87.7/88.0/89.1 | 80.9/81.4/82.7 | 57.8/59.3/63.0 | 16.7/19.6/33.0 |
| segment VGS min / max [V] | 1.1936/1.1953 | 1.1890/1.1936 | 1.1759/1.1869 | 1.1523/1.1805 |
| max drain-side drop / source-side rise [mV] | 6.4/6.4 | 11.0/11.0 | 24.2/24.1 | 48.0/47.7 |
| finger current spread (max−min)/mean, cv | 1.5 %, 0.56 % | 2.4 %, 0.61 % | 9.0 %, 2.04 % | 84.5 %, 17.21 % |
| max resolved EM utilisation @0.1 V (layer) | Metal1 2.06 | Metal3 2.04 | Metal3 6.34 | Metal3 9.97 |
| EM items FAIL / PASS / UNRESOLVED @0.1 V | 187/263/316 | 799/1652/1618 | 2607/6633/6524 | 1381/24163/12576 |
| matched current I_D = 0.6 mA × fingers [A] | 0.0060 | 0.0300 | 0.1200 | 0.6000 |
| external VDS at matched current [V] | 0.0923 | 0.1002 | 0.1399 | 0.4483 |
| P_total / P_ideal at matched current [mW] | 0.554/0.482 | 3.007/2.412 | 16.784/9.648 | 268.979/48.240 |
| BEOL fraction of the loss at matched current | 12.1 % | 18.5 % | 39.7 % | 73.4 % |
| max resolved EM utilisation @ matched current (layer) | Metal1 1.91 | Metal3 2.04 | Metal3 8.65 | Metal3 40.85 |
| identity residual [Ω] | 1.6e-06 | 8.9e-08 | 1.2e-08 | 2.5e-09 |

Areas: Activ = NMOS Activ of the PCells (no tap); array footprint = active rows only; cell footprint = bounding box including the four 10 µm pads; metal per layer in §1. W = total channel width.

Decomposition (fixed voltage): R_excess = R_dist − R_ideal is reported separately from R_eq,BEOL = (P_metals +
P_vias)/I_D² and from the device operating-point shift R_eq,devices − R_ideal (identity R_dist = R_eq,metals +
R_eq,vias + R_eq,devices − (V_G I_G + V_B I_B)/I_D², residual ≤ 1.6e-6 Ω). Excess resistance is not BEOL dissipation:
e.g. PS_NG10 R_excess 1.772 Ω vs R_eq,BEOL 1.854 Ω (the devices run at 88 mV and carry less current than at
100 mV: shift −0.083 Ω).

Explanation of the trend: R_ideal scales exactly as 1/N (R_ideal × Activ = 370.67 Ω µm² for all sizes), so the
intrinsic device is unchanged. The fixed Metal3 header cross-section (5 µm) and the longer collection paths do not
scale: the drain-side and source-side drops grow from 6.4/6.4 mV (NG10) to 48/48 mV (NG1000) of the 100 mV, the local
segment VDS falls from 88 mV to 17–33 mV, finger-current spread grows from 1.5 % to 84 % and R_dist × Activ grows
from 418 to 1845 Ω µm². Metal3 dominates the BEOL contribution from NG50 on (0.47 of 0.55 Ω for NG1000), vias dominate
NG10. The benchmark family therefore exhibits a genuine metallisation scaling limitation; it was not forced: the
layouts use DRC-minimum-spacing comb stripes over the whole array and the same pads for every size.

EM section pitch: 0.1 µm for NG10–NG200, 0.25 µm for NG1000 (cost), so the EM item counts are not comparable between sizes; the maxima are. EM (published limits, 11 years at 105 °C, NOT a lifetime statement): at the matched current every size FAILS. PS_NG1000
utilisation 10.0 at fixed voltage comes from a resolved, applicable check: identified straight cross-sections of
Metal3 source stripe 0 (2.77 µm wide, x 0…2.77 µm, y −0.4…−0.9 µm just below the array, no flag, rule JMAXM3
2 mA/µm × 2.77 µm = 5.54 mA) carrying 55.2 mA: the stripe next to the source pad collects 3.8× the mean stripe
current because the narrow header makes the near-pad stripes the low-resistance path (current redistributes
through the Metal2 row buses). Contact level: NOT_MODELLED; unresolved items are counted (UNRESOLVED), never PASS.

## 8. Mesh refinement on a larger benchmark (Test I)
PS_NG50, contact-row segmentation (reference representation), partitioned backend, VDS 0.1 / VGS 1.2
(`test_i_mesh_PS_NG50.json`, `_fine.json`; h 0.05/0.0375 with the local-refinement budget raised to 2 M points,
recorded; the default 200k budget refused h 0.05 with MESH_RESOURCE_LIMIT inside the 8 µm pad footprint).

| quantity | h 0.3 | 0.15 | 0.075 | 0.05 | 0.0375 | last step | target |
|---|---|---|---|---|---|---|---|
| triangles | 210k | 440k | 1.55M | 3.27M | 5.87M | | |
| R_DS(on) [Ω] | 3.33562 | 3.34072 | 3.34283 | 3.34335 | 3.34366 | 0.0094 % | 0.5 % |
| P Metal1 [µW] | 4.93 | 7.15 | 7.64 | 7.69 | 7.75 | 0.78 % | 2 % |
| P Metal2 [µW] | 28.31 | 28.61 | 28.85 | 28.92 | 28.96 | 0.12 % | 2 % |
| P Metal3 [µW] | 276.64 | 278.22 | 279.28 | 279.62 | 279.79 | 0.062 % | 2 % |
| P vias [µW] | 242.30 | 241.24 | 240.70 | 240.54 | 240.46 | 0.034 % | 2 % |
| M3 drain header cut [mA] | 8.967 | 9.023 | 9.065 | 9.080 | 9.087 | 0.075 % | 5 % |
| M3 drain stripe 5 cut [mA] | 4.973 | 4.969 | 4.969 | 4.969 | 4.969 | 0.005 % | 5 % |
| M2 drain bus cut x 6.2 (singular nbh.) [mA] | 1.498 | 1.454 | 1.423 | 1.414 | 1.409 | 0.34 % | 5 % |
| M3 header window ⟨\|K\|⟩ [mA/µm] | 1.884 | 1.897 | 1.906 | 1.909 | 1.911 | 0.08 % | 5 % |
| M1 drain stripe window [mA/µm] | 1.880 | 2.494 | 2.627 | 2.631 | 2.637 | 0.24 % | 5 % |
| max via \|I\| [mA] | 0.3430 | 0.3420 | 0.3415 | 0.3413 | 0.3412 | 0.03 % | 5 % |
| raw max \|K\| Metal3 [mA/µm] | 12.5 | 17.5 | 19.6 | 22.5 | 27.5 | 22 % | none (singular, flagged) |

All SA-004 targets are met between the final levels. The production level h 0.15 has quantified errors against
h 0.0375: R −0.09 %, Metal3 power −0.56 %, Metal2 −1.2 %, Metal1 power −7.8 % and the Metal1 window −5.4 %
(Metal1 local quantities need h ≤ 0.075 µm, as in SA-004). Semiconductor segmentation convergence: NOT DEMONSTRATED
(unchanged from SA-004); no coarser semiconductor or interface representation is used anywhere in SA-005.

## 9. Robustness (Test K)
`tests/test_sa005_mesher.py`, `test_sa005_sparse.py`, `test_sa005_mos.py`: tiny MeshBudget → MESH_RESOURCE_LIMIT
(stage interior_grid / network_estimate); retained ports above `max_ports` or dense above `max_dense_ports` →
EXCESSIVE_PORTS; unknown backend → INVALID_BACKEND; two ports on one node → refused as a short ("singular
interface"); refused mesh recovery → recorded fallback, otherwise GEOMETRY_OR_SOLVER_ERROR; invalid / unreachable
targets; partitioned Newton without convergence and coupled ngspice timeout → NOT_CONVERGED with R = None; EM rows
without applicable rule or crossing ideal patches → UNKNOWN / UNRESOLVED (counted in every report). Repeated-cell
transformations and surrogate domains: NOT APPLICABLE (not implemented, so no such input can be accepted).

## 10. Optimisation benchmarks (WP7, Test L)
### PS_NG50 (uniform) vs PS_NG50_TAPER (taper)

| | uniform | taper |
|---|---:|---:|
| Metal3 area (modified layer) [µm²] | 656.59 | 656.59 |
| Metal1 / Metal2 area [µm²] | 96.3 / 349.1 | 96.3 / 349.1 |
| drain / source header area [µm²] | 155.00 / 155.00 | 155.00 / 155.00 |
| Via1 / Via2 cuts | 275 / 300 | 275 / 300 |
| R_DS(on) @0.1/1.2 V [Ω] | 3.34072 | 3.28227 |
| R_eq Metal3 / Metal2 / Metal1 [Ω] | 0.3105 / 0.0319 / 0.0080 | 0.2589 / 0.0274 / 0.0080 |
| R_eq vias [Ω] | 0.269233 | 0.265132 |
| matched current [A] | 0.03 | 0.03 |
| VDS at matched current [V] | 0.100244 | 0.0983103 |
| P_total at matched current [mW] | 3.00733 | 2.94932 |
| P_Metal3 at matched current [mW] | 0.279456 | 0.23299 |
| max resolved EM utilisation by layer @ matched current | Metal1 1.92, Metal2 1.61, Metal3 2.04, Via1 0.62, Via2 0.86 | Metal1 1.92, Metal2 1.48, Metal3 0.00, Via1 0.62, Via2 0.78 |
| EM items FAIL / PASS / UNRESOLVED | 799/1652/1618 | 590/1578/1614 |

Constraints: non-Metal3 layers identical (flat XOR empty): True; labels/pads/markers identical: True; via arrays identical: True; Metal3 area difference 0.0 µm² (tolerance 0.0040 µm², 5 nm grid); Activ 50 identical fingers, same placement; DRC device/routing clean and LVS match (`drc_lvs_PS_NG50.json`, `drc_lvs_PS_NG50_TAPER.json`).

### PS_NG200 (uniform) vs PS_NG200_TAPER (taper)

| | uniform | taper |
|---|---:|---:|
| Metal3 area (modified layer) [µm²] | 1314.19 | 1314.19 |
| Metal1 / Metal2 area [µm²] | 407.3 / 785.5 | 407.3 / 785.5 |
| drain / source header area [µm²] | 155.00 / 155.00 | 155.00 / 155.00 |
| Via1 / Via2 cuts | 1100 / 1200 | 1100 / 1200 |
| R_DS(on) @0.1/1.2 V [Ω] | 1.13693 | 1.08455 |
| R_eq Metal3 / Metal2 / Metal1 [Ω] | 0.3649 / 0.0196 / 0.0020 | 0.3183 / 0.0164 / 0.0020 |
| R_eq vias [Ω] | 0.0757065 | 0.0725415 |
| matched current [A] | 0.12 | 0.12 |
| VDS at matched current [V] | 0.139864 | 0.13301 |
| P_total at matched current [mW] | 16.7837 | 15.9613 |
| P_Metal3 at matched current [mW] | 5.25539 | 4.58366 |
| max resolved EM utilisation by layer @ matched current | Metal1 2.02, Metal2 3.32, Metal3 8.65, Via1 0.65, Via2 1.70 | Metal1 2.01, Metal2 2.98, Metal3 7.78, Via1 0.65, Via2 1.48 |
| EM items FAIL / PASS / UNRESOLVED | 3644/5596/6524 | 3304/5690/6524 |

Constraints: non-Metal3 layers identical (flat XOR empty): True; labels/pads/markers identical: True; via arrays identical: True; Metal3 area difference 0.0 µm² (tolerance 0.0040 µm², 5 nm grid); Activ 200 identical fingers, same placement; DRC device/routing clean and LVS match (`drc_lvs_PS_NG200.json`, `drc_lvs_PS_NG200_TAPER.json`).



Interpretation. The taper redistributes Metal3 from the far ends of the two headers to the pad ends (linear staircase
1 → 9 µm, midpoint values, equal area to 0.0 µm²); every other layer, the vias, pads and devices are identical, so
the differences are pure bus-shape effects. Numerical uncertainty at the production mesh (h 0.15, §8): R −0.09 %,
Metal3 power −0.56 %, Metal2 −1.2 %.

* PS_NG200: R_DS(on) −4.6 %, matched-current loss −4.9 %, Metal3 loss −12.8 %, Metal2 loss also falls (current
  redistributes between stripes), finger-current spread 9.0 % → 8.4 %. The Metal3 shape addresses a physically
  meaningful bottleneck: Metal3 is 79 % of R_eq,BEOL and the excess resistance is 40 % of R_DS(on). The worst
  resolved EM item stays the Metal3 source stripe next to the pad (8.65 → 7.78) and the near-pad Via2 arrays
  (1.70 → 1.48): the taper helps but does not remove the EM failure, which is set by the comb stripes, not the headers.
* PS_NG50: R −1.7 %, loss −1.9 %, Metal3 loss −16.6 %. EM caution: the staircase header is not an identifiable
  straight piece, so its sections become UNKNOWN; the taper's Metal3 "0.00" maximum only means that no resolved Metal3
  section carries current, not that the header passes. Metal3 EM is therefore NOT compared for this pair.
* The analytical 25 % ideal-taper reduction of a uniformly fed line does not transfer to the transistor: the
  Metal3 loss falls 13–17 % (stripes untapered, staircase, non-uniform feed) and the total loss 2–5 %.

Test L (optimisation readiness), primary benchmark **PS_NG200** (PS_NG50 for fast iterations, PS_NG1000 kept as the
large-scale validation case):
* Baseline R_DS(on) 1.13693 Ω (0.1 V / 1.2 V); BEOL contribution R_eq,BEOL 0.462 Ω (Metal3 0.365, vias 0.076, Metal2
  0.020, Metal1 0.002); 39.7 % of the loss at the matched 120 mA.
* Design variables: Metal3 header profile (heights per step, both headers), Metal3 stripe widths and gaps (comb
  pitch fixed by the unit cells), pad-side stripe widening; fixed: Activ 540 µm², 200 fingers / 20 PCells and their
  placement, Metal1/Metal2/Via1/Via2, pads and markers, DRC rules (Mn.a/b/e/f, Vn), terminal footprints.
* Metal area budget: Metal3 1314.19 µm² (equal-area constraint, 5 nm grid).
* EM bottlenecks at matched current: Metal3 source/drain stripes next to the pads (8.65), Metal2 row buses (3.32),
  near-pad Via2 arrays (1.70); 6524 items UNRESOLVED (ideal patches) are not PASS.
* Numerical uncertainty: R ±0.1 %, Metal3 loss ±0.6 % at h 0.15 (mesh study), backend ≤ 3e-7; segmentation
  convergence not demonstrated (affects Metal1 local values, not the Metal3 comparison).
* Expected sensitivity: one equal-area header redistribution already moves R by 4.6 % and loss by 4.9 % (cost per
  evaluation: about 3 min end to end, 16 s for the semiconductor solve, partitioned backend).
* Research question: for a fixed Metal3 area, fixed devices and fixed via arrays, how much of the 0.45 Ω excess
  resistance and of the matched-current BEOL loss can a constrained redistribution of Metal3 between the headers and
  the comb stripes recover, and what is the trade-off against the resolved EM utilisation of the near-pad stripes and
  Via2 arrays? No optimiser exists yet; nothing about optimiser performance is claimed.

## 11. PDK and model sensitivity (WP8)
PS_NG50, one parameter at a time at the published specification bounds (NOT random variables, NOT confidence
intervals), the PDK's correlated PSP corners, and temperature (BEOL at the published 27 °C values or with the
published TC1; vias unchanged: no via TC published). `wp8_sensitivity_PS_NG50.json`.

| case | R_DS(on) [Ω] | ΔR | R_ideal [Ω] | VDS at 30 mA [V] | P_BEOL at 30 mA [mW] |
|---|---:|---:|---:|---:|---:|
| baseline | 3.34072 | +0.00 % | 2.74571 | 0.10024 | 0.5577 |
| Metal1_Rs_min (RSMET1 min = 0.085) | 3.33896 | -0.05 % | 2.74571 | 0.10019 | 0.5560 |
| Metal1_Rs_max (RSMET1 max = 0.135) | 3.34247 | +0.05 % | 2.74571 | 0.10030 | 0.5593 |
| Metal2_Rs_min (RSMET2 min = 0.073) | 3.33511 | -0.17 % | 2.74571 | 0.10006 | 0.5525 |
| Metal2_Rs_max (RSMET2 max = 0.103) | 3.34572 | +0.15 % | 2.74571 | 0.10041 | 0.5623 |
| Metal3_Rs_min (RSMET3 min = 0.073) | 3.28861 | -1.56 % | 2.74571 | 0.09852 | 0.5093 |
| Metal3_Rs_max (RSMET3 max = 0.103) | 3.39144 | +1.52 % | 2.74571 | 0.10192 | 0.6047 |
| Via1_R_min (RVIA1 min = 5) | 3.28199 | -1.76 % | 2.74571 | 0.09830 | 0.5030 |
| Via1_R_max (RVIA1 max = 20) | 3.50250 | +4.84 % | 2.74571 | 0.10558 | 0.7077 |
| Via2_R_min (RVIA2 min = 5) | 3.28258 | -1.74 % | 2.74571 | 0.09832 | 0.5037 |
| Via2_R_max (RVIA2 max = 20) | 3.49406 | +4.59 % | 2.74571 | 0.10531 | 0.6996 |
| corner_mos_ss | 3.51059 | +5.09 % | 2.93026 | 0.10612 | 0.5577 |
| corner_mos_ff | 3.28514 | -1.66 % | 2.68161 | 0.09845 | 0.5577 |
| corner_mos_sf | 3.41999 | +2.37 % | 2.83172 | 0.10292 | 0.5577 |
| corner_mos_fs | 3.30638 | -1.03 % | 2.70666 | 0.09912 | 0.5577 |
| T-40C_BEOL_reference | 3.10468 | -7.07 % | 2.50986 | 0.09245 | 0.5577 |
| T-40C_BEOL_tc1 | 3.02477 | -9.46 % | 2.50986 | 0.08980 | 0.4835 |
| T125C_BEOL_reference | 3.90780 | +16.98 % | 3.30971 | 0.11922 | 0.5577 |
| T125C_BEOL_tc1 | 4.02441 | +20.47 % | 3.30971 | 0.12309 | 0.6654 |
| T27C_BEOL_tc1 | 3.34072 | +0.00 % | 2.74571 | 0.10024 | 0.5577 |

The BEOL bounds move R by at most +4.8 % (Via1 max), the PSP corners by −1.7 … +5.1 % (through R_ideal; BEOL loss
unchanged), temperature by −9.5 … +20 %. The unresolved contact/diffusion reference plane (SA-001) is unchanged: no
contact resistance is added or fitted; no access-resistance scenario was run.

## 12. Limitations
* Resolved: total R, layer and via losses, cross-section currents, region averages, via currents (mesh-converged
  per §8; Metal1 local quantities at h ≤ 0.075 µm). Approximated: ideal contact-row patches with a uniform PSP channel
  per segment (segmentation convergence NOT DEMONSTRATED); ideal via and probe landings; ideal gate/body bias nodes;
  BEOL at 27 °C values unless TC1 selected. Singularity-sensitive: raw element maxima at re-entrant corners and patch
  corners (flagged, never used). Unsupported: contact-level EM, lifetime, temperature rise, reverse conduction,
  VDS > 1.2 V.
* The coupled ngspice path scales to NG1000 but costs 29 min of ngspice time; the partitioned backend is 11× faster
  there and is verified to ≤ 3e-7 against the coupled reference up to NG200 (§5); its device tolerance is RELTOL 1e-7.
* PSP operating-point variables for > 200 instances come from ngspice `show` (6 significant digits): classification
  only, never currents.
* The KLayout analysis-layout export (352 s for 4.5 M triangles) is the slowest post-processing stage; not optimised
  (interim §7: no redesign for satisfactory timings).
* Benchmarks are isolated test cells: chip-level density/fill fails; not fabrication-ready.

## 13. Reproduction and commits
`python tools/sa005/make_benchmarks.py`, `tools/sa005/drc_lvs_family.py`, `tools/sa005/benchmark_checks.py`,
`tools/sa005/profile_mesher.py <code root> <label>`, `tools/sa005/run_evidence.py profile|dense_ng200|backends|
verification|mesh|mesh_fine|scaling|baselines|sensitivity`, `tools/sa005/summarise.py`, `tools/sa005/acceptance.py`.
Raw run folders: `validation/sa005/` (untracked, large); machine-readable evidence: `docs/SA-005/evidence/` (every job record with budgets, stages, timings and results). Raw P1 element fields of PS_NG50 (partitioned, h 0.15): `evidence/raw/fields_raw_PS_NG50_h0.15_partitioned.npz` + gzipped JSON header (units, excitation, energy, vias); the PS_NG200 (23 MB) and PS_NG1000 (104 MB) exports are regenerated by `run_evidence.py profile` into `validation/sa005/`.
Commits since `54afc65` (newest first; the tag commit follows this report):

```
49cb988 SA-005 WP2/WP6-WP8: evidence campaigns, fallback instrumentation, report
08bed02 SA-005 WP4/WP5: sparse condensation, partitioned Newton backend, fixed-current operation
2bd6a34 SA-005 WP3: vectorised mesher, identical output, controlled resource limits
00193e2 SA-005 WP1: official-PCell power-switch benchmark family NG10..NG1000
23a6b2c SA-005 s2: amend SA-004 Test H to PARTIAL PASS; save directive SA-005
```
