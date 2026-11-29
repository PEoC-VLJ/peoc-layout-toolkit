# SA-006 errata (SA-007 WP1)

The tagged SA-006 record (`sa006-implementation`, 4d60c3b) is unchanged: `docs/SA-006/REPORT.md` and the 35 files of
`docs/SA-006/evidence/` are byte-identical to the tag (`evidence/sa006_errata_data.json`, `frozen_files`). The corrections
below are added here and do not involve a rerun or cache invalidation. Numbers are copied from frozen records by
`tools/sa007/errata_data.py`. The drain proof is checked against the actual GDS by `tools/sa007/drain_cutset.py`
(`evidence/drain_cutset_proof.json`). None of the corrections changes an SA-006 verdict.

## E1. Cut-set infeasibility: drain-side proof replaces the source-side argument (REPORT §6.1)

**What was wrong.**
- §6.1 bounded the source current with |I_S| ≥ I_D − |I_G| − |I_B|. It used the largest |I_G| + |I_B| observed over 526
  solved points (3.4e-8 A). A sample maximum is not a bound over the design domain.
- The NG1000 transfer record (`transfer_PS_NG1000.json`, `cutset.*.assumption`) states "|I_G| + |I_B| <= 0 A (measured on
  the evaluated points)". Its own points record up to 1.57e-7 A, so the statement is false.
- §6.1(1) says "recognition verifies that every Via2 cut lies inside a comb stripe"; `geometry.recognise()` performs no such
  check.
- §6.1(5) quotes 26.78 mA for all benchmarks. PS_NG1000 has 2.77 µm stripes and e_max = 1.665 µm, which gives 26.87 mA (as
  its transfer JSON says).
- "The drain net gives the same bound (180° symmetric)" was asserted without a check.

**Corrected statement (drain side).** In the fixed-current solves the external drain current is the prescribed quantity
(ideal current source). The largest recorded setpoint error is 5.6e-11 (relative); the proof allows a conservative 1e-6.

- **Domain D (SA-006 declaration):**
  - stations h_i ∈ [1, 9] µm;
  - extensions e_g ∈ [0, e_max];
  - per-net Metal3 area fixed;
  - pads, stripes, vias and all non-Metal3 layers fixed;
  - Metal3 envelope x ∈ [0, WA].
- **Cuts:**
  - C1 = the horizontal chord through the lead piece of the pad-adjacent drain stripe (the last stripe, x₁ = WA), between
    its top Via2 row and the drain header.
  - C2 = the vertical chord through the drain header at the centre of the first source column from the drain pad.
- **Ω** = the part of the drain net on the pad side of C1 ∪ C2.

Checks on the GDS (klayout.db; independent of the recogniser's claims), per benchmark:

| check | PS_NG50 | PS_NG200 | PS_NG1000 |
|---|---|---|---|
| T1 layers above Metal3 (Via3…TopMetal2) | none | none | none |
| T2 drain marker 9000/0 inside D pad, overlap with Metal1/Metal2 | yes, 0 / 0 µm² | yes, 0 / 0 | yes, 0 / 0 |
| T3 Via2 cuts outside stripes / under pads / in header bands | 0 / 0 / 0 of 300 | 0 / 0 / 0 of 1200 | 0 / 0 / 0 of 6000 |
| T3 C1 (y = 5.325 / 29.295 / 77.295 µm) above the top Via2 row (4.88 / 28.88 / 76.88 µm) | yes | yes | yes |
| T4 Ω (cut by C1, C2) contains no Via2; C2 meets the drain net only in the header | source, maximal union U, 4 finalists | source, U, 4 finalists | source, U, 2 transfers |
| T5 w(C1) ≤ w_last + e_max | 2.74 + 1.65 = 4.39 µm | 4.39 µm | 2.77 + 1.665 = 4.435 µm |
| capacity J (w_last + e_max + H_MAX), J = 2 mA/µm | 26.78 mA | 26.78 mA | 26.87 mA |
| I_ref: I_D (1 − 1e-6) / capacity | 30 mA: 1.120 → INFEASIBLE_PROVEN | 120 mA: 4.481 → INFEASIBLE_PROVEN | 600 mA: 22.33 → INFEASIBLE_PROVEN |
| I_low | 3.75 mA: 0.140 → not decided | 15 mA: 0.560 → not decided | 75 mA: 2.791 → INFEASIBLE_PROVEN |

Proof:
1. **The maximal union U covers the family.** U contains the pads, the stripes, both header bands at H_MAX over [0, WA], and
   every extension box the generator can draw at e_max inside the envelope. Every design d ∈ D satisfies
   F ⊆ M3(d) ⊆ U, where F is the fixed part (pads, stripes). This follows from `geometry.generate`: header boxes of height
   h ≤ H_MAX over [0, WA], and extension boxes inside the lead zones of width e ≤ e_max on the envelope side only.
2. **The chords match between U and every design.** In U, the C1 chord covers only the last stripe and the extension zone on
   its left. The C2 chord covers only the header: the drain extensions into the source column leave a vacant gap of at least
   0.24 µm centred at x_c, by the definition of e_max = (2·gap + w − 0.24)/2. So for every d, M3(d) ∩ chord_U equals the C1/C2 chord of d.
3. **The cuts separate Ω from every Via2 cut.** Cutting U at C1 and C2 leaves no path from the D pad to a Via2 cut. Since
   M3(d) ⊆ U and the chords of d are those of U, every design d is separated as well. The separation is also checked directly
   on the source GDS and on every SA-006 finalist and transfer layout (T4).
4. **No other entry into Ω.** There is no conductor above Metal3 (T1), and no Via2 lies in Ω, under a pad or in a header band
   (T3). The drain terminal injects current into Metal3 only (T2). The only boundary of Ω carrying current is therefore
   C1 ∪ C2.
5. **KCL and the width bounds.** KCL on Ω gives I_D = I_C1 + I_C2. Both are straight sections wider than 0.30 µm
   (w(C1) ≥ 2.74 µm, w(C2) = h_1 ≥ 1 µm), so rule A applies. If both passed, |I_D| ≤ J (w(C1) + w(C2)) ≤ J (w_last + e_max +
   H_MAX). Any I_D above this makes C1 or C2 fail for every d ∈ D. The flux is the same through every horizontal chord
   between the top Via2 row and the header, because there is no source in between. So C1 coincides with the SA-006 required
   stripe section of that piece, and C2 coincides with the required header section at the opposite-net column centre.

**Classification.** The cut-set bound is a capacity proof (INFEASIBLE_PROVEN: Metal3 scope, domain D, published reference
limit). It is not a sample-based EM failure, and it is not a reliability or lifetime statement. It is distinct from the
evaluated EM_FAIL results of individual layouts. The proof needs no leakage assumption, and the SA-006 classifications are
unchanged.

The source-side argument of §6.1 is downgraded to *conditional on a gate/body leakage bound* and is no longer used. The
`cutset_bound()` function and its records are left as they are: they sit in the cache-fingerprinted file `em_scope.py`.
Note that the function used `struct.stripe_w` (the minimum width of all stripes but the last) for both nets. On these
benchmarks that width equals the pad-adjacent stripe width, so the bound is unaffected.

## E2. Numerical uncertainty (REPORT §10, Test I)

- **Nature of the budget.** The budget is the paired, empirical, linear-sum budget recorded in SA-006. It is neither a
  guaranteed error bound nor a confidence interval.
- **Its components:**
  - *mesh*: the paired change between the two finest levels; this is not an asymptotic error estimate.
  - *reference*: the measured partitioned-vs-coupled difference. For R1 and Eref2, which have no coupled run, the largest
    measured value from other layouts was used; this is an empirical estimate for untested layouts.
  - *setpoint*.
  - *geometry quantisation*: |ΔA|/A_net. This is an engineering proxy for the effect of area rounding, not a demonstrated
    bound on the redistribution-induced change of R. It is 0 for R1 (area matched exactly at the grid) and 4.2e-6 for
    R2/Elow2.
- **What it does not cover.** The physical contact/diffusion reference plane, segmentation error and the isothermal-DC
  approximation lie outside the budget. They need not cancel between candidates.
- **Exact ratios** (improvement / budget, h = 0.075 µm; `sa006_errata_data.json`, `ratio_corrections`):

  | NG200 at 120 mA | reported §10 | exact | at 15 mA |
  |---|---|---|---|
  | R1 vs taper | 170 | 165.0 | 165.2 |
  | R2 vs taper | 510 | 504.0 | 503.3 |
  | Elow2 vs taper | 420 | 439.2 | 441.3 |
  | R1 vs uniform | 2040 | 2049.4 | – |
  | R2 vs uniform | 1200 | 1194.2 | – |
  | Elow2 vs uniform | 1530 | 1546.4 | – |

  The SA-006 completion summary's "170× / 510× / 420×" and "> 400× budget" should read approximately 165× / 504× / 439×.
  "> 400×" does not hold for R1, which is 165×. All verdicts survive the correction, since all ratios exceed the declared
  3×.
- **Negative NG50 result.** R1 vs taper is −0.0513 % (ratio −68.8, WORSE) and Eref2 vs taper is −0.450 % (WORSE),
  unchanged.

## E3. Sensitivity (REPORT §11, Test J)

**What the record contains.**
- 4 layouts (uniform, SA-005 taper, R2, Elow2).
- 13 entries each: nominal plus 12 perturbations, run one at a time. The 12 are: Metal3 Rs, Via1 R and Via2 R each at their
  min and max; 125 °C with BEOL reference values; 125 °C with TC1; and 4 correlated PDK MOS corners.
- Both currents (120 mA, 15 mA).
- Mesh h = 0.15 µm.
- In total 52 layout × scenario records and 104 solved points, all OK.

**What it does not contain.**
- R1, Eref2 and NG50 were not sampled.
- No combined BEOL × MOS corners and no correlated worst case were sampled.
- The scenarios are not statistics and support no yield claim.

**Corrections and clarifications.**
- "44 new computations", mentioned during the campaign, was a progress count of the resumed session. It is not a quantity
  of the record; the record count is 52.
- The nominal scenario uses the 0.15 µm mesh: R2 1.103882 Ω and Elow2 1.103237 Ω. Those values must not be mixed with the
  0.075 µm finalist values of §9/§10. The gain range +0.19 … +0.64 % (excluding nominal) refers to 0.15 µm.
- The 125 °C scenarios compute R at 125 °C, but screen EM against the published *reference* limits. This is not a validated
  125 °C current-density or lifetime rule.
- Throughout, "EM_PASS_IN_DECLARED_SCOPE" means that screening at the stated current and temperature passed against the
  reference limits. It is not a reliability statement.

## E4. Search terminology (REPORT §7)

- **The "best feasible f" column.** In R1/R2 (Problem R) the search flag `feasible` means *electrically and geometrically
  valid*; there is no EM constraint. In those rows the column must read **best electrically/geometrically valid
  objective**. It does not mean EM-feasible at the reference current; every layout fails EM at I_ref (E1). Only in
  Elow2/Eref2 (Problem E) does feasible mean EM-feasible in the declared Metal3 scope at the search current.
- **"OPTIMISED_LOCAL".**
  - On NG200 the R1 and R2 searches were stopped by budget exhaustion. That is not a proof of local optimality.
  - On NG50, STEP_MIN_REACHED means that no improving coordinate/pair move was found at the smallest step. That is
    stationarity with respect to the move set at that step, not a mathematical local minimum.
  - Read the label as *best found within the declared move set and budget*.
- **Best found vs incumbent.** The lowest R at 120 mA among all NG200 searches is the Elow2 geometry, found by the
  Problem-E search at 15 mA: 1.103237 Ω at h 0.15 µm, and −0.464 % vs taper at 0.075 µm. The R2 incumbent is 1.103882 Ω
  (−0.409 %). The R2 search did not reach the Elow2 geometry within its budget.
- **Rounded values.** "−0.41..−0.46 %" in STATUS and the summary is −0.409 % / −0.464 % (h 0.075 µm, 120 mA). "15 mA
  EM-feasible" refers to the declared Metal3/BEOL screening scope.

## E5. Coverage and computational evidence

- **Solver scratch.** About 37 GB of regenerable scratch (`validation/sa006/*/*/runs`) was deleted on assessor
  authorisation, after representative logs had been kept in `validation/sa006/representative_runs/`. Evidence and cache
  records were re-verified afterwards (320 JSON files; finalist GDS hashes).
- **Caches.** The cache records (`validation/sa006/*/cache`) are git-ignored, so they are not part of the tagged record. The
  frozen evidence JSON is.
- **Timeouts (REPORT §12).** A coupled reference "that timed out … was classified NOT_CONVERGED". A timeout is a
  computational failure (wall-clock limit). It is not evidence of physical or Newton non-convergence. The rerun at a longer
  limit converged.
- No finished SA-006 run is repeated. Tests and sources are unchanged.
