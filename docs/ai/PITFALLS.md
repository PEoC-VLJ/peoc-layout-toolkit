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

## Optimisation (SA-006)
- The candidate cache key includes the SHA-256 of the solver/geometry/EM source files (optimisation/evaluate.py CODE_FILES). Editing any of them while a search campaign runs makes the next search miss every cached evaluation. Edit search.py, workflow.py, tools or UI instead, or wait.
- The SA-004/SA-005 straight-piece detector (identify_sections) loses Metal3 header coverage on staircases with attached stripes (SA-005 PS_NG50_TAPER showed Metal3 utilisation 8e-12). Use optimisation/em_scope.py described sections for Metal3; a chord that differs from the described width is UNKNOWN, never PASS.
- tools/sa003/drc_lvs.py runs the decks with cwd = output folder: pass ABSOLUTE gds/workdir paths, else the log path fails (Errno ENOENT).
- Header station boundaries often lie under a stripe junction: no clean header cut exists there. Coverage comes from the column-centre cut of every free header segment plus cuts on both sides of steps inside free segments.
- The NG50/NG200 Metal3 cut-set (pad-adjacent stripe lead + first header segment) caps the net current at 2 mA/um x (w_lead + h_max): at 0.6 mA/finger EM feasibility is impossible for every Metal3 shape in the family (INFEASIBLE_PROVEN); Metal1/Metal2 also fail there.
- KLayout leaks PYTHONHOME/PYTHONPATH (its Python 3.11) into child processes: strip them before starting the CPython worker (SRE module mismatch otherwise).
- A generated candidate GDS has merged Metal3 per net: geometry.recognise() refuses it; use optimisation/provenance.load() (sidecar JSON + exact hash check).
- Stage-2 extension moves must take header area only from stations with slack; uniform compensation made every move infeasible once a station hit H_MIN (superseded run kept).
- DRC/LVS of the SA-005 taper files: top cell is <name>_TAPER with its own CDL; read the top cell from the file.
- verify.py steps are resumable (skip completed tags); killing a run loses only the layout in progress.
- Coupled (sparse) NG200 fixed-current solves take 8-53 min; under parallel load they exceeded 3600 s. Use 7200 s (tools/sa006/verify.py TIMEOUT_S) and do not run them next to the regression suite.
- Per-candidate solver scratch (validation/sa006/*/*/runs) reached ~37 GB and filled C:. verify.py now refuses to start below 10 GB free and deletes its scratch after successful runs; never delete the cache folders.
- KLayout's pya QPixmap.devicePixelRatio is a property, not a method; composite screenshots on HiDPI need margins trimmed.


## Validation (SA-007)
- FieldSolution.cross_section: I_consistent equals the cut current only for a complete cut (edge to edge of the conductor). On a partial chord (an end inside the metal) it errs by 2-9 % and does not converge; use I_line there (F-C1).
- Non-Manhattan terminal footprints (polygonal rings/disks) are not meshed exactly: footprint_check showed a 5.9/3.4/1.5 % area deficit at h 0.4/0.2/0.1 while status stays OK (F-C2). Check footprint_check; prefer Manhattan footprints.
- Large terminal footprints hit the local refinement budget (bbox seeded at h/4, MeshBudget.max_local_points 200000): a 20 x 20 um ring at h 0.1 was refused.
- solve_partitioned / _postprocess need problem.system (element blocks + lumped) for passive power; a synthetic network needs an adapter (tools/sa007/coupled_reference.py).
- tools/sa004/run_evidence.metrics() expects dense-reduction numerics; with the partitioned backend fill those keys with None (tools/sa007/segmentation.py).
- The source-side cut-set bound needs a leakage bound over the domain; use the drain side (prescribed current), verified by tools/sa007/drain_cutset.py. recognise() does not check that every Via2 lies in a stripe; the drain audit does.

## Release consolidation (SA-008)
- cross_section: COMPLETE = every interval ends on the conductor boundary (separation not needed: consistent flux = edge-current sum across the dual path); `separating` False only means a bypass exists. EM additionally needs exactly ONE interval (width rule per line).
- Terminal/landing patch nodes need CLOSED membership (tolerance 1e-9 um): exact point-in-polygon dropped nodes on slanted footprint edges (root cause of F-C2).
- Delaunay can make a triangle whose 3 vertices lie on a patch contour but which lies outside the patch (re-entrant corners, thin channels): it is contracted into the equipotential. conforming inserts its centroid; only for vertices in ONE merged patch polygon (otherwise extra refinement changes accepted results, 1.45e-5 on drain_bus_probes).
- Patches of ONE contraction group (an electrode's pieces, e.g. the contacts of a k=1 finger group) must be refined between each other: the network passes refinement_groups to the mesher (A3); without it the gaps were bridged (3 regression failures).
- Via landings overlapping a contact group are contracted into its node: include them as model-merged landings in the intended patch.
- Python patch scripts on Windows: write with the file's original line endings (tools/sa008/fix_eol.py); never heredoc multi-line Python with nested quotes.
- KLayout: plain show-in-menu macros in <home>/pymacros were not listed in the menu in our tests; the release macro registers its Tools action itself (autorun). `-rm` start-up scripts run BEFORE user autorun macros. Quit test instances with a deferred close, not app.exit inside a timer callback (heap crash).
- KLAYOUT_HOME=<empty temp folder> gives an isolated configuration for fresh-launch tests without touching the user's KLayout home.
- The PSP runtime (validation/dev4) is git-ignored: an old-revision worktree needs a junction to it for comparison runs.

## Multi-profile (SA-009)
- Field panel mode index 0 is 'Display off': select modes by label in scripts (a Draw in mode 0 silently draws nothing).
- Canonical v1 loader divides thickness by 1000 assuming nm; v2 profiles convert by the declared unit. Never feed a v2 file to load_canonical.
- em_screening NOT_AVAILABLE shortcut applies to v2 profiles only; legacy stacks keep item-level UNKNOWN (SA-004 test k).
- field_id hashes potentials, excitation and meta only: adding provenance keys (profile digest) does not change field ids.
- Session-script layer-state checks must compare with the state captured before the FIRST Draw (apply_payload auto-draws).
