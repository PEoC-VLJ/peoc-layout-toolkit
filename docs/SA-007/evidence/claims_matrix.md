# SA-007 claims matrix (WP5)

**Status meanings:**
- **NUMERICALLY_VERIFIED.** The numerical solution of the stated model is checked against an independent reference,
  analytic or separately implemented, or by refinement with a stated budget.
- **SUPPORTED_WITHIN_MODEL.** Follows from the model and its evidence, but rests on unvalidated physical inputs or
  assumptions.
- **PROVEN_WITHIN_SCOPE.** A mathematical statement within the declared domain and limits.
- **PHYSICALLY_VALIDATED.** Agreement with silicon at a compatible reference plane. **No claim has this status.**
- **NOT_ESTABLISHED.** Not supported.

The statuses are not interchangeable.

| # | assertion (as it may be stated) | evidence | assumptions | status |
|---|---|---|---|---|
| 1 | The sheet FEM reproduces analytic resistances (rectangle, series via network) to ≤ 1e-9 and a radial 2-D case to 0.07 % | test_c P1, P4a, P2 | the stated model (sheets, ideal patches, lumped vias) | NUMERICALLY_VERIFIED |
| 2 | The FEM agrees with an independently implemented FV solver on R (≤ 0.1 %), on partial-chord flux via I_line and on region averages (≤ 3.9e-4), and on via currents (≤ 7.6e-5) | test_c P3, P4b, P4c (supplementary) | same model definition | NUMERICALLY_VERIFIED |
| 3 | The "consistent" cross-section current is valid for complete cuts only; on partial chords it errs by 2–9 % and does not converge (finding F-C1) | test_c P2 diagnostics, SA-007 report | – | NUMERICALLY_VERIFIED (negative finding) |
| 4 | Non-Manhattan terminal footprints are not meshed exactly: a 1.5–5.9 % area deficit, while the extraction still returns OK (finding F-C2) | test_c P2 footprint_check | – | NUMERICALLY_VERIFIED (negative finding); all project benchmarks are Manhattan |
| 5 | The PSP/network coupling (coupled and partitioned backends, fixed VDS and fixed ID) matches an independently assembled ngspice netlist: ≤ 1.3e-13 and ≤ 7e-10 respectively; conservation ≤ 1.1e-14 | test_d | the same ngspice binary, PSP OSDI and model card (not independent of the simulator) | NUMERICALLY_VERIFIED (coupling only, not geometry extraction) |
| 6 | NG200: header+comb designs reduce R_DS(on) by 0.409 % (R2) and 0.464 % (Elow2) vs the manual taper at equal Metal3 area, 120 mA | SA-006 verify_mesh, test_i; errata E2 | isothermal DC, canonical values, unresolved contact reference plane | SUPPORTED_WITHIN_MODEL; resolved beyond the empirical numerical budget (165–504×) |
| 7 | NG200 Elow2 passes scoped EM screening at 15 mA in all 13 scenarios (0.72–0.80), where the taper is marginal (0.97; fails at Via2 R min, 1.010) | SA-006 test_j, Table 3 | the published reference limits; one-at-a-time scenarios, h 0.15 µm | SUPPORTED_WITHIN_MODEL (screening, not reliability) |
| 8 | NG50: automated design is not better than the manual taper (+0.05 %) | test_i NG50 | as #6 | SUPPORTED_WITHIN_MODEL (negative result) |
| 9 | No Metal3 shape of the declared family can pass the Metal3 EM limits at the reference currents (NG50 30 mA, NG200 120 mA, NG1000 600/75 mA) | drain_cutset_proof; errata E1 | the declared domain D; the published J limit; fixed non-Metal3 layers | PROVEN_WITHIN_SCOPE |
| 10 | NG200 shape rules transferred to NG1000 lower R by 13.8 / 14.6 % | SA-006 transfer_PS_NG1000 | coarse mesh h 0.15 µm, not refined | SUPPORTED_WITHIN_MODEL (unrefined) |
| 11 | The found designs are optimal | – | – | NOT_ESTABLISHED (local, budget-limited compass search) |
| 12 | Predicted R_DS(on) matches silicon | test_e | – | NOT_ESTABLISHED (SILICON_VALIDATION_NOT_ESTABLISHED) |
| 13 | Contact-segmentation (Metal1 loss) is converged | test_f | – | NOT_ESTABLISHED (NOT_DEMONSTRATED; P_Metal1 +105 % from k = 7 to contacts) |
| 14 | Total R_DS(on) is insensitive to the segmentation level (≤ 0.27 % from k = 1 to contacts on NG10) | test_f | the model's ideal contact patches | SUPPORTED_WITHIN_MODEL |
| 15 | EM lifetime / reliability of any layout | – | – | NOT_ESTABLISHED (no lifetime model) |
| 16 | The workflow is novel / first / superior to commercial tools | prior_art | – | NOT_ESTABLISHED; defensible: a reproducible open engineering case study |
| 17 | Original GDS files are never modified by the tools | SA-002…006 hash checks; test_h (source hashes) | – | NUMERICALLY_VERIFIED (by hash) |
