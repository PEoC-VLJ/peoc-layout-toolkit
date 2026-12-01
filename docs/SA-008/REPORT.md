# SA-008 report: professional release, scientific consolidation and practical usability

**Revision.** Branch `sa008-release` from `b42bd2e`. Final revision and tag: see section 9.
- Frozen tags unchanged: `sa006-implementation` = `4d60c3b`, `sa007-implementation` = `cfe2f4f`.
- Release identifier: `0.5.0rc1` (release candidate; the stable designation is subject to Scientific Assessor review).
- Nothing was pushed.

**Evidence and declaration.**
- Evidence: `docs/SA-008/evidence/`, with SHA-256 for every file in `reproducibility_manifest.json`.
- The experimental declaration (`experimental_declaration.md`) was committed before any new run.
- Addenda A1 and A2 were committed before the after-fix evidence runs. They record two findings that changed the plan;
  thresholds were not relaxed.

## 1. Summary of changes

| Area | Change | Files |
|---|---|---|
| F-C1 | `cross_section` classifies each cut and selects the estimator: COMPLETE (every interval ends on the conductor boundary) -> consistent KCL flux; PARTIAL -> line integral of K; through an ideal patch -> no current; refusals ZERO_LENGTH / NO_METAL / AMBIGUOUS_CUT / COVERAGE_MISMATCH. EM only for complete single-interval cuts | `resistance/field_analysis.py`, `em_screening.py`, `optimisation/em_scope.py` |
| F-C2 root cause | terminal and landing patch nodes selected with closed membership (tolerance 1e-9 µm); exact point-in-polygon dropped nodes on slanted footprint edges | `resistance/physical_network.py`, `geometry/conforming.py` |
| F-C2 gate | conformity of every ideal terminal patch (passive probes, MOS D/S probes, finger contact groups; model-merged via landings recorded) by relative symmetric difference <= 0.5 % per piece + topology; else FOOTPRINT_MISMATCH / FOOTPRINT_TOPOLOGY, no quantitative result | `resistance/footprint_conformity.py`, `probe_extraction.py`, `mos_extraction.py` |
| patch-notch mesh defect (found by the gate) | a triangle with its three vertices on one patch contour but lying outside the patch was contracted into the equipotential (0.6-0.9 % excess per finger contact group); its centroid is now inserted | `geometry/conforming.py` |
| drain-side proof | production `drain_capacity_proof` (all preconditions checked on the actual geometry and on the maximal admissible union) replaces the leakage-dependent `cutset_bound` in the optimiser | `optimisation/capacity_proof.py`, `workflow.py` |
| interface | grouped inputs, bold result line, *Check inputs*, *Model scope / help*, engineering units, status text not colour-only, plain tab names; ruler result with estimator/scope; optimiser proof, counts, Problem-specific display, cancel labelling, Compare toggling both layouts | `ui/probe_tool.py`, `ui/field_panel.py`, `ui/optimiser_panel.py`, `resistance/presentation.py` |
| robustness | progress writes retried and never fatal on Windows file locks (worker crashed after a cancel in the GUI test) | `optimisation/search.py`, `workflow.py` |
| release | version 0.5.0rc1; single-file macro install (registers the Tools entry itself), README start section, user/demo guides, release notes, exercises, demo fixture | `resources/PEoC_Probe_Resistance.lym`, `docs/SA-008/*`, `Examples/README.md` |

## 2. Acceptance tests

| Test | Verdict | Measured | Evidence |
|---|---|---|---|
| A Baseline and cache protection | **PASS** | 127 frozen files (SA-006/SA-007 docs and evidence, all example layouts): 0 modified, 0 removed, 0 added; 269 SA-006 cache entries byte-identical; code fingerprint a02ad01a -> ff9865f9 (old entries cannot be returned); runtime verify rc 0; new runs only in `validation/sa008/` | `baseline_before.json`, `baseline_after.json` |
| B F-C1 independent correction | **PASS** | see 3.1 | `test_b_cross_section_before/after.json`, `tests/test_sa008_cross_section.py` |
| C F-C2 fail-safe conformity | **PASS** | see 3.2 | `test_c_footprint_before/after.json`, `test_c_mos_prepare.json`, `tests/test_sa008_footprint.py` |
| D Production cut-set proof | **PASS** | capacities 26.78 / 26.78 / 26.87 mA, relative difference to SA-007 0; all 6 SA-007 classifications reproduced; 7 adversarial cases UNSUPPORTED | `test_d_capacity_proof.json`, `tests/test_sa008_capacity_proof.py` |
| E Electrical non-regression | **PASS** | old code on this machine reproduces SA-007/SA-006 exactly (0.0); new code: passive 0.0, modified copy 0.0, MOSFET 2.6e-9, NG10 R 3.9e-7 with identical EM status and Metal3 section currents (max 3.2e-11); KCL/power 1e-9 / 1e-12 | `test_e_nonregression_old/new.json`, `test_e_attribution_passive.json` |
| F Actual GUI and diagnostics | **PASS** | real KLayout 0.30.12 GUI, see section 4; 6 defects found there and fixed | `test_f_gui_*.json`, `screenshots/raw/` |
| G Educational / demo workflow | **PASS** | live examples reproduced in the GUI; every frozen showcase number verified against the SA-006/SA-007 records | `test_g_showcase_numbers.json`, `DEMO_GUIDE.md`, `Examples/README.md` s.7 |
| H Release usability | **PASS** | fresh KLayout process with an empty isolated home: Tools entry present, dialog 0.5.0rc1 opens with 3 tabs, package loaded from this repository; user home untouched | `test_h_fresh_launch.json`, `RELEASE_NOTES.md` |
| I Full regression | **PASS** | 500 collected (468 pre-SA-008 + 32 SA-008), 500 passed, 0 failed, 0 skipped, 0 deselected, PSP runtime required; 42.7 min | `test_i_full_regression.json`, `test_i_full_junit.xml` |
| J Reproducibility and handover | **PASS** | report, manifests, guides, raw screenshots, review ZIP verified against the final revision | `reproducibility_manifest.json`, `validation/sa008/review/SA-008_review.zip` |

## 3. Before/after findings

### 3.1 F-C1 (Test B)

**Before.** On b42bd2e code, the reported cross-section current was always the consistent flux.

**After.** The selected estimator depends on the cut, with tolerances as declared.

| Case | Exact | Before: reported current, error | After: status, estimator, error |
|---|---|---|---|
| R1 full, reversed, oblique, on a mesh line | ±1 mA | 5e-14 | COMPLETE, consistent, 5e-14 (signs correct) |
| R1 partial straight / oblique | 0.5 mA | **25 %** | PARTIAL, line integral, 4.7e-14 |
| R1 partial, one end outside | 0.5 mA | **12.5 %** | PARTIAL, line integral, 4.6e-14 |
| H1 rectangle with hole, full cut (2 intervals) | 1 mA | refused (midpoint in the hole) | COMPLETE, consistent, 1.3e-11 |
| H1 outer edge to hole (not separating) | 0.5 mA (symmetry) | 1.3e-11 | COMPLETE, `separating` false + bypass note, 1.3e-11 |
| Cut through a terminal / via landing patch | undefined | 0 A returned | COMPLETE_UNRESOLVED, no current |
| Two polygons / zero length / no metal | — | midpoint error / exception | AMBIGUOUS_CUT / ZERO_LENGTH / NO_METAL with message |
| P2 annulus partial chord, h 0.4/0.2/0.1 | analytic | consistent 0.17 / 1.11 / 2.34 % (non-convergent) | line integral 3.49 / 0.064 / **0.095 %** (target <= 0.5 % at finest) |
| P3 constriction partial cut, h 0.2/0.1/0.05 | SA-007 FV | consistent 5.3 / 4.9 / 2.5 % | line integral 3.1e-5 / 1.2e-6 / 6.5e-5 (<= 5 %) |

**Coarse-mesh behaviour.** At h 0.4 the line integral is less accurate (3.5 %) than the consistent value. The consistent value
does not converge on partial cuts, while the line integral does. This is stated in the result text ("mesh dependent, refine
to check").

**EM.**
- Required SA-006 sections are complete cuts and unchanged (Test E: identical statuses).
- The accepted SA-006 test of two parallel branches still classifies each branch, and still refuses the two-branch chord
  (single-interval requirement).

### 3.2 F-C2 (Test C)

**Root cause.**
- Before: every non-Manhattan terminal patch lost the nodes on its slanted edges. The measured deficits were:
  - annulus 5.89 / 3.40 / 1.48 %;
  - rotated square 1.97 %;
  - SA-004 tapered fixture 1.29 / 3.45 %.
  All returned OK.
- After the closed-membership fix, every case conforms. Worst symmetric differences: annulus 0 / 1.3e-6 / 4.7e-8, octagon
  2.4e-7, rotated square 0, rectangles and a 0.01 µm square 0.
- Annulus R now converges monotonically from below to the analytic 0.0242703 Ω: 0.024021 / 0.024198 / 0.024250 Ω, error
  -0.082 % at h 0.1.
- Before, R was above the analytic polygon bounds (+0.068 %, SA-007 F-C2). It was closer only because the patch deficit
  compensated the discretisation error.

**Gate.** Unit tests cover the shifted equal-area shape (20 %, detected although the area matches), the missing tiny piece
(TOPOLOGY) and the excess component. They also cover the refusal path end to end: no `resistance`, no field, and
diagnostic-only values labelled NOT VALID.

**Multi-piece terminals (addendum A3).** During development, a terminal drawn as two boxes 1 nm apart was bridged by the mesh
and refused (FOOTPRINT_TOPOLOGY). The first full regression then exposed the same mechanism in MOSFET finger groups with
several contacts (k = 1): 3 failures. The mesh now refines between all patches of one contraction group (A3). After that, the
split boxes, a 1 nm sliver, a 1 nm dot and a 1 nm pinhole all conform; a needle notch is refused by the mesher
(GEOMETRY_OR_SOLVER_ERROR).
- No constructed geometry now triggers the gate. It remains a tested safety net: synthetic shifted/missing/excess fixtures,
  and an end-to-end forced failure.

**MOSFET (addendum A1).**
- The gate first refused every MOSFET preparation: finger contact groups at 41-134 %.
- Two causes:
  - Via1 landings contracted into the contact node by the model definition. These are now part of the intended patch and
    reported as model-merged.
  - Notch triangles (0.6-0.9 %), now meshed out.
- After: NMOS_NG1 (28 groups) and PS_NG10 (280 groups) conform at 0.0.

**Existing fail-safe statuses retained.** EMPTY_INTERSECTION, AMBIGUOUS_LAYER, MULTIPLE_ISLANDS.

### 3.3 Drain-side proof (Test D)

**Production vs SA-007.** Production `drain_capacity_proof` vs SA-007 E1:

| Case | Capacity | Status, with ratio |
|---|---|---|
| NG50, NG200 | 26.78 mA (stage 2) | 30 mA PROVEN (1.120); 120 mA PROVEN (4.481); 3.75 / 15 mA NOT_DECIDED_BY_BOUND |
| NG1000 | 26.87 mA | 600 mA PROVEN (22.33); 75 mA PROVEN (2.791) |

**Further checks.**
- Stage 1 (e = 0): capacity 23.48 mA (NG50).
- Both current signs give the same status.
- A current exactly at capacity is NOT_DECIDED: exceedance must be strict, after the 1e-6 setpoint tolerance.

**Adversarial cases, all UNSUPPORTED with the failing precondition named:**
- Via2 outside a stripe;
- Via2 in the drain header;
- Metal4 present;
- drain marker over Metal2;
- fixed-voltage drive;
- unknown Metal3 rule;
- no Metal3 in the technology.

**Consumers.**
- The optimiser (classification and progress) and the GUI (validation text) use the new record.
- The legacy `cutset_bound` remains, deprecated, only for SA-006 reproduction scripts.

### 3.4 Electrical non-regression (Test E)

**Method.** Same geometry, bias and mesh. Pre-SA-008 code runs from a detached worktree at b42bd2e, with a junction to the
pinned PSP runtime.

**Old code.** Exactly reproduces SA-007 (8.171074, 8.116464, 141.537294 Ω) and the SA-006 NG10 record (0.0).

**New code.**

| Case | Change vs old | Note |
|---|---|---|
| Passive | 0.0 | the first notch fix version changed it by 1.45e-5: extra refinement between separate via landings; narrowed so only triangles inside one merged patch are refined; attribution in `test_e_attribution_passive.json` |
| MOSFET NG1 | 2.6e-9 | — |
| NG10 coupled, two currents | R 3.87e-7 / 3.90e-7 | EM status (EM_FAIL / EM_PASS_IN_DECLARED_SCOPE) and every Metal3 section status identical; section currents within 3.2e-11 |

**Optimiser at the SA-007 quickstart settings.** PS_NG50 stage 1, Problem R, budget 8, h 0.15, fresh cache:
- uniform 3.341475 Ω -> incumbent 3.279394 Ω;
- SA-007 values 3.3415 -> 3.2794 Ω; the incumbent differs by -1.3e-6;
- BUDGET_EXHAUSTED, OPTIMISED_LOCAL.

## 4. GUI usability evidence (Test F, real KLayout 0.30.12 GUI)

**Method.** `tools/sa008/klayout_gui_check.py` drives the actual dialog widgets in the KLayout GUI process on copies of the
examples.
- 15 raw grabs, unedited: `screenshots/raw/`.
- The GUI scale factor (devicePixelRatio) is recorded for each grab in `test_f_gui_*.json`.
- Source GDS hashes are unchanged in every part.

**Workflows exercised.**
- **Passive.** 8.171 -> 8.116 Ω on a modified copy.
- **MOSFET.**
  - Invalid gate marker: input message, no run.
  - Valid retry: 141.5 Ω.
- **Field analysis.**
  - |K| with locked range (0–6.46 mA/µm).
  - Complete ruler: 1.000 mA consistent, EM FAIL utilisation 2.78 at the demo current.
  - Partial ruler: 500.0 µA line integral, no EM.
  - Region average.
  - Native 2.5D rendered (OpenGL available).
  - Footprint conformity line of a two-piece terminal (conforming, 0 %).
- **Optimiser.**
  - Validation shows the proof.
  - Live 8-evaluation run (875 s, separate process; the GUI stayed responsive). The search ran on revision c276c67; its baseline and final values were re-solved by **Compare** on the final code with identical R (3.341475 / 3.279394 Ω).
  - Export with sidecar; the exported GDS reopened with its provenance hash verified, and recognised as a generated
    candidate.
  - Compare draws both layouts with one locked range (0–17.56 mA/µm): baseline 3.3415 Ω EM_FAIL (2.04), optimised
    3.2794 Ω EM_FAIL (1.92).
  - Cancel of a separate PS_NG10 job: CANCELLED, exit 0, incumbent kept.
  - Unsupported layout refused with guidance.

**Defects found only in the real GUI and fixed (all re-verified in the GUI).**
1. **Region average** with the placeholder text raised an uncaught ValueError. It now returns guidance.
2. **Problem R** showed "best EM-feasible" and "minimum violation 0.0", which is meaningless because EM is not constrained.
   It is now problem-specific.
3. **Proposal counts** showed "new 0" after 8 evaluations, because the final progress record lacked the cache flags.
4. **A cancelled run** was labelled "[OK] finished", and a contradictory "no final result" was appended.
5. **Compare** never showed the optimised layout. It now opens it in its own view and toggles.
6. **The worker crashed** (exit 1) when the GUI held `progress.json` during the final atomic replace (Windows). Progress
   writes are now retried and advisory.

**Small corrections.**
- Layer names replace GDS numbers in the loss split.
- Milestone codes were removed from labels.
- A split-marker demo fixture was added and later removed (A3: it now conforms).

**Fresh launch (Test H).**
- Started KLayout with `KLAYOUT_HOME` = a new empty folder.
- The release macro was copied as the single installed file.
- Plain show-in-menu macros were not listed in our test, so the macro now registers its Tools action at start-up.

**Not tested.**
- **High-DPI.** Only the existing Windows scaling of this machine was used, as recorded per grab; no second scaling
  configuration was available or tested.
- **Keyboard and contrast.** Keyboard navigation was not tested beyond Qt defaults (form layouts, a default button). No
  contrast measurement was made; status never relies on colour alone.
- **Manual interaction.** The run was not mouse-driven by a person. Computer-use control of KLayout was declined in this
  session, so every GUI step used the dialog's own widget methods inside the real GUI process.

## 5. Resources

**Solver wall time used in SA-008 runs:** about 75 min against the 2 h planning budget, excluding the regressions.
- GUI optimiser run 875 s.
- Compare and cancel runs about 10 min in total.
- Evidence scripts about 6 min.
- Focused tests 13 min.
- Full regressions: 3 runs of about 43 min each (two found real defects).

**Limits respected.**
- One heavy job at a time.
- Free disk stayed at or above 32 GB (minimum before a run 32 GB; warning level 15 GB never reached).
- No NG200 coupled or NG1000 electrical run.
- No large optimisation campaign.
- SA-008 scratch: `validation/sa008` (git-ignored).

## 6. Full regression (Test I)

**Command.** `python -m pytest tests Testing -q -p no:cacheprovider --junitxml=docs/SA-008/evidence/test_i_full_junit.xml`.
- Final production revision `dcfbc00`. Later commits change only evidence and documents.
- PSP runtime verified AVAILABLE (rc 0) before the run.

**Result.**
- 500 collected: the expected 468 from SA-006/SA-007 (459 + 9) plus 32 new SA-008 tests.
- **500 passed, 0 failed, 0 skipped, 0 deselected.**
- Wall time 2565 s.
- 8 warnings: the existing FutureWarning of the legacy educational pipeline; no new warning.

**History of earlier full runs (failures found and fixed, none hidden).**
1. **Run 1** (release candidate 4b00ca9): 497 passed, 3 failed. Multi-contact finger groups were bridged by the narrowed
   notch rule. Fixed by addendum A3 (contraction groups).
2. **Run 2** (bccf895): 499 passed, 1 failed. An SA-005 test substitutes the reference triangulator with the original
   `triangulate()` signature, which the new keyword broke. Fixed by passing the groups through the existing `info`
   argument (dcfbc00).
3. **Run 3** (dcfbc00): 500 / 500 passed.

No test was removed or relaxed. The one intentionally changed expectation is `test_e_tapered_smooth_conductor` (SA-004),
which needed no change: it passes after the F-C2 root-cause fix.

**New tests.**
- `tests/test_sa008_cross_section.py`: F-C1 estimator, refusals, EM scope.
- `tests/test_sa008_footprint.py`: gate metric, topology, landings, refusal path, closed membership.
- `tests/test_sa008_capacity_proof.py`: SA-007 reproduction, sign/stage/boundary, adversarial geometry, workflow
  classification.
- `tests/test_sa008_gui_logic.py`: result and proof text, scope text, progress writer under a Windows file lock.

## 7. Known limitations (unchanged physics; out of scope)

**Physical model.**
- Silicon validation NOT ESTABLISHED.
- Contact/diffusion reference plane unresolved.
- Metal1 contact-segmentation convergence NOT demonstrated.
- Contact EM NOT_MODELLED.
- No electrothermal coupling.
- EM is screening at 105 °C / 11 years / DC.

**Optimisation.** PS_NG family only, bounded budget, local result. NG1000 is a coarse-mesh transfer.

**Numerical.**
- **Partial cuts.** The line integral is mesh-dependent (3.5 % at h 0.4 on the annulus).
- **Patch geometry.** Unresolvable footprints (e.g. needle notches) are refused by the mesher or the gate, not repaired.
- **Gate threshold.** The 0.5 % gate is a geometric safeguard, not an error bound on R.

**Interface.**
- **Foreground runs.** Passive and MOSFET extraction run in the KLayout process: seconds for the examples, with a busy
  cursor; there is no cancel for these.
- **Long jobs.** Only the optimiser runs in a separate cancellable process.

**Release.**
- Installation is a single macro file plus `PEOC_REPO`, running from the local repository.
- The existing ZIP installer still installs the legacy dev6 toolkit app, not this dialog. This is documented; no new
  installer was built.

## 8. Scope deviations

**Addendum A1.**
- The intended internal patch includes model-merged via landings.
- The notch mesh correction was added.

**Addendum A2.**
- The completeness rule no longer requires separation. Derivation: the consistent flux equals the edge-current sum across
  the cut's dual path.
- The F-C2 root cause was fixed instead of only refusing. As a result, the declared expectation "P2 refused at every level"
  became "P2 conforms".

**Other.**
- The F-C1 P2 check used release-valid fields rather than diagnostic-only ones.
- No example layout was added or changed (the demo fixture added during SA-008 was removed after A3).
- `Examples/README.md` was revised explicitly (labels, exercises).

## 9. Release recommendation

**Mandatory gates.** A–J all PASS. Test C of SA-007 can be closed:
- F-C1 is corrected and the estimator is always stated.
- The F-C2 root cause is fixed, and the gate remains as a tested safety net.
- The drain-side proof is in production.

**Recommendation.** Designate **0.5.0rc1** as the first stable local academic release (0.5.0), subject to the Scientific
Assessor's review.

**The release remains:**
- an academic tool;
- not silicon-validated;
- not sign-off;
- not a fabrication-ready layout generator.

**Restrictions to keep in mind.** The open physical items listed in section 7.

**Revision.**
- Implementation tag `sa008-implementation` on the final commit of branch `sa008-release`. Tags `sa006-implementation` and
  `sa007-implementation` are unchanged.
- No merge into the main branch and no push were performed; the merge decision is left to the user and the assessor.
