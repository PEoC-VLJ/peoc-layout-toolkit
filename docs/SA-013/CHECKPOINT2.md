# SA-013 Checkpoint 2 — bounded multilayer pilot (scientific pilot review gate)

Branch `sa013-multilayer-via-codesign` (local only). Decisions: `docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md`,
`docs/directives/SA-013_interim_assessment_and_team_access.md`. Evidence root: `docs/SA-013/pilot/`.
Operating point: 30 mA (primary) and 3.75 mA, V_GS 1.2 V, V_BS 0 V, 27 °C, mos_tt, official PSP 103, production partitioned
Newton with matched current; coarse h = 0.15 µm, fine h = 0.075 µm; segmentation 'contacts' unless stated.
All R differences are paired (candidate − reference, identical settings). 1 mΩ = 1e-3 Ω.

## 1. Headline

- **Contract A (fixed resources): negative.** O50: the coupled Metal2/via proposal A6 is *worse* than the reference by
  +0.72 mΩ (fine), +0.82 mΩ (coarse), +0.64 mΩ (3.75 mA), +1.77 mΩ (1 µm segmentation). The 1-D model had predicted
  −0.09 mΩ. The matched seeded control is also worse (+0.43 mΩ coarse). Both are far above the regenerated-layout floor (2.9e-3 mΩ).
  O25: A6 and the control are **NOT_REPRESENTABLE** in the production solver (terminal-footprint conformity gate,
  prepare stage, coarse and fine). That says nothing about their electrical performance (s.6).
- **Contract B (limited expansion): positive, resource-bought.** B-M2V2 (bus +1 µm per net, +Via2): −60.1 mΩ (O50, −1.84 %)
  and −28.2 mΩ (O25, −0.94 %) at fine mesh. B-COMB: −61.4 / −31.6 mΩ. B-M1 (straps 0.30 µm): −0.96 / −2.57 mΩ (coarse).
  Interaction terms are at the regenerated-layout resolution (effects are additive within resolution).
  All four B finalists that were bundled are DRC clean (device/routing) and LVS-matched. Gains are **not** equal-resource improvements.
- **Real-device adjoint: PASS.** d R/d ln ρ_Metal1 (O25, 30 mA): adjoint 0.025126 Ω vs central FD 0.025135 Ω
  (0.037 % discrepancy, target ≤ 1 %). Frozen-current indicator 0.023676 Ω (−5.8 %).
- **Reproducibility:** every independent pilot re-solve of the references reproduced the archived SA-012 values *bit-identically*
  (relative difference 0.0 at coarse 30 mA, fine 30 mA and fine 3.75 mA, both organisations; target 1e-5).

## 2. Deliverables and acceptance

| # | Item | Verdict | Measured value | Evidence |
|---|---|---|---|---|
| 1 | Reference consistency gate (O25 ±34.25 µm² resolved) | PASS | Metal3 per net 328,295,000 DBU² both methods; lower-layer XOR 0 | `pilot/gate.json`, CHECKPOINT1 s.7.1 |
| 2 | Frozen A/B manifests, exact evaluated GDS | PASS | 17 evaluated/audited GDS with SHA-256; B_COMB = exact sum of increments | `pilot/candidates.json`, `pilot/layouts/` |
| 3 | Same-configuration reproduction (target 1e-5 rel.) | PASS | 0.0 relative (6 comparisons, independent solves, no cache) | `analysis.json` `repeatability` |
| 4 | Regenerated-layout discretisation sensitivity (A0) | PASS (measured) | O50 +2.89e-6 Ω; O25 +7.80e-5 Ω (coarse) | `records/baseline/*_A0.json` |
| 5 | Contract A: ≥ 1 A6-type proposal per organisation with full nonlinear FEM-PSP | PARTIAL PASS | O50 evaluated (coarse/fine/low/seg); O25 NOT_REPRESENTABLE (FOOTPRINT_MISMATCH) | `records/`, `diagnosis.json` |
| 6 | Contract A improvement | FAIL (negative result) | O50 A6 +0.722 mΩ fine; CTRL +0.435 mΩ coarse | `analysis.json` |
| 7 | Contract B individual + combined, marginal gains | PASS | table s.4 | `analysis.json` |
| 8 | Interaction term (all four at identical settings) | PASS (coarse) / NOT RUN (fine) | O50 −3.5e-6 Ω, O25 −8.2e-5 Ω | `analysis.json` `interaction` |
| 9 | Matched controls vs guided proposals | PARTIAL PASS | Contract A O50 only; no Contract B controls exist → conclusion restricted to proposal performance | s.3, s.4 |
| 10 | Coarse/fine and segmentation sensitivity | PASS | s.5 | `records/fine`, `records/seg` |
| 11 | EM (actual nonlinear operating points, 30 and 3.75 mA) | PASS (reported) | s.7 | `analysis.json` `fine` |
| 12 | Real-device adjoint (O25, 30 mA, Metal1 ln ρ) | PASS | 0.037 % vs FD; floor 1e-5 Ω | `adjoint.json` |
| 13 | Field records (fine, 30/3.75 mA) with SHA-256 | PASS | 14 field records, 28 npz + adjoint vector | `fields/*.json.gz`, `FIELDS_MANIFEST.sha256` |
| 14 | 2-D field and difference maps; per-layer/per-via losses | PASS | binned 0.5 µm display maps; raw peaks separate | `maps/` |
| 15 | Pinned DRC/LVS (≤ 6 bundles) | PASS | 6/6 DRC clean (device/routing), LVS match; refs reused (byte-identical) | `drc_lvs.json`, `drc_lvs/` |
| 16 | Ledger (budget, runtime, memory) | PASS | 37 operating points + 2 adjoint (39 of 41), 1.38 h of 2.5 h, 6/6 bundles, peak 1.53 GB | `ledger.json` |
| 17 | Mesher-conformity defect case | PASS (recorded, open) | reproduced prepare-only, identical diagnostics | `defect_case/case.json` |
| 18 | Targeted regression | PASS | 80 passed (SA-013 tests) | `pilot/tests/junit_targeted.xml` |
| 19 | Remote availability + collaborator instructions | PASS | origin/develop `551a9ca`; SA-011/012 reachable; SA-013 local only; main = v0.5.0rc6 | `pilot/TEAM_ACCESS.md` |
| 20 | KLayout integration requirements (no GUI) | PASS | R1–R7 | `pilot/KLAYOUT_INTEGRATION_REQUIREMENTS.md` |
| — | Full repository regression | NOT RUN | excluded by the decision | — |

## 3. Contract A — fixed resources (reported separately)

| Org | Candidate | Kind | Predicted ΔR (1-D) | Coarse ΔR | Fine ΔR 30 mA | Fine ΔR 3.75 mA | Seg (k=5) ΔR | DRC/LVS |
|---|---|---|---|---|---|---|---|---|
| O50 | A0 | regenerated reference (resource-identical) | 0 | +0.0029 mΩ | — | — | — | — |
| O50 | A6 | analytical capacity-constrained coupled Metal2/Via split | −0.090 mΩ | +0.823 mΩ | +0.722 mΩ | +0.644 mΩ | +1.774 mΩ | clean / match |
| O50 | CTRL | seeded matched control (non-guided, same resources) | −0.031 mΩ | +0.435 mΩ | — | — | — | — |
| O50 | A2 | earlier audited Contract A proposal | +6.96 mΩ | +11.16 mΩ | — | — | — | — |
| O25 | A0 | regenerated reference | 0 | +0.078 mΩ | — | — | — | — |
| O25 | A6, CTRL | as above | −0.030, −0.004 mΩ | NOT_REPRESENTABLE | NOT_REPRESENTABLE | NOT_REPRESENTABLE | — | — |
| O25/O50 | A6L, CTRLL | reference-lattice Via1 variants | — | REJECTED construction-level: Contract A violation (Via1 −1 … −8 cuts per net) | | | | |

Conclusion: on O50 the 1-D model predicts the wrong sign for A6 and CTRL. The measured differences are 150–300× the
regenerated-layout floor and keep their sign across coarse/fine/low-current/segmentation. The guided proposal is worse
than the unguided control. Per the decision, no further Contract A search was made. Negative result.

## 4. Contract B — limited expansion (resources added; never an equal-resource comparison)

| Org | Candidate | Added resources | Predicted ΔR | Coarse ΔR | Fine ΔR 30 mA | Fine ΔR 3.75 mA | Marginal (coarse) | DRC/LVS |
|---|---|---|---|---|---|---|---|---|
| O50 | B-M1 | Metal1 +13.75 µm² | −1.42 mΩ | −0.958 mΩ | — | — | −0.070 mΩ/µm² | not bundled |
| O50 | B-M2V2 | Metal2 +61.9 µm², Via2 +120 | −36.9 mΩ | −60.17 mΩ | −60.12 mΩ | −56.58 mΩ | −0.97 mΩ/µm² | clean / match |
| O50 | B-COMB | +75.65 µm², Via2 +120 | −38.3 mΩ | −61.13 mΩ | −61.37 mΩ | −57.76 mΩ | −0.81 mΩ/µm² | clean / match |
| O25 | B-M1 | Metal1 +15.0 µm² | −3.95 mΩ | −2.57 mΩ | — | — | −0.171 mΩ/µm² | clean / match |
| O25 | B-M2V2 | Metal2 +61.9 µm², Via2 +108 | −9.94 mΩ | −28.35 mΩ | −28.23 mΩ | −26.55 mΩ | −0.46 mΩ/µm² | clean / match |
| O25 | B-COMB | +76.9 µm², Via2 +108 | −13.9 mΩ | −31.00 mΩ | −31.61 mΩ | −29.75 mΩ | −0.40 mΩ/µm² | clean / match |

Marginal values divide the whole ΔR by the added metal area. B-M2V2 also adds Via2 cuts, so they are not per-layer attributions.
Interaction (coarse) = R_COMB − R_M1 − R_M2V2 + R_REF: O50 −3.5e-6 Ω (floor 2.9e-6 Ω), O25 −8.2e-5 Ω (floor 7.8e-5 Ω).
Both are at the regenerated-layout resolution, so no interaction is resolved. A fine-mesh interaction is NOT RUN (B-M1 fine not in budget).
Predicted vs actual: the 1-D model underestimates B-M2V2 by 1.6× (O50) and 2.9× (O25) and overestimates B-M1 by about 1.5×. The signs are correct.
Loss accounting, coarse B-COMB − REF: O50 Metal3 −25.0, Metal1 −0.9, Metal2 +1.2, vias −32.5, devices −4.0 mΩ;
O25 Metal3 −18.6, Metal1 −2.4, Metal2 +0.8, vias −8.8, devices −2.0 mΩ. The gain is mostly Metal3 and via loss relief from the wider bus/Via2 field.
No non-sensitivity-guided controls exist for Contract B, so the conclusion is restricted to proposal performance.

## 5. Numerical sensitivity

| Quantity | O50 | O25 |
|---|---|---|
| Same-configuration repeat (coarse / fine / 3.75 mA) | 0.0 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 |
| Regenerated layout A0 − REF (coarse) | +2.9e-6 Ω | +7.8e-5 Ω |
| Mesh: ΔR fine − ΔR coarse | A6 −1.0e-4; B-M2V2 +5.2e-5; B-COMB −2.4e-4 Ω | B-M2V2 +1.2e-4; B-COMB −6.1e-4 Ω |
| Segmentation (k=5 / k=10, ~1 µm) absolute R shift | REF −5.20 mΩ | REF −15.0 mΩ |
| Segmentation: paired ΔR (alt vs contacts) | A6 +1.774 vs +0.823 mΩ | B-COMB −29.50 vs −31.00 mΩ |

Segmentation moves absolute R by 5–15 mΩ. It changes the O50 A6 paired difference by 2× (same sign) and the O25 B-COMB difference by 5 %.
Coarse-vs-fine paired differences agree to ≤ 0.6 mΩ. No certified uncertainty is claimed.

## 6. O25 Contract A failures (assessor interim item 1–3)

- `records/coarse/O25_taper_{A6,CTRL}.json` and `records/fine/O25_taper_A6.json` are preserved (charged, EVALUATION_FAILED, stage prepare).
- Mechanism (hypothesis): re-centring the Via1 column changes the Via1/Cont relation from a 15 nm overlap with one contact to
  a 5 nm overlap with one contact plus an exact abutment with the next. The contracted landing patch enlarges the
  represented contact-group patch (meshed 0.0865 vs drawn 0.061 µm², 40–42 %). The areas are identical at h = 0.15 and 0.075, so this is not mesh resolution.
- Minimal defect case: `defect_case/` (REF and A6 clips, Cont/Via1 boxes, `--repro` prepare-only reproduction, identical diagnostics). Open.
  The production mesher and its tolerances are unchanged.
- The rejected reference-lattice variants (A6L, CTRLL) and their Contract A violations are preserved in `candidates.json`. A0L is byte-identical to A0.

## 7. EM (separate objective; actual nonlinear operating points, fine mesh)

| Org | Candidate | 30 mA status / max util. (limiting layer) | 3.75 mA status / max util. | 3.75 mA per layer M1/M2/M3/V1/V2 |
|---|---|---|---|---|
| O50 | REF | EM_FAIL 1.920 (Metal1) | EM_PASS_IN_DECLARED_SCOPE 0.2396 | 0.240/0.182/0.196/0.078/0.096 |
| O50 | A6 | EM_FAIL 1.913 (Metal1) | EM_PASS_IN_DECLARED_SCOPE 0.2397 | 0.240/0.188/0.193/0.077/0.095 |
| O50 | B-M2V2 | EM_UNKNOWN 1.920 | EM_UNKNOWN 0.2396 | 0.240/0.146/0.214/0.077/0.077 |
| O50 | B-COMB | EM_UNKNOWN 1.920 | EM_UNKNOWN 0.2396 | 0.240/0.146/0.214/0.077/0.077 |
| O25 | REF | EM_FAIL 3.464 (Metal1) | EM_PASS_IN_DECLARED_SCOPE 0.4323 | 0.432/0.118/0.250/0.071/0.071 |
| O25 | B-M2V2 | EM_FAIL 3.463 (Metal1) | EM_PASS_IN_DECLARED_SCOPE 0.4321 | 0.432/0.105/0.265/0.070/0.064 |
| O25 | B-COMB | EM_FAIL 3.463 (Metal1) | EM_PASS_IN_DECLARED_SCOPE 0.4322 | 0.432/0.105/0.265/0.069/0.064 |

- O50 B EM_UNKNOWN: one required Metal2 cross-section on the widened bus cannot be evaluated (COVERAGE_MISMATCH,
  meshed 3.315 vs chord 3.35 µm). Never PASS. Other-layer UNRESOLVED checks (≈ 1,500–1,800) are excluded, not passed.
  Junction regions have no applicable rule. The contact level is NOT_MODELLED.
- The EM bottleneck is the Metal1 finger straps (location list in `analysis.json` `bottlenecks`). No candidate changes it.
  B variants lower Metal2/Via2 utilisation and raise Metal3 utilisation.
- Pareto (per contract): Contract B on O25: B-COMB is non-dominated (lowest R, same EM status and Metal1 maximum).
  On O50 the B variants cannot be EM-ranked (EM_UNKNOWN). Contract A: the reference dominates A6 in R; EM is equal within 0.1 %.

## 8. Real-device adjoint (O25 corrected reference, 30 mA, fine mesh, same mesh for all three solves)

| Item | Value |
|---|---|
| Parameter | ln ρ_Metal1 (uniform Metal1 sheet-resistance scale); perturbations exp(±0.05); FD denominator 0.1 |
| Primal residual at converged point | 7.7e-13 A (relative 2.6e-11); Newton 3 iterations |
| Adjoint J^T λ = e_D residual | 1.2e-11; λ_D = 3.3006 Ω (small-signal dV_D/dI) |
| Operator check K − Σ groups | 2.8e-11 (max |K| 1.05e4) |
| R(−0.05) / R(0) / R(+0.05) | 3.0177512 / 3.0189775 / 3.0202648 Ω |
| Central FD | 0.0251352 Ω |
| Adjoint (numerically approximated nonlinear adjoint, FD PSP stamps δ = 1e-5 V) | 0.0251258 Ω |
| Frozen-current indicator P_M1/I² | 0.0236759 Ω (−5.8 % vs FD) |
| Discrepancy adjoint vs FD | 9.4e-6 Ω absolute, 0.037 % relative; absolute floor 1e-5 Ω; ΔR = 5.1e4 × per-solve resolution |
| Signs | all positive, agree |
| Runtime | stamps 4.0 s; adjoint LU + solve 1.7 s; FD re-solves 26.7 s + 39.7 s; total 76 s; within the 1.44 GB peak of the reference fine run |
| Verdict | PASS |

Other groups (adjoint / frozen): Metal2 0.0304/0.0285, Metal3 0.2187/0.2027, Via1 0.1148/0.1081, Via2 0.0778/0.0732 Ω.
These are not verified by FD.
Both perturbed solves were labelled CONSERVATION_FAILED by the post-solve audit. The audit uses the *unperturbed* sheet
resistances, so a ≈ 4e-4 imbalance is expected. Newton converged normally (residual 2.5e-11), and R± was recovered from the
retained V_DS/I record without re-solving (`tools/sa013/pilot_adjoint_recover.py`). The attempts are counted as charged.
Limitations: a single perturbation bracket (O(δ²) truncation not separated; second difference 0.0244 Ω reported);
not a shape derivative; not generalised to other parameters.

## 9. Ledger

| Category | Used / cap |
|---|---|
| baseline | 4 / 4 |
| coarse | 11 / 12 (2 failed: O25 A6, CTRL) |
| fine + low (shared solves) | 8 + 8 / 8 + 8 (1 failed: O25 A6) |
| segmentation | 4 / 4 |
| contingency / diagnostic | 0 / 1, 0 / 1 |
| adjoint | 2 / 3 (both converged, audit-labelled CONSERVATION_FAILED, recovered) |
| Main pilot / total operating points | 37 / 37, 39 / 41 |
| DRC/LVS bundles | 6 / 6 (references reused, not charged) |
| Campaign wall | 1.38 h / 2.5 h; longest attempt 474 s; peak process-tree RSS 1.53 GB; min available system memory 4.28 GB (reserve 2 GB) |

Uncharged non-solve work: construction-level variants, the prepare-only defect reproduction, maps and analysis.
Peak memory is sampled every 2 s over the Python process plus its ngspice children.

## 10. Source-change inventory (since checkpoint 1, 5451b6e)

| Commit | Content |
|---|---|
| 6f85c4c | decision record; reference consistency gate; CHECKPOINT1 erratum/clarifications |
| bce66fa | pilot candidate set, frozen A/B manifests |
| ec85865 | campaign driver (`tools/sa013/pilot_run.py`), adjoint experiment (`pilot_adjoint.py`) |
| 0ee41f2 | interim decision; diagnosis; defect case; opt-in Via1 lattice (`multilayer/proposals.py`, default unchanged; test) |
| f87ed60 | campaign records, ledger, fields manifest, adjoint, analysis, maps, DRC/LVS, targeted JUnit |
| 832575b | TEAM_ACCESS.md, KLAYOUT_INTEGRATION_REQUIREMENTS.md |

Production modules are unchanged: solver, mesher, evaluator, EM, footprint gate. The only production-package edit is the
opt-in `via1_lattice` option in the experimental `multilayer/proposals.py`.

## 11. Team software availability

See `pilot/TEAM_ACCESS.md`: read-only `git ls-remote` check, collaborator update instructions (PowerShell), PEOC_REPO,
macro hash check, runtime check, and prerequisites not delivered by `git pull` (KLayout, CPython + numpy/scipy/klayout,
optional psutil, git-ignored `validation\dev4` PSP/ngspice runtime, optional PDK folder for the S540/S565 example only).

## 12. Limitations

- Resolved: total R differences at both meshes; same-configuration reproducibility; adjoint-vs-FD for one parameter.
- Approximated: 1-D frozen-current predictions (low confidence, sign wrong for Contract A); numerical PSP stamps in the adjoint;
  binned display maps (raw peaks reported separately); the single FD bracket.
- Singularity-sensitive: local field peaks at terminal/junction regions (flagged); EM junction regions have no rule.
- Unsupported / NOT_REPRESENTABLE: O25 Contract A coupled proposals (footprint gate); fine-mesh interaction term;
  contact-level EM; Contract B matched controls (none exist).
- Silicon validation: none. All results are SPICE/FEM model results under the canonical profile.
- Contract B gains buy additional metal and vias. They are not equal-resource optimisation.

## 13. Stop

Stopped at the scientific pilot review gate. No push, merge, tag or release. The SA-013 branch remains local.
Review ZIP and field-data ZIP: s.14 (built after this commit; manifests verified).
