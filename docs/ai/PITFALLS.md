# Known traps (read when touching the relevant area)

## Solver / numerics
- Passive sparse LU: SuperLU default pivoting took 46.8 s at 40k nodes; symmetric mode without pivoting took 0.19 s. Use no-pivot only for the passive SPD system, with the residual check and fallback to partial pivoting. Never for the nonlinear system.
- Mesh node keys are rounded to 12 decimals; footprint/cut coordinates must be rounded identically (fixed in 5853d0f). Otherwise a corner node can drop out of a terminal.
- Energy checks: use the gauge-invariant pairwise form. Naive v^T(Kv) loses precision at fine meshes and caused false failures.
- Schur reduction: diagonal corrections are logged and tolerance-scaled; reject a reduction that exceeds the error budget instead of loosening the tolerance.
- Cross-section flux: elements touching the cut only at a vertex must be counted (a bug halved the current once).
- Equipotential regions (k=1 finger, ideal contact/via patches) suppress gradients: flag as unresolved, never report zero current density.
- Convergence of R_DS(on) says nothing about local peaks at sharp corners.

## Layout / PDK
- Official PCell headless: path without spaces, matching Tcl library, isolated Python env for callbacks (recorded in provenance). Width limit is per finger (<= 10 um).
- PCell Metal1 stripes (0.16 um) are too narrow for Via1: widen with routing metal, leave the PCell untouched.
- LVS: the body label must sit on the tap metal; the single-finger tap is only about 0.6 um wide.
- Probe over Metal1+Metal2 gives AMBIGUOUS_LAYER: bind layers explicitly.
- S540 GDS has a non-exact DBU: rebuild coordinates on an exact 0.001 um grid. Its pads hold about 3.4 M vias that the mesher cannot resolve.
- Density DRC fails on isolated cells by design: report as a separate chip-level category, never hide it.

## KLayout GUI (pya)
- Keep Python references to widgets and tab pages, or pya destroys them.
- `self.result` shadows `QDialog.result`: use another name.
- Overlay indices 0-2 are kept for older demo scripts.
- 2.5D: clicking the d25 play button crashes if the recipe is not registered; select the `fit_*` camera presets by name instead. Physical scale is primary; exaggerated Z views must be labelled.

## Performance
- SA-005: ngspice-47 defaults to Sparse 1.3; Markowitz reordering dominates large coupled circuits (58.6 s of 71.6 s at 72k equations). `.options klu` was slower on that circuit. Use the partitioned backend for large cases.
- One `print @dev[var]` per value costs O(circuit): 11,200 prints took ~200 s. Read PSP opvars with one `show n : vars` table (6 digits).
- Isolated, voltage-driven PSP instances at RELTOL <= 1e-8 fall into gmin/source stepping (2171 iterations for 2800 devices); RELTOL 1e-7 converges in 4.
- Mesh recovery can fail on seeds 1e-12 um apart (an edge sampled from both ends): the recorded near-duplicate merge fallback handles it; regression fixture in tests/test_sa005_mesher.py.
- klayout.db Region built from a RecursiveShapeIterator becomes empty once its Layout is garbage-collected: keep the Layout alive.
- Dense Schur recovery matrix is n_interior x n_ports doubles (2.6 GB at NG200, ~59 GB at NG1000): dense backend is refused above 1500 ports.
- The mesher is the bottleneck (pure-Python loops, full point-in-polygon scans), not the solve. Keep the mesh-size safety limit unless replaced by controlled resource handling.
- Full suite takes 13+ min and infrastructure tests dominate; run it in the background and only at the end.

## Test counts
- `tests/` and `Testing/` must both run. 308 at SA-002 included both; 393 at SA-004.
