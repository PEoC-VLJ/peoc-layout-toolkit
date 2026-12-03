# SA-009 report: verified multi-technology passive extraction and general-layout usability

**Branch.** `sa009-multiprofile`, from `d30580c`, a documentation-only descendant of `v0.5.0rc5`. The final revision is
the commit tagged `sa009-implementation`. Accepted tags, the rc5 publication baseline, the backups
(`C:\Users\jduro\peoc_backup\*.bundle`) and all historical evidence are unchanged. Nothing was pushed. No new release
candidate is tagged; that is left to the assessor's review.

**Scope delivered.**
- A second, verified passive stack: **GF180MCU 1P6M, MetalTop 9 kÅ, MIM option B**.
- A data-only, versioned user-profile format with GUI import and validation.
- A capability contract enforced in the dialog and the worker.
- A full geometry snapshot for stale-result protection.
- Saved analysis settings.
- No change to the FEM, the sparse network, the PSP coupling or the optimiser numerics; SG13G2 results reproduced.

## 1. Root-cause audit (WP1)

Full table: `CHECKPOINT1.md`, section 1 (20 items).
- The numerical core was already technology-independent (checkpoint: remapped layers give bit-identical solutions).
- The blockers were around it:
  - a fixed GUI list;
  - a loader that accepted only the SG13G2 file, assumed nm thickness without reading the unit and validated almost
    nothing;
  - capabilities and EM labels keyed on the SG13G2 name;
  - no profile digest in results;
  - a GF180 "illustrative" entry built in code from resistivity divided by thickness.

How SA-009 resolves them:

| Audit item | Resolution | Where |
|---|---|---|
| fixed selector, no import | registry: built-in verified profiles + validated user imports | `profiles/registry.py`, `ui/probe_tool.py` |
| loader units / thickness unit / no validation | schema `peoc.technology/2`: explicit units, full validation, value-set availability | `profiles/technology.py` |
| capabilities by name prefix | capability report derived from profile data; device/optimisation bindings by exact profile id | `technology.capability_report` |
| GF180 illustrative (derived value) | removed from the selector and the worker; replaced by the verified profile | `ui/probe_tool.py`, `ui/extraction_job.py` |
| EM labelled SG13G2 for any stack | v2 profiles without EM rules: overall `NOT_AVAILABLE` (SG13G2 and legacy behaviour unchanged) | `resistance/em_screening.py` |
| warnings by class | label by the actual validation state | `resistance/probe_extraction.py` |
| no digest in jobs/results | spec + digest in every job; the worker refuses a changed profile; digest in the result provenance | `registry.make_stack`, `extraction_job.py` |
| marker on a process layer not detected | `MARKER_COLLISION` (engine) and the input check (dialog) | `probe_extraction._bind`, `probe_tool.check_inputs` |
| rc5 residual edit-detection gap (moves inside a bounding box) | full geometry snapshot (hierarchy transforms, markers, solve layers) | `ui/geometry_snapshot.py` |

**Capability matrix.**

| Profile | Passive | K | J | 2.5D | EM | MOSFET | Optimisation | State |
|---|---|---|---|---|---|---|---|---|
| SG13G2 target/min/max (before and after) | yes | yes | yes | yes | yes | `sg13_lv_nmos` | PS_NG Metal3 | canonical, verified |
| GF180 illustrative (before) | Metal1 only | yes | no | no | item UNKNOWN | no | no | ILLUSTRATIVE (derived value) |
| GF180MCU 1P6M/TM9K (after) | yes, 6 metals + 5 vias | yes | yes | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | CANONICAL_VERIFIED (numerical) |
| user profiles (after) | yes | yes | per layer with thickness | per elevation | NOT_AVAILABLE | NOT_AVAILABLE | NOT_AVAILABLE | USER_DEFINED_UNVERIFIED or lower |

Silicon validation is `NOT_ESTABLISHED` for every profile.

## 2. Profile schema and the GF180 source-to-parameter manifest

- **Schema** (`profiles/technology.py` docstring; template `profiles/templates/passive_profile_template.json`):
  - required: `schema`, `profile_id`, `name`, `technology`, `validation_state`, `source.description`,
    `reference_conditions.temperature_C` (may be null), `conductors[]`;
  - each conductor: `gds`, `level`, `sheet_resistance{unit, nominal, min, max, ref}`, optional `thickness`, optional
    `elevation`;
  - `cuts[]`: `gds`, `lower`, `upper`, `resistance_per_cut{...}`;
  - `recorded_only`; `em` must be null.
- **Units:** `ohm/sq`, `mohm/sq`; `ohm/cut`, `ohm/via`; `um`, `nm`.
- **Digest:** SHA-256 of the key-sorted, compact JSON.

**GF180 manifest.** Source: `google/gf180mcu-pdk` @ `de3240d` (Apache-2.0; archived 2026-09-23). The tables are stored
byte-exactly in `third_party/gf180mcu_docs_excerpt/` and checked against their git blob SHAs. Every value is asserted
equal to its source row by `tests/test_sa009_gf180_profile.py`.

| Parameter | Value (min / nominal / max) | Source row |
|---|---|---|
| Metal1–Metal5 sheet resistance | 76 / 90 / 104 mΩ/sq | Electrical Parameters 5.1, `5_General_Specification1.csv`, rows "Metal 1".."Metal 5" |
| MetalTop (9 kÅ) sheet resistance | 31 / 40 / 49 mΩ/sq | same table, row "Top metal (9kA)" |
| Via1–Via5 resistance per cut (0.26 × 0.26 µm) | – / 4.5 / 15 Ω | Electrical Parameters 5.2, `5_General_Specification2.csv` (MIN "--": no min value set) |
| Metal1–Metal5 thickness | 0.55 µm | Interconnect Spec 2.1, `3_General_conductor.csv`, "for typical cap" (cross-check: DRM 8.0 antenna table 0.54 µm) |
| MetalTop (9 kÅ) thickness | 1.0025 µm | same, row "TM (9KA)" (DRM 8.0: 0.99 µm) |
| GDS layers | Metal1 34/0, Via1 35/0, Metal2 36/0, Via2 38/0, Metal3 42/0, Via3 40/0, Metal4 46/0, Via4 41/0, Metal5 81/0, Via5 82/0, MetalTop 53/0; recorded: COMP 22/0, Poly2 30/0, Contact 33/0 | DRM 4.1, `06_Drawn_layer10.csv` |
| Stack option | 1P6M, TM9K, MIM Option B | DRM 2.10 #16; 6LM content per DRM 2.8 |
| Reference temperature | not stated by the source (recorded as null) | 5.1 / 5.2 |
| EM rules | recorded, NOT applied | DRM 14.2 Tables 14.3/14.4 |

Nothing is derived. Values are not tuned to the tests. The legacy GF180 display profiles are not used.

## 3. Acceptance tests

| Test | Outcome | Measured | Evidence | Verdict |
|---|---|---|---|---|
| A Baseline | SG13G2 passive 8.171074 Ω in the GUI session and in the worker test; full suite including passive, NMOS and optimiser tests passes; source and fixture SHA-256 unchanged in the sessions; accepted tags unchanged | 568 passed, 0 failed | `session/session.json` step 2; `evidence/full_suite_junit.xml` | PASS |
| B Profile audit | traceable GF180 stack table, units checked, explicit capability contract | 8 manifest tests | section 2; `tests/test_sa009_gf180_profile.py` | PASS |
| C GF180 references | strip, vias, overlap/open, parallel cuts, 2-D L path | table below | `evidence/gf180_references.json`; `tools/sa009/gf180_references.py`, `fvm_reference.py` | PASS |
| D Generality | unrecognised two-metal layout (layers 211/212/213), imported SYNTHETIC profile, remapping, ×3 scaling, field output, GUI without preset | remapped R, V, via currents and all element K bit-identical; R, V, P ratios 3 (1e-10); via and sheet currents unchanged | `tests/test_sa009_generality.py`; session step 6 | PASS |
| E Invalid inputs | malformed / contradictory profiles refused before any solve; unsupported quantities refused; no SG13G2 fallback | 32 validation tests (23 malformed cases, file-level refusals, status downgrade, missing value set); GUI: template refused with 7 reasons, selection unchanged | `tests/test_sa009_profile_validation.py`; session step 5 | PASS |
| F Safe workflow | single KLayout session, 11 steps, no crash, no stale result | table section 3.2 | `session/` (screenshots, `session.json`) | PASS (scripted, not mouse-driven) |
| G Reproducibility | template, original fixtures, scripts, source hashes, saved settings and JSON results | section 5 | `Examples/sa009/`, `docs/SA-009/evidence/` | PASS |
| H Regression | complete suite on the final production revision | 568 passed + 8 subtests, 0 failed, 0 skipped; PSP runtime AVAILABLE | `evidence/full_suite_junit.xml` | PASS |

### 3.1 Test C: GF180 numerical verification (nominal values, I = 1 mA)

Model: thin metal sheets, ideal equipotential terminal and via-landing footprints, lumped cut resistance, no
semiconductor current. FEM meshes h = 0.104 / 0.052 / 0.026 µm. The independent reference is a finite-volume solver
(own grid and assembly, numpy/scipy only) at d = 0.065 / 0.0325 / 0.01625 / 0.008125 µm, Richardson-extrapolated.

| Case | Reference R (Ω) | FEM R at h 0.104 / 0.052 / 0.026 | FEM finest error | FEM Richardson error | Conservation (max) | Verdict |
|---|---|---|---|---|---|---|
| 1a Metal1 strip 5.2 × 0.78 µm | 0.480000 (exact) | 0.480000 ×3 | −2.5e-11 | — | KCL 1.2e-14, power 2.5e-11 | PASS |
| 1b MetalTop strip | 0.213333 (exact) | 0.213333 ×3 | −3.9e-12 | — | KCL 1.3e-14 | PASS |
| 2 Metal1–Via1–Metal2 series | 5.174076 (FVM) | 5.171881 / 5.173132 / 5.173680 | −7.7e-5 | +6.4e-6 | KCL 2.7e-12, cut sum = I to 1.2e-10 | PASS |
| 3 1 parallel cut | 4.991396 | 4.989383 / 4.990592 / 4.990998 | −8.0e-5 | −3.9e-5 | cut sum to 3.4e-10 | PASS |
| 3 2 parallel cuts | 2.709189 | 2.706902 / 2.708332 / 2.708762 | −1.6e-4 | −9.0e-5 | per cut 0.500 / 0.500 mA (FVM: equal) | PASS |
| 3 4 parallel cuts | 1.569147 | 1.567289 / 1.568361 / 1.568743 | −2.6e-4 | −1.2e-4 | per cut 0.250 × 4 mA (FVM: equal) | PASS |
| 4 overlap without a via | OPEN expected | status `OPEN`, no resistance | — | — | — | PASS |
| 5 asymmetric L path, MetalTop | 0.359614 | 0.358953 / 0.359331 / 0.359500 | −3.2e-4 | +6.4e-5 | KCL 3.5e-14 | PASS |

- **Targets:**
  - ≤ 0.5 % against refined references: worst 0.032 % on the finest FEM mesh.
  - Conservation ≤ 1e-6: worst 3.4e-10.
- **Other checks.** Field-integrated power equals I²R to ≤ 3.3e-10. The current direction is positive in every case.
  The direction metric is the area integral of K_x over the A conductor (A·µm); the original evidence key
  `mean_Kx_on_A_layer_a_per_um` holds that integral, not a mean (corrected labels in the SA-009-C1 evidence). The FVM
  reproduces the exact strip values to 1e-11, which verifies the reference itself.
- **Observed convergence (corrected in SA-009-C1).**
  - With refinement, the FEM values increased and the FVM values decreased in every non-trivial case. For example, in
    case 2 the finest values span the observed interval 5.17368–5.17418 Ω, and both Richardson estimates lie inside it.
  - Opposite-sided convergence observed on a few levels is **not** a proof of a rigorous enclosure; no guaranteed bound
    is claimed.
  - Observed orders are FEM 1.2–1.7 and FVM about 1.35, limited by re-entrant corners and landing-patch edges.
- **Cut-current units (corrected in SA-009-C1).** The original evidence key `fvm_levels[].cut_currents_a` holds FVM cut
  currents at the 1 V normalisation, not at 1 mA. Only their split was compared above (equal in the symmetric arrays).
  The SA-009-C1 evidence normalises them to I_A before comparing them per cut with the FEM currents, and adds an
  asymmetric three-cut case (section 8).
- **What this is.** Numerical verification of the model with the published specification values; not silicon
  validation. No DRC deck was run on the fixtures; they are not claimed to be DRC-clean.

### 3.2 Test F: continuous GUI session (`tools/sa009/gui_session_sa009.py`)

The session runs in the user's KLayout, from the Tools entry, at the normal display scaling. It is driven through the
dialog's widgets by a script: **not mouse-driven**. A hands-on pass remains required before any stable release.

| Step | Result | Verdict |
|---|---|---|
| 1 Profile list | 5 entries: SG13G2 target/min/max, GF180 nominal/max; capability summary with digest | PASS |
| 2 SG13G2 baseline | R = 8.171074 Ω (background worker) | PASS |
| 3 Switch to GF180 fixture and profile | R = 5.173132 Ω at h 0.052, **identical** to the headless value; −0.018 % from the independent reference; EM `NOT_AVAILABLE` | PASS |
| 4 GF180 fields | K map on Metal2 (8,145 elements, 93 arrows) exported; EM legend `NOT_AVAILABLE`; 2.5D refused (no elevation); MOSFET mode refused in the input check; optimiser validation `NOT_AVAILABLE` | PASS |
| 5 Invalid profile import | template refused with 7 reasons; selection unchanged | PASS |
| 6 User profile on an unrecognised layout | imported (SYNTHETIC; nominal, max); no example preset; R = 1.962863 Ω; K per layer; J drawn for the layer with a thickness, all elements 'unknown' for the layer without one; settings saved | PASS |
| 7 Edit inside a bounding box | result cleared; undo + Extract: 1.962863 Ω again; Draw works | PASS |
| 8 Cancel and restart | cancelled, worker gone; restart R = 1.965115 Ω (h 0.026) | PASS |
| 9 Source switch with the wrong profile | SG13G2 layout with the user profile: layout check "over no conductor", Extract `EMPTY_INTERSECTION`; loading the saved settings warns "DIFFERENT layout"; SG13G2 again 8.171074 Ω | PASS |
| 10 Draw / Clear / export | layer display restored exactly; image after Clear; JSON written | PASS |
| 11 Close all, reopen | "No layout open"; reopened | PASS |
| Sources | SHA-256 of the fixtures and the profile unchanged | PASS |

## 4. Regression (test H)

- **Complete suite** (`tests/` and `Testing/`), run on production code identical to commit `82444be`; only
  documentation and the review-package script changed afterwards: **568 passed, 8 subtests passed (576 JUnit cases),
  0 failed, 0 skipped**, 34.5 min. Evidence: `evidence/full_suite_junit.xml`.
- PSP runtime verification (`tools/runtime/verify_psp_runtime.py`): `AVAILABLE`, no problems (required, not skipped).
- SA-009 tests: 55 in six `tests/test_sa009_*.py` files (synthetic stack 3, GF180 manifest 8, validation 32, worker
  profiles 4, geometry snapshot 4, generality 4). The reference scripts' JSON evidence comes in addition.
- Test count grows from 500 (SA-008) by the SA-009 tests and the rc4/rc5 tests added since.
- SG13G2 non-regression inside the suite: passive, NMOS, optimiser, field, EM, GUI-logic and delivery tests all pass.
  The 13 accepted tags are unchanged; this milestone adds only `sa009-implementation`.
- **Verdict H: PASS.**

## 5. Reproducibility (test G)

- **Profiles:**
  - GF180: `profiles/verified/gf180mcu_1p6m_tm9k_mimB.json`;
  - template: `profiles/templates/passive_profile_template.json`;
  - synthetic example: `Examples/sa009/synthetic_two_metal_profile.json`.
- **Original fixtures** (project licence, regenerated by their scripts):
  - `Examples/sa009/checkpoint/` (`tools/sa009/checkpoint_reference.py`);
  - `Examples/sa009/gf180/` (`gf180_references.py`);
  - `Examples/sa009/synthetic/` (`make_synthetic_fixtures.py`).
- **Evidence:** `evidence/checkpoint1_reference.json`, `evidence/gf180_references.json`, `session/session.json`; the
  saved settings and the exported result of the session are in `evidence/session_outputs/`.
- **Review package:** `docs/SA-009/SA-009_review.zip` with `MANIFEST.json` (SHA-256 of every file).
- **User manual addendum:** `USER_GUIDE_ADDENDUM.md`.
- **Feasibility note (§8):** `FEASIBILITY.md`.

## 6. Limitations

- **Resolved:**
  - user and second-technology passive profiles;
  - capability gating;
  - profile digest in jobs and results;
  - edits inside a bounding box (snapshot).
- **Approximated (model, unchanged):**
  - thin sheets with uniform current through the thickness;
  - ideal landing and terminal patches;
  - lumped vias.
- **Singularity-sensitive:** local |K| peaks at re-entrant corners and patch edges are mesh-dependent (reported raw;
  observed convergence order about 1.2–1.7).
- **GF180:**
  - **not available:** EM (rules recorded, not applied), native 2.5D (no elevations), MOSFET, optimisation;
  - **not covered by this profile:** the 2–5LM options (top drawn metal follows MetalTop rules), dummy fill (datatype
    4), metal slots (datatype 3), MIM layers;
  - **not available:** the min value set (via MIN not published); the reference temperature is unknown.
- **User profiles:**
  - no EM rules accepted in this release;
  - no temperature model;
  - a wrong profile with identical layer numbers cannot be detected automatically.
- **Not validated:** silicon validation for any profile. GUI checks are scripted. A personal hands-on pass is required
  before a stable claim.
- **Other:**
  - The old SA-002 demo script (`tools/sa002/klayout_demo.py`) selected the removed illustrative GF180 entry by index
    3; that index now selects GF180 nominal. Historical evidence is unchanged.
  - Sections 6 and 7 of the rc5 report remain valid for SG13G2.
