# SA-009 — Scientific Assessor review and corrective directive

**Reviewed:** `sa009-multiprofile`, `f3164ede47f2547935ed62b5e4d53d63a2e2b39b` (`sa009-implementation`, peeled commit).  
**Disposition:** passive numerical verification accepted for the declared model and GF180MCU 1P6M/TM9K/MIM B profile; implementation acceptance pending a bounded corrective patch. No new release candidate or SA-010 implementation is authorised yet.

## Independent checks

- Cloned the supplied complete Git bundle, verified bundle and Git object connectivity, inspected all 14 tags and the publication baseline. Review ZIP: 68 payload files plus manifest; all byte lengths and SHA-256 values match. Eight archived upstream files match their recorded SHA-256 and Git blob SHA-1 values. This checks local provenance consistency, not a new retrieval from upstream.
- JUnit: 576 reported cases, 568 testcase elements, zero failure/error/skipped elements, duration 2069.209 s. Diff from `82444be` to `f3164ed` contains no production code. Full Windows suite and native GUI were not rerun by SA because KLayout and the pinned PSP runtime are unavailable here.
- Independently ran `python -m pytest tests/test_sa009_profile_validation.py tests/test_sa009_gf180_profile.py -q`: 40 passed.
- Reran the included separately assembled FVM reference for series Metal1–Via1–Metal2 and L-shaped MetalTop at all four grid sizes. Agreement with archived FVM values within 2e-11 ohm. Series extrapolation 5.17407605997663 ohm; L extrapolation 0.35961438433415144 ohm. Recorded finest FEM results and reported worst discrepancy 0.032% meet the 0.5% criterion. No claim of silicon validation.
- Reviewed the 11 successful scripted GUI steps and the Metal2 K-map export. Current direction and legend are consistent with the series fixture. Scripted evidence is not mouse-driven user acceptance.
- Source thickness 1.0025 um is indeed the TM(9KA) row under typical capacitance thickness; retain that interpretation as a model parameter, not measured physical thickness. GF180 max is a set of published maxima, not a calibrated correlated process corner. Unknown reference temperature, unavailable min via value, no GF180 EM/2.5D/MOS/optimisation remain explicit.

## Corrective requirements (SA-009-C1)

Work in a separate `sa009-corrections` branch from `f3164ed` (or clearly documented descendant). Preserve all existing tags, evidence, publication branch and original fixtures. Do not change FEM, PSP, or optimiser numerics or start SA-010. Do not push. Record every change and test.

### C1.1 — Canonical physical layer identity (blocking)

`profiles/technology.py:validate` compares GDS role strings directly. Reproduced: replacing the second synthetic conductor's GDS string with `'0' + first_conductor.gds` produces zero errors, although `_ld` in `resistance/probe_extraction.py` maps both strings to the same integer layer/datatype pair. This can assign distinct physical models to the same conductor. Similarly, marker collision detection in `ui/probe_tool.py:check_inputs` compares raw strings; review engine and GUI together.

Use a single canonical numeric layer/datatype identity throughout validation, mapping, role collision detection and marker inputs (either reject noncanonical spellings or normalise consistently). Include conductors, cuts and recorded-only roles. Test leading zero aliases, whitespace if accepted, marker-vs-process collisions, and duplicate aliases across all roles. Refuse prior to any solve. Do not alter historical profile digests or accepted files.

### C1.2 — Total validation and no implicit technology fallback (blocking)

Reproduced with mutations of `Examples/sa009/synthetic_two_metal_profile.json`:

| Mutation | Observed |
|---|---|
| `conductors[0].sheet_resistance.unit = []` | TypeError: unhashable type: list |
| `cuts[0].lower = []` | TypeError: unhashable type: list |
| `conductors[0].name = []` (with existing cut) | TypeError: unhashable type: list |
| `recorded_only = {"contacts": ["33/0"]}` | AttributeError: list has no attribute items |

`import_profile` catches ProfileError only. Validate type before indexing/membership/sorting, including nested groups, numeric range/overflow, duplicate roles, nonfinite JSON values, and malformed combinations. All invalid files should produce actionable diagnostics and preserve previous selection. If thickness and elevation are independently specified, reject unexplained contradictions or clearly document differing physical meanings; a 100 um elevation span with a 0.5 um thickness currently passes validation. Avoid arbitrary tolerances without stating the physical convention.

In `ui/probe_tool.py:_fill_layers`, a ProfileError sets index 0 and loads SG13G2. This is a confirmed implicit fallback, contrary to the directive; do not silently substitute a technology even after displaying a warning. Keep prior valid selection explicitly or invalidate and block extraction until user selects a valid profile. Verify digest mismatches after import, re-selection, config loading, and worker launch. Worker must build from the exact parsed bytes it has verified (avoid a second independent read). Test actual GUI/worker flow, not only direct `make_stack` exceptions.

### C1.3 — Fail-closed stale-result checks and export (blocking)

The full geometry hash is a useful improvement. However, `_snapshot_changed` returns False when the recorded hash or current hash is None; `poll_job` skips the snapshot check if the launch hash is missing. In addition `probe_tool.export`, `field_panel.export_raw`, `export_em` and `export_image` (when markers already exist) lack a fresh validity check. These are source-inspection findings, not a reproduced native GUI crash.

Require a valid snapshot at launch/application/reuse, or explicitly mark unverified and block current-result reuse. Check immediately before all export operations, independent of watcher visibility/timing; distinguish archived results if a deliberately separate archive workflow exists (not required here). Include relevant hierarchy, unsaved geometry, current source, profile digest and analysis inputs. Ensure changed settings or profiles cannot produce a stale image or export labelled as current. Test in-between-tick edits, missing snapshot, source/profile switches, changed settings, overlay already drawn and normal export after re-extraction. Retain the existing worker isolation, cancellation, Qt lifecycle protections. Do not broaden to new visualisation features.

### C1.4 — Configuration round trip and technology-specific reporting

`load_config` checks schema then uses required nested keys without comprehensive validation and applies controls before validating the complete payload. It saves `fields.layer` as a display string but does not restore it. Saved source SHA is on-disk only, even when unsaved geometry is selected. Validate config structure, ranges and capability compatibility before application; reject invalid config atomically; warn on geometry mismatch (including unsaved snapshot identity when applicable). Store stable layer identity and restore it after a compatible solve (or explicitly report why it cannot be restored). No silent clamping, unknown modes or fallback. Test round trip with multiple layers, partial capability and malformed settings.

`probe_tool.field_summary` unconditionally reports EM conditions 105 C / 11 years / DC even for GF180 and user profiles. Use profile-specific applicability and provenance. For GF180/custom show NOT_AVAILABLE with no borrowed SG13G2 conditions. Preserve SG13G2 published-reference interpretation and contact EM NOT_MODELLED. Check GUI, raw/report exports and help for misleading carryover.

### C1.5 — Scientific wording and reproducibility

Replace guaranteed bracket statements in REPORT with observed convergence interval; opposite-sided observed convergence alone does not establish a rigorous enclosure. Retain all original values. Correct units/labels if appropriate: FVM `cut_currents` are at 1 V, not 1 mA; normalise explicitly before comparing to FEM physical currents, and label the area-weighted K sum as an integral (not a mean) or divide by area. Add an asymmetric unequal-current via-array case, preferably small, to verify per-cut current magnitude/sign and conservation, not just symmetry and total current. Do not infer extra GF180 device/EM capabilities.

## Completion and release gate

1. Add targeted regression tests for all blocking findings and configuration/reporting issues. Report before/after reproduction and exact changed files. Re-run the affected SA-009 tests, SG13G2 passive/MOS/optimisation smoke tests, full GUI workflow with added refusal/export/config steps, and the complete regression suite on the final production revision, with raw JUnit. No NG200/NG1000 campaign. If a fix requires major architecture changes, checkpoint first.
2. Save updated evidence separately; retain original `sa009-implementation` tag and evidence. Use a new corrective commit/tag only with assessor review; do not reuse rc5 version identity for a later release. Provide a small updated review ZIP and updated bundle if convenient. Record precise revision and runtime.
3. Following review, user hands-on acceptance and rights checks, consider a new candidate (e.g. `v0.5.0rc6`, not yet authorised). Do not call it stable/sign-off/silicon-validated. Public website remains on the reviewed rc5 baseline until acceptance. Do not start SA-010 before explicit assessor acceptance.
