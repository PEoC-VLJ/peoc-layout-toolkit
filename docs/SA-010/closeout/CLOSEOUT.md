# SA-010 pilot closeout: errata and record corrections

Directive: `docs/directives/SA-010_pilot_assessment.md` ("Bounded closeout", points 1–6). Records and documentation only.
No new solve, no headroom experiment, no 12-seed campaign, no code or EM-semantics change.

`docs/SA-010/pilot/PILOT_REPORT.md` and every committed pilot record stay **byte-identical**. This document is the errata.
Where it and the pilot report differ, this document applies.

Machine-readable data (all derived from retained records):

| File | Content |
|---|---|
| `closeout_data.json` | values for points 1–5 (`closeout_extract.py`; input SHA-256 recorded) |
| `raw_record_inventory.json` | the 180 solver records (`inventory_raw_records.py`) |
| `raw_records_PS_NG50.tar.gz`, `raw_records_PS_NG200.tar.gz` | packed raw solver records and search ledgers (JSON only), with `raw_records_manifest.json` (`pack_raw_records.py`) |
| `pytest_sa010.txt` | SA-010 test log |

## Summary

| Point | Verdict | Key measured values | Evidence |
|---|---|---|---|
| 1 EM reporting | CORRECTED | NG200 fine: raw `EM_UNKNOWN`, 104 unknown required checks, Metal3 utilisation 5.29–7.76 (C 6.068868). NG50 fine: raw `EM_FAIL`, overall max 1.920 on **Metal1**, Metal3 max 1.565 (C) – 1.847 (Eref2). I_low: coarse scope only | `closeout_data.json` `p1_em` |
| 2 Reference designs | CORRECTED | NG50 R1 = R2 = Elow2 (one geometry), historical fine 3.280816 Ω quoted from SA-006; NG200 Elow2 = start. Eref2 = minimum-violation reference. A: best new worse, incumbent unchanged | `p2_reference_designs` |
| 3 Energy bookkeeping | CORRECTED | gate/body term +9.12e-6 Ω (NG50, 2.8e-6 rel.), +2.07e-6 Ω (NG200, 1.9e-6 rel.), from raw terminal data; matched-mesh Metal3 uniform → C −18.5 % / −17.4 % | `p3_energy`, `p3_matched_mesh_raw` |
| 4 Interpretation, GP | CORRECTED | 19 fits / 18 GP-chosen + 2 B-fallback solves per case; within 2 SD 17/18 per case; B sign agreement 35 % / 70 %; C = B on the analytical replay | `p4_gp` |
| 5 Budget, records | CORRECTED; 180 records RECONSTRUCTED | 60 evaluations × 2 operating points per case; 86 + 94 = 180 solver records, 0 invariant failures | `p5_budget`, `raw_record_inventory.json` |
| 6 Limitations | RECORDED | §6 | — |

## 1. EM reporting

Three findings are reported separately.

**(a) Raw aggregate status of the fine finalists** (h 0.075 µm, I_ref = 30 mA NG50 / 120 mA NG200):

| Case | Design | Raw status | Max util. (layer) | Metal3 util. | Metal3 required/evaluable | Unknown required |
|---|---|---|---|---|---|---|
| NG50 | start | EM_FAIL | 1.920 (Metal1) | 1.581 | 66/66 | 0 |
| NG50 | A / B / C | EM_FAIL | 1.920 / 1.920 / 1.920 (Metal1) | 1.586 / 1.573 / **1.565** | 66/66 | 0 |
| NG50 | manual / Eref2 | EM_FAIL | 1.920 / 1.918 (Metal1) | 1.585 / 1.847 | 66/66 / 22/22 | 0 |
| NG200 | start | **EM_UNKNOWN** | 6.156 (Metal3) | 6.156 | 90/90 | **104** |
| NG200 | A / B / C | **EM_UNKNOWN** | Metal3 | 6.160 / 6.103 / **6.068868** | 90/90 | **104** |
| NG200 | manual / Eref2 | **EM_UNKNOWN** | Metal3 | 7.756 / 5.289 | 96/96 / 64/64 | **104** |

**(b) Demonstrated violations.** In every finalist, all required Metal3 checks were evaluable, and the known Metal3
utilisation exceeds 1. A Metal3 EM violation at I_ref is therefore demonstrated for each finalist, independently of the
unknown items. For NG200 the raw aggregate is nevertheless `EM_UNKNOWN`, not `EM_FAIL`, because 104 required checks are
unknown. For NG50, the 1.92 maximum is a Metal1 value, not the Metal3 maximum.

**(c) Family infeasibility.** The drain-side capacity proof was revalidated for the 20-station family (same maximal union
as SA-006): `INFEASIBLE_PROVEN` at I_ref, `NOT_DECIDED_BY_BOUND` at I_low (3.75 mA / 15 mA). This is a separate result.
It does not depend on (a) or (b).

**At I_low** the status `EM_PASS_IN_DECLARED_SCOPE` exists only in the **coarse** (h 0.15) search records: NG50 max
0.24 (Metal1), Metal3 0.196–0.229; NG200 Metal3 0.66–0.97. It is a screening pass in the evaluated scope (published
limits, 105 °C / 11 years / DC, contact EM `NOT_MODELLED`). It is not a fine-mesh result and not a full-device
reliability pass. No fine solve was made at I_low.

Errata to `PILOT_REPORT.md`: §1 row "EM screening" and §6. "Every finalist `EM_FAIL` at I_ref (max utilisation NG50
1.92, NG200 6.09)" is replaced by (a)–(c). "6.09–6.18" were coarse values of the resistance-track finalists.

## 2. Historical best resistance vs Eref2

* NG50: SA-006 R1, R2 and Elow2 are **one geometry** (alias, hash `0f9aacb0…`): coarse 3.278612 Ω. Its h 0.075 value,
  3.280816 Ω, is the SA-006 historical fine value. It is quoted, not re-solved.
* NG200: SA-006 Elow2 is the common start (fine 1.105492 Ω).
* Eref2 is the SA-006 **minimum-violation (EM) reference**, not a resistance optimum: fine 3.293908 Ω (NG50),
  1.110720 Ω (NG200).
* Method A: its best **new** candidate is worse than the start (NG50 fine 3.280264 vs 3.277232 Ω; NG200 1.107303 vs
  1.105492 Ω). Its retained incumbent (`best_verified`) is the **unchanged start**. The verdict "A WORSE" in §1 / §2
  refers to the best new candidate only.

## 3. Energy bookkeeping

* Identity (inward current sign, V_S = 0): **R_energy_total = R_DS_on + (P_G + P_B) / I_D²**, with P_G = V_GS I_G and
  P_B = V_BS I_B. The term was computed from the raw terminal data of every finalist and agrees with
  `loss_decomposition.json` (R_energy_total − R_DS_on):

  | Case | Signed term (fine finalists) | Relative to R_DS_on |
  |---|---|---|
  | NG50 | +9.109e-6 to +9.125e-6 Ω | 2.8e-6 |
  | NG200 | +2.071e-6 to +2.079e-6 Ω | 1.9e-6 |

  The shares in `PILOT_REPORT.md` §4 are fractions of R_energy_total.
* The Metal3 shares of about 7.9 % (NG50) and 27.8 % (NG200) are **present-state power-equivalent shares**. They are not
  rigorous headroom ceilings: in the nonlinear coupled model, removing Metal3 loss changes the device bias. The sentence
  "even a lossless Metal3 would bound the gain at about 7.9 %" is withdrawn. Near-lossless hypothetical-material runs
  (the proposed headroom experiment, not authorised) would be sensitivity studies, not attainable fixed-area shape bounds.
* Mixed fidelity: §4's "from uniform to C, Metal3 fell by 17 % (0.3650 → 0.3032 Ω at h 0.15/0.075)" compares a coarse
  uniform record with a fine finalist. Retained matched-mesh records (all h 0.15, I_ref):

  | Case | Metal3 uniform → C | R_DS_on uniform → C |
  |---|---|---|
  | NG50 | 0.31051 → 0.25305 Ω (−18.5 %) | 3.341475 → 3.270622 Ω (−2.12 %) |
  | NG200 | 0.36496 → 0.30150 Ω (−17.4 %) | 1.165531 → 1.096947 Ω (−5.88 %) |

  Component comparisons between start and finalists at h 0.075 are matched (all fine).

## 4. Interpretation and GP diagnostics

* "The design space is now the dominant limitation" (§8) is a **plausible engineering interpretation**. It is not a proven
  global optimum and not an exhaustion of the search. There is no claim that B or C is globally optimal.
* B's direction predictor is weak: sign agreement 35 % (NG50) / 70 % (NG200), correlation 0.51 / 0.50 (20 proposals each).
* C's analytical result is **negative**: on the replay (10 starts × 20 calls) C equals B (median gap 4.4e-4), and no case
  is better.
* GP per case: 19 fits (all OK), 18 GP-chosen solves + 2 B-fallback solves. Coverage within 2 SD **17/18** in each case
  (within 1 SD 12/18 NG50, 13/18 NG200). This sample does not demonstrate population calibration. The phrase
  "calibrated within the sample size" (§5) is withdrawn.
* Start condition: historical labels were used offline to select the GP target form (residual for NG50, direct for
  NG200). Method C is therefore a **common-seed start with no historical training-label warm-start**, not a fully
  history-blind cold start.

## 5. Budget units, costs and the 180-record count

* **Units.** The pilot made 120 **search candidate evaluations** in total (60 per case = 3 methods × 20). Each requested
  two operating points (I_ref, I_low), so it made 240 operating-point solves, not 120 individual nonlinear bias solves.
  The one cache hit per method is the start evaluation, outside the 20-call budget. "120 / 120 solver calls" in §7 means
  candidate evaluations.
* **Actual costs per case, each distinct geometry counted once** (s):

  | Phase | NG50 | NG200 |
  |---|---|---|
  | Initialisation, distinct seeds | 5 seeds, 436 | 7 seeds, 1,607 (incl. the 865 s uniform solve of the stopped OneDrive run, reused; the 744 s of the second run are not added) |
  | Search (phase wall, all methods) | 4,982 | 8,227 |
  | Fine verification (1 operating point each) | 6 solves, 509 | 6 solves, 10,300 (incl. one 8,813 s, A) |

  Interrupted-run logs are kept: `pilot/PS_NG50/PS_NG50_run1_eref2_failure.log` and
  `pilot/PS_NG200/PS_NG200_run1_onedrive_slow.log`.
* **180 records, reconstructed from the retained raw records:**

  | Case | Identity | Files | Unique geometries | Invariant failures |
  |---|---|---|---|---|
  | NG50 | 5 init + 3 × (5 seed copies + 20 new) + 6 fine | 86 | 62 | 0 |
  | NG200 | 7 init + 3 × (7 seed copies + 20 new) + 6 fine | 94 | 65 | 0 |

  Each method keeps its own cache. The seed copies are cache copies, not new solves. B and C solved 3 (NG50) / 2 (NG200)
  identical geometries separately, because C's first two steps are B fallbacks. Each fine geometry also has a coarse
  record. The NG50 aliases (R1 = R2 = Elow2) share one record. All 180 records have status OK and pass the invariants.
* **Per-candidate provenance** is preserved in the packed records. Each record holds the geometry vector and hash, GDS
  SHA-256, settings, stack/runtime/code fingerprints, invariants, area errors, terminal currents, KCL and power balance,
  energy split and EM. The search ledgers are the three `archive.json` files per case. The finalists are in `fine`.
* **Missing (labelled, no rerun authorised):**
  * candidate DRC/LVS evidence (not produced by the pilot);
  * candidate GDS files and solver scratch: not packed. GDS for NG200 are in `C:\Users\jduro\peoc_work\sa010\PS_NG200`,
    for NG50 in the OneDrive `validation/sa010/pilot` archive;
  * an h 0.075 re-solve of the NG50 SA-006 historical geometry.
* Test logs: `pytest_sa010.txt`, 23 passed (7 method, 16 analytical reference). Scratch stays outside OneDrive
  (`PEOC_SA010_WORK`).

## 6. Limitations

* The pilot is an accepted **one-seed experiment** within the nominal model (target value set, VGS 1.2 V, VBS 0, 27 °C).
  There is no robustness across process corners, bias or temperature, and no statistical ranking of methods.
* EM: no Metal3 design of the family is EM-feasible at I_ref (proof). The I_low pass is coarse-scope screening only.
  Contact EM is not modelled.
* The review package contained no new full regression and no GUI integration evidence. Production integration is
  deferred. Method C is not the production default. The pilot is **not released**: no tag, no RC, no merge.
* The energy split is an energy-equivalent decomposition, not a series-resistor model. Mesh-sensitivity numbers (paired
  coarse/fine differences) are empirical indicators, not certified error bounds.
* Not done, as decided: the headroom experiment, the 12-seed campaign, replication and new electrical simulations under
  SA-010.
* All prior tags and evidence are unchanged.
