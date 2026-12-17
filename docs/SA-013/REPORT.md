# SA-013 report: physics-guided multilayer & via co-design (pilot, verification, WP6, delivery)

Directive trail:
- `docs/directives/SA-013_physics_guided_multilayer_directive.md`
- `SA-013_checkpoint1_assessment_and_pilot_authorisation.md`
- `SA-013_interim_assessment_and_team_access.md`
- `SA-013_pilot_assessment_and_wp6_authorisation.md` (this report answers it)
- `SA-013_final_scientific_acceptance.md` (2026-12-17): scientific investigation **ACCEPTED** within its demonstrated scope; WP6 provisionally accepted; one corrective full regression authorised. With that regression clean (section 8.4), final SA-013 software acceptance is granted under s.4 of that decision.

Branch `sa013-multilayer-via-codesign` (from develop 551a9ca).
- Pilot accepted at 22dafaf.
- Revisions (section 8.5):
  - original final regression on **a791c13**: FAIL (3 pre-existing);
  - correction **46bb4ad**, hardened in **4b1bf2c** after the s.3 review;
  - final regression on **4b1bf2c**: PASS (956/956 + 8 subtests).

## 1. Results in brief

- **Adjoint (s.4): VERIFIED.**
  - Two charged corrective attempts used a consistent Metal1 sheet-resistance perturbation: operator, audit and field all use the perturbed conductances.
  - Both perturbed solves conserve: KCL 2.5e-8, power balance 1.8e-8, Newton residual 2.5e-11, set point 1e-11.
  - Adjoint 0.025126 Ω vs central FD 0.025135 Ω: 0.037 %, 9.4e-6 Ω absolute.
  - Label: *local numerically approximated derivative of R_DS(on) w.r.t. ln(Metal1 sheet resistance)* at the O25 corrected reference, 30 mA, h 0.075 µm. One parameter, one bracket. Not a shape derivative. The other layers' adjoint values remain PROVISIONAL.
- **Mesher defect (s.5): source audit confirmed, documented fail-closed limitation.**
  - A Via1 landing that touches two finger Cont groups contracts both into one node: 0.0865 vs 0.0609/0.0617 µm² intended, confirmed exactly.
  - A pre-mesh detector (`proposals.landing_bridges`) finds 7 (O25 A6) and 10 (O25 CTRL) bridging cuts, and 0 in all 17 other pilot layouts.
  - No gate, tolerance, via position or mesher change. Affected candidates are NOT_REPRESENTABLE with a precise diagnostic.
- **WP6 (s.6–s.8):** a separate Multilayer & Via co-design workflow (backend `klayout_power_switch_extractor/mlcodesign/`, tab `ui/mlcodesign_panel.py`).
  - Generation is deterministic and reproduces all 11 audited pilot candidate SHA-256s.
  - The new worker path reproduces the archived pilot reference **bit-identically**: 3.270622066512735 Ω, difference 0.0, same fingerprint and mesh.
  - Targeted tests: 10/10 PASS. Scripted native KLayout session: 12/12 PASS.
  - Full regression:
    - original: a791c13, **3 FAILED** (pre-existing repository-portability defect; section 8);
    - corrected: 4b1bf2c, **956 passed of 956 collected + 8 subtests, 0 failed, 0 errors, 0 skipped**, 30.2 min, PSP AVAILABLE.
- **Reporting corrections (s.3)** were made from existing records only (`pilot/corrections.json`); see the errata in section 2. The pilot conclusions are unchanged:
  - Contract A (fixed resources): negative on O50. O25 electrical performance is undetermined (not representable), **not** physically infeasible.
  - Contract B (expanded resources): resistance reductions that are bought with added resources, and are not equal-resource improvements.
  - The O50 negative result does not establish global optimality.

## 2. Errata to CHECKPOINT2 (historical records are not changed; the corrections live in `pilot/corrections.json` and here)

| # | CHECKPOINT2 statement | Correction | Evidence |
|---|---|---|---|
| E1 | s.1/s.2 #16 and s.9: "37 operating points + 2 adjoint (39 of 41)" | The ledger's 37 already **included** the 2 adjoint re-solves: 35 main + 2 adjoint = **37/41** at Checkpoint 2. The ledger file was correct; only the report text was wrong. After the two s.4 corrective attempts (adjoint +1, diagnostic +1) the ledger is at **39/41** (main 35/37). | `pilot/ledger.json` totals |
| E2 | s.1 "Interaction terms are at the regenerated-layout resolution (effects are additive within resolution)"; s.4 "no interaction is resolved" | The coarse interaction is computed from four comparable points: O50 −3.53e-6 Ω, O25 −8.21e-5 Ω. With **one** regenerated-layout sample (O50 +2.89e-6, O25 +7.80e-5 Ω) and paired mesh sensitivities up to 2.4e-4 / 6.1e-4 Ω, the interaction is **NOT RESOLVED**: it is neither shown to be zero nor shown to be below numerical noise. Additivity is **not** established. No fine-mesh interaction exists (B_M1 fine was not run). | `corrections.json` `interaction`, `interaction_assessment` |
| E3 | s.5 numerical sensitivity, mixed classes | Three classes are reported separately: (a) same-mesh repeatability = 0.0, which shows deterministic reproduction, **not** accuracy; (b) regenerated-layout variation, one sample per organisation, distribution not characterised; (c) paired mesh sensitivity per candidate. "Floor" wording withdrawn. | `corrections.json` `numerical_variation` |
| E4 | s.3/s.4 headline numbers without mesh basis | Every Contract B number carries its basis: coarse = h 0.15 µm vs `records/baseline/*_REF` (O50 443,750 / O25 545,137 triangles); fine = h 0.075 µm vs `records/fine/*_REF`; same code fingerprint 0559d045. B_M1 has coarse only. | `corrections.json` `contract_B_mesh_basis` |
| E5 | s.7 EM table gave statuses only | Known violations at 30 mA (fine): O50 REF 44 Metal3 + 593 Metal1/2 FAIL; A6 44 + 457; B_M2V2/B_COMB 32 + 512 plus 1 unresolved required check; O25 REF 27 + 720; B variants 21 + 720. At 3.75 mA all are in declared scope except O50 B variants (EM_UNKNOWN). | `corrections.json` `em` |
| E6 | Unresolved EM check described next to Metal3 coverage fields | The single unresolved required check (O50 B_M2V2/B_COMB) is a **Metal2** (10/0) section: chord 3.35 µm = widened bus 2.35 + 1.0 µm, COVERAGE_MISMATCH. All 66 required Metal3 sections are evaluable. | `corrections.json` `em_discrepancy_resolution` |
| E7 | s.4 marginal values per µm² only | Exact increments per layer and cut type (O50 B_M1 Metal1 +13.75 µm²; B_M2V2 Metal2 +61.9 µm² + Via2 +120; B_COMB +75.65 µm² + 120; O25 +15.0 / +61.9 + 108 / +76.9 + 108). ΔR divided by each resource total **separately**, not an attribution. | `corrections.json` `contract_B_resources` |
| E8 | s.1/s.2 #12 "Real-device adjoint: PASS" | At Checkpoint 2 both FD runs carried CONSERVATION_FAILED: the audit and field used unperturbed block sheet resistances. The resistance values were recovered, but conservation was unverified, so the adjoint status was **PROVISIONAL**. It is now **VERIFIED** with a consistent perturbation (section 4). | `pilot/adjoint.json`, `pilot/adjoint_verification.json` |
| E9 | s.6 "Mechanism (hypothesis)" | Mechanism confirmed exactly by the source audit (section 5). | `pilot/defect_case/AUDIT.md` |

## 3. Acceptance matrix (decisions 2026-12-11 and 2026-12-17)

| Item | Requirement | Verdict | Measured value | Evidence |
|---|---|---|---|---|
| s.2 | Preserve ledger, geometries, records, rejected proposals, failures, DRC/LVS | PASS | All pilot records, layouts, rejected A6L/CTRLL, failed O25 records unchanged; ledger only appended (2 corrective events) | `git log -- docs/SA-013/pilot`, `pilot/ledger.json` |
| s.3 | Reporting corrections from existing records | PASS | E1–E7, no new solve | `pilot/corrections.json`, section 2 |
| s.4 | Reconstruct from retained states | PASS | Reference residual 2.55e-11, KCL 1.73e-7 | `pilot/adjoint_verification.json` `reference` |
| s.4 | Corrective attempts (≤ 2, within 41) | PASS | 2 attempts, ledger 39/41, wall 40 s + 43 s | `pilot/ledger.json`, `adjoint_verification.json` |
| s.4 | Synthetic tests before the attempts | PASS | 6/6 | `tests/test_sa013_perturbation.py` |
| s.4 | Verification of the derivative | PASS (VERIFIED, scoped) | 0.037 % (9.4e-6 Ω) vs ≤ 1 % / 1e-5 Ω | `adjoint_verification.json` |
| s.5 | Source audit, synthetic tests, four statuses | PASS (fail-closed limitation) | 0.0865 vs 0.061 µm² exact; detector 7/10/0 | `pilot/defect_case/AUDIT.md`, `tests/test_sa013_conformity_semantics.py` (4/4) |
| s.6 A | Configuration (identity, devices, contract, budgets, planes, scope, operating point, mesh) | PASS | Frozen config with digest; budgets refused above the frozen limit | `mlcodesign/job.py` `make_config`, `scope.py` |
| s.6 B | Deterministic generation, fixed vs expanded, diagnostics, resource delta, preview | PASS | 11/11 pilot SHA-256 reproduced; O25 A6 NOT_REPRESENTABLE, O25 A2 REJECTED, OVER_BUDGET fail-closed | `tests/test_sa013_mlcodesign.py`, GUI steps 03/04 |
| s.6 C | Matched-current evaluation, separate R/EM rankings, violations, losses, predicted vs measured, provenance | PASS | Worker FEM-PSP path bit-identical to the pilot (ΔR 0.0); rankings per organisation, current and mesh | `docs/SA-013/wp6/equivalence.json`, GUI step 09 |
| s.6 D | Field viewers; exact passive / frozen / verified / provisional kept apart; loss maps not sensitivity maps | PASS | 4 labelled categories; verified only for Metal1 at the verified point | GUI step 10, `mlcodesign/sensitivity.py` |
| s.6 E | Non-destructive export with manifest; actual verification status | PASS | Byte copy + manifest; NOT_VERIFIED stated for new bytes | GUI step 08, tests |
| s.6 | Only exact verified geometries inherit DRC/LVS | PASS | O50 B_M1/A0/A2 NOT_VERIFIED; A6, B_M2V2, B_COMB VERIFIED by exact SHA | tests |
| s.7 | Operational accounting independent of closed ledgers | PASS | Scientific mode refused (ledger 39/41 closed); ledger hash unchanged | GUI step 05, tests |
| s.7 | Workers, cancellation, limits, process-tree cleanup | PASS | Cancel in-point < 30 s; no worker alive after exit | GUI steps 06/07/12, `wp6/gui_session/runner.json` |
| s.7 | Frozen inputs, freshness, safe Draw/Clear/Export/mode switch, fail-closed | PASS | In-memory edit → STALE, draw/export refused; undo valid; switch releases field | GUI steps 08/11 |
| s.8 | Targeted regressions | PASS | mlcodesign 10/10, perturbation 6/6, conformity 4/4 | pytest |
| s.8 | Short native scripted KLayout session (stubs) | PASS | 12/12; references, ledgers and real KLayout home unchanged | `docs/SA-013/wp6/gui_session/` |
| s.8 | Full regression tests/ + Testing/ on the implementation commit (original, kept unchanged) | FAIL | 3 FAILED, 954 passed (957 incl. 8 subtests), 0 errors, 0 skipped, 45.9 min on a791c13; all 3 in `test_sa007_drain_cutset` (stale OneDrive source path); fix committed | `docs/SA-013/final/regression/` |
| Final decision s.3 | Moved-source resolution review (6 points) | PASS | inside repository, no traversal, SHA-256 kept, missing/incompatible refused, no bare-name match, historical bytes unchanged; 14/14 committed records resolve inside with matching SHA-256 | section 8.3, `tests/test_provenance_moved_clone.py` (7) |
| Final decision s.4 | One additional full regression (corrected revision) | PASS | 4b1bf2c: 956 collected, 956 passed, 0 failed, 0 errors, 0 skipped; 8 subtests passed; 1815 s; PSP AVAILABLE | `docs/SA-013/final/regression_corrected/` |
| s.8 | PSP runtime | PASS | AVAILABLE, no problems | `tools/runtime/verify_psp_runtime.py` |
| s.8 | Installation / delivery | PASS | Distribution closure test (workflow layouts + rule values hash-checked); delivery tests 39 passed + 8 subtests (25.7 min) | `tests/test_sa013_mlcodesign.py::test_distribution_contains_every_file_the_workflow_reads` |
| s.9 | Review ZIP + manifest, 174-member ZIP, backup, subset | PASS / PARTIAL (off-machine backup) | See section 9 | `docs/SA-013/archive/` |

## 4. Adjoint verification (s.4)

- **Operating point:** O25 corrected reference (`O25_taper_REF.gds`, b666aebf), 30 mA, h 0.075 µm.
  - Same mesh for all three solves (1,861,539 triangles); same code fingerprint.
  - `x.problem.system is x.system` asserted.
- **Perturbation:** `multilayer/perturbation.perturbed_sheet` scales the Metal1 block sheet resistance and replaces the operator `K + (1/f − 1)·G_M1` in both the system and the reduction.
  - The audit, the field and the energy balance therefore all see the perturbed conductances.
  - Everything is restored afterwards and the restoration is checked.
  - Synthetic tests (6/6) cover: fresh-assembly equality; power/KCL/energy/current consistency; reproduction of the earlier audit gap (1/f − 1)·P_M1; exact restoration; and the adjoint grouping dK = (e^−δ − 1)·G.

| Run | Status | R (Ω) | Newton residual | KCL | Power balance | Passive vs quadratic |
|---|---|---|---|---|---|---|
| ln ρ +0.05 | OK, all checks | 3.020264750970652 | 2.48e-11 | 2.51e-8 | 1.76e-8 | 1.73e-7 |
| ln ρ −0.05 | OK, all checks | 3.017751234574933 | 2.55e-11 | 2.51e-8 | 1.76e-8 | 1.74e-7 |

- Central FD (R₊ − R₋)/0.1 = 0.025135 Ω; adjoint 0.025126 Ω; the signs agree.
- The frozen-current indicator P_M1/I² = 0.023676 Ω is 5.8 % low.
- The perturbed resistances equal the values recovered at Checkpoint 2 to 1.5e-11 Ω.
- States retained (`O25_taper_REF_30mA_M1{p,m}005.*.npz`, field manifest updated; supplementary archive, section 9).

## 5. Mesher defect (s.5)

The four statuses are kept separate in `pilot/defect_case/AUDIT.md`:
- physical legality: construction-legal;
- contact/landing semantics: two contact groups united;
- numerical conformity: FOOTPRINT_MISMATCH at the 0.5 % gate;
- electrical solve: not attempted.

The mechanism, the exact area confirmation, the synthetic tests (4/4) and the pre-mesh detector are described there. No tolerance, via, budget or mesher change was made. In WP6 such candidates are NOT_REPRESENTABLE, are never evaluated, and their reason is shown. Future work (not authorised): a landing model that keeps per-segment pins under a shared via.

## 6. WP6: Multilayer & Via co-design workflow

- **Backend** `mlcodesign/`:
  - `scope`: backend boundary.
  - `references`: two audited references, pinned by SHA-256. The evaluation objects regenerate the reference bytes exactly (O50 e202a24f, O25 b666aebf).
  - `recipes`: A0, A6, A2, B_M1, B_M2V2, B_COMB, with four statuses and budget check.
  - `verification`: SA-012 + SA-013 bundles, byte-exact.
  - `job`: prepare/evaluate worker. It reuses the production `Evaluator._solve`; operational accounting; the scientific mode is refused.
  - `payloads`: archived pilot rows; the 3 failed attempts are listed and not ranked.
  - `ranking`: fixed and expanded ranked separately; measured ΔR only against a same-fingerprint reference; EM_FAIL/EM_UNKNOWN never EM-ranked.
  - `sensitivity`, `export`, `presentation`.
- **GUI** `ui/mlcodesign_panel.py` (+ worker script): a fifth workflow in the selector. Manual probes, Metal3 optimisation, the Resistance Explorer and the Device + Metal3 co-design are unchanged (GUI step 01 checks the mode list).
  - Field ownership hooks in `field_panel.py`.
  - Mode switching releases the field.
  - Shutdown stops a running worker.
- **Equivalence** (`docs/SA-013/wp6/equivalence.json`): one operational re-evaluation of O50_B REF at 30 mA, h 0.15 µm, through `mlcodesign.job.compute`. It equals the archived pilot record bit-identically.
  - It is a software check, not a scientific operating point, and is not charged to any ledger (ledger hash unchanged).
- **Screenshots** (`docs/SA-013/wp6/gui_session/`):
  - 01 configuration;
  - 02 refusals;
  - 03 O25 Contract A statuses;
  - 04 O50 Contract B candidates;
  - 05 scientific mode refused;
  - 06 stub job;
  - 08 controlled test field (labelled; not a solution of the candidate);
  - 09 in-memory edit refused;
  - 10 archived rankings;
  - 11 sensitivity categories.
- **User guide:** `docs/SA-013/wp6/USER_GUIDE.md`.
- **Delivery fix found during s.8:** the distribution shipped no `docs/**/*.gds` and no PCell rule values. An installed copy would have refused both co-design workflows ("reference unavailable" / import failure).
  - `build_dist.py` now ships the 4 pinned workflow layouts and `sg13g2_tech_mod.json` (Apache-2.0), all hash-checked at build time.
  - A closure test covers every file the workflow reads.

## 7. Ledger

The SA-013 pilot ledger was closed at **39/41** operating points:
- main 35/37 (baseline 4, coarse 11, fine 8, low 8, segmentation 4);
- contingency 0/1;
- adjoint 3/3;
- diagnostic 1/1;
- DRC/LVS bundles 6/6.

The WP6 equivalence check and all GUI/stub jobs are operational and outside the ledger. The historical ledger is not rewritten.

Accounting recorded per the final decision (s.2):

| Category | Real-device attempts |
|---|---|
| Scientific campaign (charged, `pilot/ledger.json`) | 39 |
| Additional operational electrical equivalence check (WP6, `wp6/equivalence.json`), retrospectively accepted as a software verification check | 1 |
| **Total dedicated real-device attempts** | **40** |

No further dedicated electrical solves are authorised.

## 8. Regression records

### 8.1 Final regression on the implementation commit (one run, not repeated)

- Commit a791c13ad78313a76533223438ba989cc0dc46d0 (clean tree), `tools/maintenance/run_full_regression.py`, isolated (unique basetemp, empty KLayout home).
- Result: **3 failed, 954 passed** (949 collected + 8 subtests), 0 errors, 0 skipped; wall 2756 s. Evidence: `docs/SA-013/final/regression/` (`run.json`, `full_regression_junit.xml`, `console.log`).
- PSP runtime: AVAILABLE, no problems (`verify_psp_runtime.py`).
- **Verdict: FAIL** (not clean). Integration (s.10) was therefore **not** performed.

### 8.2 The three failures

- `tests/test_sa007_drain_cutset.py::test_drain_cutset_proof_per_benchmark[PS_NG50|PS_NG200|PS_NG1000]`.
- Cause: `optimisation/provenance.load` opens `source_gds` from the SA-006 sidecar records (`Examples/sa006_results/*.json`). Those records hold an **absolute path into the retired OneDrive clone**. That folder no longer exists (OneDrive retirement, 2026-12-09), so `Layout.read` fails (errno 2).
- Pre-existing: provenance.py, the records and the test are unchanged by SA-013 (`git diff develop a791c13` empty on these paths; code from 1f14e1e, 2026-11-29). develop 551a9ca has the same defect in this environment. It is not a scientific or numerical change.
- No SA-013 test and no SA-010/011/012 test failed.

### 8.3 Correction and moved-source review

- `provenance._source_path`: an absolute recorded path that no longer exists is resolved to the longest trailing part that exists inside this repository. The existing SHA-256 identity check still decides (fail closed). A missing source is never invented.
- The historical records are unchanged. provenance.py is not in any solver code fingerprint, so archived comparisons are unaffected.
- Targeted: `tests/test_provenance_moved_clone.py` (3 new: resolution, identity still required, no invention) + drain-cutset, SA-008 capacity proof, SA-010 reference problems: **76 passed**.
- **Review per final decision s.3** (source inspection + targeted tests):
  - It found one material case: a stale path on a missing drive with `..` parts (`Z:/../../Windows/win.ini`) resolved to `ROOT/../../Windows/win.ini`, outside the repository.
  - Hardening in 4b1bf2c:
    - tails with `.`/`..` are never used;
    - every candidate must resolve to a file inside the repository;
    - a relative recorded path that escapes is refused (`UnsupportedLayout`) instead of being opened relative to the working directory;
    - a bare file name is never matched (at least folder + file name);
    - the longest tail wins, and the recorded SHA-256 still decides, so a wrong file is refused, never used;
    - a missing source is refused (`Unable to open`).
  - No solver change.

| Point (s.3) | Result | Evidence |
|---|---|---|
| Resolves inside the intended repository | PASS: 14/14 committed records with `source_gds` resolve inside, SHA-256 equal | sweep at 4b1bf2c; `test_stale_absolute_source_path_resolves_inside_repository` |
| No traversal / escape through fallback | PASS after hardening | `test_fallback_never_escapes_the_repository` |
| Exact SHA-256 identity kept | PASS | `test_source_identity_still_required` |
| Missing or incompatible source refused | PASS | `test_missing_source_is_refused`, `test_missing_source_is_not_invented` |
| No ambiguous incorrect source | PASS (longest tail, bare names excluded, SHA-256 decides) | `test_bare_file_name_is_never_matched` |
| Historical JSON and GDS bytes preserved | PASS (hashes before/after; git tree clean) | `test_historical_records_unchanged_by_loading` |

Targeted: `test_provenance_moved_clone.py` 7/7, drain cutset 3/3, SA-008 capacity proof, SA-010 reference problems, SA-009 profile validation: 68 passed.

### 8.4 Final corrected regression (authorised once, decision 2026-12-17 s.4)

- Commit **4b1bf2c6fbacb31ffe9a7651afce120b3d0d7082** (clean tree, `tracked_changes: false`); start 2026-12-17 09:50:40, end 10:20:56.
- Isolated runner: unique basetemp outside OneDrive, empty KLayout home, run lock; workstation kept awake.
- Collected **956**; passed **956**, failed **0**, errors **0**, skipped **0**; subtests **8 passed** (JUnit cases 964 = 956 + 8); warnings 8; runtime **1815 s** (30.2 min).
- PSP runtime: AVAILABLE, no problems (`verify_psp_runtime.txt`).
- Evidence: `docs/SA-013/final/regression_corrected/` (`run.json`, `full_regression_junit.xml`, `console.log`, `collection.txt`, `verify_psp_runtime.txt`).
- The original failed run in `docs/SA-013/final/regression/` is unchanged.
- **Verdict: PASS**. Final SA-013 software acceptance is granted under s.4 of the final decision.
- Run once; no rerun.

### 8.5 Revision map

| Role | Commit |
|---|---|
| Original final regression (FAIL, 3 pre-existing) | a791c13 |
| Corrected implementation revision | 46bb4ad (correction), 4b1bf2c (s.3 hardening) |
| Final passing regression | 4b1bf2c |
| Subsequent evidence-only commits | after 4b1bf2c on the feature branch (regression evidence, report, status, rc7 proposal, review ZIP); see section 10 |
| Integration commit | develop `--no-ff` merge; recorded in `docs/SA-013/final/INTEGRATION.md` (integration supplement) |

## 9. Deliverables and inventory

| Item | Location | SHA-256 | Size / members |
|---|---|---|---|
| Final compact review ZIP (immutable pre-integration archive) | `docs/SA-013/archive/SA-013_final_review.zip` (+ `SA-013_final_review_manifest.json`) | see manifest | committed SA-013 tree at the closeout commit (the manifest records `git_head`) |
| Integration supplement | `docs/SA-013/final/INTEGRATION.md` (+ `integration.json`) on develop after the merge | — | merge, bundle, tests, push, ancestry |
| Previous pilot review ZIP (174 members) | `docs/SA-013/archive/SA-013_pilot_review.zip` | 7afe3212…4601 | 4,957,638 B, 174 |
| Field archive (not in git) | `validation/sa013/SA-013_pilot_fields.zip` | 4eb3a4a0…ac0b | 493,273,993 B, 30 |
| Field supplement (not in git) | `validation/sa013/SA-013_pilot_fields_supplement.zip` | 73a0fcac…21f0 | 4 perturbed states |
| Backup cross-reference | `docs/SA-013/archive/BACKUP_CROSSREF.json` | — | all 33 manifest entries covered |
| Compact field subset (in git) | `docs/SA-013/archive/SA-013_field_subset.zip` | abfe6804…5d74 | 11.2 MB, 6 state/adjoint files |

- **Backups:** re-verified 2026-12-17: primary and local copies of both field archives and the 174-member pilot ZIP match their SHA-256. A git bundle does **not** contain the git-ignored field archives. The local copies (`~/peoc_backup/sa013_20261211/`) of both field archives are SHA-256-verified. **The off-machine NAS copy is PENDING**: the NAS was unreachable at packaging time, checked twice. Copy the two ZIPs when it is reachable and verify their SHA-256 against `BACKUP_CROSSREF.json`.
- **Repository size:** git pack 66 MB before SA-013 final. The additions are about 17 MB of ZIPs (11.2 MB subset, 5 MB pilot review, final review) plus about 0.5 MB of PNGs. The 565 MB of field archives stay out of git.

## 10. Commits (since the pilot acceptance at 22dafaf)

- `0506397` SA-013: pilot assessment + WP6 decision recorded; reporting corrections from existing records (mesh basis, comparable interaction, variation classes, EM Metal2 unknown, resource increments)
- `28d58df` SA-013 adjoint verification: consistent sheet-resistance perturbation (operator, audit, field) with synthetic tests; corrective-attempt driver (purpose recorded, allocations checked)
- `fc252fb` SA-013 s.5: FOOTPRINT_MISMATCH source audit (landing contraction unites two contact groups; areas confirmed exactly), synthetic diagnostics, pre-mesh landing_bridges detector (no gate/mesher change)
- `d57b04c` SA-013 s.4: adjoint verification VERIFIED (consistent Metal1 sheet perturbation, corrective attempts 2/2, ledger 39/41; adjoint 0.025126 vs central FD 0.025135 ohm, 0.037 %); perturbed states added to the field manifest
- `97aa924` SA-013 WP6: Multilayer & Via co-design workflow (separate tab; audited references and recipes; frozen config with Contract A/B budgets; deterministic generation with construction/representability/budget/DRC-LVS statuses; operational accounting; separate R and EM rankings; labelled sensitivities; non-destructive export); targeted tests; worker equivalence check bit-exact to the pilot record
- `d5f4a6f` SA-013 WP6: scripted native KLayout session (12/12 PASS, stub evaluator, references/ledgers/home unchanged, no orphan worker) with screenshots; tab label ampersand, frozen-manifest predictions for archived rows, taller sensitivity table
- `f3447a2` SA-013 delivery: distribution ships the pinned co-design workflow layouts and the Apache-2.0 PCell rule values (hash-checked) with a closure test; field supplement archive, verified local backups (NAS pending), compact field subset, 174-member pilot review ZIP and backup cross-reference
- `8b6504f` SA-013 WP6: user guide
- `a791c13` SA-013: report draft (errata, acceptance matrix), rc7 release proposal, website content draft
- `46bb4ad` Provenance: resolve stale absolute source paths (retired clone) inside the repository; SHA-256 identity still required (fixes the 3 SA-007 drain-cutset regression failures)
- `2753486` SA-013: final regression record (a791c13: 3 pre-existing failures, integration withheld), report and status updated
- `2f94707` STATUS: under 40 lines
- `151c453` SA-013: final scientific acceptance and corrective regression authorisation recorded
- `4b1bf2c` Provenance moved-source review (decision s.3): fallback never leaves the repository (no '.'/'..' parts, resolved containment, relative escape refused), bare file names never matched, missing source refused; SHA-256 identity unchanged; focused tests
- `682291e` SA-013 evidence: corrected final regression 4b1bf2c (956/956 + 8 subtests, PSP AVAILABLE); report (acceptance, s.3 review, revision map, 40-attempt accounting), status, rc7 licence inventory review (option a), website status
- (this report update and the closeout commit with the final review ZIP follow; the integration merge is in `docs/SA-013/final/INTEGRATION.md`)

## 11. Limitations

- **Resolved:**
  - the derivative dR/dln ρ_Metal1 at one operating point;
  - the deterministic reproduction of references and generated candidates;
  - the bit-identity of the WP6 worker path.
- **Approximated:**
  - frozen-current 1-D predictions (which underestimate B_M2V2 by 1.6–2.9×);
  - frozen-current sensitivity indicators (5.8 % low for Metal1);
  - provisional adjoint values for Metal2, Metal3 and vias;
  - the verified Metal1 derivative itself (accepted 2026-12-17): it is local to one operating point (O25 reference, 30 mA, h 0.075 µm) and one parameter (ln ρ_Metal1). It is checked against a single central-difference bracket (±0.05) and uses a numerically approximated Jacobian (finite-difference PSP stamps). There is no geometric shape-derivative validation and no demonstrated optimisation-efficiency advantage.
- **Singularity-sensitive:**
  - local field peaks at junctions and landing patches (EM junction regions have no applicable rule);
  - contact level NOT_MODELLED.
- **Unsupported / unavailable:**
  - O25 Contract A coupled proposals: NOT_REPRESENTABLE, electrical performance undetermined;
  - fine-mesh interaction (B_M1 fine not run): the interaction is NOT RESOLVED;
  - the distribution of the regenerated-layout variation (one sample);
  - other references, devices, widths and arbitrary layouts in WP6;
  - EM reliability sign-off;
  - silicon, fabrication and dynamic claims.
- **DRC/LVS:** only exact bytes with pinned bundles are VERIFIED. O50 B_M1, A0 and A2 have none. The scope is the isolated device test cell (chip-level density/fill excluded).
- **Search:** the O50 Contract A negative result does not establish global optimality. No further search, GP campaign or expansion was made.
- **Verification method:** the GUI session is scripted with a stub evaluator (no mouse-driven acceptance, no new electrical GUI campaign).
