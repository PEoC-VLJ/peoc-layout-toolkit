# SA-007: Independent validation, research positioning and reproducibility

- **Starting point:** 4d60c3b, tag `sa006-implementation` (unchanged).
- **Directive:** `docs/directives/SA-007.md`.
- **Experimental declaration:** `evidence/experimental_declaration.md`, committed a651d71 before any new run.
- **Production code:** no change. `klayout_power_switch_extractor/` and every cache-fingerprinted file are unchanged, so the
  SA-006 cache stays valid.
- **New code:** scripts under `tools/sa007/` and two test files.
- **One documentation fix:** a button label in `Examples/README.md`.

## Verdicts

| Test | Verdict | Measured value | Evidence |
|---|---|---|---|
| A Frozen baseline | PASS | Tag `sa006-implementation` = 4d60c3b. 35 SA-006 evidence files + REPORT byte-identical to the tag. No protected path (SA-006 docs, benchmarks, finalists, package code, PDK, third_party) changed since the tag. Runtime: ngspice-47 22d5cae2…, OSDI 3d00d8fa…, PDK 5e6d592 | `evidence/sa006_errata_data.json`, `evidence/reproducibility_manifest.json` |
| B Scientific errata | PASS | Drain-side cut-set proof verified on the GDS for NG50/NG200/NG1000 (capacity 26.78 / 26.78 / 26.87 mA; I_ref ratios 1.120 / 4.481 / 22.33; NG1000 I_low 2.791) with no leakage assumption. Uncertainty, sensitivity, terminology and coverage corrections traced to frozen records (exact ratios 165.0 / 504.0 / 439.2) | `SA-006_ERRATA.md`, `evidence/drain_cutset_proof.json`, `evidence/sa006_errata_data.json` |
| C Independent passive reference | PASS (two negative findings, F-C1 and F-C2) | Finest FEM vs reference, R: P1 1.9e-12, P2 6.9e-4 (analytic), P3 1.0e-3 (own FV, Richardson), P4a 1.7e-13, P4b 1.0e-11, P4c 3.9e-4. Flux (I_line), region averages and via currents ≤ 1.0e-3 | `evidence/test_c_passive_reference.json` |
| D Independent coupling reference | PASS | 5 operating points (fixed VDS 0.05/0.1/0.6 V, fixed ID 0.5/1 mA). Coupled vs reference: R ≤ 1.5e-14, segment currents ≤ 1.3e-13, node V ≤ 3.2e-16 V. Partitioned vs reference: R ≤ 7.0e-10, currents ≤ 3.1e-10, node V ≤ 2.4e-11 V. Reference KCL ≤ 1.1e-14, power ≤ 7.6e-15. Linear control exact (6.5e-16) | `evidence/test_d_coupled_reference.json` |
| E Physical validation audit | PARTIAL PASS: audit complete; **SILICON_VALIDATION_NOT_ESTABLISHED** (not a validation pass) | Provenance verified (MDM hashes, pad map, instrument configuration). No compatible reference plane: single-SMU force/measure per terminal, one pad per terminal, no documented de-embedding, and the PSP card was fitted to these structures. Kelvin structure and protocol proposed (§5) | `evidence/test_e_physical_audit.json` |
| F Segmentation | PARTIAL PASS: study complete; convergence **NOT_DEMONSTRATED** | NG10, h 0.1 µm, k = 1/2/4/7/contacts. R changes ≤ 0.27 %; P_Metal1 0 → 1.84 µW (+105 % from k = 7 to contacts, not monotone). Mesh effect at contacts: R 0.009 %, P_Metal1 1.1 % | `evidence/test_f_segmentation.json` |
| G Prior art | PASS (search non-exhaustive, 4 sources need full-text verification) | 13 sources in an evidence matrix (5 DOI-verified). Novelty assessed: an open reproducible engineering case study; no "first / superior" claim | `evidence/prior_art.md` |
| H Reproducibility and handover | PASS | Tables and figures regenerated from frozen records; claims matrix (17 assertions); quickstart reproduced headless (passive, MOSFET, 2.5D input, small optimisation); 12 UI labels found in the code; source GDS hashes unchanged | `evidence/tables.md`, `figures/`, `evidence/claims_matrix.md`, `USER_GUIDE.md`, `evidence/test_h_quickstart.json` |
| I Regression and resources | PASS | No production code changed, so the frozen 459-test suite evidence (SA-006 Test A) is reused. Focused tests run: 9 new tests (`tests/test_sa007_*.py`) + the SA-006 test files: 49 passed, 0 failed, 0 skipped (139 s; `evidence/test_i_focused_junit.xml`); PSP runtime check AVAILABLE. New computation about 15 min in total, peak < 2 GB, no NG200 coupled or NG1000 run, no GPU dependency, disk ≥ 40 GB free | §7 |

## 1. WP1: SA-006 errata (Test B)

All corrections are in `SA-006_ERRATA.md`. The tagged record is untouched.

**Cut-set proof (E1).**
- **Why the source-side argument fails.** The SA-006 source-side argument needed a bound on |I_G| + |I_B| over the whole
  design domain, but only a sample maximum existed. The NG1000 record even states 0 A while recording up to 1.57e-7 A.
- **The drain side needs no such bound.** There the external current is prescribed, so KCL on the region Ω (drain pad,
  header beyond the first source column, lead of the pad-adjacent drain stripe) gives I_D = I_C1 + I_C2 exactly.
- **What `tools/sa007/drain_cutset.py` verifies**, directly on the GDS:
  - no layer above Metal3;
  - the drain marker lies on Metal3 only;
  - every Via2 lies in a stripe, which the recogniser never checked;
  - C1 lies above the top Via2 row;
  - Ω contains no Via2.
- **Where the separation is checked:** the source layouts, all SA-006 finalists and transfers, and the maximal admissible
  union U ⊇ M3(d) for every design d in the family, with a chord-matching argument.
- **Width bounds.** They use the measured width of the pad-adjacent drain stripe: 2.74 µm (NG50/NG200) and 2.77 µm
  (NG1000; e_max 1.665 µm). This gives 26.87 mA for NG1000.
- **Outcome.** All SA-006 INFEASIBLE_PROVEN classifications stand; NG50/NG200 at I_low are not decided by the bound. This is
  a capacity proof (scope: Metal3, published limit), distinct from sample-based EM_FAIL results.

**Uncertainty (E2).**
- The budget is empirical and paired. It is not a bound or a confidence interval.
- The area term is an engineering proxy.
- Exact ratios replace the rounded 170/510/420; ">400×" does not hold for R1, which is 165×.
- Physical-model terms (reference plane, segmentation) are outside the budget and need not cancel between candidates.

**Sensitivity (E3).**
- The record has 52 layout × scenario entries: nominal + 12 perturbations × 4 layouts, at 2 currents, h 0.15 µm. The "44
  computations" was a campaign progress count, not a record quantity.
- R1, Eref2 and combined corners were not sampled.
- The 125 °C rows use the reference EM limits.

**Terminology (E4).**
- In Problem R, "feasible" means electrically and geometrically valid.
- "OPTIMISED_LOCAL" means best within the move set and budget, not a proven local minimum.
- The best R found across all NG200 searches is the Elow2 geometry; the R2 incumbent is a different geometry.

**Coverage (E5).**
- Deletion of the `runs/` scratch, with logs preserved.
- The cache is git-ignored.
- A timeout is a computational failure, not evidence of non-convergence.

## 2. WP2A: independent passive reference (Test C)

**Reference implementation.** `tools/sa007/fv_reference.py` is a vertex-centred finite-volume solver: 5-point stencil, own
rasterisation, terminal and via treatment, assembly and post-processing, using numpy/scipy only. It shares only the
**model definition** with the FEM: sheets, ideal terminal and landing patches, lumped 9 Ω vias. Analytic references are
derived in `tools/sa007/passive_reference.py`.

| case | reference | FEM h [µm] | R error (finest) | field / current error (finest) | note |
|---|---|---|---|---|---|
| P1 rectangle 10 × 2 µm | analytic | 0.5/0.25/0.1 | 1.9e-12 | – | P1 is exact for a linear potential |
| P2 annulus (256-gon, r1 1, r2 4 µm) | analytic Rs ln(r2/r1)/2π | 0.4/0.2/0.1 | 6.9e-4 | chord flux (I_line) 1.0e-3; wedge mean \|K\| 2.6e-4, mean K 4.7e-4 | outside the polygon bounds by 0.06 %: explained by F-C2 |
| P3 asymmetric constriction | own FV, 3 grids, order 1.32 (singular patch corners) | 0.2/0.1/0.05 | 1.0e-3 | flux 6.5e-5; region averages ≤ 6.0e-5 | FEM R converges from below |
| P4a series via network | analytic | 0.5 | 1.7e-13 | – | – |
| P4b five vias, 0.5 µm strips (as declared) | own two-layer FV | 0.25/0.1/0.05 | 1.0e-11 | via currents 2.3e-11 | effectively 1-D (cuts cover the strip width) |
| P4c five centred vias, 2 µm strips (supplementary, added after P4b proved 1-D) | own two-layer FV, order 1.33 | 0.25/0.1/0.05 | 3.9e-4 | via currents 7.6e-5; region 3.9e-4 | genuine 2-D via crowding |

Targets: R ≤ 0.5 %, fields ≤ 5 %. All are met. Two deviations from the declaration, both documented in the evidence:
- **Annulus scaled.** The FEM refused the declared R_out 10 µm at h 0.1: the local refinement of the ring-terminal
  bounding box needs 640 000 points against a 200 000 budget. The geometry was halved; the targets and mesh levels are
  unchanged.
- **P4c added.** It is supplementary to the declared cases.

**Negative findings** (reported, not fixed; no production code changed):
- **F-C1.** `cross_section()['I_consistent_a']` is exact for a complete cut. On a partial chord it errs by 2–9 % and does
  not converge (P2 diagnostics: 0.17 → 1.1 → 2.3 %). `I_line` converges (≤ 1e-3).
  - **Impact on SA-006:** none. Every SA-006 EM section is a complete cut whose chord equals the described width.
  - **Impact on GUI users:** a ruler ending inside the metal must be read with `I_line`. This is documented in the user
    guide and in PITFALLS.
- **F-C2.** A non-Manhattan terminal footprint is meshed with an area deficit of 5.9 / 3.4 / 1.5 % at h 0.4 / 0.2 / 0.1,
  while the extraction still returns OK. Its `footprint_check` reports the deficit.
  - **Impact:** none on the project benchmarks, which are all Manhattan (`footprint_check` 2e-16).
  - **Proposed later fix (needs a directive):** refuse a mismatch or warn about it.

## 3. WP2B: independent coupling reference (Test D)

**The stated equivalent network.**
- 4 × sg13_lv_nmos segments: w 2.5 µm, l 0.13 µm.
- A drain ladder of 2/4/4/4 Ω, and a source ladder of 2/4/4/4 Ω in the opposite direction.
- It tests **coupling, not geometry extraction**.

**The independent reference.**
- A netlist written from scratch: plain resistors and the official wrapper.
- The same pinned ngspice-47 and OSDI, run at reltol 1e-10.
- Its own driver, raw parser and KCL/power post-processing, with no project import.

**The existing paths.** The resistors are split into 4 sub-resistors, so that the Schur reduction eliminates interior
nodes:
- `reduce_passive` + `solve_operating_point` (coupled);
- `FullOperator` + `solve_partitioned` (Newton with isolated PSP evaluations).

**Results.** All declared tolerances were met by several orders of magnitude (Verdicts table). Fixed-ID setpoints were
within 1e-9. A linear control (each device replaced by 100 Ω) matches the analytic nodal solution to 6.5e-16.

**Limits.**
- The reference shares the simulator, the PSP OSDI and the model card with the coupled path, so the agreement tests the
  multiport, reduction, fixed-current drive and post-processing. It is not an independent PSP implementation.
- The partitioned path is the more independent check of the Newton coupling.
- A harness adapter was needed: the partitioned post-processing requires a `system` for passive power (PITFALLS).
- The SA-005/006 coupled-vs-partitioned agreement on real layouts (≤ 2.1e-8) remains secondary evidence.

## 4. WP3: physical validation audit and segmentation (Tests E, F)

**Data audited** (pinned PDK archive, S540_S565.gds identical to the pinned tree):
- 767 LV-NMOS files (352 `.mdm`);
- the IHP model-vs-measurement reports (`doc/report_nmos_lv*.pdf`);
- the S540–S565 pad map;
- the S540_2 / S542_1 `dc_idvd` MDM files (hashes match SA-001).

**Findings.**
- **Instrument configuration.** Every terminal is forced (V) and measured (I) by one SMU (SMU1 D, SMU2 G, SMU3 S, SMU4 B),
  with no sense channel declared.
- **Pads.** The test structures have one pad per terminal (5 DUTs on 20 pads).
- **Unknowns.** Remote sense at the probe tips, probe contact resistance and de-embedding are not documented.
- **Reference plane.** It therefore includes at least the pads, the access metal, the contacts and the diffusion.
- **Model card.** The IHP card is fitted to these structures, and RSW1 (93.6 Ω·µm at mos_tt; traced through
  PSP103_parlist/scaling/macrodefs in SA-001) is a fitted lumped term that may absorb part of that access.
- **SA-001 comparison.** It stays exploratory: compact model only, PSP − measured = −8.0 … +4.1 Ω on S540_2/S542_1, with no
  fit.
- **Pads cannot be meshed.** The S540 pads carry about 3.4 M vias.
- **Result.** No dataset with a compatible reference plane for a distributed power device exists in the pinned PDK:
  **SILICON_VALIDATION_NOT_ESTABLISHED**.

**Proposed Kelvin structure and protocol** (for a future tape-out; nothing fabricated or simulated here):
- **Structures.** On one test die, the PS_NG50 uniform, manual taper and SA-006 layouts, plus a de-embedding set.
  - The de-embedding set: an open; a short (drain and source pads strapped in Metal3); BEOL-only replicas without the active
    device, with Metal1 shorted at the contacts; and single-finger NMOS W 5 µm / L 0.13 µm, NG1/NG10.
  - Each device terminal gets a force pad and a separate sense pad.
  - The sense taps are drawn as narrow Metal3 lines landing on the drain and source pads at the probe-marker footprint. That
    footprint defines the reference plane, identical to the 9000/9001 terminal patches of the model.
- **Measurement.**
  - Four-wire DC: force I_D, sense V_DS at the taps.
  - VGS 1.0 / 1.2 V; I_D sweeps up to and below the 15 mA screening current, with short pulses (≤ 1 ms, duty ≤ 1 %) to limit
    self-heating.
  - Chuck at 27 °C and 125 °C, with the chuck temperature logged.
  - At least 5 dies per wafer; corner and wafer IDs recorded.
- **Uncertainty sources:** SMU accuracy; sense-tap offset (from the short structure); thermal rise (from pulse-width
  variation); die-to-die spread; and the BEOL sheet and via spread, measured on the replicas and the standard PCM.
- **Comparison.** Declare the operating points and metrics beforehand, and keep the measurements as validation data: no
  refit of PSP, RSW1 or contact resistance. Check model-only (NG1) agreement before any distributed comparison, and avoid
  double counting by comparing the BEOL replicas separately.

**Segmentation (Test F).**
- **Run.** NG10, VDS 0.1 V, VGS 1.2 V, partitioned backend, h 0.1 µm, the existing modes k = 1, 2, 4, 7 and contacts (14
  rows; k = 7 is supplementary).
- **Total R is insensitive.** It changes by at most 0.27 %.
- **Metal1 is not converged.**
  - P_Metal1 grows from 0 (k = 1) to 0.38, 0.63, 0.90 and 1.84 µW; the successive changes are not monotone, with +105 %
    from 7 to contacts.
  - The equipotential-constrained Metal1 area falls from 8.0 to 0 µm².
  - The Metal1 region averages are zero inside constrained hulls. Where a region is unconstrained at both levels they agree
    within 0.1–0.2 %.
- **The mesh effect is small.** At contacts, h 0.075 vs 0.1 changes R by 0.009 % and P_Metal1 by 1.1 %. R at 0.075 µm is
  15.15803 Ω, the same as SA-004's dense backend (15.1580 Ω).
- **Verdict: NOT_DEMONSTRATED.** The finest mode is the physical limit of the representation (one ideal equipotential patch
  per contact row). What a convergence claim would need:
  - a resolved contact/diffusion model with finite contact resistance (17 Ω per cut target) and silicide sheet spreading
    between the contacts and the channel edge;
  - RSW1 handled without double counting (re-fit, or partitioned into its components), under a separate directive.

## 5. WP4: prior art and positioning (Test G)

`evidence/prior_art.md` holds the search log (16 queries, 2026-11-29), an evidence matrix of 13 sources and a novelty
assessment.

**Closest precedents:**
- Ershov et al. ISPSD 2010 (commercial R3D: distributed R_DS(on), current density, measured validation claimed);
- Gassot et al. ESSDERC 2003 (FE metal R_on of LDMOS routings);
- Sagneri et al. TPEL 2013 (layout-parameter optimisation of integrated LDMOS);
- Kniffin/Thoma/Victory (compact layout-dependent metal resistance; venue unverified);
- the open KLayout-PEX (extraction only, early stage).

**Defensible contribution:** a reproducible open-source engineering case study. It consists of an open KLayout/SG13G2
workflow with unmodified PSP coupling and independent numerical references, plus a topology-aware EM coverage and
capacity proof for a fixed-area family, and a scoped EM-constrained comparison with its negative results.

**Not supported:** "first", "superior", "publication-ready" and silicon accuracy.

**Recommended positioning:** open-source silicon / compact-modelling venues. A device or power venue would need the Test E
protocol and the full-stack comparator, whose design is in `prior_art.md` §5: same active array and terminals, full-stack
buses with official thick-metal rules, and an area-cost metric. That comparator is not built.

## 6. WP5: evidence bundle and handover (Test H)

- `tools/sa007/figures_tables.py` regenerates Tables 1–5 and 3 figures from frozen records, with the units, mesh, operating
  point and scope in every caption. Inputs and outputs are hashed in `figures_manifest.json`.
- `evidence/claims_matrix.md` maps 17 assertions to their evidence and status. Its statuses are NUMERICALLY_VERIFIED,
  SUPPORTED_WITHIN_MODEL, PROVEN_WITHIN_SCOPE and NOT_ESTABLISHED; no claim is PHYSICALLY_VALIDATED.
- `USER_GUIDE.md` is the quickstart. `tools/sa007/quickstart_demo.py` reproduces it on copies:
  - passive extraction: 8.171 Ω; Metal2-widened copy 8.116 Ω; source hash unchanged;
  - NG1 MOSFET: 141.54 Ω;
  - 2.5D analysis layout and official z() script written (rendering needs the GUI, see SA-004 Test J and SA-006 Test L);
  - the saved PS_NG50 stage-1 optimisation configuration: BUDGET_EXHAUSTED after 8 distinct evaluations, incumbent 3.2794 Ω at 30 mA (h 0.15 µm), output GDS with provenance, all invariants pass, source unchanged (530 s);
  - UI labels: the 12 quoted labels are all present in the code.
- **Documentation fix:** `Examples/README.md` said "*Start*"; the button is "*Start optimisation*".

## 7. Regression, resources and scope (Test I)

- **No production code changed.** `git diff sa006-implementation -- klayout_power_switch_extractor` is empty, and the cache
  fingerprint (CODE_FILES) is unchanged. The frozen full-suite evidence is therefore reused: 459 passed, 0 failed, 0
  skipped (`docs/SA-006/evidence/test_a_suite.json`).
- **Run in SA-007:** the 9 new tests (`tests/test_sa007_drain_cutset.py`, `tests/test_sa007_references.py`) and the SA-006
  test files: 49 passed, 0 failed, 0 skipped (139 s; `evidence/test_i_focused_junit.xml`); PSP runtime check AVAILABLE.
- **Resources:**
  - Test C 27 s, Test D 13 s, Test F 45 s, quickstart 538 s.
  - Peak memory below 2 GB per case; one job at a time.
  - Scratch under `validation/sa007/` deleted after the evidence was written; C: ≥ 40 GB free throughout.
- **No GPU, no new dependency** (matplotlib was already installed), no new campaign, no NG200 coupled or NG1000 run, no PSP
  change, no fit.

## 8. Limitations

- **Resolved numerically:**
  - passive FEM against analytic and independent FV references;
  - the PSP/network coupling against an independent netlist;
  - SA-006 comparisons within their empirical budget.
- **Approximated:**
  - ideal terminal, landing and contact patches;
  - uniform PSP channel per segment;
  - isothermal DC;
  - canonical BEOL values;
  - EM as screening against published limits.
- **Singularity-sensitive:** raw peaks at patch rims and re-entrant corners. These are reported, never compared.
- **Unsupported / not established:**
  - silicon accuracy;
  - contact-segmentation convergence of Metal1 loss;
  - EM lifetime;
  - global optimality;
  - full-stack designs;
  - non-Manhattan terminal footprints (F-C2).
- **Literature:** the search is not exhaustive, and 4 sources need full-text verification.

## 9. Closure request

Qualified closure is requested for:
- the errata, the independent numerical references (C, D), the audit (E) and the segmentation study (F), the last two with
  their negative outcomes;
- the prior-art assessment and the handover.

Physical validation remains NOT_ESTABLISHED and segmentation convergence NOT_DEMONSTRATED. Neither is labelled a success.

Proposed tag: `sa007-implementation`. No SA-008 or publication activity without assessor and user approval.
