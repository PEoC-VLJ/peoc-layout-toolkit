# 0.5.0rc7.post1 — corrected re-publication of 0.5.0rc7 (academic pre-release, 2026-12-19)

- `Examples/sa006_results/*.json` (10 provenance records): the source path is repository-relative instead of a former
  machine-specific absolute path. Only that field changed; source SHA-256, geometry hash and identity checks are unchanged
  (`docs/release/rc7/sidecar_correction.json`).
- The two SA-010 closeout raw-record archives are no longer distributed in the ZIP (private machine paths inside;
  kept in the repository). The release builder now scans inside packaged archives.
- Release metadata: CITATION date, installation (checkout update, ZIP install, rc6 rollback), ZIP quick start.
- No change to the solver, models, profiles, algorithms or results.

# 0.5.0rc7 — integrated release candidate: Resistance Explorer, Device + Metal3 and Multilayer & Via co-design (published 2026-12-17; superseded by 0.5.0rc7.post1)

Academic pre-release candidate (research use; not production-qualified, not silicon-validated). Adds the accepted
SA-011 Resistance Explorer (passive candidate search, PASSIVE_LINEAR / PAIR_EQUIPOTENTIAL, common mesh), the SA-012
Device + Metal3 co-design (verified SG13G2 LV NMOS PS_NG50 family, matched-current nonlinear evaluation, exact-geometry
DRC/LVS status) and the SA-013 Multilayer & Via co-design (two audited references, six recipes, Contract A fixed vs
Contract B expanded resources, NOT_REPRESENTABLE / EM_FAIL / EM_UNKNOWN never counted as pass). Sensitivity: one
verified local nonlinear derivative (R_DS(on) w.r.t. ln Metal1 sheet resistance at the O25 reference, 30 mA, h 0.075 um);
other adjoint values provisional; no shape derivative. SA-010 Gaussian-process search present only as experimental,
non-default research code. Repository portability: stale absolute provenance paths resolved inside the repository with
SHA-256 identity required. Packaging: notices name the actual users of the GPL-3.0 PCell components; review archives
and files with private machine paths are left out of the release ZIP (kept in the private repository). No solver, PSP,
profile value or optimiser change for the release. Evidence: full regression 956 passed + 8 subtests on `4b1bf2c`;
`docs/release/rc7/`.

# 0.5.0rc6 — configuration and GUI hardening, multi-profile passive extraction (2026-12-06)

Academic release candidate (research use; not production-qualified, not silicon-validated). Contains the accepted
SA-009/SA-009-C1 multi-profile passive extraction (GF180MCU 1P6M/TM9K passive R/K/J, staged user-profile import) and
the rc6 hardening. **Configuration:** total number checks (no overflow on huge JSON numbers), transactional profile
import (stage, then commit), typed source metadata, export freshness re-checked after the file dialog. **GUI lifecycle:**
Clear/Close restore the layer display; results finishing while the window is closed or minimised are kept but never
drawn automatically; non-modal Help; minimise/maximise buttons; window geometry stored (`peoc-extractor-window`);
KLayout exit ends background jobs and stops an optimisation run within a 5 s grace period (only its own processes);
deferred baseline/optimised comparisons are re-verified (geometry, source, layouts, inputs, profile) before reuse,
drawing or export. No solver, PSP, profile value or optimiser change; SA-010 not included. Evidence: full regression
698 passed + 8 subtests, 0 failed/skipped (`a705418`); `docs/rc6_hardening/`. Independent manual group acceptance was
not performed (removed as a gate by the assessor, 2026-12-06).

# 0.5.0rc5 — Scientific Assessor review of rc4 (2026-12-02)

Acceptance-test A10/A11 corrected (undo and extract again before fields / 2.5D); overlay no longer refused after an undo
when the geometry equals the extracted geometry (shape counts added to change detection); stale view reference after
closing and reopening the same file fixed; USER_GUIDE wording (resistance
per unit length; excitation independence instead of "R is exact"). Evidence: worker vs in-process EM equivalence,
stability checks, Windows delivery test. No numerical change. Details: `docs/SA-008/RELEASE_CORRECTION.md`, section 7.

# 0.5.0rc4 — rc3 user acceptance failure corrections (2026-12-02)

Extraction in a separate KLayout batch process (responsive window, stage and time, Cancel run, stale results discarded;
PS_NG50 no longer "Not Responding"); one dialog per session with an operating-point line; Draw always on the source
layout; element-aware current arrows that follow the zoom; fixed image export (crash); compact, collapsible dialog;
LOSS SPLIT table; profile-derived technology labels; corrected acceptance instructions. No numerical change.
Details: `docs/SA-008/RELEASE_CORRECTION.md`, section 6.

# 0.5.0rc3 — urgent release correction (2026-12-02)

Installation fix (repository found without `__file__`), full layout awareness (edits, analysis views, no layout),
recognised examples with verified settings, candidate highlighting, and a reworked field display: |K| default,
single-layer view, numeric colour bar, log scale, genuine current vectors, image export. No numerical change.
Details: `docs/SA-008/RELEASE_CORRECTION.md`.

# 0.5.0rc2 — live layout check (2026-12-02)

After the first user acceptance test: the dialog follows the current layout, shows per-marker conductor overlaps and guides an ambiguous conductor choice; technology scope note. No numerical change.

# 0.5.0rc1 — SA-008 release candidate (2026-12-01)

Release candidate of the KLayout power-transistor resistance extractor. Details: `docs/SA-008/RELEASE_NOTES.md`.
- Cross-section current: estimator selected by cut completeness (F-C1); only complete single-interval cuts are EM-checked.
- Terminal-footprint conformity gate and its root-cause fix (closed patch membership); patch-notch mesh correction (F-C2).
- Production drain-side Metal3 capacity proof replaces the leakage-dependent bound in the optimiser.
- Dialog consolidation: grouped inputs, result headline, input check, scope/help, proof and progress display;
  single-file macro installation with PEOC_REPO.

# 0.4.0.dev6 — Installation ownership and explicit legacy migration

Hash-catalogued migration with preview-bound approval, verified external backup and rollback; truthful uninstall status; process name/PID reporting; preserved user profiles. Native test checkpoints improve diagnosis without changing PSP–PEX.

# Changelog

## 0.4.0.dev5 — 2026-10-30

- Bind all ten official LVS devices to actual diffusion/Contact/Metal1 regions, preserving shared nodes, individual geometry and junction partitions; require explicit ideal G/B declarations when physical contacts are absent.
- Keep original external Source Metal2 OPEN with no fabricated currents/R_ON. Execute ten PSP instances jointly in a separately hashed, clearly constructed five-via fixture; retain signed per-finger currents, local bias/power and external reconciliation.
- Certify actual FEM operators constructively and export an exactly equivalent positive backbone/algebraic correction to stabilize nonlinear SPICE without coefficient clipping or negative material resistors.
- Add per-via current/drop/power, actual Metal2 potential/current fields, section fluxes, mesh/pad/bias studies and explicitly assumed interconnect sensitivity. Do not claim bus improvements below resolution or uncertainty.
- Execute pinned official DRC preflight separately from LVS/electrical checks; retain violations and classify inactive RF/NQS declarations versus fatal active-model failures.
- Reuse existing MOS controls, add per-finger table/current-map result tabs and stale/in-flight invalidation. Add regression/installer/native evidence and reversible, verified workspace cleanup.

## 0.4.0.dev4 — 2026-10-29

- Compile official pinned IHP QS/NQS PSP with isolated OpenVAF/MSVC and execute ngspice-47 x64. Reproduce all 366 official DC reference points; archive model-only bias sweeps and runtime hashes.
- Execute a genuine four-terminal LVS-bound single NMOS + actual GDS PEX network. Replace intrinsic point anchors with verified finite Contact/Metal1 landing footprints; verify convergence, KCL, power, exported-netlist replay and separate local-bias MOS-only baseline.
- Distinguish secant/incremental resistance and same-model numerical verification from independent compact-model or silicon validation. Explicitly exclude device Contact/diffusion resistance from PEX to avoid adding PSP intrinsic terms twice.
- Export signed FEM operators as certified reciprocal PSD multiports rather than negative material resistors; refuse uncertifiable operators. Execute six adversarial SPICE benchmarks and retain coefficients exactly.
- Add explicit hash-pinned backend configuration, real Gate/Drain/Body/temperature/corner GUI solving, independent reference verification, invalidation and provenance exports. Native Windows Qt/PSP checks remain separate from Python regression.
- Prepare ten-finger identity inventory without equal-current or equivalent-width assumptions. Preserve original Source-disconnected/open tests and all historical releases/profiles/data.

## 0.4.0.dev3 — 2026-10-29

- Execute isolated native Windows KLayout 0.30.12 viewer/editor regressions. Fix fresh-profile Tip timeout and stale native geometry capture; select contact rulers explicitly by ID.
- Recover internal landing union contours, validate incidence/area, clip refinement to physical geometry and preserve translated-sheet equivalence.
- Add rectangle/trapezoid/triangle local-injection FEM and independent finite-volume convergence, field-energy tests, potential maps and clearly constructed via/open/bypass fixtures.
- Vendor hash-pinned official IHP LVS and PSP source closure. Recognize actual MOS devices and bind a single NMOS G/D/S/B to verified Contact/Metal1 mesh nodes.
- Add four-port configured pilot and strict ngspice/OSDI provenance adapter, KCL/power protocol validation and OPEN handling. Actual PSP execution/baseline blocked; no fabricated MOS R_ON.
- Extend reproducible source distribution with scientific artifacts and explicit native/automated evidence. Preserve all historical releases, original GDS and custom profiles.

## 0.4.0.dev1 — 2026-10-28

Selectively integrate the actual v0.3.3 port preview, probe and runtime checks over
the v0.4.0 geometry/network architecture. Check all patches, preserve hierarchy and
holes, and distinguish metal bypass topology from ideal zero-ohm electrode shorts.
The main captured-port solve uses real passive PEX, with additive ElectrodeGroup
boundaries, strict context invalidation and separate passive reports. No MOS compact
model or synthetic numerical fallback is introduced.

Fix release validation after normal pytest/cache generation in Python and PowerShell.
Hash every declared file, allow only recognized extra runtime metadata, reject
undeclared payload even under cache names, and restrict deployment to declared files.
Add regression tests for native DB/L2N, multi-polygon GUI adapters, cache installation,
profile/view/file changes, and ZIP reproducibility after tests. Native desktop Qt
and embedded ABI acceptance remain separate from headless validation.

## 0.4.0.dev0 — 2026-10-28

Consolidate v0.3.2 plus root-only work; requested v0.3.3 unavailable. Preserve a
verified complete snapshot and all historical releases/data. Canonical root build
and installation replace historical source lookups; unified version/test settings.

Correct real-geometry/hole/unit handling in the inspector. Recover all contour
segments before Delaunay face classification, verify coverage and remove synthetic
and nonconforming fallbacks. Retain signed FEM weights. Add real-layout passive
metal/cut network construction, explicit electrodes and PDK material adapter, OPEN /
SHORT classification and KCL/power checks. Preserve educational MOS estimates with
explicit metadata; no terminal MOS R_ON or silicon-validation claims.

Invalidate stale results, retain provenance in reports and fix double-counted total
width. Preserve the existing toolkit features and expose synthetic examples only by
an explicit teaching-mode request. Make KLAYOUT_HOME isolation consistent.

Build deterministic SHA-256-manifest ZIPs with complete test fixtures and the
PowerShell installer. Deploy only manifest-owned files, preserve user profiles and
unowned/modified modules, archive replacements and roll back partial failures.
Tests cover Python and real Windows PowerShell against isolated destinations.

Scientific models still pending: PSP/BSIM coupling, true MOS terminal R_ON,
independent PDK/silicon validation, contact spreading and calibrated thermal/EM.

## 0.4.0.dev2 — 2026-10-28

- Separate local D/S voltage footprints from selected resistive metal, preserving explicit Full-Plane mode and multiple patches. Read temporary native rulers; show exact yellow contact overlays.
- Validate containment and holes; invalidate results on footprint/mode changes.
- Resolve physical cut landings geometrically, then locally seed their actual intersections before conforming P1 FEM assembly; distinguish absent landings from numerical resolution failures.
- Copy native iterator coordinates before advancing transient wrappers; normalize mesh node coordinates consistently.
- Add reproducible contact-position and sub-grid-via convergence benchmarks, fixture hashes and native GUI regression macro.
- Add PDK LVS/compact-model/backend contracts without enabling an unvalidated MOS equation.
- Preserve installer SHA checks, cache exclusions, rollback and deterministic ZIP rules. No new dependencies.
