# SA-001 — Module reuse and refactoring plan

**Recommendation.** Keep the FEM, meshing, LVS and PSP modules. They are the
validated core, and each change to them must reproduce the SA-001 numbers. Replace
only the linear solver and the SG13G2 parameter data. Move the calibrated
"educational" model and the unsourced EM/thermal prototypes out of the scientific
path. Free-form layout optimisation is not part of this plan (SA-001 restriction).

## Decision per module

| Module(s) | Role | Evidence it works | Decision |
|---|---|---|---|
| `geometry/physical_layout.py`, `layout_loader.py`, `contact_footprints.py` | GDS → µm polygons, holes, cut list | geometry_io tests; hashes stable across runs | **Keep** |
| `geometry/conforming.py`, `geometry/mesh.py` | Conforming Delaunay, P1 cotangent assembly | Analytic and FVM agreement, convergence (BENCHMARKS.md) | **Keep algorithm.** Refactor: vectorised assembly to COO/CSR arrays; lift the 200,000-point cap only once memory is measured |
| `resistance/physical_network.py` | Electrodes, via contraction, OPEN/SHORT, KCL/power acceptance | scientific tests + reproduction | **Keep semantics and acceptance checks.** Refactor internals to sparse matrices |
| `resistance/solvers.py` | Pure-Python Jacobi-CG on dicts | Correct but slow (scaling benchmark) | **Replace** with `scipy.sparse` direct solve (Cholesky/LU) and AMG-preconditioned CG for large cases. Keep the old solver as a cross-check |
| `resistance/reference_fvm.py`, `distributed_benchmarks.py`, `validation_benchmarks.py` | Independent references and benchmark cases | Reproduced (BENCHMARKS.md) | **Keep** as the verification suite |
| `resistance/fem_certificate.py`, `spice_operator.py` | Passive SPICE export of the FEM operator | `test_spice_passivity`, multifinger runs converge | **Keep** |
| `geometry/ihp_lvs.py`, `resistance/lvs_binding.py`, `mos_pex.py`, `ngspice_backend.py`, `backend_config.py`, `multifinger_*.py` | Official LVS → PSP instances coupled to PEX in ngspice | Reproduced; PSP matches IHP reference curves (dev4) | **Keep** as the reference path. Make the terminal access policy explicit per run (PSP audit) |
| `reporting/bus_fields.py` | Per-triangle K and power, section fluxes | Energy reconciliation test | **Keep.** Add J = K / t once thickness comes from the spec table |
| `profiles/data/ihp_sg13g2_*.json` | Material data | Does not match the spec (PDK_PARAMETERS.md) | **Replace** with a new spec-traceable table (new file; keep the old ones for reproducing archived runs) |
| `resistance/em_analyzer.py`, `electro_thermal.py` | EM risk, self-heating | Unsourced limits and thermal constants | **Quarantine**: not used for any result until rebuilt on the spec table |
| `resistance/pipeline.py`, `core/physics.py`, `resistance/transistor.py`, `resistance/benchmark.py`, `src/peoc_toolkit_device*.py` | Calibrated "educational" R_on | Fitted to S542_1, so agreement with S542_1 is circular | **Retire from the scientific path.** Keep only for teaching, labelled |
| `src/peoc_toolkit_*` (rest) | Older app: menu, 2.5D viewer, raster solver, XSection | Not covered by scientific tests | **Freeze.** Port only what the new UI needs |
| `ui/*.py` | Port capture, previews, MOS workflow | geometry_io + UI tests | **Keep** port capture. Add marker-layer probes |
| `tools/install`, `tools/packaging`, `deployment.py`, `release_artifacts.py` | Windows installer, release hashes | Infrastructure tests | **Keep, do not extend** during the scientific milestones |

## Refactoring sequence, each step gated

| Step | Change | Gate (must pass before the next step) |
|---|---|---|
| R0 | Done in SA-001: Git baseline, test categories, reproduction harness (`tools/sa001/`) | — |
| R1 | Sparse assembly and solver behind the existing `build_network` / `solve_network` API | `scientific_*` tests pass. Every reproduced resistance in BENCHMARKS.md matches within 1e-9 relative (same mesh). KCL/power residuals ≤ 1e-9. Runtime and memory for the scaling case reported |
| R2 | Spec-traceable SG13G2 table (target, min, max, DW, TC1, EM per layer and per cut) as a new profile | Every value cites spec section/page and PDF hash. Archived runs still reproducible with the old profile |
| R3 | Access-resistance experiment on the measured test structures S540/S542 (PSP audit §5) | Result reported with uncertainty; boundary decision recorded |
| R4 | Marker-layer probes (layer numbers configurable: the 1000/1001 fixture exists) | Probe ports give the same R as equivalent manual ports on `inverter.gds` and the analytic sheets |
| — | Free-form layout optimisation | **Not started.** Only after the Scientific Assessor accepts the extraction model |

## What not to carry over

* Treating the constructed 10-finger fixture as a reference device.
* Any material value without a pinned source.
* Agreement with SPICE presented as silicon validation.
* Shortest-path resistance as a stand-in for effective resistance.
