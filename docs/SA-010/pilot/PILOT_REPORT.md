# SA-010 bounded electrical pilot (one seed): results for scientific review

**Branch** `sa010-physics-ml-optimisation` (from `6959fc6`).
- **Directives:** `docs/directives/SA-010_checkpoint1_decision.md`, `docs/directives/SA-010_pilot_discussion.md`.
- **Preregistration:** `preregistration_amended.json`, frozen in `127ef2c` before any electrical pilot solve. The offline split
  was frozen in `1858293`, before any fit.
- **Not done:**
  - the 12-seed campaign;
  - any electrical solve beyond the authorised budget;
  - LLM, cloud or GPU use;
  - SA-020;
  - merges with `rc6-config-hardening`;
  - changes to the solver, PSP, generator or historical records.

Raw data sits next to this file:

| File | Content |
|---|---|
| `PS_NG50/`, `PS_NG200/` | `pilot_<case>.json` + logs |
| `pilot_summary.json` | summary of both cases |
| `loss_decomposition.json` | loss decomposition |
| `gp_and_direction_diagnostics.json` | GP and direction diagnostics |
| `offline_*.json` | offline split and GP validation |
| `analytic_replay.json` | analytical replay |
| `figures/` | figures |

## 1. Verdicts per required evidence item

| Item (decision §5) | Status | Measured | Evidence |
|---|---|---|---|
| Best verified incumbent and best new candidate | REPORTED | §2 | `pilot_summary.json` |
| R_ON vs evaluation count; vs cumulative wall time | REPORTED | figures | `figures/r_vs_evaluations.png`, `r_vs_walltime.png` |
| Geometry, area, connectivity invariants | PASS | all 86 (NG50) and 94 (NG200) solved records pass the invariants; every area error is within its family tolerance (common family max 0.00375 of 0.003875 µm²; Eref2 in its SA-006 family 0.01125 of 0.019375 µm², as the original) | `pilot_<case>.json` (`invariants`) |
| EM screening and feasibility | REPORTED (no EM-feasible R design) | every finalist `EM_FAIL` at I_ref (max utilisation NG50 1.92, NG200 6.09); `EM_PASS_IN_DECLARED_SCOPE` at I_low; capacity proof `INFEASIBLE_PROVEN` at I_ref still applies to the 20-station family | §6 |
| GP prediction, calibration, acquisition, fit | REPORTED | §5 | `gp_and_direction_diagnostics.json`, `offline_gp_validation.json` |
| Fine-mesh comparison of distinct finalists | PASS (B, C IMPROVED; A WORSE) | §2 | `pilot_<case>.json` (`fine`) |
| Peak memory, storage, failures, reproducibility | REPORTED | §7 | |
| Drift check (1e-5) | PASS | max 1.42e-6 (NG50), 2.12e-6 (NG200), 10 operating points each | `drift` |
| Capacity-proof revalidation | PASS | identical maximal union (region hash) and status, 4- vs 20-station family | `capacity_proof_revalidation` |

## 2. Resistance results

All values: R_ON at I_ref, V_GS 1.2 V, fine mesh h 0.075 µm, all solved now with the current code.

- **Coarse (h 0.15) baselines:** uniform NG50 3.341475 Ω, NG200 1.165531 Ω.
- **Historical-optimiser reference:**
  - NG200: SA-006 Elow2 is the common start.
  - NG50: SA-006 R1 = R2 = Elow2 (one geometry). Its h 0.075 value, 3.280816 Ω, is quoted from SA-006; it was not re-solved
    fine here.
  - Its h 0.15 value reproduces within 1.2e-6.

| Design | NG50 R (Ω) | Δ vs start | NG200 R (Ω) | Δ vs start |
|---|---|---|---|---|
| Common start (NG50: projected analytic taper; NG200: SA-006 Elow2) | 3.277232 | 0 | 1.105492 | 0 |
| Manual SA-005 taper (exact) | 3.279136 | +1.90 mΩ (WORSE) | 1.110643 | +5.15 mΩ (WORSE) |
| SA-006 historical best | 3.280816 (SA-006) | +3.58 mΩ | 1.105492 (= start) | 0 |
| Eref2 external (exact, EM minimum-violation design) | 3.293908 | +16.68 mΩ (WORSE) | 1.110720 | +5.23 mΩ (WORSE) |
| A pattern search: best new | 3.280264 | +3.03 mΩ (WORSE) | 1.107303 | +1.81 mΩ (WORSE) |
| B physics reallocation: best new | 3.275274 | −1.96 mΩ (IMPROVED) | 1.101366 | −4.13 mΩ (IMPROVED) |
| C physics + GP: best new | **3.272754** | **−4.48 mΩ (IMPROVED)** | **1.099189** | **−6.30 mΩ (IMPROVED)** |

**Relative gains of the best design (C):**

| Reference | NG50 | NG200 |
|---|---|---|
| Common start | −0.137 % | −0.570 % |
| Manual taper | −0.195 % | −1.031 % |
| SA-006 historical | −0.246 % | −0.570 % |
| Uniform (h 0.15, paired with C at h 0.15) | −2.12 % | −5.88 % |

**Paired verdict rule** (preregistered): u = |ΔR_fine − ΔR_coarse|.

| Case | u range | Effects | Effect / u |
|---|---|---|---|
| NG50 | 1.1e-6 – 1.9e-5 Ω | 1.96–4.48 mΩ | at least 100× |
| NG200 | 5e-6 – 3.8e-5 Ω | 1.81–6.30 mΩ | at least 50× |

**Effect of the larger design space vs the effect of the search:**

| Effect | NG50 | NG200 |
|---|---|---|
| Larger space alone: best common seed − best 4-station seed (h 0.15, no search) | −3.51 mΩ (the projected analytic taper, which the 4-station family cannot express) | 0 (the start is a 4-station design) |
| Search, fine mesh | B −1.96, C −4.48 mΩ | B −4.13, C −6.30 mΩ |

None of the new best designs can be expressed in the 4-station family. The search gains therefore rely on the larger space,
but they come from the search, not from a seed.

## 3. Numerical vs engineering significance

- **Numerically significant.** The B and C gains exceed:
  - the paired mesh uncertainty by at least 50×;
  - the code drift (≤ 2.1e-6 relative) by at least about 280×.

  They are therefore not mesh or solver noise. One seed per method gives no statistical statement on method ranking.
- **Small in engineering terms.**

  | Comparison | Gain |
  |---|---|
  | Best over the common start | 0.14 % (NG50), 0.57 % (NG200) |
  | Best over the manual taper | 0.20 % (NG50), 1.0 % (NG200) |
  | Uniform → shaped header (mostly captured by the seeds already) | 2.1 % (NG50), 5.9 % (NG200) |

  - The process tolerance of the Metal3 sheet resistance (profile min/max value sets) is far larger than 0.6 %. Whether the
    ranking survives across corners has **not** been checked: the pilot used the target value set only.
  - At engineering scale the pilot shows a ceiling, not a breakthrough.

## 4. Loss decomposition

Existing records, no new solve: `loss_decomposition.json`. Energy-equivalent split R_part = P_part / I_D².

| Part | NG50 start | NG50 C | NG200 start | NG200 C | NG200 uniform (h 0.15) |
|---|---|---|---|---|---|
| R_ON (Ω) | 3.2772 | 3.2728 | 1.1055 | 1.0992 | 1.1655 |
| PSP devices | 2.7176 (82.9 %) | 2.7174 (83.0 %) | 0.6990 (63.2 %) | 0.6985 (63.5 %) | 0.7032 (60.3 %) |
| R_ideal (all segments at the external bias) | 2.6800 | 2.6800 | 0.6700 | 0.6700 | 0.6700 |
| Metal3 | 0.2590 (7.9 %) | 0.2544 (7.8 %) | 0.3078 (27.8 %) | 0.3032 (27.6 %) | 0.3650 (31.3 %) |
| Vias (all cut layers) | 0.2648 (8.1 %) | 0.2647 (8.1 %) | 0.0749 (6.8 %) | 0.0745 (6.8 %) | 0.0757 (6.5 %) |
| Metal2 | 0.0273 | 0.0278 | 0.0216 | 0.0209 | 0.0197 |
| Metal1 | 0.0085 | 0.0085 | 0.0021 | 0.0021 | 0.0020 |

- **Device debiasing** (devices − R_ideal) is small: 0.038 Ω (NG50) and 0.029 Ω (NG200).
- **NG50** is device-dominated (83 %). Even a lossless Metal3 would bound the gain at about 7.9 % of R_ON, and that bound is
  not reachable at fixed metal area.
- **NG200:**
  - Metal3 is 28 % of R_ON, and the search reduced it only from 0.3078 to 0.3032 Ω (−1.5 %).
  - From uniform to C, Metal3 fell by 17 % (0.3650 → 0.3032 Ω at h 0.15/0.075), and that accounts for most of the 5.9 %
    device-level gain.
- **Vias** carry as much loss as Metal3 in NG50. They lie outside the design family: the via count is fixed.

## 5. Machine learning (method C) diagnostics

- **Offline validation** (`offline_gp_validation.json`).
  - **Split:** frozen 60/20/20, grouped by geometry; NG50 85/28/29, NG200 71/23/25 geometries.
  - **Test RMSE:**

    | Model | NG50 | NG200 |
    |---|---|---|
    | Direct GP | 0.225 mΩ | 0.043 mΩ |
    | Residual GP | 0.285 mΩ | 0.115 mΩ |
    | Uncalibrated separable physics model | 23.4 mΩ (bias +20.9) | 23.4 mΩ |
    | Training mean | 8.5 mΩ | 3.3 mΩ |

  - **Selection** (preregistered rule, validation RMSE): residual for NG50 (0.114 vs 0.128 mΩ); direct for NG200.
  - **Negative selection outcome:** on the NG50 test set the direct GP was better (0.225 vs 0.285 mΩ).
  - **Coverage** on test: 79–96 % within 1 SD, 96–100 % within 2 SD (slightly over-conservative).
  - **The separable model on its own:**
    - It is correlated with the observed change: r = 0.91 for NG50 stage 1, 0.72 for NG200 stage 1.
    - It underestimates the change: about 80 % of it for header-only designs (NG50 stage 1), about 40 % when extensions
      are present (not modelled). So it is useful as a direction and as a GP prior, not as a predictor.
- **Online, NG50 / NG200:**

  | Diagnostic | NG50 | NG200 |
  |---|---|---|
  | GP fits | 19 / 19 OK | 19 / 19 OK |
  | Fallbacks | 0 | 0 |
  | GP-chosen solves (plus 2 B steps before 3 points) | 18 | 18 |
  | Total GP time | 51 s | 45 s |
  | Isotropic length scale | 0.21–0.42 | 0.09–0.29 |
  | Prediction RMSE vs solved R | 1.69 mΩ | 1.40 mΩ |
  | Mean predictive SD | 1.57 mΩ | 1.21 mΩ |
  | Within 1 SD / 2 SD | 67 % / 94 % | 72 % / 94 % (calibrated within the sample size) |
  | Mean z | +0.46 (slightly optimistic) | +0.13 |

  - ConvergenceWarnings show the noise level at its bounds. The solver is deterministic, so this is expected; it is
    reported, not tuned.
- **Direction checks** (B proposals, predicted separable vs solved change):
  - sign agreement: 35 % (NG50), 70 % (NG200);
  - correlation: 0.51 (NG50), 0.50 (NG200).

  The separable model is a weak local guide near an already tapered design.
- **Analytical replay** (`analytic_replay.json`, 10 starts, 20 calls each):

  | Method | Gap to the continuous optimum (median) | Improvement over the start (median) |
  |---|---|---|
  | B | 4.4e-4 | 0.63 |
  | C | 4.4e-4 (identical to B; no case better) | 0.63 |
  | A | 0.57 | 0.046 |

- **Interpretation:**
  - In both electrical cases C found 2.2–2.5 mΩ more than B after B's reallocation had converged.
  - On the analytical replay C gave no advantage.
  - With one electrical seed this is **not** evidence of ML superiority. It is a reproducible observation worth one targeted
    replication if, and only if, Metal3 work continues (§8).

## 6. EM and feasibility

All resistance-track finalists fail Metal3 EM at I_ref:

| Case | Max utilisation |
|---|---|
| NG50 | 1.92 |
| NG200 | 6.09–6.18 |

- At I_low they pass in the declared scope.
- The drain-side capacity proof (`INFEASIBLE_PROVEN` at I_ref, `NOT_DECIDED_BY_BOUND` at I_low) applies unchanged to the
  20-station family: same maximal union, same bounds. No shape of the family can meet Metal3 EM at I_ref.
- Contact EM remains `NOT_MODELLED`. EM conditions: SG13G2 105 °C / 11 years / DC.

## 7. Cost, resources, failures, reproducibility

Wall time is in seconds.

| | NG50 A | NG50 B | NG50 C | NG200 A | NG200 B | NG200 C |
|---|---|---|---|---|---|---|
| Proposals | 44 | 21 | 21 | 56 | 26 | 23 |
| Solver calls (budget 20) | 20 | 20 | 20 | 20 | 20 | 20 |
| Failed calls | 0 | 0 | 0 | 0 | 0 | 0 |
| Cache hits (the start) | 1 | 1 | 1 | 1 | 1 | 1 |
| Duplicate geometries | 0 | 0 | 0 | 0 | 0 | 0 |
| Rejected by geometry check (no solve) | 23 | 0 | 0 | 35 | 5 | 2 |
| Unique geometries | 21 | 21 | 21 | 21 | 21 | 21 |
| Wall time of the method | 1807 | 1712 | 1458 | 2193 | 3187 | 2843 |
| Equivalent uncached wall time | 1895 | 1800 | 1495 | 2302 | 3292 | 2905 |
| Best new found at solve # | 3 | 2 | 17 | 16 | 18 | 20 |
| Peak RSS (MB) | 232 | 325 | 334 | 402 | 406 | 439 |

- **Search budget used:** 120 / 120 solver calls.
- **Initialisation (separate):**

  | Case | Distinct seed geometries | Solve time | Note |
  |---|---|---|---|
  | NG50 | 5 (R1 = R2 = Elow2 alias) | 436 s | |
  | NG200 | 7 | 1607 s | plus 865 s of a first run stopped after one solve (see below) |

- **Fine verification (separate, I_ref, h 0.075):**

  | Case | Solves | Time | Peak RSS |
  |---|---|---|---|
  | NG50 | 6 | 83–90 s each | |
  | NG200 | 6 | 215–572 s each, plus one at 8,813 s | ≤ 445 MB |

  - The 8,813 s solve was A's NG200 design: 8,719 s in mesh preparation with the same triangle count (3.55 M). This is a
    geometry-specific mesher cost, reported and not investigated: the solver stays unchanged.
- **Storage:**
  - kept records: under 10 MB per case;
  - solver scratch deleted after each solve (SA-006 policy): NG50 4.0 GB (after the run), NG200 16.8 GB (during the run).
- **Incidents** (logs kept in `PS_NG50/` and `PS_NG200/`):
  - NG50 run 1 stopped at Eref2 loading, before any search: the SA-006 output GDS has no pad labels. Fixed by regenerating
    Eref2 exactly in its own family, hash-checked.
  - NG200 run 1 was about 6.5× slower: OneDrive was synchronising the solver scratch. It was stopped after one solve, and the
    work directory moved outside the synchronised folder. The solved record was reused, with no change to numerics or
    accounting.
- **Reproducibility:**
  - A and B are deterministic.
  - C uses seed 20261203 + iteration; its GP is deterministic (tested).
  - GP environment: CPython 3.13.2, scikit-learn 1.9.1, numpy 2.4.6, scipy 1.18.1. Lock file:
    `tools/sa010/gp_env/requirements.lock.txt`; dist-info hashes in the preregistration.
  - The source layouts are unchanged (hash before and after).

## 8. Assessment: design space vs algorithm, headroom, and where effort should go

- **The design space is now the dominant limitation, not the search algorithm.**
  1. The gains from the larger space plus the search (0.14–0.57 % over the start) are a small fraction of the uniform →
     taper gain the seeds already captured (2.1–5.9 %).
  2. B's whole-vector reallocation converged within 4 solves on NG200. Its successive gains were 2.36, 0.09, 0.013 and
     0.006 mΩ: the fixed point of the separable model is reached.
  3. On the analytical replay B and C come within 4.4e-4 of the continuous optimum.
  4. At fixed Metal3 area, fixed via count and fixed fingers, the remaining Metal3 loss can only be redistributed, not
     removed.

  The algorithm is not saturated: C still found 2.2–2.5 mΩ beyond B. But the scale of what remains is small compared with
  the 28 % (NG200) Metal3 share, which the family cannot remove.
- **Proposed bounded Metal3 headroom experiment** (NOT run; needs approval). Purpose: measure the upper bound of any Metal3
  shape optimisation and the sensitivity of R_ON to Metal3, before any further Metal3 search effort.
  - **Cases:** NG50, NG200. **Designs:** uniform, common start, C best: 3 per case.
  - **Hypothetical derived profiles:** RSMET3 scaled ×1.0 (control, reproduces the records), ×0.5, ×0.25 and ×0.01
    (near-lossless Metal3).
    - Clearly labelled `HYPOTHETICAL_SENSITIVITY`: not traceable to the IHP spec, never a design result. The canonical
      profile file stays unchanged; the scaled copies get their own digests.
    - Optional lever comparison: Metal2 ×0.5 and Via2 R ×0.5 on the start design.
  - **Outputs:**
    - dR_ON / d ln R_s(M3) per design;
    - R_ON(R_s → 0), the asymptotic ceiling of Metal3-only optimisation;
    - whether the shape ranking (start vs C) survives the scaling;
    - the lever ranking: Metal3 vs Metal2 vs vias.
  - **Cost** at h 0.15, both currents: 3 designs × 4 scales × 2 cases = 24 solves, plus 2 × 2 lever solves = 28 solves,
    about 1.7 h (NG50 about 85 s, NG200 about 130 s each). Optional h 0.075 confirmation of the ×0.01 ceiling: 4 solves.
  - **Expected scale**, from the decomposition and first order only, to be measured: halving R_s(M3) ≈ −0.13 Ω (NG50, −4 %)
    and ≈ −0.15 Ω (NG200, −14 %).
- **Recommended allocation of further effort** (a ranking for discussion, not a claim):
  1. **Joint finger / metallisation sizing.** NG50 is 83 % devices. Trading finger width, count or pitch against bus and
     header area at fixed footprint (figure of merit R_ON·A) addresses the dominant term. It needs a new parameterised family
     and a device-area constraint, so it needs a directive.
  2. **Multilayer optimisation:**
     - Via2 and Metal2 count and placement together with Metal3;
     - vias are 8 % (NG50), as large as Metal3, and are fixed in the current family;
     - Metal3 + via co-design is the natural next family if Metal3 work continues.
  3. **Terminal discovery** (pad position and count, multiple source or drain taps). The header loss comes from lateral
     current collection towards one pad. Moving or splitting terminals changes the path length itself, which is
     potentially the largest Metal3 lever for long buses (NG200 / NG1000). Passive solves can screen it cheaply before
     coupled MOSFET solves.
  4. **Not recommended now:** the 12-seed Metal3-only campaign. Its maximum expected result is a ranking of methods on gains
     of about 0.1–0.6 % of R_ON. If one more Metal3 experiment is wanted, use the headroom experiment above, plus at most one
     replication of B vs C on NG200.

## 9. Limitations

- **Resolved:** the scalar R_ON of every reported design, at two meshes, paired.
- **Approximated:**
  - the energy decomposition, an energy-equivalent split, not a series-resistor model;
  - the separable header model behind B and C's residual target (exact only for the 1-D separable bus);
  - the GP's posterior SD, a surrogate uncertainty, not a physical one.
- **Singularity-sensitive:** EM maxima (raw peaks in the records) and local current densities; not used for ranking.
- **Unsupported, not done:**
  - process corners (min/max value sets) and temperature;
  - silicon validation (none claimed);
  - more than one seed per method;
  - the warm-start experiment;
  - EM-constrained optimisation (proven infeasible at I_ref within the family);
  - NG10 and NG1000.
- **Comparison caveats:**
  - NG50's SA-006 historical h 0.075 value is quoted from SA-006; the current code reproduces SA-006 within 1.4e-6 at
    h 0.15.
  - The start differs between cases by the preregistered rule: NG50 projected taper, NG200 Elow2.
