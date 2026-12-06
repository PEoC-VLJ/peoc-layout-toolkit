# Release notes: 0.5.0rc6 (academic release candidate)

## 0.5.0rc6 (2026-12-06, rc6 closeout)
Decision: `docs/directives/rc6_closeout_and_SA-011_readiness.md`. Accepted for publication as an **academic release
candidate**, not as production-qualified or silicon-validated software. All scientific restrictions below and in
`docs/SA-009/REPORT.md` remain in force.

**Included since rc5.**
- **Multi-profile passive extraction (SA-009, SA-009-C1, accepted as the scientific development baseline).**
  Technology schema `peoc.technology/2` and a profile registry: IHP SG13G2 Rev. 1.2 (unchanged) and GF180MCU
  1P6M/TM9K, passive R/K/J only. EM, 2.5D, MOSFET and optimisation are NOT_AVAILABLE for GF180 and user profiles.
  User-profile import is unverified.
- **Configuration hardening.**
  - Huge or non-finite numbers in settings files are refused with a problem line.
  - Profile import is transactional: stage, then commit.
  - Source metadata is typed.
  - Every export checks freshness again after the file dialog.
  - Details: `docs/rc6_hardening/HARDENING.md`.
- **GUI lifecycle and usability.** Details: `docs/rc6_hardening/GUI_HARDENING.md` and `RELEASE_VERIFICATION.md`.
  - Clear overlay and Close restore the layout's layer display.
  - A result that finishes while the window is closed or minimised updates the text, but nothing is drawn until
    Draw. Reopening re-verifies it.
  - Help is a separate, non-modal window, and Esc no longer closes the extractor.
  - The window has minimise and maximise buttons, and its geometry is stored as one KLayout configuration entry
    (`peoc-extractor-window`).
  - At KLayout exit, background extractions end. A running optimisation is asked to cancel, and after 5 s only its
    own process tree is ended (`KLAYOUT_EXIT_NOTE.txt` in its work folder).
  - Baseline/optimised comparisons finished in the background are verified (geometry, source, layouts, inputs,
    profile) before reuse, drawing or export. Stale comparisons are discarded.

**Unchanged.**
- The solver, mesher, PSP coupling, profile values, EM limits and optimisation workflow.
- The installed macro `resources/PEoC_Probe_Resistance.lym`.
- SA-010 (experimental optimisation) is **not** part of rc6.

**Verification.**
- Full regression on `a705418`: 698 passed and 8 subtests, with 0 failures, errors or skips; PSP runtime AVAILABLE.
- Scripted KLayout sessions: G1–G12, G6 and G12.
- Release packages verified in disposable environments: `docs/rc6_hardening/release/`.
- **Independent manual group acceptance was not performed.** The assessor removed it as a blocking gate on 2026-12-06.
  This is a policy change, not a claim that manual acceptance took place. Scripted sessions are not mouse-driven.

**Distribution.**
- The release packages exclude `Examples/1.gds`, `Examples/inverter.gds` and the three layouts derived from
  `1.gds`. Their redistribution rights are UNCONFIRMED (`third_party/THIRD_PARTY_NOTICES.md`).
- These files remain in the private repository. The demonstration layout `sa002_demo/drain_bus_probes.gds` is one of
  them, so the package's passive demonstration uses the private repository checkout.

**Installation, uninstall and rollback.** As for rc5 (below). For rollback to rc5, point `PEOC_REPO` at a checkout of
`v0.5.0rc5`.

## Earlier release candidates (SA-008)

## 0.5.0rc5 (2026-12-02, Scientific Assessor review of rc4)
Evidence and details: `docs/SA-008/RELEASE_CORRECTION.md`, section 7. No new feature; installed macro unchanged.
- **Acceptance test A10–A11.** After the edit invalidates the result: undo, Extract again, then draw fields and open 2.5D.
- **Overlay after undo.** Draw was refused (*layout has unsaved edits*) after an undo and a new extraction. An overlay is
  now stale only if the geometry differs from the extracted geometry. Shape counts were added to the change detection.
- **Reopened file.** Extract could report *Object has been destroyed already* after a file was closed and reopened at
  the same view index; the dialog now rebinds to the current view.
- **Wording.** Resistance per unit length (not sheet resistance) decreases when a conductor is widened. "R is exact" is
  replaced by the excitation-independence and accuracy statement.
- **Evidence.** Worker vs in-process EM equivalence (identical in 5 cases), stability checks, Windows delivery test with
  KLayout closed, targeted regression 93 passed.

## 0.5.0rc4 (2026-12-02, corrections after the rc3 user acceptance test)
Root causes, verification and limitations: `docs/SA-008/RELEASE_CORRECTION.md`, section 6. Installed macro unchanged:
restart KLayout only.
- **Responsive extraction.** **Extract** runs in a separate KLayout batch process (same code and Python). The window stays
  usable; the result line shows the stage and elapsed time; **Cancel run** stops it; one run at a time; a result is
  discarded if the layout, its geometry or the settings changed meanwhile. The bottleneck report (Export EM only) follows
  the result in the same process.
- **One dialog.** Closing and reopening from Tools returns the same dialog with its settings and result. An
  *Operating point* line states the excitation (physical / NORMALISED / MOSFET bias) and whether the shown result belongs
  to the current settings. Loading the verified settings again keeps a valid result.
- **Field view.** Draw switches to the source layout's tab (not the 2.5D analysis layout); Clear restores the layer
  display; export after Clear redraws first; the image export no longer crashes KLayout.
- **Vectors.** Element-aware sampling (one arrow per cell, inside the metal), so narrow conductors keep arrows at full
  view; re-sampled after zoom and pan without a new solve; reference arrow and scale in the legend and image; shared scale
  in Compare.
- **Compact dialog.** About 40 % of the screen, on the right; scope note, marker help, advanced solver options and details
  collapsible.
- **MOSFET details.** LOSS SPLIT as a table (Ω and % of R_DS(on), per metal layer, gate/body term, identity residual).
- **Other.** Conductor choices that do not fit a newly opened layout are set back to auto with a note; technology labels
  and EM-limit naming come from the profiles; marker help refers to the Layers panel and the toolbar Box tool.
- **Unchanged.** No numerical, solver or model change (8.171 / 8.116 / 141.5 / 3.341 Ω reproduced).

## 0.5.0rc3 (2026-12-02, urgent release correction: user experience and visualisation)
Root cause, verification and limitations: `docs/SA-008/RELEASE_CORRECTION.md`.
- **Installation.** The Tools macro finds the project through `PEOC_REPO` (process or Windows registry), never through
  `__file__`, and ignores an old package copy. This fixes *Cannot import the extractor from .../salt/gf180mcu/pymacros*.
  **Replace the installed `.lym` file** with `resources/PEoC_Probe_Resistance.lym`.
- **Layout awareness.** Opened, closed and switched layouts and cells; geometry and marker edits clear stale results and
  overlays; analysis views (2.5D, Compare) never replace the source; safe state with no layout.
- **Guided configuration.** Delivered examples are recognised (SHA-256) and offer **Load verified settings** (editable,
  re-checked). For other layouts, a unique conductor under a marker is selected and reported; ambiguous candidates are
  outlined in the layout.
- **Field display.**
  - The default is |K| on the layer with the most Joule power, shown alone over a dimmed layout, with a numeric colour
    bar and a structured legend (counts for the shown layer).
  - Log scale with a distinct zero.
  - Genuine current vectors.
  - Export image with legend.
  - µm units in the 2.5D legend.
- **Technology note.** The dialog title no longer carries a fixed technology; the Task box states what the selected
  profile supports.
- **Unchanged.** No numerical, solver or model change (8.171 / 8.116 / 141.5 Ω reproduced).

## 0.5.0rc2 (2026-12-02, after the first user acceptance test)
- **Live layout check.** The dialog follows the current KLayout layout and view. It clears results that belonged to
  another layout and, under the markers, shows whether each marker has shapes and which conductors lie under it.
- **Conductor choice.** An ambiguous marker is shown before Extract, with the conductor box framed, and Extract tells you
  where to choose. Previously the result was a bare AMBIGUOUS_LAYER.
- **Technology scope.** A visible note states that IHP SG13G2 is the only verified technology.
- **Unchanged.** No numerical or model change; the installed macro file is unchanged.
- **Superseded in rc3.** The fixed "IHP SG13G2" label in the title (now the selected profile's scope note).

## 0.5.0rc1

**Status.** Release candidate of the first stable local academic release of the KLayout power-transistor resistance
extractor for IHP SG13G2.
- The stable designation (0.5.0) depends on the Scientific Assessor's review of SA-008.
- It is not a production, sign-off or certified release.

**Version scheme.** The project version line continues from `0.4.0.dev6` (frozen baseline, tag `v0.4.0.dev6-baseline`).
- `0.5.0rc1` is the first release candidate after the SA-001 to SA-008 milestones (PEP 440).
- No milestone tag has been moved.

## What changed since SA-007 (`b42bd2e`)

### Scientific corrections (production code)

**F-C1: cross-section current.** `FieldSolution.cross_section` now classifies every cut and reports a selected current
with its estimator.
- **COMPLETE cut.** Every interval of the ruler inside the conductor ends on the conductor boundary (outer edge or a
  hole), and the meshed coverage equals the drawn chord. The selected current is the consistent (KCL) flux.
  - Separation is not required. A cut that does not separate the conductor (for example, from an edge into a hole) is
    still complete. It reports `separating = false` with a note that current can bypass it, so it is not the total
    terminal current.
- **PARTIAL cut** (at least one ruler end inside the metal). The selected current is the finite-segment line integral of K.
  This value depends on the mesh.
- **Cut through an ideal patch.** No selected current (`*_UNRESOLVED`).
- **Coverage mismatch.** No selected current.
- **Refusals.** Zero-length rulers, rulers on no metal and rulers crossing two polygons are refused with a code
  (`ZERO_LENGTH`, `NO_METAL`, `AMBIGUOUS_CUT`).
- **EM.** Only complete single-interval cuts enter EM classification. Any other cut is UNKNOWN, never PASS.
- **Unchanged fields.** The raw `I_line_a` and `I_consistent_a` are unchanged.

**F-C2: terminal-footprint conformity.** Each ideal terminal patch must match its drawn footprint. This covers external
probes, MOSFET drain/source probes and finger Contact groups.
- **Measure.** Relative symmetric difference, gate 0.5 % per piece, with topology checks.
- **Otherwise.** The status is `FOOTPRINT_MISMATCH` or `FOOTPRINT_TOPOLOGY`. No resistance or field is returned, and
  nothing is cached.
- **Diagnostic-only mode.** `diagnostic_on_mismatch=True` returns the values only under `diagnostic_only`, labelled
  NOT VALID.

**F-C2 root cause.** Mesh nodes on slanted footprint edges were dropped from the terminal by an exact point-in-polygon
test. The test now uses closed membership with a 1e-9 µm tolerance (`resistance/physical_network.py`). All tested
non-Manhattan footprints now conform, and the gate remains as a safety net.

**Mesh defect found by the F-C2 gate.** A mesh triangle could have all three vertices on one terminal's patches (re-entrant
corners of a Contact ∪ Via1-landing union, or gaps between the contacts of one finger group) while lying outside them.
Such triangles were made equipotential.
- **Size.** 0.6–0.9 % excess patch area per finger contact group at h 0.15.
- **Fix.** The mesher inserts the centroids of such triangles, but only within one contraction group (`geometry/conforming.py`,
  groups passed from the network).
- **Effect.**
  - Passive results are unchanged.
  - MOSFET NG1 changes by 2.6e-9 and NG10 by 3.9e-7, with identical EM classifications (SA-008 report, Test E).

**Drain-side capacity proof in production.** New module `optimisation/capacity_proof.py`, which replaces the
leakage-dependent `em_scope.cutset_bound` in the optimiser.
- **Preconditions.** All are checked on the actual geometry and on the maximal admissible union.
- **Statuses.** `INFEASIBLE_PROVEN` (strict exceedance only), `NOT_DECIDED_BY_BOUND` or `UNSUPPORTED`.
- **Reproduces SA-007.** 26.78 / 26.78 / 26.87 mA.
- **Legacy code.** `cutset_bound` is kept, deprecated, only to reproduce SA-006 records.

### Interface
**Dialog title and tabs.**
- Title: "Power-transistor resistance extractor 0.5.0rc1 - IHP SG13G2".
- Tabs: **Extraction**, **Field analysis**, **Metal3 optimisation**. The milestone codes were removed from the labels; the
  menu entry is unchanged.

**Extraction tab.**
- **Grouped inputs.** Task, Terminals (with marker help), Mesh/solver/excitation, MOSFET operating point.
- **Headline.** A bold result line with R, bias, current, mesh and technology. The status is text (`[OK]` / `[!]`), never
  colour only.
- **New buttons.** **Check inputs** verifies the marker layers and that the layout is saved for MOSFET mode, before a
  run. **Model scope / help** shows the scope and limitations.
- **Result text.** Uses engineering units. It shows the MOSFET loss split with the gate/body identity term and the footprint
  conformity.

**Field analysis.**
- The ruler result leads with the selected current, estimator and cut status.
- EM is evaluated only for complete cuts.
- The raw estimators are shown as "Advanced".

**Metal3 optimisation.**
- A scope line.
- The capacity proof for both currents, updated with the stage and currents.
- Proposal counts: new, cache, rejected, duplicates.
- Best V_DS/I, best EM-feasible and minimum violation shown separately.
- A plain-language classification and termination reason.
- Default work directory `validation/optimiser_runs/`.
- Generated candidates are recognised and refused with guidance.

## Compatibility
**Result and export schema.** Additions only.
- New keys: `cross_section.{I_selected_a, estimator, cut_status, complete_cut, I_consistent_applicable, reason,
  intervals, separating, units}`, `footprint_conformity`, `diagnostic_only`, optimiser `capacity_proof`.
- Removed from optimiser results: `cutset_bound`, replaced by `capacity_proof`.
- A non-conforming extraction now has status `FOOTPRINT_MISMATCH` instead of OK.
- Older JSON files keep their meaning; they are evidence at their own revision.

**Cache.** The evaluation cache key contains the SHA-256 of the solver/geometry/EM sources. SA-006 cache entries are
therefore never returned to this release.
- The SA-006 caches (`validation/sa006/*/cache`, 269 entries) are kept unchanged.
- Manifest: `docs/SA-008/evidence/baseline_before.json`.

**Scripting API.** `ProbeResistanceDialog.set_inputs`, `set_mos_inputs`, `run`, `tabs` and `output` are unchanged.
`summary()` and `mos_summary()` return the detail text.

## Supported environment
| Component | Version |
|---|---|
| OS | Windows 10/11 x64 (tested on Windows 11) |
| KLayout | 0.30.x (tested 0.30.12 with its embedded Python 3.11 for the GUI) |
| Python (solver worker, tests) | CPython 3.13 with numpy, scipy, klayout (pip `klayout>=0.30.12,<0.31`), pytest |
| PSP runtime | ngspice-47 + PSP 103.6 OSDI, pinned, git-ignored (`docs/runtime/BOOTSTRAP.md`) |
| PDK | IHP-Open-PDK commit 5e6d592 (vendored, not redistributed in the release ZIP) |
| Technology values | `ihp_sg13g2_spec_rev1p2.json` (IHP SG13G2 Process Specification Rev. 1.2) |

## Known limitations (unchanged physics)
- **Silicon validation:** NOT ESTABLISHED.
- **Physical model:**
  - The contact/diffusion reference plane is unresolved.
  - Metal1 contact-segmentation convergence is NOT demonstrated.
  - Contact EM is NOT_MODELLED.
  - No electrothermal coupling.
- **EM screening:** published limits at the reference conditions; not a lifetime prediction.
- **Optimisation:**
  - Supported only for the PS_NG Metal3 comb/header family, with a bounded budget and local results.
  - NG1000 is a coarse-mesh transfer only.
- **Footprints:** non-Manhattan terminal footprints are refused unless the mesh represents them within 0.5 %. A finer mesh
  does not always help.
- **Native 2.5D:** needs KLayout with OpenGL. It extrudes 2-D sheet fields and is not a 3-D solution.

## Installation, uninstall and rollback

**Installation (verified in a fresh process with an empty KLayout home, Test H).**
1. Copy `resources/PEoC_Probe_Resistance.lym` to `<KLayout home>\pymacros\` (`%USERPROFILE%\KLayout\pymacros\`).
2. Set the user environment variable `PEOC_REPO` to the repository folder.
3. Restart KLayout.

The macro registers **Tools > Power-transistor resistance extractor (...)** at start-up. The code runs from the repository:
nothing else is copied, and no PDK, cache or user file is redistributed.

**Uninstall.** Delete the `.lym` file and the variable.

**Rollback.** Check out tag `sa007-implementation` (or `b42bd2e`) in a separate worktree and point `PEOC_REPO` at it. That
older macro shows the entry `Probe resistance / MOSFET R_DS(on) (SA-002/SA-003)` in the menu.

**Legacy installer.** The ZIP installer `tools/install/install.py` / `manage_versions.ps1` installs the legacy dev6 *PEoC
Layout Toolkit* app (`PEoC_Layout_Toolkit.lym`). It does not install this extractor dialog and is unchanged in this release.

**Dependencies.**
- KLayout 0.30.x with numpy/scipy available to its embedded Python (true for the tested installation).
- CPython 3.13 with numpy, scipy and klayout, for the optimiser worker.
- The pinned ngspice-47/PSP runtime, for MOSFET mode (`python tools/runtime/verify_psp_runtime.py`).
- No network access is needed for the saved demonstration.
