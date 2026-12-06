# SA-010 checkpoint 1: audit, historical data, analytical reference, common design space and preregistration

**Branch.** `sa010-physics-ml-optimisation`, from `6959fc6` (SA-009/C1 accepted). Directives recorded in `ffc2568`.
- **Not run:** no electrical optimisation campaign (it waits for this review).
- **Not changed:** solver, compact model, generator, historical records.
- **Not used:** LLMs, cloud, GPU.

Machine-readable evidence: `docs/SA-010/checkpoint1/` (`archive_inventory.json`, `manual_representability.json`,
`analytical_reference.json`, `preregistration.json`, `candidate_schema.json`).

## 1. Audit of the existing optimiser (SA-006)

| Component | What it does | Limitation found |
|---|---|---|
| `geometry.recognise` / `generate` | PS_NG comb/header family; header heights on N equal pad-relative stations (stage 1) + stripe-group extensions near/mid/far (stage 2); 5 nm grid; per-net Metal3 area frozen; rounding residual repaired on one station | SA-006 used **N = 4** (7.75 µm stations). The repair station width fixes the area-repair quantum (Eref2 issue, §4) |
| `search.PatternSearch` | opportunistic compass search, pairwise header transfers + extension moves, declared step ladder, feasibility-first ranking, invalid proposals cost no solve | local; one solve per poll; no use of the solved current distribution |
| `evaluate.Evaluator` / `Cache` | fixed-current coupled solve (partitioned backend) at two currents per geometry; cache keyed by geometry hash + settings + stack/runtime/**code** fingerprints | the code fingerprint covers 13 solver/geometry files; SA-007–SA-009 changed 7 of them, so **no historical record is cache-compatible now** |
| `em_scope`, `capacity_proof` | described-section Metal3 EM; drain-side cut-set capacity bound | the proof is valid only within the family and its assumptions (SA-006/SA-008); it is not universal |
| `analytic.py` | 1-D bus loss closed forms, clipped proportional width, station enumeration (SA-006 Test B) | reused here |
| `workflow.py` | GUI/CLI driver, uniform / taper / current-weighted starts | unchanged |

**Where the historical limitation comes from** (search terminations from `validation/sa006/*/*/result.json`):

| Case | Terminations | Interpretation |
|---|---|---|
| NG50 | R1, R2, Eref2, Elow2 all `STEP_MIN_REACHED` before budget (R1: 44 of 60) | **Representational:** the search converged locally in the 4-station space, but the manual taper, outside that space, is better (h 0.075: manual 3.279135 Ω vs R1 3.280816 Ω, +0.05 %) |
| NG200 | all `BUDGET_EXHAUSTED` (30/30) | **Budget-limited:** the automated designs still beat the manual taper (Elow2 1.105492 vs manual 1.110642 Ω at 120 mA, h 0.075) |
| both, EM at I_ref | `INFEASIBLE_PROVEN` (capacity proof) | **Objective/constraint definition:** no shape of the family meets Metal3 EM at the reference current |

The historical anchors are checked against the original records (SA-006 REPORT §8–9, h = 0.075 µm, fixed current,
V_GS 1.2 V). They are references, not targets.

## 2. Historical dataset (`tools/sa010/inventory_sa006.py` → `archive_inventory.json`)

| | NG50 | NG200 |
|---|---|---|
| geometry records (cache) | 143 | 120 |
| operating-point records | 286 (30 mA, 3.75 mA) | 240 (120 mA, 15 mA) |
| distinct geometry hashes / repeats / file aliases | 143 / 0 / 0 | 120 / 0 / 0 |
| families | 4 stations: 44 stage 1, 99 stage 2 (symmetric) | 30 stage 1, 90 stage 2 |
| settings variants | 1 (h 0.15, partitioned, contacts, tt, 27 °C) | 1 |
| invariant failures / failed points | 0 / 0 | 0 / 0 |
| stack fingerprint = current | 143 / 143 | 120 / 120 |
| code fingerprint = current | **0 / 143** | **0 / 120** |
| R range at I_ref (h 0.15) | 3.2786–3.3415 Ω | 1.1032–1.1655 Ω |
| median wall time per geometry (2 currents) | 56 s | 133 s |

- The totals, 263 geometries and 526 operating points, confirm the directive's numbers; these are not 526 independent
  designs.
- Labels are expected to differ from the current code only by the SA-008 mesh/patch corrections (recorded as ≤ 4e-7
  for MOSFET results). That is **not assumed**: the preregistration re-solves the four representable SA-006 seeds per
  case with the current code (as part of the common seed evaluations) and permits archive warm-start only if
  |ΔR|/R ≤ 1e-5.
- The archive's 4-station designs are exactly representable in the common 20-station space (§4). In the fair
  cold-start comparison no method sees archive labels.

## 3. Analytical reference (`optimisation/physics_reference.py`, `tests/test_sa010_reference_problems.py`, 16 tests)

| Reference | Result |
|---|---|
| Continuous bus, uniform injection (reused SA-006) | ideal taper: −25.000 % bus loss (reduction 0.25 exactly); not a total-R_ON prediction |
| Discrete stations, grid, bounds, exact area: greedy marginal allocation | equals brute force on 3 instances; active upper bound handled; reduction vs uniform 22.45 / 24.17 / 24.38 % for 4 / 10 / 20 stations |
| Prototype pairwise-transfer search (method-B correctness fixture) | reaches the exact optimum from uniform for 4 / 10 / 20 stations; rejects bound violations; detects duplicates; exact area preserved. **Needs 53 / 436 / 5,068 evaluations**: not usable as the electrical method |
| One-shot proportional reallocation h ∝ √q from one set of station losses + grid projection | equals the exact discrete optimum in one step (separable problem); the continuous relaxation is a lower bound |
| Passive sensitivity identities dR/dr_e = (i_e/I)², dR/dg_e = −(ΔV_e/I)² on 3 random networks | finite differences agree to ≤ 5.7e-7 relative; Euler check Σ r_e ∂R/∂r_e = R to 3e-16 |

**Consequence for the design of method B.** The budget (20 solves) excludes transfer-only search. One coupled solve
yields every station's Metal3 loss, which permits a whole-vector reallocation per solve. In the coupled problem the
station "weights" change with the geometry, so the step is iterated and each step solved. The identities are exact
only for a fixed linear network; they are not shape derivatives of the PSP-coupled problem, so direction checks by
finite differences are part of the protocol.

## 4. Common design space and admissible incumbents (`tools/sa010/manual_representability.py`)

- **The exact manual taper (SA-005) is a 10-station, header-only, symmetric design.** It has equal 3.1 µm stations with
  pad-relative heights 8.6 → 1.4 µm (mean 5.0 µm = uniform header, equal area).
  - Generated from the **uniform source** in a 10-station family, it is **identical on every layer** to
    `PS_NG50_TAPER.gds` and `PS_NG200_TAPER.gds` (XOR area 0), with area error 0 and the SA-006 invariants passing.
  - It is **not** representable in the SA-006 4-station family.
- **Proposed common family `sa010-common-20/1`:** 20 stations (1.55 µm), the common refinement of 3.1 and 7.75 µm, plus
  stage-2 groups near/mid/far, symmetric; 23 variables. Generated from the uniform source, these are identical on
  every layer to the original files, with invariants passing:

  | Seed | NG50 | NG200 |
  |---|---|---|
  | uniform | identical | identical |
  | manual SA-005 | identical | identical |
  | SA-006 R1 | identical | identical |
  | SA-006 R2 | identical | identical (area error +0.00275 µm², within SA-006 tolerance, same as the original) |
  | SA-006 Elow2 | identical | identical |
  | SA-006 **Eref2** | **not identical**: 0.0155 µm² Metal3 XOR | **not identical**: 0.0155 µm² |

- **Why Eref2 differs.** The SA-006 generator repairs the rounding residual on one station. Eref2's repair was a 5 nm
  step on a 7.75 µm station, which a 1.55 µm repair station cannot reproduce. Proposal: keep Eref2 as an **external
  verified incumbent** in its exact original geometry, evaluated with identical final settings, and state that the
  common space cannot express it exactly. A projected variant would be labelled "Eref2-projected". The accepted
  generator is not changed. Eref2 is the EM minimum-violation design; every resistance-track incumbent is exactly
  representable.

## 5. Proposed methods (same space, same seeds, same budget)

- **A, existing pattern search:** `search.py` unchanged, transplanted to the 20-station space; the step ladder scaled to
  the station pitch.
- **B, physics-guided deterministic.** Each solve gives the Metal3 power per station P_k; the station weight is
  q_k = P_k h_k.
  - **Step:** h ← clip(c √q, h_min, h_max), projected to the 5 nm grid with the exact quanta count by marginal gain
    (`proportional_allocation`).
  - **Stage 2:** group extensions moved by the measured lead-zone losses.
  - **Stalls:** if a reallocation does not improve, ranked pairwise transfers on the declared ladder follow.
  - Every step is solved; finite-difference direction checks on a predeclared subset (2 per case).
- **C, B + local Gaussian process.**
  - **Model:** Matérn 5/2 ARD GP, bounded length scales, noise floor 1e-8, deterministic restarts (3).
  - **Target:** direct R_ON or the residual against the separable physical predictor R0 + Σ q_k/h_k / I², chosen on
    the predeclared offline archive split before any campaign.
  - **Acquisition:** expected improvement over admissible grid candidates generated from B-moves and local
    perturbations; one exploration proposal in every four.
  - **Safeguards:** exact geometry checks and geometry-hash duplicate rejection before every solve; deterministic
    fallback to B when the fit fails or no novel admissible candidate exists.
  - **Labelling:** PREDICTED values are never reported as results (`candidate_schema.json`).
- **Dependencies (decision requested).** scikit-learn is **not installed** (also not BoTorch or GPyTorch; PyTorch CPU is
  present but will not be required). Proposal: a separate pinned optimiser environment (CPython 3.13 + scikit-learn,
  BSD-3), never imported by the KLayout GUI. The alternative is a small numpy/scipy GP with its own validation tests.
  Installing scikit-learn needs your download approval.

## 6. Preregistration and budget (`preregistration.json`, proposed: frozen only after review)

| Item | Value |
|---|---|
| Cases | NG50 first, then NG200 after a resource review; NG10 debug only; NG1000 excluded |
| Objective | R_ON = (V_D − V_S)/I_D at fixed I_ref (NG50 30 mA, NG200 120 mA), V_GS 1.2 V, V_BS 0, 27 °C, tt, contacts, PSP unmodified, SG13G2 target profile |
| Tracks | R (EM archived; a winner with violations is labelled); E (feasibility first at I_low, actual EM records, UNKNOWN never PASS) |
| Search fidelity | h 0.15 µm, both currents per evaluation (as SA-006); no coarse proxy |
| Common seeds | uniform, manual (exact), analytic taper (projected, labelled), SA-006 R1/R2/Elow2 (exact); Eref2 external |
| Search budget | 20 full evaluations per method per case = **120**; common seeds 12 (separate budget); final verification ≤ 8 fine solves per case |
| Estimated time | NG50 ≈ 1.4 h, NG200 ≈ 2.7 h of search + seeds; fine verification 2–8 h (NG200 h 0.075: 8–53 min each in SA-006) |
| Resources | one electrical worker at a time; ≤ 0.5 GB per worker at h 0.15 (SA-006 max 444 MB); SA-006 scratch policy |
| Seeds | one per method in the electrical pilot (pilot, no superiority claim); 10 repeats on cheap references |
| Data | no archive in the fair comparison. Warm start is a separate later experiment, gated by the drift check. Offline surrogate validation on an archive split by geometry hash: 60 / 20 / 20 %, seed 20261203, manifest saved before fitting |
| Winner rule | gain must exceed the paired numerical uncertainty at h 0.075, else INDISTINGUISHABLE; the incumbent is never degraded; ML promoted only with a gain beyond uncertainty or a reproducible solve reduction |

## 7. Decisions requested

1. The common family `sa010-common-20/1` (20 stations + 3 groups, symmetric), with Eref2 as an external incumbent.
2. Approval of the methods A/B/C as described, and of the budget (120 search calls + 12 common seeds + ≤ 16 fine
   solves).
3. **GP dependency:** a pinned scikit-learn optimiser environment (needs download approval) or a numpy/scipy GP.
4. The archive drift tolerance (1e-5) and the offline split, before any surrogate fitting.

## 8. Limitations of this checkpoint

- No electrical evaluation was run in SA-010. Historical values are quoted from the archived records; their
  compatibility with the current code is measured only in the campaign's seed step.
- The station-weight model behind B is exact only for the separable 1-D problem. In the coupled problem it is a
  heuristic whose every step is solved.
- One seed per method in the electrical pilot: no statistical claims.
