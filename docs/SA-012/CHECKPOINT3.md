# SA-012 Checkpoint 3: bounded NG50 pilot (WP3/WP4) — scientific review gate

Date: 2026-12-07. Branch `sa012-joint-device-metallisation` (local only).
Decisions: `docs/directives/SA-012_plan_acceptance.md` and `docs/directives/SA-012_interim_assessment.md`.
Preregistration: `docs/SA-012/checkpoint1/preregistration.json`, committed in b231222 before any WP3 attempt.

**Evidence**
- Raw phase records: `docs/SA-012/pilot/{init,search,fine,emfine,seg}.json`.
- Analysis: `docs/SA-012/pilot/analysis.json` (`tools/sa012/analyse.py`).
- Ledger: `docs/SA-012/ledger.json`.

**Scope**
- Two admissible organisations (O50 = 50 × 5 µm, O25 = 25 × 10 µm). No claim about other finger counts.
- No silicon, reliability, fabrication, efficiency or dynamic claim.

## 1. Results (I_D = 30 mA matched current, V_GS 1.2 V, V_BS 0, 27 °C, mos_tt; R_DS(on) in Ω)

| Design | Coarse h 0.15 | Fine h 0.075 | Mesh Δ | R_ideal | R_excess (fine) | R·footprint Ω·mm² |
|---|---|---|---|---|---|---|
| A O50 uniform | 3.341475 | 3.343801 | +0.00233 | 2.679972 | 0.663828 | 0.005598 |
| A repeat (independent workdir) | 3.341475 | — | — | 2.679972 | — | — |
| B O50 historical Method C geometry (strongest incumbent) | 3.270622 | 3.272754 | +0.00213 | 2.679972 | 0.592782 | 0.005479 |
| B′ O50 historical Method B geometry | 3.273144 | 3.275274 | +0.00213 | 2.679972 | 0.595302 | 0.005483 |
| O50 analytic taper | 3.275102 | 3.277232 | +0.00213 | 2.679972 | 0.597260 | 0.005486 |
| C O25 uniform | 3.061910 | 3.065791 | +0.00388 | 2.552604 | 0.513187 | 0.005132 |
| **D O25 analytic taper** | 3.008261 | **3.011717** | +0.00346 | 2.552604 | 0.459113 | **0.005042** |
| E O25 Method B best | 3.008592 | 3.012072 | +0.00348 | 2.552604 | 0.459468 | 0.005042 |
| C O25V2CAP uniform (Via2 = 300) | 3.156111 | 3.159215 | +0.00310 | 2.552604 | 0.606611 | 0.005289 |

**Notes on the table**
- The footprint is the common envelope, 54 × 31 µm = 1674 µm². The channel area is 32.5 µm² for every design.
- R_energy_total = R_DS(on) + (P_G + P_B)/I_D² differs from R_DS(on) by < 1e-5 Ω, because the gate leakage is about 1e-9 A.

**Historical incumbent verified (interim item 4)**
- The SA-010 Method C and Method B geometries were materialised with exact geometry-hash matches.
- The fine values reproduce the archive to all printed digits: 3.272754368517 Ω and 3.275274328420 Ω.
- Every coarse value reproduces SA-010.

**Repeatability**
- An independent same-geometry repeat (separate workdir, not a cache hit) gives a relative difference of 0 at both currents (tolerance 1e-5).
- **PASS.**

**Numerical health**
- Setpoint error ≤ 5e-11, KCL ≤ 3.1e-8 and power balance ≤ 4.5e-8 at every point.
- min V_GT ≥ 0.75 V (strong inversion).

## 2. Paired fine-mesh comparisons (preregistered rule: favourable at fine mesh and |Δ_fine| > s)

s = |mesh Δ(X) − mesh Δ(Y)| is the paired mesh-sensitivity indicator.

| Pair | Δ_fine Ω | Relative | s Ω | Verdict |
|---|---|---|---|---|
| B vs A (historical Metal3 optimisation) | −0.07105 | −2.12 % | 0.00019 | IMPROVES |
| C vs A (organisation, uniform Metal3) | −0.27801 | −8.31 % | 0.00156 | IMPROVES |
| C vs B (organisation vs strongest incumbent) | −0.20696 | −6.32 % | 0.00175 | IMPROVES |
| D vs C (analytic taper on O25) | −0.05407 | −1.76 % | 0.00042 | IMPROVES |
| D vs B (best O25 vs incumbent) | −0.26104 | −7.98 % | 0.00132 | IMPROVES |
| E vs D (Method B search vs its start) | +0.00035 | +0.012 % | 0.00002 | **WORSE** |
| E vs B | −0.26068 | −7.97 % | 0.00135 | IMPROVES |
| O25V2CAP vs O25 (Via2 halved) | +0.09342 | +3.05 % | 0.00078 | WORSE |
| O25V2CAP vs A | −0.18459 | −5.52 % | 0.00078 | IMPROVES |
| O25V2CAP vs B | −0.11354 | −3.47 % | 0.00097 | IMPROVES |

**Ablation reading**
- The organisation effect (C − A: −0.278 Ω) is about 4× the historical Metal3-optimisation effect (B − A: −0.071 Ω).
- On O25 the analytic taper captures the whole Metal3 gain.
- The Method B search found **no improvement** over its analytic start, so E is a negative search result. It is preserved, and D is the best O25 design.

## 3. Equipotential device reference and distributed access (interim item 2)

**Split of the O25 gain**
- R_ideal (all PSP segments biased at the external terminals) is 2.679972 Ω for O50 and 2.552604 Ω for O25.
- The O25 gain over A therefore splits into:
  - an equipotential device-reference part, −0.127368 Ω (46 % of C − A);
  - a distributed-access part (R_excess), −0.150641 Ω (54 %).

**The reference difference is official PSP geometry dependence, not segmentation**
- (a) R_ideal is bit-identical across segmentation: 2.679972230094848 Ω for O50 and 2.5526038765715393 Ω for O25, under contact rows, 1.0 µm and 2.5 µm segments. With m = 1/k, k identical instances at equal bias are exactly one instance.
- (b) The model instances differ only in geometry (`docs/SA-012/pilot/instance_params.json`; extractor LVS, geometry only).
  - Each finger is one official `sg13_lv_nmos` instance with l = 0.13u, ng = 1, m = 1 and its own LVS diffusion values.

    | Layout | Fingers | w | AS/AD per finger (p) | PS/PD per finger (µm) | Edge fingers | Total AS = AD | Total PS = PD |
    |---|---|---|---|---|---|---|---|
    | O50 (and PS_NG10) | 50 (10) | 5u | 0.95 / 0.95 | 5.38 | AS or AD 1.7p, PS or PD 10.68 µm | 51.25p | 295.5 µm |
    | O25 (and NG10_O5x10) | 25 (5) | 10u | 1.9 / 1.9 | 10.38 | AS or AD 3.4p, PS or PD 20.68 µm | 55p | 311 µm |

  - The official wrapper (`sg13g2_moslv_mod.lib`) passes w, l, nf = ng and the explicit as/ad/ps/pd to the unmodified PSP.
- The NG10 smoke reference difference (13.3999 vs 12.7630 Ω) has the same origin: the PSP width dependence of a 5 µm versus a 10 µm finger instance.

**Restriction**
- This is the official model's geometry dependence under the extractor's per-finger instance convention. Whether it represents silicon is not assessed.
- A per-device comparison (one w = 250u instance with nf = 50 vs nf = 25) was not run, because it is not authorised.

**Distributed access split** (fine, 30 mA, P_part/I²)

| | A | B | C | D |
|---|---|---|---|---|
| Metal3 | 0.312 | 0.254 | 0.238 | 0.198 |
| Metal2 | 0.032 | 0.028 | 0.033 | 0.028 |
| Metal1 | 0.009 | 0.009 | 0.024 | 0.024 |
| Vias | 0.269 | 0.265 | 0.187 | 0.181 |
| Devices | 2.722 | 2.717 | 2.584 | 2.581 |

- O25 halves the per-finger count, which raises Metal1 loss (longer straps) but lowers via and Metal3 loss.
- V2CAP raises the via term to 0.250 Ω.

**Finger currents**
- Spread (max−min)/mean: 2.4 % (A), 2.1 % (B), 2.0 % (C), 1.75 % (D).
- CV 0.62 %, 0.58 %, 0.71 % and 0.69 % respectively.

## 4. Segmentation (4 checks, h 0.15, 30 mA)

| Design | Contact rows | 1.0 µm (k) | 2.5 µm (k) |
|---|---|---|---|
| B (O50) | 3.270622 | 3.265427 (5), −0.16 % | 3.263820 (2), −0.21 % |
| E (O25) | 3.008592 | 2.993581 (10), −0.50 % | 2.988796 (4), −0.66 % |
| Paired E − B | −0.26203 | −0.27185 | −0.27502 |

- Coarser segmentation lowers R, more for the longer O25 fingers.
- The sign and size of the O25 advantage are stable: −0.262 to −0.275 Ω, within ±5 % of itself.
- The default (one segment per contact row) is the finest and gives the highest, conservative R. Segmentation convergence is not demonstrated beyond this bracket.

## 5. EM (interim item 3) — separate from the resistance ranking

| Design | 30 mA FEM screen | 3.75 mA FEM screen (max utilisation, layer) | Capacity proof 30 / 3.75 mA |
|---|---|---|---|
| A, B, B′, taper (O50) | EM_FAIL | EM_PASS_IN_DECLARED_SCOPE (0.24–0.26) | INFEASIBLE_PROVEN / NOT_DECIDED_BY_BOUND |
| C, D, E (O25) | EM_FAIL (Metal1 3.46) | EM_PASS_IN_DECLARED_SCOPE (0.43, Metal1) | **UNSUPPORTED / UNSUPPORTED** |
| O25V2CAP | EM_UNKNOWN | EM_UNKNOWN (5 of 66 required Metal3 regions not evaluable) | UNSUPPORTED |

- Low-current results are actual nonlinear solves, never rescaled.
- The O25 capacity proof is UNSUPPORTED because its applicability condition T3 fails. This is not evidence of feasibility.
- At 30 mA every design fails the screen. O25 uses about 1.8× more of its Metal1 margin than O50 (3.46 vs 1.92).
- **EM-aware ranking at 3.75 mA, among those passing in scope:** O50 designs (utilisation 0.24) rank ahead of O25 (0.43). This is the reverse of the resistance ranking.
- "Declared scope" excludes unresolved lower-layer regions (coverage in the records). It is not a reliability statement.

## 6. Resource fairness (interim item 1)

**Preregistered contract** (`preregistration.json`; deltas vs NG50 from `checkpoint2/prechecks.json`)

| Resource | O50 | O25 | O25V2CAP |
|---|---|---|---|
| Metal3 total / per net (S, D) µm² | 656.59 / 328.30, 328.30 | 656.59 / 362.55, 294.05 | same as O25 |
| Metal2 µm² | 349.119 | 505.441 (+156.32) | 505.441 |
| Metal1 µm² | 96.342 | 102.592 (+6.25) | 102.592 |
| Via1 | 277 | 362 (+85) | 362 |
| Via2 | 300 | 600 (+300) | 300 (0) |
| Cont | 1017 | 1082 (+65) | 1082 |

**Limits**
- Envelope = the anchor bbox; pads, headers and comb x-geometry identical.
- No added layer, feed or pad; grid 5 nm.
- Within an organisation, non-Metal3 geometry is fixed and per-net Metal3 is conserved.
- These limits were not changed after any result.

**Classification**
- Cont and Metal1 are intrinsic (PCell, diffusion sharing).
- The Metal2 bus area follows the device height (recipe-determined).
- The Via2 count is discretionary.
- **O25V2CAP matches only the Via2 count.** Metal2 (+45 %), Via1 (+31 %), Metal1 and Cont still exceed O50, so it is not a strict equal-resource comparison. Strict equal-all-metal is NOT_REPRESENTABLE with this recipe.

**Claim (restricted)**
- With recipe-determined lower-layer resources, O25 has 7.98 % lower R_DS(on) than the strongest historical O50 incumbent (D vs B, fine mesh).
- With Via2 matched but Metal2/Via1 still larger, the advantage over B shrinks to 3.47 %, and to 5.52 % over A (both uniform Metal3 on O25).
- Part of the O25 advantage is therefore attributable to its extra lower-layer resources. About 46 % of the advantage over A is the device reference itself (section 3).

## 7. Search accounting and fairness

**Method B on O25** (SA-010 implementation, unchanged), started from D, the better of the C/D seeds.
- The preregistered budget was 20 solver calls, of which 13 were electrical evaluations.
- 7 proposals passed generation but failed the post-write geometry invariants: Via2 enclosure/endcap rules Vn.c and Vn.c1, because O25's Via2 rows sit higher in the stripes.
  - They had no solve and 0 s wall time.
  - They still consumed the search budget and were charged to the ledger as failed attempts.
  - Evidence: `docs/SA-012/pilot/search_rejections.json` (geometry-only re-check).
- The historical O50 Method B run had 20 electrical evaluations, so **the O25 search was disadvantaged** (13 vs 20).
- The remaining search cap (16) was not spent: no escalation, and the interim assessment authorises no additional evaluations.
- The negative result (E does not improve D) is therefore bounded by a 13-evaluation search.

## 8. DRC/LVS of every finalist (interim item 7; `docs/SA-012/checkpoint3/drc_lvs_*.json`)

All 8 finalist bundles were run on the exact evaluated candidate GDS, archived in `checkpoint3/layouts/` with `manifest.json`:
- A, B, B′, O50 taper, C, D, E and O25V2CAP;
- vendored IHP decks with the hashes recorded;
- main and antenna DRC 0 violations; LVS match;
- one extracted device W 250u, L 0.13u, with AS/AD 51.25p (O50) or 55p (O25).

Chip-level density/fill is excluded (isolated test cell).

Bundles used: 6/10 initial + 8/8 finalist.

## 9. Ledger, runtime and memory (interim items 5 and 6)

Each operating point is counted separately: both currents, the repeat, failed or rejected attempts, refinement and segmentation.

| Category | Used / cap |
|---|---|
| Smoke | 2 / 3 |
| Init A–D | 8 / 10 |
| Search | 20 / 36 (7 rejected) |
| EM low | 32 / 46 (7 rejected) |
| Fine primary | 8 / 8 |
| Segmentation | 4 / 4 |
| **Total** | **74 / 107** |

- 1 cache hit, recorded separately and not charged.
- 60 solves were actually executed.
- Campaign wall time 6579 s (1.83 h of the 6 h ceiling); maximum per attempt 311 s (cap 1800 s); one worker.
- Peak RSS 0.41 GB per attempt.
- Measured available memory was 7–9 GB, not the nominal 24 GB ceiling. The disk guard was ≥ 3 GB free, with 6.7–7.5 GB actually free.
- A guard requiring ≥ 2 GB of available memory was added to the Runner during the pilot. It was active only for the final fine point; the earlier phases had only the disk guard, with headroom > 6 GB.
- Newton/PSP-call counts: NOT_RECORDED (the evaluator does not expose them).

## 10. Updated A–J acceptance matrix (directive)

| Item | Verdict | Measured / evidence |
|---|---|---|
| A Analytical | PASS | 15/15 independent checks (`tests/test_sa012_analytic.py`) |
| B PCell semantics | PASS | audit + LVS + instance parameters (`checkpoint1/pcell_audit.json`, `pilot/instance_params.json`) |
| C Generator | PARTIAL PASS | deterministic, byte-identical NG50/NG10, DRC/LVS clean; only 2 of the target ≥ 3 organisations admissible (exclusion accepted) |
| D Fairness | PARTIAL PASS | envelope, pads, W_tot, L and total Metal3 exact; per-net Metal3 ±34.25 µm² and lower-layer resources differ (disclosed; V2CAP sensitivity) |
| E Electrical | PASS | repeat relative difference 0 (tol 1e-5); historical incumbents reproduced exactly |
| F Joint ablation | PASS (restricted) | A–E at fine mesh with paired verdicts; E negative, with fewer electrical evaluations than the historical search (13 vs 20) |
| G Numerical robustness | PARTIAL PASS | paired mesh indicators ≪ differences; segmentation bracket −0.16…−0.66 %, not converged; EM UNKNOWN/UNSUPPORTED preserved |
| H Performance | PASS | ledger 74/107, 1.83 h, 0.41 GB; iteration counts NOT_RECORDED |
| I GUI | NOT RUN | requirements only (`GUI_REQUIREMENTS.md`); WP5 not authorised |
| J Regression | PARTIAL PASS | targeted suite: 106/107 passed (`checkpoint3/targeted_junit.xml`, 1780 s); 1 transient failure (see below); rerun of that file 5/5 passed (`checkpoint3/targeted_rerun_sa006_mos_junit.xml`); full regression deferred to the final milestone (decision) |

**Targeted regression note.**
- `tests/test_sa006_mos.py::test_candidate_resolved_with_actual_psp_and_conservation` returned EVALUATION_FAILED once, in the 13-file targeted run.
- The test does not keep the error text, so the cause is **unexplained**.
- No SA-012 change touches the code it exercises (`optimisation/evaluate.py`, the extraction and the solver are unchanged since 7c17b74).
- The same evaluations pass when run standalone, and the file passes 5/5 on rerun.
- It must be watched in the final full regression.

## 11. Limitations

- **Resolved:** R_DS(on) at 30 mA for the 9 designs, with fine/coarse pairs.
- **Approximated:**
  - the finger segmentation (bracket only);
  - the per-finger PSP instance convention, which is the origin of 46 % of the organisation gain.
- **Singularity-sensitive:** the raw current-density peaks (flagged in the records), which are not used.
- **Unsupported:**
  - the EM capacity bound for O25;
  - a strict equal-all-metal comparison;
  - finger counts other than 25 and 50.
- No silicon validation; SPICE agreement is not silicon evidence.

## 12. Gate

The pilot is complete within budget. No preregistered limit was changed. One fairness asymmetry was found and disclosed: the O25 search budget was consumed by invariant-rejected proposals.

**Stopped at the scientific pilot review gate.** No push, merge or tag.
