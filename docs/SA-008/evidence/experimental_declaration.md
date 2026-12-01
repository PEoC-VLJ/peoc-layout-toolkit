# SA-008 experimental declaration

Committed before any new SA-008 run. Revision base: `b42bd2e` on branch `sa008-release`.
Baseline record: `baseline_before.json`.

## Policy
- **Production code.** SA-008 changes production code. The evaluation cache key contains the SHA-256 of the solver,
  geometry and EM sources (`optimisation/evaluate.py` CODE_FILES). The SA-006 caches can therefore never be returned to the
  new code.
- **SA-006 caches.** `validation/sa006/*/cache` (269 entries, manifest in `baseline_before.json`) are read-only and are not
  moved, migrated or recomputed.
- **New runs.** These use `validation/sa008/*` only.
- **Resource limits:**
  - One heavy job at a time.
  - At least 10 GB free disk before a solver run starts; warning at 15 GB.
  - Solver timeout per run: 1800 s.
  - Planning budget: about 2 h of solver wall time.
  - No NG200 coupled run and no NG1000 electrical run.
- **Timeouts and retries.** A timeout is a computational failure, not non-convergence. At most one justified retry, then
  the blocker is reported.
- **Frozen material.** SA-006 and SA-007 evidence, source layouts and the SA-007 guide stay byte-identical. Test A compares
  `baseline_after.json` with `baseline_before.json`.

## WP1: F-C1 cross-section estimator
**Entry points.**
- `FieldSolution.cross_section`, which gains `I_selected_a`, `estimator`, `cut_status`, `I_consistent_applicable`,
  `intervals` and `reason`.
- Its consumers: `em_scope._classify_section`, `em_scope.evaluate` (other layers), `em_screening.screen`,
  `bottlenecks`, the field panel ruler and the probe-tool report.

**Rule (fixed before the runs).**
- **COMPLETE.** The cut is COMPLETE only when all three conditions hold:
  - every interval of the segment inside the conductor polygon ends on the polygon boundary (outer ring or a hole);
  - every interval lies on a cycle of the interval/ring graph, so it is not a bridge (a cut from the outer ring into a
    hole alone does not separate the conductor);
  - the meshed coverage equals the geometric chord (relative difference 1e-6 or less).
- **Selected current:**
  - COMPLETE: the consistent flux.
  - Otherwise: the line integral of the element K.
  - Cuts that cross an ideal or equipotential patch are flagged UNRESOLVED. A partial cut through a patch returns no
    selected current.
- **No-metal, zero-length or ambiguous cuts** are refused with a reason.
- **EM.** Only COMPLETE cuts enter EM classification. Any other cut is UNKNOWN (COVERAGE), never PASS.

**Cases and tolerances.**

| Case | Reference | Tolerance |
|---|---|---|
| R1 rectangle 10 x 2 um, full cut, reversed and oblique full cut | I = 1 mA, signed | 1e-6 relative |
| R1 straight and oblique partial cuts | (I/W) x crossed width | 1e-6 relative |
| R1 partial cut | `cut_status` = PARTIAL, estimator = line | exact |
| P2 annulus partial chord (diagnostic-only field after WP2), h 0.4/0.2/0.1 | analytic fraction | finest 0.5 % or less; trend reported |
| P3 partial nonuniform cut | SA-007 FV Richardson value | 5 % or less |
| H1 rectangle with a hole, full two-interval cut | I | 1e-6 relative |
| H1 cut ending in the hole | `cut_status` = NOT_SEPARATING, line selected | status exact; value reported vs I/2 |
| Zero length, no metal, two polygons, cut through a terminal patch | refusal or UNRESOLVED with a reason | exact |

Absolute floor for near-zero currents: 1e-12 A.

**EM equivalence.**
- An NG10 fixed-current evaluation with the new code must give the same Metal3 section rows (status, I) as the SA-006 cache
  record of the same candidate, within the numerical tolerance (I relative 1e-6).
- Conservation (normalised KCL and power) must be 1e-6 or less.

## WP2: F-C2 terminal-footprint conformity
**Represented patch.** The union of the mesh triangles whose three nodes are the terminal row. This is where the P1
field is identically zero.

**Intended footprint.** The exact boolean of the marker and the bound conductor, per connected piece.

**Metric.** Per piece, the relative symmetric difference area(XOR) / area(intended).
- The XOR is computed by klayout.db on a 1e-5 um integer grid.
- Floor: 2e-5 um x perimeter (grid rounding), applied per piece. A missing or empty piece therefore always gives about
  100 %.

**Gate.**
- Every piece must have a symmetric difference of 0.5 % or less.
- The number of represented connected components must equal the number of intended pieces.
- No represented component may lie outside the intended pieces.
- Otherwise the status is `FOOTPRINT_MISMATCH` (or `FOOTPRINT_TOPOLOGY`). The result is not quantitative and is not
  cached. A diagnostic-only estimate is available only when explicitly requested.

**Justification.** The 0.5 % gate is an engineering safeguard on geometric conformity. It is set to detect the SA-007
finding (deficits of 1.5 to 5.9 %) while passing exactly conformed Manhattan patches (difference about 1e-12). It is not a
bound on the error in R.

**Coverage.** External probes (passive), the MOSFET drain/source probes and the internal finger Contact-landing groups.

**Cases.**
- P2 annulus at h 0.4/0.2/0.1: expected refusal at every level.
- A 45-degree octagon: refused or passed according to the measured value.
- P1 rectangle: OK.
- A footprint near the DBU scale (0.01 um square): measured and reported.
- A clipped footprint (marker larger than the metal): OK, area equals the boolean.
- A shifted equal-area shape: detected by the XOR, not by the area.
- Disconnected footprints and layer ambiguity: existing statuses retained.
- NG1 and NG10 MOSFET preparation: OK.

## WP3: production drain-side capacity proof
**Module.** New `optimisation/capacity_proof.py`. It does not import tools.

**Preconditions.** The SA-007 E1 checks T1 to T5:
- T1: no stack layer above Metal3 present.
- T2: drain marker inside the D pad, with no Metal1 or Metal2 overlap.
- T3: every Via2 lies inside a stripe; none under the pads or in the header bands; chord C1 above the top via row of the last
  drain stripe.
- T4: topology on the source geometry, on the maximal admissible union U of the stage, and on any given candidate.
- T5: chord widths are within bounds, and the official Metal3 rule of the active stack applies with the same per-width
  linear rule (`A_current_per_width`) at the minimum and maximum widths.

**Drive and current.**
- The drive must be fixed-current. Any other drive gives UNSUPPORTED.
- Required current lower bound: |I_D| (1 - 1e-6).

**Classification.**
- INFEASIBLE_PROVEN only on strict exceedance.
- NOT_DECIDED_BY_BOUND otherwise.
- UNSUPPORTED with a reason when any precondition fails.

**Expected values.**
- Stage-2 capacity: 26.78 mA (NG50 and NG200) and 26.87 mA (NG1000), within 1e-9 relative of the SA-007 record.
- Classifications: I_ref 30, 120 and 600 mA INFEASIBLE_PROVEN; NG1000 I_low 75 mA INFEASIBLE_PROVEN; NG50 and NG200
  I_low NOT_DECIDED_BY_BOUND.

**Adversarial geometry-only fixtures.** Each must give UNSUPPORTED:
- a Via2 outside a stripe;
- Metal4 present;
- a drain marker overlapping Metal2;
- a Via2 in the header band;
- a non-fixed-current drive;
- an unknown rule.

Stage 1, both current signs, and currents exactly at, below and above the capacity are also tested.

**Legacy code.** The old `em_scope.cutset_bound` stays only as a deprecated historical function. The optimiser and GUI use
the new proof.

## Electrical non-regression (Test E)
| Case | Reference | Tolerance |
|---|---|---|
| Passive `drain_bus_probes` at h 0.1 | SA-007 8.171 Ohm | 1e-9 relative (same geometry and mesh) |
| NMOS_NG1 | SA-007 141.54 Ohm | 1e-6 relative |
| NG10 EM evaluation | as WP1 | as WP1 |
| Focused SA-002 to SA-007 tests | existing tolerances | unchanged |

## GUI and demonstration
- **GUI.** Real KLayout 0.30.x on Windows, driven through computer use. Each GUI gate that cannot run is NOT RUN.
- **Optimiser demonstration.** PS_NG50 stage 1, Problem R, 30/3.75 mA, budget 8, h 0.15, new cache
  `validation/sa008/demo_ng50`. Reference (SA-007 quickstart): 3.3415 -> 3.2794 Ohm. Expected: the same values within
  1e-6 relative, unless the changed EM coverage rules alter the record (any change is documented).
- **Stop criteria.**
  - Solver budget exhausted.
  - Disk below 10 GB.
  - A genuine regression in a frozen reference: stop and report, no threshold change.

## Addendum A1 (committed before the after-fix evidence runs)

**Finding.** During WP2 development, the gate applied as declared refused every MOSFET preparation.
- Preparation only: NMOS_NG1, and PS_NG10 with 280 finger contact groups.
- Finger contact groups showed 41-134 % symmetric difference (`test_c_mos_prepare.json` history in the WP2 commit).

**Cause 1: ownership.** By the documented model, a Via1 landing patch that overlaps a Contact group is contracted into the
same ideal node.
- The intended patch of a terminal is therefore its footprint UNION the model-merged landing patches on the same layer.
- These landings are reported separately (`model_merged_landings`, `model_merged_landing_area_um2`). This is the model
  definition, not a geometry repair.

**Cause 2: mesh defect of the F-C2 class.** At re-entrant corners and thin channels of a patch union, Delaunay formed
triangles whose three vertices lie on the patch contour but whose centroid lies outside it. These were contracted into the
equipotential: 0.6-0.9 % excess per group at h 0.15.
- **Correction** (`geometry/conforming.py`): such triangles get their centroid inserted as a Steiner point, then the domain
  is re-triangulated inside the existing recovery loop.
- **Result.** Both cases then conform exactly (0.0 %).

**Unchanged.** Gate, metric and tolerances are not changed.

**Consequence for Test E.**
- The MOSFET mesh changes near Contact/Via unions, and passive meshes change wherever a patch union has such notches.
- Same-mesh agreement with SA-007 (NG1 141.54 Ohm at 1e-6) is therefore checked by re-running the pre-SA-008 code
  (revision b42bd2e). The post-fix change is reported as an intentional correction with its magnitude.
- Not a relaxed criterion: the post-fix value is not required to equal SA-007; its deviation is reported.

## Addendum A2 (committed before the after-fix evidence runs)

Two findings from the focused regression run of the development code (156 passed, 2 failed; log
`validation/sa008/pytest_wp12.log`).

**A2.1: completeness rule of a cut (WP1).**
- **Finding.** The declared rule required every interval to be a non-bridge of the ring graph, so that the cut separates
  the conductor. The accepted SA-006 test `test_parallel_branches_are_not_one_width` failed with that rule. A cut across
  one branch of a conductor loop is a valid single-line EM cross-section, but under the rule it became UNKNOWN.
- **Derivation.** The consistent flux, sum over straddling elements e and left nodes i of (G_e v)_i, reduces (zero row
  sums; the antisymmetric left-left pairs cancel) to the sum of edge currents between the left and right nodes of the
  straddling elements. That is the discrete flux across the dual path of the cut.
  - It is exact whenever every interval ends on the conductor boundary, outer ring or hole.
  - Separation is not needed.
  - The partial-cut error arises only at ends inside the metal.
- **Evidence.** The development run of H1 (outer edge to hole) gave I_consistent = I/2 to 1.3e-11 (mirror symmetry
  reference); `test_b_cross_section_before.json` shows the same.
- **Corrected rule.**
  - COMPLETE = every interval ends on the boundary, plus the coverage check.
  - `separating` is reported. A non-separating complete cut carries a reason stating that current can bypass it.
  - The status NOT_SEPARATING is removed.
- **Unchanged.** Tolerances, the partial-cut rule, EM single-interval requirement and the unresolved-patch rules.

**A2.2: F-C2 root cause (WP2).**
- **Finding.** `test_e_tapered_smooth_conductor` (SA-004): box markers on a tapered conductor give slanted footprints,
  which failed the gate (1.29 % / 3.45 % deficit).
- **Root cause.** `physical_network.patch_nodes` selected terminal nodes with an exact point-in-polygon test. Mesh nodes
  sampled on a slanted footprint edge (rounded to 12 decimals) can lie about 1e-13 um outside the edge and were dropped
  from the equipotential. This is the source of every non-Manhattan deficit, including SA-007 P2.
- **Correction.** Closed membership with a 1e-9 um tolerance (`geometry.conforming._closed_member`). This is not a new
  mesher.
- **Development result.** Every footprint case of `fc2_footprint.py` now conforms (worst 1.3e-6): annulus, octagon,
  rotated square, rectangles, tiny square. The annulus R converges from below toward the analytic value: 0.024021 /
  0.024198 / 0.024250 Ohm at h 0.4/0.2/0.1, analytic 0.024270 Ohm. Before the fix it was above the polygon bounds
  (SA-007 F-C2).
- **Consequences.**
  - The 0.5 % gate stays as the safety net.
  - The declared expectation "P2 refused at every level" no longer applies. A2.2 removes the cause instead of only
    refusing, and the refusal path is still tested (synthetic fixtures in `tests/test_sa008_footprint.py`).
  - The F-C1 P2 check now uses a release-valid field rather than a diagnostic-only one.
  - Results change only for non-Manhattan terminal footprints; Manhattan footprints already had exact membership.

## Addendum A3 (committed before the final evidence and regression reruns)

**Finding.** The first full regression of the release candidate (`validation/sa008/full_regression.log`) had 3 failures in
accepted SA-003/SA-004 MOSFET tests (497 passed). With coarse width segmentation (k = 1), a finger contact group holds
several separate contact squares contracted into one node.
- The A1 notch correction had been narrowed to "triangles inside one merged patch polygon" to avoid refining between
  separate via landings (which changed passive R by 1.45e-5).
- With that narrowing, the Metal1 between the contacts of one group was bridged again. The gate refused it as
  FOOTPRINT_TOPOLOGY (drawn 0.1024 um2, meshed 0.1776 um2).

**Correction.** The network builder passes a contraction-group label per refinement region (electrode name, or one label
per via landing). The mesher joins merged patch polygons that hold the same label, and refines a triangle only when its
three vertices fall in one contraction component and its centroid lies outside every patch. This is exactly the
node-contraction condition.

**Development result.**
- The 3 tests pass.
- Separate via landings are not refined.
- A terminal drawn as two boxes 1 nm apart, a 1 nm sliver, a 1 nm dot and a 1 nm pinhole all conform (0.0). A needle
  notch is refused by the mesher (GEOMETRY_OR_SOLVER_ERROR).

**Consequences.**
- No constructed geometry now triggers the conformity gate. The gate is kept as a safety net and its refusal path is
  tested with synthetic and forced-failure fixtures.
- The demo shows the conformity line instead of a refusal. The split-marker demo fixture added earlier in SA-008 is
  removed.
- Gate, tolerances and the Test E criteria are unchanged. All after-fix evidence and the full regression are rerun on the
  final revision.
