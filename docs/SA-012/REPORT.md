# SA-012 consolidated report: joint device-metallisation (NG50), corrected comparison and WP5 co-design workflow

Branch `sa012-joint-device-metallisation`; integration into develop and the tag `sa012-joint-codesign` are recorded in
section 12 (final closeout). Decisions:
- docs/directives/SA-012_plan_acceptance.md;
- docs/directives/SA-012_interim_assessment.md;
- docs/directives/SA-012_pilot_assessment.md (corrective phase);
- docs/directives/SA-012_final_scientific_acceptance.md (scientific acceptance and software closeout, section 12).

The pilot evidence (CHECKPOINT1–3, docs/SA-012/pilot/, the original ledger) is unchanged; corrections are in
**ERRATA.md**.

## 1. Summary
- The pilot's 7.98 % (D vs B) was a **total-Metal3-area** result. The corrected, **per-net matched** comparison
  regenerates O25 and O25V2CAP with source and drain Metal3 each equal to the O50 anchor (328 295 000 DBU² per net,
  error 0 DBU²). It keeps W_tot, L, PCells, footprint, envelope, feed, frozen lower layers and via landing.
- **Corrected result (fine mesh, 30 mA):** CM_O25_taper has 3.018978 Ω vs B 3.272754 Ω, **−7.75 %** (IMPROVES; paired
  mesh indicator 1.30 mΩ against |dF| = 253.8 mΩ). vs A it is −9.71 %.
- **About 50 % of that gain is the change of the equipotential reference** R_ideal (official PSP card, O25 vs O50:
  −0.127368 Ω). The rest is R_excess, which is not purely metal/via. The O25 organisation also has more Metal2, Via1,
  Via2, Metal1 and Cont (disclosed). When the Via2 count is equalised (O25V2CAP_taper), the gain vs B is −5.09 %, of
  which 76 % is R_ideal.
- **EM at 3.75 mA:** O25 designs pass in the declared scope at about 0.43 utilisation (Metal1), O50 at 0.24–0.26.
  O25V2CAP is **EM_UNKNOWN** (5 of 70 required Metal3 regions not evaluable). At 30 mA, every design except O25V2CAP
  is EM_FAIL; O25V2CAP is EM_UNKNOWN **with known violations** (28 FAIL and 5 UNKNOWN required Metal3 sections, 720 FAIL
  other-layer checks per geometry; ERRATA E11).
- **Accepted** by the assessor (docs/directives/SA-012_final_scientific_acceptance.md): 3.018977535330422 Ω vs
  3.272754368517457 Ω, **−7.7542 %**, under exact per-net Metal3 matching and bounded but unequal lower-layer resources.
  Strict equal-all-metal comparison remains unsupported.
- **WP5:** a separate "Device + Metal3 co-design" workflow is implemented and exercised in a real scripted KLayout
  session (10/10 steps). Its GUI evaluation reproduces the campaign record to about 1e-12.
- No silicon validation, no fabrication claim. SPICE agreement is not silicon evidence.

## 2. Corrected contract and feasibility (s.3)
- **Contract:** docs/SA-012/corrective/contract.json, preregistered in 0d149ae before any corrective solve.
- **Generator:** `optimisation/exact_area.py`.
  - Integer-grid per-net targets are recovered from the anchor.
  - Error-diffusion snapping with one repair station split into two sub-steps differing by 5 nm gives a residual of
    **0 DBU²**.
  - The Via2 landing floor is built in: O25 needs a drain header height of at least 1.88 µm at the Via2 stations; for
    V2CAP the floor is 0.68 µm, below H_MIN = 1 µm.
- **Representable:** yes, for all four designs; no target was relaxed.
- **DRC/LVS:** 4/4 device and routing DRC clean, LVS match (W 250u, AS/AD 55p, PS/PD 311u).
  - Evidence: docs/SA-012/corrective/drc_lvs_CM_*.json.
  - Bundles used: 4 of 6.

| Design | Geometry hash | GDS SHA-256 | Area error S / D (DBU²) |
|---|---|---|---|
| CM_O25_uniform | f9f498ef0db2 | 31d71eb0dbba | 0 / 0 |
| CM_O25_taper | 5b0ed4073a7d | b666aebfa576 | 0 / 0 |
| CM_O25V2CAP_uniform | f9f498ef0db2 (Metal3 only; same as O25 uniform) | bd51e020c325 | 0 / 0 |
| CM_O25V2CAP_taper | d929f333ec70 | 270d8967d3c1 | 0 / 0 |

**Lower-layer resources, frozen per organisation (Δ vs O50):**

| Organisation | Metal1 | Metal2 | Cont | Via1 | Via2 |
|---|---|---|---|---|---|
| O25 | +6.25 µm² | +156.32 µm² | +65 | +85 | +300 |
| O25V2CAP | +6.25 µm² | +156.32 µm² | +65 | +85 | 0 |

Strict equality of all metals is NOT_REPRESENTABLE with this recipe.

## 3. Matched-current results (s.4)
Conditions: 30 mA and 3.75 mA, V_GS 1.2 V, V_BS 0, 27 °C, mos_tt, official PSP103; h = 0.15 and 0.075 µm.

A and B are the pilot records, reused under the preregistered rule. The rule was verified from the cache identities in
docs/SA-012/corrective/analysis.json `reuse`: identical stack, runtime and code fingerprints (code 73756e23…);
identical settings except the current list; 6 entries.

**Per-net matched family (primary). R_DS(on) in Ω.**

| Design | Coarse 30 mA | Fine 30 mA | Fine − coarse | R_ideal | R_excess (fine) | Fine 3.75 mA |
|---|---|---|---|---|---|---|
| A O50 uniform | 3.341475 | 3.343801 | +0.00233 | 2.679972 | 0.663828 | 3.127711 |
| B O50 historical Method C | 3.270622 | 3.272754 | +0.00213 | 2.679972 | 0.592782 | 3.060866 |
| CM_O25_uniform | 3.076217 | 3.080057 | +0.00384 | 2.552604 | 0.527453 | 2.895758 |
| **CM_O25_taper** | 3.015547 | **3.018978** | +0.00343 | 2.552604 | 0.466374 | 2.838891 |
| CM_O25V2CAP_uniform | 3.170776 | 3.173883 | +0.00311 | 2.552604 | 0.621280 | 2.984466 |
| CM_O25V2CAP_taper | 3.103284 | 3.106139 | +0.00286 | 2.552604 | 0.553535 | 2.921312 |

**Paired verdicts** (preregistered rule; s = paired mesh indicator, not a certified bound).

| Pair | dR fine (mΩ) | Relative | s (mΩ) | Verdict | Share from ΔR_ideal |
|---|---|---|---|---|---|
| CM_O25_taper vs B | −253.78 | −7.75 % | 1.30 | IMPROVES | 0.50 |
| CM_O25_taper vs A | −324.82 | −9.71 % | 1.11 | IMPROVES | 0.39 |
| CM_O25_uniform vs B | −192.70 | −5.89 % | 1.71 | IMPROVES | 0.66 |
| CM_O25_uniform vs A | −263.74 | −7.89 % | 1.51 | IMPROVES | 0.48 |
| CM_O25V2CAP_taper vs B | −166.62 | −5.09 % | 0.72 | IMPROVES | 0.76 |
| CM_O25V2CAP_uniform vs B | −98.87 | −3.02 % | 0.98 | IMPROVES | 1.29 (access part worse than B) |
| CM_O25_taper vs CM_O25_uniform | −61.08 | −1.98 % | 0.41 | IMPROVES | 0 |
| CM_O25V2CAP_taper vs CM_O25V2CAP_uniform | −67.74 | −2.13 % | 0.25 | IMPROVES | 0 |
| CM_O25V2CAP_uniform vs CM_O25_uniform | +93.83 | +3.05 % | 0.73 | WORSE | 0 |
| B vs A | −71.05 | −2.12 % | 0.19 | IMPROVES | 0 |

- **Effect of the correction:**
  - the matched taper (3.018978 Ω) is 7.26 mΩ worse than the pilot's total-area D (3.011717 Ω);
  - the gain vs B drops from −7.98 % to −7.75 %.
- **No new Method B search** was run (not authorised), so the search row E has no per-net matched counterpart.
- **Numerics:** worst |setpoint|, KCL or power-balance residual is 4.7e-8 over all points.
- **Low-current runs:** actual nonlinear solves, never rescaled.

**Separate family: original total-area study (unchanged; docs/SA-012/pilot/analysis.json).**

| Design | Fine 30 mA (Ω) |
|---|---|
| D O25 analytic taper | 3.011717 |
| E O25 Method B best | 3.012072 |
| C O25 uniform | 3.065791 |
| C O25V2CAP uniform | 3.159215 |
| B | 3.272754 |
| A | 3.343801 |

- Total Metal3 is equal, per-net Metal3 is reallocated by ±34.25 µm².
- This study is reported separately and never ranked with the matched family.

## 4. Loss, segmentation and EM assessment
**Energy-equivalent split, CM_O25_taper − B (fine, Ω).** devices −0.1346, metals −0.0358, vias −0.0834.

| Layer | Δ (Ω) |
|---|---|
| Metal3 | −0.0516 |
| Metal2 | +0.0007 |
| Metal1 | +0.0151 |

- ΔR_ideal = −0.127368 Ω and ΔR_excess = −0.126408 Ω. R_excess includes the device-current redistribution, so it is
  not purely metal/via.

**Segmentation bracket (h 0.15 µm, 30 mA), CM_O25_taper vs B (B from the pilot, same settings and identities).**

| Segmentation | ΔR | Relative |
|---|---|---|
| Contact rows | −0.25508 Ω | −7.80 % |
| 2.5 µm | −0.26807 Ω | −8.21 % |
| 1.0 µm | −0.26489 Ω | −8.11 % |

- Within CM_O25_taper, the segmented R is −0.50 % (1.0 µm) and −0.66 % (2.5 µm) relative to contact rows.
- R_ideal is unchanged by segmentation.
- The contact-row default gives the highest R of the bracket. It is **not a demonstrated conservative bound**;
  segmentation convergence is not demonstrated.

**Scoped EM, fine mesh.**

| Design | 3.75 mA status | Max utilisation (layer) | 30 mA status |
|---|---|---|---|
| B | EM_PASS_IN_DECLARED_SCOPE | 0.240 (Metal1) | EM_FAIL |
| A | EM_PASS_IN_DECLARED_SCOPE | 0.256 (Metal3) | EM_FAIL |
| CM_O25_taper | EM_PASS_IN_DECLARED_SCOPE | 0.432 (Metal1) | EM_FAIL |
| CM_O25_uniform | EM_PASS_IN_DECLARED_SCOPE | 0.433 (Metal1) | EM_FAIL |
| CM_O25V2CAP_uniform / taper | **EM_UNKNOWN** | 0.43 where evaluable | EM_UNKNOWN with 28 FAIL + 5 UNKNOWN required Metal3 sections and 720 FAIL other-layer checks (each geometry, coarse and fine) |

- The EM-aware ranking (B, A, then the O25 designs) is the reverse of the resistance ranking.
- O25 places a higher load on its Metal1 (intrinsic to the PCell). "Declared scope" excludes unresolved lower-layer
  regions; it is not a reliability statement.

## 5. Compact-model representation audit (s.5)
Evidence: docs/SA-012/corrective/psp_audit.json; 4 of 4 standalone PSP configurations.

**Wrapper `sg13_lv_nmos`:** w = total width, ng → PSP nf, m → mult. Externally given as/ad/ps/pd pass unchanged;
swgeo = 1.

| Configuration | R (Ω) |
|---|---|
| Per-finger O50 | 2.679972230094848 |
| Aggregate O50 (w 250u, ng 50, AS/AD 51.25p, PS/PD 295.5u) | 2.679972231454831 |
| Per-finger O25 | 2.5526038765715393 |
| Aggregate O25 (ng 25, 55p / 311u) | 2.552603877235783 |

- The two representations agree within 1.4e-9 Ω.
- The O25 − O50 difference is **−0.127368 Ω under both**, so it is not an artefact of the per-finger convention.
- It is a property of the official card for the two geometries. It is **not attributed to width alone** and not
  decomposed further.
- No material inconsistency was found.
- This model-representation sensitivity (≈1e-9 Ω) is reported separately from the mesh sensitivity (paired s ≤ 1.7 mΩ)
  and from the segmentation sensitivity (≤ 0.66 %).

## 6. WP5: Device + Metal3 co-design workflow (s.8)
**Code**
- `klayout_power_switch_extractor/codesign/`:
  - family legality;
  - budgets and resources;
  - deterministic designs;
  - byte-exact DRC/LVS registry;
  - separate rankings;
  - paired rule;
  - safe export with a manifest;
  - accepted payloads;
  - freshness checks;
  - worker jobs.
- `ui/codesign_panel.py`: a third workflow in the selector. It reuses the Explorer worker class: separate KLayout batch
  process, limits, cooperative cancel, then a stop of the worker's own process tree.
- Field-panel ownership hooks; shutdown stops the worker.

**Unchanged:** Manual probes, the fixed-device optimiser and the Explorer.

**Scoped to the verified family.** Arbitrary layouts are never presented as regenerable.

**User guide:** docs/SA-012/wp5/USER_GUIDE.md, with a verified example.

**Scripted KLayout session** (tools/sa012/run_codesign_gui_session.py; docs/SA-012/wp5/gui_session/, 12 screenshots
from widget or layout-view renders): **10/10 steps PASS**.
- Tab and tables: O25 and O50 VERIFIED, N_f = 40 LEGAL_NOT_VERIFIED.
- Prepare: 4 designs, all exact and VERIFIED.
- Accepted rankings for both families, never mixed; V2CAP EM_UNKNOWN is not ranked.
- Baseline B and candidate previews; the source view is kept.
- One completed evaluation: CM_O25_taper, 30 mA, h 0.15 µm, 3.01554675059809 Ω vs campaign 3.0155467505951554 Ω.
- Field on the candidate view.
- Safe export: SHA-256 equal and manifest written; overwrite and write-over-source refused.
- Cancel during a solve (CM_O25V2CAP_taper): the worker tree is stopped and no result is kept.
- Candidate file changed on disk: Draw refused STALE, export refused, designs and results discarded.
- Switch back to Manual: the field is released.
- Shutdown with a running worker: the worker is gone after exit.
- Protected layouts are unchanged, and the user's KLayout home is unchanged.

**GUI electrical allowance: 2 of 2 used.**
- 1 completed point (OK).
- 1 point aborted by cancel (ABORTED_BY_CANCEL). This outcome was annotated in the ledger after the session, because the
  session's annotation check was wrong; the check has since been fixed.

**Post-session fixes (text only; not re-run in the GUI, covered by unit tests):**
- a non-discarding check no longer says "discarded";
- unknown worker memory is shown as "not recorded" instead of 0 MiB.

**Superseded in part by the closeout (section 12):** accounting (ERRATA E12), fixed scope (E13), in-memory freshness
(E14), EM presentation (E15), memory monitor (E16).

**Unit tests:** tests/test_sa012_codesign.py, 10 tests.
- prepare / cancel / stale-refusal worker lifecycle, which stops before any solve;
- legality, budgets and resources, determinism, byte-exact verification, rankings, paired rule, export safety, payload
  families, freshness.

## 7. Corrective ledger (s.7)
Evidence: docs/SA-012/corrective/ledger.json.

| Category | Used / cap |
|---|---|
| Coarse | 4 / 4 |
| Fine | 4 / 4 |
| Low-current fine | 4 / 4 |
| Segmentation | 2 / 2 |
| GUI electrical | 2 / 2 |
| Operating points total | **16 / 16** |
| PSP reference configurations | 4 / 4 |
| DRC/LVS bundles | 4 / 6 |

- Failed attempts: none; aborted: 1 (the GUI cancel).
- Campaign wall time 2247 s of 7200 s. Maximum per point 242 s (cap 1800 s). One worker.
- Peak RSS 0.23 GB per attempt.
- Minimum available memory during runs 6.07 GB (reserve 2 GB); minimum free disk 7.1 GB (reserve 3 GB).
- GUI worker memory: NOT_RECORDED (no sample was taken: the monitor sampled only when a memory limit was set; ERRATA E16).
- Newton/PSP iteration counts: NOT_RECORDED (not exposed).
- Cache hits: none charged.
- The original ledger is closed at 74/107 (corrective/ORIGINAL_LEDGER_CLOSEOUT.md) and was not rewritten.

## 8. Regression and diagnostics (s.9)
- The pilot's 106/107 targeted result and its 5/5 rerun stand. The failure stays **UNEXPLAINED**.
- **Diagnostic capture added** (acceptance criteria unchanged):
  - `optimisation/evaluate.py` attaches `failure_stage` and `failure_context` (memory, disk, prepare info, log tails) to
    failed evaluations only;
  - `tests/test_sa006_mos.py` assertions print status, stage, diagnostics and traceback.
- **This changes the code fingerprint** from 73756e23 to 0559d045. It was applied after all corrective and GUI evidence
  had been produced, so every corrective record carries 73756e23.
- **Targeted tests after the change:** 38 passed (test_sa006_mos, test_sa012_codesign, test_sa012_exact_area,
  test_sa012_analytic).
- **Final full regression** of tests/ and Testing/ at c5647b5 (C:\Python313, KLAYOUT_HOME = an empty temporary
  folder):
  - **820 passed, 1 failed**, plus 8 subtests passed; 2215 s.
  - Evidence: docs/SA-012/final/full_regression_junit.xml (hostname and user folder redacted).
- **The failure:** `tests/test_reproducible_delivery.py::test_deterministic_build_complete_manifest_and_no_legacy_sources`.
  - `FileNotFoundError` when writing the release ZIP into the pytest temporary folder `two/`, right after
    `mkdir(parents=True, exist_ok=True)` had created that folder (`tools/packaging/build_dist.py:281`).
  - The test does not touch SA-012 code.
  - The file passes **5/5 when rerun in isolation** (docs/SA-012/final/rerun_delivery_*_junit.xml).
  - The cause is **UNEXPLAINED**. A transient file-system interference (temporary folder removed or locked by another
    process) is plausible but not demonstrated. It is a different test from the pilot's transient failure. (Closeout:
    no mechanism is established; see ERRATA E17 and section 12.)
- `tests/test_sa006_mos.py` passed in the full run.
- **PSP runtime verification:** `status: AVAILABLE`, no problems (docs/SA-012/final/verify_psp_runtime.txt).

## 9. Limitations
- **Resolved:**
  - R_DS(on) at 30 mA, fine/coarse pairs, for the 6 per-net matched designs (A, B and 4 CM);
  - paired verdicts;
  - exact per-net Metal3.
- **Approximated:**
  - finger segmentation (bracket only, not converged; no conservative-bound claim);
  - mesh (paired indicator only, no certified bound).
- **Singularity-sensitive:** raw current-density peaks (flagged, not used).
- **Unsupported or unknown:**
  - O25V2CAP EM (EM_UNKNOWN);
  - O25 capacity proof (UNSUPPORTED);
  - contact resistance (NOT_MODELLED);
  - iteration counts and GUI worker memory (NOT_RECORDED).
- **Resources:** lower-layer resources differ between organisations (disclosed, not equalised). Part of the O25 gain is
  attributable to them and to the compact-model reference.
- **Search and organisations:** E (Method B search) was not repeated under the corrected contract (not authorised).
  Only 2 verified organisations (O50, O25 and its V2CAP variant); N_f = 40 is legal but not verified.
- **WP5 evidence:** scripted, not mouse-driven. The hands-on acceptance has not been done.
- **Scope of claims:** one machine, one corner and temperature. No silicon, dynamic, efficiency or reliability claim.

## 10. A–J acceptance matrix (updated)
| Item | Verdict | Measured / evidence |
|---|---|---|
| A Analytical | PASS | 15/15 (`tests/test_sa012_analytic.py`) |
| B PCell and model semantics | PASS | PCell audit + LVS; wrapper semantics audit, per-finger vs aggregate within 1.4e-9 Ω (`corrective/psp_audit.json`) |
| C Generator | PARTIAL PASS | exact per-net generator deterministic (A reproduced byte-identically, 7fff9097fd00); 4/4 DRC/LVS clean; only 2 of the target ≥ 3 organisations admissible |
| D Fairness | PARTIAL PASS | per-net Metal3 exact (0 DBU²), W_tot, L, envelope, pads and feed exact; lower-layer resources differ (disclosed; equal-all-metal NOT_REPRESENTABLE). The original total-area study remains unsatisfied for D |
| E Electrical | PASS | reuse identities verified; GUI reproduces the campaign point to about 1e-12; residuals ≤ 4.7e-8 |
| F Joint ablation | PASS (restricted) | A, B vs 4 CM designs at fine mesh with paired verdicts; best CM_O25_taper −7.75 % vs B (s 1.30 mΩ); no search under the corrected contract |
| G Numerical robustness | PARTIAL PASS | paired mesh indicators ≤ 1.71 mΩ ≪ differences; segmentation bracket −0.50 / −0.66 % (not converged); EM UNKNOWN preserved |
| H Performance | PASS | corrective ledger 16/16 points, 2247 s, ≤ 242 s per point, 0.23 GB; memory and disk reserves held; iteration counts NOT_RECORDED |
| I GUI | PASS (scripted, restricted) | 10/10 session steps (`wp5/gui_session/runner.json`); closeout session with stubbed jobs 10/10 (`closeout/gui_session/runner.json`); hands-on acceptance not done |
| J Regression | **PASS** (closeout) | final full regression at b81d514: 849 passed, 0 failed, 0 errors, 0 skipped, 8 subtests passed, 8 warnings (`closeout/regression/`); PSP runtime AVAILABLE. Historical: c5647b5 820 passed / 1 UNEXPLAINED failure (kept, `final/`) |

## 11. Commits and changed files (since the pilot assessment record 97c30fd)
| Commit | Content |
|---|---|
| 0d149ae | corrected contract preregistered (exact per-net Metal3) |
| 3a0f3ec | WP5 backend, worker and GUI tab; corrective DRC/LVS bundles; PSP audit |
| 4010042 | corrective campaign results, analysis, errata, original-ledger close-out |
| c5647b5 | scripted KLayout session, evaluator failure diagnostics, fixes |
| 3f2a450 | report, user guide, regression evidence |
| e5c2eaa | review manifest (package submitted for review: SA-012_final_review.zip, sha256 3e5eed7b…be7) |
| b444078 | closeout F1–F4: accounting, scope boundary, in-memory freshness, EM per mesh with known violations; decision recorded |
| d60efbe | closeout s.4: release-write diagnostics, isolated full-regression runner |
| b81d514 | closeout: native KLayout verification with stubbed jobs (**final implementation commit**, full regression) |
| (closeout docs) | report, errata, guide, status, regression and integration evidence, archive, SA-013 plan |

The changed-file inventory of the reviewed package is docs/SA-012/final/changed_files.txt (up to c5647b5). The complete
inventory of the closeout, from 97c30fd to the closeout documentation commit, is docs/SA-012/closeout/changed_files.txt.

## 12. Final closeout (docs/directives/SA-012_final_scientific_acceptance.md)
**Scientific acceptance.** The corrected per-net comparison is accepted: CM_O25_taper 3.018977535330422 Ω vs B
3.272754368517457 Ω, −7.7542 %, under exact per-net Metal3 matching and bounded, unequal lower-layer resources. No further
SA-012 optimisation, FEM-PSP campaign, PSP reference campaign or geometry study was run. Both ledgers are unchanged
(pilot 74/107, corrective 16/16; SHA-256 checked before and after the closeout GUI session).

**Known EM violations** (no solve; docs/SA-012/em_counts.json, copied from the 74 raw evaluator records, all with code
fingerprint 73756e23). Each corrected V2CAP geometry at 30 mA: 28 FAIL, 5 UNKNOWN and 35/37 PASS required Metal3 sections;
720 FAIL, 917 PASS and 1795 UNRESOLVED (excluded) other-layer checks; overall status EM_UNKNOWN. The co-design tab and the
accepted payload show these counts with the status (ERRATA E11).

**Software corrections (all tested without electrical solves).**

| Item | Change | Evidence |
|---|---|---|
| F1 accounting | `codesign/operations.py`: default **operational** accounting (independent JSON-lines job records; never a campaign ledger); **scientific verification** reads the closed corrective ledger and is refused before a worker starts. Resource preflight before every point (2 GB memory, 3 GB disk; REFUSED_RESOURCES), time limit per point, worker-tree memory limit 8 GiB, cancellation, own-process-tree stop | tests/test_sa012_closeout.py (stub evaluator: operational points run with the ledger exhausted; scientific points LEDGER_REFUSED; ledger hash unchanged); GUI steps 04–06 |
| F2 scope | `codesign/scope.py`: W_tot, L, organisation, profile id, value set, profile digest, current, mesh, time limit, design identity, evaluator and accounting checked in the GUI and again in the worker before generation; W_tot and L are fixed labels; the tab is bound to ihp_sg13g2_spec_rev1p2 'target' and shows it | 17 parametrised refusal tests; GUI step 02 (O40 and another profile refused in the GUI; W_tot 200 µm refused by the worker with the GUI check bypassed; nothing generated) |
| F3 in-memory freshness | candidate geometry snapshot (ui.geometry_snapshot over the family layers and markers) at Prepare; compared with the in-memory cell before Show field, Draw, field export and design export; export also re-checks the file geometry; manifest carries the snapshot | unit test (edit refused, edit + undo valid, other cell refused, no snapshot refused); GUI steps 07–08 |
| F4 presentation | ARCHIVED / SESSION labels with provenance (code fingerprint, profile, evaluator, accounting); current and mesh in resistance and EM tables; EM ranked at one mesh, NOT_AVAILABLE_AT_THIS_MESH otherwise; known violations with unresolved checks; full hashes; VERIFIED only after successful generation and invariants; memory monitor samples the worker process tree every poll | unit tests; GUI step 09 (stub results never ranked) |

The original EM view of the total-area family combined fine and coarse 3.75 mA bases (ERRATA E15). The family of
supported devices is unchanged. The evaluator fingerprint distinction is kept: archived records 73756e23, later code
0559d045 and beyond (ERRATA E18); historical cache identities are not rewritten.

**Native KLayout verification** (tools/sa012/run_codesign_closeout_session.py; docs/SA-012/closeout/gui_session/, 10
widget / layout-view renders, session evidence redacted): **10/10 steps PASS**, no FEM-PSP evaluation (stub evaluator,
controlled rc6 test field, labelled), protected layouts and both ledgers unchanged, user KLayout home unchanged, worker gone
after exit. Measured: 20 worker-tree memory samples in a 4 s stub job; cancel during a point stopped in 0.22 s.

**Delivery-test failure (s.4).** Lifecycle inspected: the test builds the same release into `tmp_path/one` and
`tmp_path/two`; `build_distribution` creates the folder, collects about 30 s of files and writes the ZIP. The recorded
failure was the second write (`two/`, about 58 s into the test): the open for writing found no folder. No code in tests/,
Testing/ or the package deletes folders outside its own work folders; pytest removes numbered session folders only when
their lock is dead. **The cause remains UNEXPLAINED.** Corrections (no suppression, no retry, no skip):
- `tools/packaging/build_dist.py`: a failed write keeps its exception type and adds the folder-existence chain, listing,
  seconds since mkdir and pid (tests/test_release_write_diagnostics.py simulates the vanished folder: one attempt,
  FileNotFoundError with diagnostics);
- `tools/maintenance/run_full_regression.py`: unique `--basetemp`, private TEMP/TMP and an empty KLAYOUT_HOME under
  C:/peoc_pytest (outside OneDrive), a run lock against concurrent full regressions, and recorded collection, JUnit,
  console, counts, warnings and runtime (redacted).
The original failed JUnit and the five reruns stay in docs/SA-012/final/.

**Final full regression** (tools/maintenance/run_full_regression.py at **b81d514**, no tracked changes):
- collected 849; **849 passed, 0 failed, 0 errors, 0 skipped**; 8 subtests passed; 8 warnings (FutureWarning: the
  deprecated educational `PowerSwitchPipeline.run` estimate, called by legacy tests);
- runtime 11 816 s. One test took 9950 s of it: `tests/test_sa003_layout.py::test_K_convergence_failure_in_workflow`
  (302 s at c5647b5). It forces ngspice to fail with impossible tolerances and passed (NOT_CONVERGED as expected). The
  Windows System log shows the computer in Modern Standby from 00:36:47 to 03:17:44 (9657 s) while this test was running
  (run 00:21:05 to 03:38:02); one rerun of the test with the same harness took 307 s and passed
  (closeout/regression/slow_test_rerun/). The duration is therefore a suspended machine, not a test or code effect; the
  result is unaffected. Future full regressions should keep the machine awake;
- evidence: docs/SA-012/closeout/regression/ (run.json, collection.txt, full_regression_junit.xml, console.log).
- PSP runtime: `status: AVAILABLE`, no problems (docs/SA-012/closeout/verify_psp_runtime.txt).

**Archive** (docs/SA-012/archive/, committed; a second copy in the user's backup folder): the original submitted packages
byte-identical (SA-012_final_review.zip 3e5eed7b…8be7, SA-012_pilot_review.zip c54c6820…fd80) and SA-012_closeout_review.zip (f587d29a…9a52) with its
manifest and SHA-256 (all decisions, docs, code, tests, tools, example layouts and the raw records of every phase from the
git-ignored validation/sa012, PDK and runtime copies excluded). Privacy and credential review: section 13.

**Integration:** section 14.

## 13. Privacy and credential review (before publication)
- Scanned: every commit of the branch not on origin/develop, docs/SA-012, docs/SA-013, tools/sa012, the co-design code and
  the complete raw records of validation/sa012, for the local user name, host name, e-mail addresses and credential
  patterns (GitHub / AWS tokens, password / secret / api-key assignments).
- Found and fixed before publication:
  - the first closeout GUI session evidence contained the user's home folder in temporary job paths. That commit was local
    and unpushed; it was undone with a soft reset and recommitted (b81d514) with redacted session evidence (home folder
    → `~`, user and host names → REDACTED). No published commit contained it;
  - the unredacted pytest JUnit / log copies and the stub job-record file under validation/sa012 are excluded from the
    archive (redacted versions are committed).
- False positives only otherwise (`publicKeyToken` in Windows executable manifests of excluded virtual environments).
- The archive builder (tools/sa012/package_closeout.py) refuses to write if any archived text file matches.
- Not published anywhere public: the repository is the private organisation repository; no GitHub release.

## 14. Integration (directive s.7; evidence docs/SA-012/closeout/integration/)
| Step | Result | Evidence |
|---|---|---|
| Local and remote refs before | PASS: origin develop 7c17b74 = local, main 15332ca, 18 tags identical locally and remotely, no `sa012-joint-codesign` anywhere; remote refs unchanged between recording and merge | remote_refs_before.txt, tags_before.txt |
| Pre-integration bundle | PASS: develop, main, the SA-012 branch (1e272b8) and 18 tags; `git bundle verify` okay; SHA-256 1fb210f9…e8c1, kept in the user's backup folder | bundle.txt |
| `--no-ff` merge into develop | PASS: a558c97, parents 7c17b74 and 1e272b8, no conflicts; merged tree identical to the closeout commit | `git show a558c97` |
| Interaction tests on a558c97 | PASS: 188 passed, 0 failed/errors/skipped, 634 s (SA-010, SA-011, SA-012, delivery, release, source layout; isolated basetemp, empty KLAYOUT_HOME) | interaction_tests_console.log, interaction_tests_junit.xml |
| Annotated tag `sa012-joint-codesign` | PASS: collision check clean; tag object 8ec18ff on the accepted closeout commit 1e272b8 | remote_refs_after.txt |
| Push | PASS: `develop` 7c17b74..a558c97 and the explicit tag only (`--no-follow-tags`, explicit refspecs) | remote_refs_after.txt |
| After the push | PASS: 18 existing tags unchanged locally and remotely; main 15332ca and `v0.5.0rc6` unchanged; 1e272b8 reachable from origin/develop | remote_refs_after.txt |
| Branch deletion | PASS: local `git branch -d sa012-joint-device-metallisation` (never pushed; no remote branch) | — |

Not done (forbidden by the decision): no merge into main, no release tag, no GitHub Release, no public source publication;
the rc6 line is unchanged. The integration evidence and this section were committed on develop after the merge, so the
tagged closeout commit does not contain them.
