# SA-009-C1: corrections after the Scientific Assessor review

**Branch.** `sa009-corrections`, from `f3164ed` (`sa009-implementation`, unchanged). Directive:
`docs/directives/SA-009_assessor_review.md`. Final revision: the head of `sa009-corrections`, recorded in the C1 review package manifest. No new tag: a corrective tag needs assessor review.
- **Preserved:** all 14 tags, the original SA-009 evidence (`docs/SA-009/evidence/`, `docs/SA-009/session/`,
  hash-checked), the original fixtures (restored byte-exactly after a rerun) and the rc5 publication baseline.
- **Not done:** no push, no new release candidate, no SA-010 / SA-020 work.
- **Not changed:** the FEM, PSP and optimiser numerics.

**Reproduction.** `tools/sa009_c1/reproduce_findings.py` was run on the uncorrected code (`findings_before.json`) and on
the corrected code (`findings_after.json`):

| Finding | Before | After |
|---|---|---|
| Unhandled exceptions from malformed profiles (list-typed unit / lower / name, recorded group as list) | 8 (TypeError, AttributeError) | 0: every case is a ProfileError with reasons |
| Invalid profiles accepted (leading-zero aliases conductor/cut/recorded; 100 µm elevation over 0.5 µm thickness) | 4 accepted, 0 errors | 0: all refused |
| Engine: marker `0211/0` aliasing process layer 211/0 | not detected (`CONFLICTING_TERMINALS` by coincidence) | `MARKER_COLLISION` |
| `NaN` token in a profile file | read as NaN | refused when parsed |

## C1.1 Canonical physical layer identity (blocking): corrected

- **Root cause.** Validation and collision checks compared GDS *strings*, while the engine parses them to integers.
- **Fix.**
  - Profiles must spell roles canonically (`L/D`, no leading zeros or spaces). A noncanonical spelling is refused with
    the canonical form suggested.
  - All role collisions (conductors, cuts, recorded layers) compare the integer pair.
  - Marker inputs are parsed tolerantly to the same pair (`layer_id`) and compared with every role in the engine
    (`MARKER_COLLISION`, new `INVALID_MARKER`), in the dialog's input check and in settings files.
  - No historical profile or digest changed: the SG13G2 and GF180 files are already canonical.
- **Tests:** `tests/test_sa009_c1_profiles.py`: alias cases across all roles, engine alias cases, layer-identity helpers.

## C1.2 Total validation and no implicit technology fallback (blocking): corrected

- **Validation.** `validate()` type-checks every field before membership, sorting or arithmetic. It refuses:
  - non-finite and too-large numbers (including JSON integers that overflow a float) and booleans used as numbers;
  - malformed nested groups and duplicate roles;
  - non-finite JSON tokens (`NaN`, `Infinity`) at parse time.
- **Thickness versus elevation convention.** `elevation` gives the surfaces of the same conductor whose thickness is
  given, so top − bottom must equal the thickness within 1 nm (the resolution of values in µm with three decimals).
  Otherwise the profile is refused.
- **No fallback.** A refused selection keeps the previous valid selection and says so. If there is none, the stack is
  invalidated and Extract is blocked. SG13G2 is never substituted. Import turns any failure into a refusal.
- **Exact bytes.** The registry reads each profile once and builds from those bytes. At job launch `freeze_spec` embeds
  the verified bytes in the job; the worker builds from them and refuses a digest mismatch. `load_canonical` accepts
  the verified bytes; the SG13G2 file is unchanged.
- **Digest checks:**
  - on import;
  - on (re-)selection;
  - on settings loading (by digest);
  - at launch (file changed between selection and Extract: refused);
  - in the worker (tampered content: refused).
- **Tests:** `test_sa009_c1_profiles.py`: 40 malformed-type cases, 600 deterministic fuzzed mutations (validation never
  raises, loading raises only ProfileError), non-finite tokens, worker-from-frozen-bytes. GUI session steps 2–3.

## C1.3 Fail-closed stale-result checks and export (blocking): corrected

- **Fail closed.** A missing snapshot at extraction, an unreadable current snapshot, or a different one means the
  result is unverified:
  - launch without a readable snapshot is refused;
  - a result arriving without a launch snapshot is discarded;
  - Draw and reuse use the full snapshot every time, with no unsaved-edits shortcut;
  - the watcher keeps a cheap tick, which only invalidates sooner.
- **`verify_current(action)`**, run immediately before Export JSON, raw fields, EM screening and image export, whether
  or not an overlay is drawn, and independent of watcher timing. It checks:
  - the source layout/cell;
  - the full geometry snapshot (hierarchy, unsaved edits);
  - analysis inputs and profile (key + digest);
  - the file hash;
  - the result's profile digest.

  A refusal clears the result and writes nothing. Fields shown by the optimiser's Compare are a separate, labelled
  analysis of files on disk and are exempt. Worker isolation, cancellation and the Qt lifecycle safeguards are
  unchanged.
- **Tests.** `test_sa009_c1_reporting.py`: OverlayState with geometry changed or unverifiable. GUI session steps 4–7,
  each with no event processing between change and export: in-between-tick edit, missing snapshot, unreadable snapshot
  at launch, changed settings with an overlay drawn, profile switch, source switch, normal export after re-extraction.

## C1.4 Settings round trip and technology-specific reporting: corrected

- **Settings.**
  - **Atomic validation:** a settings file is fully validated before anything is applied (structure, types, ranges
    against the controls' limits with no clamping, profile digest, marker validity and collision, conductor membership,
    field mode against capability: EM, J). Any problem refuses the file and nothing changes.
  - **Field layer:** saved by its GDS identity (or `ALL`) and restored after the next compatible solve, or reported if
    absent.
  - **Source identity:** the saved source includes the geometry snapshot, so unsaved geometry is compared too; a
    difference is applied with a visible warning.
- **EM reporting.**
  - `field_summary` takes the EM conditions from the profile's own EM report. Without EM rules it states
    `NOT_AVAILABLE`, with no borrowed conditions.
  - SG13G2 is unchanged: 105 °C / 11 years / DC; contact EM `NOT_MODELLED`.
  - The help text labels the SG13G2-only parts (MOSFET, optimisation, the EM conditions) and appends the selected
    profile's capability report.
  - The EM export of a GF180 or user profile carries status `NOT_AVAILABLE` (session step 6).
- **Tests.** `test_sa009_c1_reporting.py` (help text). GUI session step 8: six malformed settings files refused
  atomically (controls unchanged); the valid round trip restores layer 213/0 after Extract. Step 9: GF180 details show
  EM `NOT_AVAILABLE` with no 105 °C / 11 years.

## C1.5 Scientific wording and reproducibility: corrected

- **REPORT §3.1.** "bracketed" is replaced by the observed convergence interval, explicitly not a rigorous enclosure.
  Notes were added on the original evidence keys: `cut_currents_a` is at 1 V; `mean_Kx_...` is an area integral.
- **Reference script.**
  - FVM cut currents are stored at 1 V and normalised to I_A before per-cut comparison.
  - The direction metric is the area integral of K_x, plus a true mean.
  - New case 6: Metal5 → Via5 → MetalTop, three cuts.
- **C1 evidence** (`gf180_references_c1.json`): every original case reruns **bit-identically** (FEM and FVM R values),
  and the original evidence file is unchanged.

  | Case 6 quantity | Value |
  |---|---|
  | Per-cut currents | 0.3792 / 0.3108 / 0.3100 mA, clearly unequal (22 % spread) |
  | FEM vs independent FVM per cut | ≤ 3.8e-5 of I, signs agree |
  | Sum of cut currents | I to 6e-11 |
  | R | 2.262739 Ω (FVM Richardson); FEM finest −0.035 %, Richardson −0.015 % |
- **Fixtures.** The rerun had rewritten the original fixtures: GDS headers carry a write timestamp; the geometry and
  results were identical. The fixtures were restored from Git, and all fixture writers now refuse to overwrite an
  existing file.

## Verification

| Check | Result | Evidence |
|---|---|---|
| Targeted C1 tests | 63 (`test_sa009_c1_profiles.py` 60, `test_sa009_c1_reporting.py` 3) | pass |
| Affected SA-009 / GUI-logic / field tests | pass (rerun after each package) | commit messages |
| GUI session (10 steps, KLayout, Tools entry, scripted, not mouse-driven) | all PASS; SG13G2 8.171074 Ω; synthetic 1.962863 Ω; GF180 5.171881 Ω; sources unchanged; no crash | `session/session.json`, PNGs |
| Complete suite + PSP runtime | **631 passed + 8 subtests (639 JUnit cases), 0 failed, 0 skipped**, 24.1 min, on `8b683ee`. PSP runtime `AVAILABLE`. After it, only line endings of `registry.py` and `gf180_references.py` were restored to LF (`git diff --ignore-cr-at-eol` empty), plus documentation and the package script | `full_suite_junit.xml` |

## Changed files (`git diff --stat f3164ed..final`)

```
     Examples/sa009/gf180/asymmetric_three_cuts.gds     |  Bin 0 -> 554 bytes
     docs/SA-009/REPORT.md                              |   19 +-
     docs/SA-009/corrections_c1/CORRECTIONS_C1.md       |  144 ++
     docs/SA-009/corrections_c1/findings_after.json     |  260 ++++
     docs/SA-009/corrections_c1/findings_before.json    |  224 +++
     docs/SA-009/corrections_c1/full_suite_junit.xml    |    1 +
     .../SA-009/corrections_c1/gf180_references_c1.json | 1605 ++++++++++++++++++++
     docs/SA-009/corrections_c1/session/01_sg13g2.png   |  Bin 0 -> 58758 bytes
     .../session/02_profile_refused_no_fallback.png     |  Bin 0 -> 57097 bytes
     .../corrections_c1/session/06_normal_export.png    |  Bin 0 -> 49834 bytes
     .../session/08_config_round_trip.png               |  Bin 0 -> 76382 bytes
     .../session/09_gf180_em_not_available.png          |  Bin 0 -> 58355 bytes
     docs/SA-009/corrections_c1/session/session.json    |  188 +++
     docs/directives/SA-009_assessor_review.md          |   60 +
     .../profiles/canonical.py                          |    7 +-
     .../profiles/registry.py                           |   44 +-
     .../profiles/technology.py                         |  303 ++--
     .../resistance/field_display.py                    |    4 +-
     .../resistance/presentation.py                     |   13 +-
     .../resistance/probe_extraction.py                 |   14 +-
     klayout_power_switch_extractor/ui/field_panel.py   |   35 +
     klayout_power_switch_extractor/ui/probe_tool.py    |  365 +++--
     tests/test_sa009_c1_profiles.py                    |  159 ++
     tests/test_sa009_c1_reporting.py                   |   42 +
     tools/sa009/checkpoint_reference.py                |    3 +-
     tools/sa009/gf180_references.py                    |   52 +-
     tools/sa009/make_synthetic_fixtures.py             |    5 +-
     tools/sa009_c1/gui_session_c1.py                   |  244 +++
     tools/sa009_c1/make_review_zip_c1.py               |   43 +
     tools/sa009_c1/reproduce_findings.py               |   83 +
     30 files changed, 3692 insertions(+), 225 deletions(-)
```
Plus `docs/SA-009/corrections_c1/SA-009-C1_review.zip` (review package).

## Remaining restrictions

- GUI checks are scripted, not mouse-driven. A hands-on user acceptance pass is still required.
- Unchanged from SA-009:
  - **GF180:** EM, 2.5D, MOSFET and optimisation are not available; no min value set; the reference temperature is
    unknown; GF180 max is a set of published maxima, not a correlated corner; the thickness is the typical-capacitance
    model value, not a measured thickness.
  - **Other:** silicon validation is not established for any profile; a wrong profile with identical layer numbers
    cannot be detected.
- The watcher's cheap tick still hashes only while unsaved edits exist (performance). Correctness does not depend on
  it, because every reuse and export re-checks fully.
- No new release candidate. `v0.5.0rc6` is not authorised; the public website stays on the rc5 baseline.
