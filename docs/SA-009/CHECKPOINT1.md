# SA-009 checkpoint 1: technology architecture audit and analytical reference

**Branch.** `sa009-multiprofile`, created from `d30580c` (publication metadata, a descendant of `v0.5.0rc5` that changes
only documentation). The directive is recorded in `28e2376`. Tags and history are unchanged. Backups:
`C:\Users\jduro\peoc_backup\peoc_repo_2026-12-02_{b8f73fc,d30580c}.bundle` (verified).
**Scope of this checkpoint.** WP1 audit and one small analytical reference. No production code was changed; GF180
parameters have not been sourced yet (WP2, after review).

## 1. Where technology assumptions live (passive path first)

Classes: **P** = physics data that legitimately belongs to a profile; **A** = accidental SG13G2 default to remove or
generalise; **G** = deliberately SG13G2-only, to stay capability-gated.

| # | Location | Assumption | Class | Proposed action |
|---|---|---|---|---|
| 1 | `profiles/canonical.py` `TechnologyStack` | conductors (GDS, R_s, thickness, TC1, EM limits, derived elevation), cuts (GDS, endpoints, R per cut, EM limits) | P | keep; it is already generic |
| 2 | `load_canonical` | accepts only schema `peoc.technology.canonical/1` with `canonical: true` (the SG13G2 file) | A | versioned data-only schema for verified and user profiles; the SG13G2 file stays byte-identical (its SHA-256 is cited in the evidence) |
| 3 | `load_canonical` | requires `source.pdf_sha256` (SG13G2 ships a PDF; GF180 documentation is HTML/RST) | A | require a pinned source revision plus per-value references, independent of the document format |
| 4 | `load_canonical` | units: only `ohm/sq`, `ohm/cut`; any other unit raises a bare `KeyError` | A | explicit unit table with a validation message |
| 5 | `load_canonical` | thickness divided by 1000 **without reading its `unit`** (correct only because SG13G2 uses nm) | A | convert by the declared unit, refuse unknown units |
| 6 | `load_canonical` | no checks for positive or finite values, duplicate GDS numbers, layer collisions or stack order | A | WP3 validation (directive list) |
| 7 | `load_canonical` | contact layer recognised by the name `Cont` | A | declared role field (`contact`, recorded only) |
| 8 | `stack_at_temperature` | TC1 validity range −40…125 °C hard-coded | A | read the range from the profile; refuse if absent |
| 9 | `ui/probe_tool.py` `PROFILE_KEYS`, `make_stack` | fixed list: SG13G2 target/min/max + `gf180:illustrative`; no file import | A | registry: built-in verified profiles + user-imported files |
| 10 | `probe_tool.gf180_illustrative`, `extraction_job.make_stack` (duplicate) | GF180 "illustrative": Metal1 only on 34/0, R_s = 3.5e-8 Ω·m / 0.57 µm = 0.0614 Ω/sq, i.e. **resistivity divided by thickness**, citing an approximate "~35 nΩ·m" from DRM_08; no vias; COMP 22/0, Poly2 30/0, Contact 33/0 as semiconductor layers | A | keep visibly ILLUSTRATIVE until WP2; never present it as verified; remove the derived value from the selector once a verified GF180 profile exists; one definition only (no duplicate) |
| 11 | `profiles/data/*.json` (`gf180mcu_reference_v015`, ...) | legacy **3-D display** profiles (z positions, colours) for the old toolkit; **no sheet or via resistances**; GF180 mixes 0.57 µm (physical_parameters) with 0.54 µm (layer heights); a fitted transistor "calibration" | A | not usable for extraction; do not import into the new registry |
| 12 | `probe_tool.technology_summary` | capabilities keyed on `profile_id.startswith('ihp_sg13g2')` | A | derive the capability report from the profile contents (section 2) |
| 13 | `resistance/em_screening.py` | rule logic is data-driven (`current_per_width` / `current_per_line` / `current_per_cut`), but the classification and source strings name "SG13G2 Rev. 1.2 §2.15"; a profile without limits gives item-level UNKNOWN, not an overall NOT_AVAILABLE | A (texts), P (rules) | label from the profile's EM source; overall `NOT_AVAILABLE` when the profile has no EM rules; leave the SG13G2 interpretation unchanged |
| 14 | `probe_extraction.py` | any non-CANONICAL stack is labelled "ILLUSTRATIVE technology values" | A | label by the actual validation state |
| 15 | `probe_extraction.py` result | profile SHA-256 recorded only for file-loaded canonical stacks; `extraction_job` records a key such as `sg13g2:target`, not a digest | A | digest of the normalised profile in every job, cache and result record |
| 16 | `presentation.LAYER_NAMES` | SG13G2 names as display fallback | A | profile names only |
| 17 | `field_analysis` (J = K/t), `field_layout_export` (2.5D) | J only with thickness, 2.5D only with elevations; otherwise None / UNRESOLVED_ELEVATION | P | keep; expose as capabilities |
| 18 | marker defaults 9000–9003 | editable; collision with a process layer of the selected profile is not checked | A | WP3/WP4 collision check |
| 19 | `mos_extraction`, `lvs_binding`, `geometry/ihp_lvs`, `ngspice_backend` | official IHP LVS + PSP, `sg13_lv_nmos` only (`SUPPORTED_MODELS`) | G | gated: refused for every other profile |
| 20 | `optimisation/*` (`geometry`, `capacity_proof`, `em_scope`) | PS_NG family, SG13G2 layer numbers, Metal3 | G | gated: refused for every other profile |

**Programmatic loading.** The engine accepts any `TechnologyStack` object (section 3). Only the SG13G2 canonical
file loads from disk. The legacy JSON profiles load through `profiles/manager.py`, but they carry no resistances. The
GUI accepts no profile file. Stack variants exist only as SG13G2 value sets (target/min/max bounds).

## 2. Proposed capability contract

Every profile produces a capability report before Extract. A capability that is not satisfied is disabled or refused,
with the missing field named.

| Capability | Required profile data | If missing |
|---|---|---|
| Passive extraction (R, potential) | every conductor: GDS, R_s > 0; every cut: GDS, both endpoints defined, R per cut > 0 | refuse the profile |
| Sheet current K | as passive | — |
| Volume-averaged J = K/t | thickness of the layer, with unit | J column disabled for that layer |
| Native 2.5D | elevation of each layer drawn | layer listed as UNRESOLVED_ELEVATION; view disabled if none |
| EM screening | EM rules with kind, value, unit, applicability, reference conditions (temperature, lifetime, DC/AC), source | `NOT_AVAILABLE` (never PASS); contact EM stays NOT_MODELLED |
| Nonlinear device extraction | a model binding implemented and verified in code (today: SG13G2 `sg13_lv_nmos` only) | refused; a model name in a profile does not enable it |
| Optimisation | an implemented, verified design-space family (today: SG13G2 PS_NG Metal3) | refused |

**Validation states**, reported separately from the capabilities:
- `CANONICAL_VERIFIED`: source-traceable and numerically verified in this project;
- `USER_DEFINED_UNVERIFIED`;
- `ILLUSTRATIVE`;
- `SYNTHETIC` (test only).

Physical or silicon validation is a separate field: `NOT_ESTABLISHED` for every profile, SG13G2 included.

**Capability matrix today (before SA-009).**

| Profile | Passive | K | J | 2.5D | EM | MOS | Optimisation | State |
|---|---|---|---|---|---|---|---|---|
| SG13G2 target / min / max | yes | yes | yes | yes (DERIVED elevations) | yes (published limits) | `sg13_lv_nmos` | PS_NG Metal3 | canonical, numerically verified |
| GF180 illustrative | Metal1 only | yes | no | no | no | no | no | ILLUSTRATIVE (derived value) |
| User-defined | not possible | | | | | | | |

## 3. Analytical reference (`tools/sa009/checkpoint_reference.py`)

The test stack is synthetic: one conductor on layer **201/0**, a number used by neither PDK. Its R_s is an arbitrary
test value. The engine is unchanged, I = 1 mA, and the fixtures are original
(`Examples/sa009/checkpoint/`). Evidence: `docs/SA-009/evidence/checkpoint1_reference.json`. Fast regression:
`tests/test_sa009_synthetic_stack.py` (3 tests).

| Case | Expected | Observed | Verdict |
|---|---|---|---|
| 1 Strip 20 × 1 µm, footprints 1 µm, R_s 0.1 Ω/sq | R = 1.8 Ω exactly (uniform field; P1 FEM is exact for linear potentials) | 1.8000000000001 / 1.8000000000000 / 1.8000000000001 Ω at h 0.5 / 0.25 / 0.1 µm (412 / 1,624 / 10,060 triangles); max \|rel. error\| 6.1e-14; KCL ≤ 3.5e-14; power balance ≤ 6.1e-14; solver residual ≤ 4.3e-15 | PASS |
| 2 Remap 201/0 ↔ 8/0, same parameters | identical solution | R 1.98 Ω on both; element sheet currents bit-identical (max difference 0) | PASS |
| 3 All resistances ×3 at 1 mA | R, V, P ×3; K unchanged | ratios 3.0000000000 (deviation ≤ 2e-13); max relative K change 6.3e-13 | PASS |
| 4 Width step 2 µm → 0.5 µm (2-D spreading) | above the 1-D sum 1.75 Ω and converging | 1.77381 / 1.77874 / 1.78095 Ω at h 0.25 / 0.125 / 0.0625; last change 0.12 %; Richardson estimate ≈ 1.7827 Ω (observed order 1.2, limited by the re-entrant-corner singularity) | PASS (bounds and convergence; no exact value) |

SG13G2 non-regression check during the checkpoint: 8.171074 Ω (worker equals in-process) and the GUI-logic tests pass
(12 tests).

**What this shows.** The solver, mesher, field post-processing and conservation checks are independent of layer
numbering and parameter values. **What it does not show:** that any GF180 value is right (WP2); vias of a second stack;
user-profile validation (WP3).

## 4. Next steps after review, and decisions requested

1. **Profile format.** I propose one versioned data-only schema, `peoc.technology/2`, with explicit units, a
   validation state, capability data and per-value source references. The SG13G2 `/1` file keeps loading through the
   existing path, byte-identical. User files are imported as JSON only (no code), validated, and digested.
2. **GF180 (WP2).**
   - Read the official GF180MCU documentation at a pinned upstream revision.
   - Choose one documented BEOL option (metal count and top-metal thickness), for which sheet resistance per metal, via
     resistance per cut and thicknesses are all published for the **same** option.
   - If the vias or thicknesses of that option are not published, stop at a documented blocker or pick another option;
     no value is derived from resistivity.
   - Licence: the upstream PDK is Apache-2.0; confirm for the pinned revision before importing any data.
3. **Illustrative GF180 entry.** Keep it, labelled, until the verified profile exists; then remove the derived Metal1
   value from the selector. It is never upgraded to verified.
4. **Open question for the assessor.** Should EM screening for GF180 be attempted only if its rules (stack option,
   temperature, lifetime, direction) are unambiguous? Otherwise the overall status is `NOT_AVAILABLE`.
