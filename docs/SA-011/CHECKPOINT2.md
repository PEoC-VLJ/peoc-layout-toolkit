# SA-011 Checkpoint 2: passive Resistance Explorer on real layout geometry

Date 2026-12-07. Branch `sa011-resistance-explorer` (local only), on top of the accepted Checkpoint 1 (c0c8df0, 3a8efd4)
and the recorded decision `docs/directives/SA-011_checkpoint1_acceptance_and_checkpoint2.md` (1b0d15e). Implementation
23fa1ac, campaign and evidence 6686a6d. Evidence folder `docs/SA-011/checkpoint2/` (stage files `s1`…`s7.json`,
`s6b.json`, `ledger.json`, `summary.json`, `targeted_junit.xml`). Scripts `tools/sa011/cp2_campaign.py`,
`tools/sa011/cp2_summary.py`, `tools/sa011/make_cp2_fixtures.py`. **Review gate: work stops here.** No push, no
merge, no tag, no GUI change, no MOS/PSP coupling, no ML, no optimisation.

Scope statement: every result is PASSIVE (thin-sheet conductors, ideal equipotential via landings plus lumped cut
resistance, ideal equipotential candidate footprints). Unknown contact-interface resistance is NOT_MODELLED. Parameters
come only from the canonical SG13G2 profile (Rev. 1.2, `make_stack('sg13g2:target')`), the verified GF180MCU profile
(nominal) and the imported synthetic passive profile of SA-009. No value was fitted. Nothing here is silicon
validation; agreement with production or with the independent FVM is numerical agreement under the same model.

## 1. What was built (additive; no production module changed)

| Module | Role |
|---|---|
| `explorer/assembly.py` | `LayoutScope` (cell/hierarchy, texts with instance transforms, provenance), `bind` (VALID / INVALID / INACCESSIBLE with reasons), `common_network` = production `build_network` refinement, meshing and via-landing union **without contracting the candidates**, `build_model` (one common conforming mesh for all candidate footprints, SA-008 footprint-conformity gate per candidate), `OperatorCache` keyed by GDS hash, cell, profile digest, value set, mesh parameters, candidate footprints, constraints and code digest; any mismatch or a changed GDS raises `StaleOperator` (fail closed) |
| `explorer/engine.py` | pair classes, method **M** (direct pair solve), **F** (`ContactResponse`: grounded factorisation per component, streamed bounded RHS batches, deduplicated contact rows, only the contact block Z kept, exact bordered pair system with residual and 1-norm condition estimate, verified M fallback, field reconstruction of a selected pair by one extra solve), **S** (`Reduced`: exact spatial reduction on the element operator), ranking with near-tie groups, field export through the production `FieldSolution` (flags and singularity warnings retained), conservation checks |
| `explorer/operator.py` | element operator (per-triangle 3×3 blocks and lumped vias on global rows) for ownership and loss partitions |
| `explorer/layout_discovery.py` | marker, label, manual and unlabelled grid candidates on real layouts; exact containment with KLayout Region booleans (holes, non-Manhattan), exclusion masks, minimum separation, access sets, reasoned rejection records, unsearched record |
| `explorer/ledger.py` | hard CP2 caps; every expensive action is charged before it runs; failed and aborted attempts stay charged |
| `explorer/partition.py` | refactored to accept the element operator; CP1 behaviour unchanged (CP1 tests pass) |

Assembly modules of production (`physical_network`, `sparse_fem`, `probe_extraction`, `field_analysis`,
`footprint_conformity`) were **not** changed. The common network replicates `build_network` statement by statement;
exact equivalence is shown in P3. Production regressions were run (section 9).

One numerical change inside the explorer after the first campaign attempts (6686a6d): F's grounded factorisation is now
verified with a backward-error probe b = G r. The production check (`factorize_spd`, all-ones probe, tolerance 1e-10)
measures forward accuracy amplified by cond(G_g). With a single-node ground on fine meshes that residual was 2.8–3.3e-10,
so the check rejected factorisations that were backward stable: the backward-probe residual is ≤ 2.1e-16 in every run.
Both residuals are reported per component. F is not trusted on the probe alone: every F value is checked against M
(P1) and by the bordered residual.

## 2. Campaign and verdicts P1–P8

Fixtures and meshes. GF180 project fixtures of SA-009 (`asymmetric_three_cuts`, `parallel_cuts_four`,
`l_path_metaltop`; h = 0.104 µm). New project fixture `Examples/sa011/{sg13g2,gf180,synthetic}/explorer_bus.gds`,
with a chamfer, a hole, 21 via cuts, a hierarchical rotated/mirrored PAD cell with a label, a floating island and the
unsupported layer 999/0 (h = 0.2 µm). `drain_bus_probes` (private repository only; h = 0.1). `NMOS_NG1_W5_L013`
passive (h = 0.15). `PS_NG10` passive (h = 0.15). `PS_NG50` map (h = 0.15). Original GDS SHA-256 values were checked
before and after every stage and were unchanged in all stages (`originals_unchanged: true` in every stage file).
Modified layouts (candidate footprints written as markers 9100+k) are derived copies in the git-ignored
`validation/sa011/derived/`, with SHA-256 recorded.

| ID | Requirement | Measured | Verdict | Evidence |
|---|---|---|---|---|
| P1 | M/F/S same mesh ≤ 1e-8 | F vs M: max 7.9e-12 over 8 fixtures (36+6+6+45+24+3+15 pairs compared; all classes and statuses identical). S vs M: max 1.3e-11 (11 configurations). NG50: F vs M on 3 map entries ≤ 3.7e-12. F fallbacks 0; bordered residual ≤ 1.1e-13; bordered condition ≤ 4.5e6 | PASS | `summary.json` fixtures[*].F_vs_M_max_rel, S |
| P2 | Slices 1/2/4/8 in x and y; element, via, constraint ownership | explorer_bus SG13G2, all 8 configurations on 15 pairs: S vs M ≤ 3.5e-12. Every triangle and every via is owned exactly once (17084/17084 triangles, 21/21 vias in each configuration). Via-landing rows on partition interfaces 0/14/14/14 (x) and 0/0/6/12 (y) of 42, each represented once. Also x4 on three-cuts (1.4e-12), x4 on drain_bus (1.3e-11), x4/y4 on NG10 (2.3e-13, 1.6e-13; 107/107 vias, 77253/77253 triangles) | PASS | `s3.json` explorer_bus_sg13g2.methods.methods.S |
| P3 | Production comparison; separate discretisation from unresolved differences | **Exact part:** a common model with only [B, A] reproduces production (same triangle count) to 2.1e-12 (three-cuts), 3.5e-12 (parallel four), 2.6e-13 (L-path), 3.4e-13 (explorer_bus), 8.2e-12 (drain_bus). **Common mesh vs per-pair production mesh** (16 valid comparisons): 6.7e-13 … 5.4e-4. Largest: explorer_bus marker-to-label 5.4e-4; drain_bus grid pair 4.0e-4. Because the same pairs agree to round-off when the candidate sets are identical, these differences are attributed to the different meshes (refinement around the other footprints). They are **not refined** (cap; P4). Status agreement 19/19, including 2 OPEN cases where production reports `OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH` and the explorer reports DISCONNECTED | PASS (exact equivalence); PARTIAL PASS (discretisation part attributed, not refined) | `s1`–`s6.json` equivalence_BA_only, production* |
| P4 | Analytical, refined FEM and independent FVM ≤ 0.5 %; honest unresolved cases | Independent FVM (own grid and assembly; Richardson over d = 0.065…0.008125), explorer at h = 0.104 with two unused candidates present: three-cuts −0.167 %, parallel four −0.118 %, L-path (re-entrant corner) −0.184 %. **Refined monolithic study: RESOURCE STOP.** The refined-reference cap (3) was used up by three aborted attempts (s1 twice, s2 once; section 6), so CP2 has no refined FEM result of its own. The SA-009-C1 production refinement vs the same FVM is cited, not re-run (finest h = 0.026: −0.035 %, −0.026 %, −0.032 %); it transfers to the explorer through the exact [B, A] equivalence. Analytical cases: only in CP1 | PARTIAL PASS | `s1.json` fvm, `s2.json` *.fvm, sa009_c1_production_refinement |
| P5 | Reciprocity, nonnegativity, OPEN/invalid, coverage, exhaustive truth, near-ties, no mixed semantics | Reciprocity (F, R_ab vs R_ba) ≤ 2.0e-14; all R > 0. Every pair classified (36/6/6/66/28/28/66/45/120 pairs). OPEN (DISCONNECTED), REFUSED_OVERLAP, and records not ranked are kept apart. M-truth rank order equals F/S order in every exhaustive pilot. Smallest adjacent gap 2.2e-5 (drain_bus); near-tie groups marked with a stated tolerance basis. One semantics (PAIR_EQUIPOTENTIAL) everywhere | PASS | `*.json` P5, ranking |
| P6 | Interface/global KCL, energy, per-cut via currents, loss contributions, landing groups across slices; ≤ 1e-6 | Normalised free-row KCL ≤ 9.6e-12 and energy residual ≤ 8.6e-12 (definitions in `engine.conservation_checks`: KCL / I_A, \|P − V I\| / (V I); absolute floor eps·max\|G\|·V reported). Field energy vs I²R ≤ 9.0e-12. Per-cut currents vs FVM: three unequal cuts ≤ 1.6e-4·I, same signs; four symmetric cuts ≤ 2.6e-11·I. Σ cut currents = I ≤ 3.5e-13. Σ P_s/I² = R for one excitation ≤ 8.8e-12 (x1–x8, y1–y8). Landing groups spanning slices counted (up to 14 of 42). Singular-point warnings and ideal/flag areas retained (raw maxima labelled not converged) | PASS | `s1`, `s2`, `s3`, `s6b.json` fields* |
| P7 | Costs: assembly, factorisation, RHS, query, reconstruction; peak RSS, sizes, fill-in, cache, cold vs warm | Measured per fixture (section 3). Cache: explorer_bus cold build 0.47 s, warm verified lookup 0.005 s; s6b reused the NG10 operator from cache after an identity check. Peak RSS: ledger-sampled additional RSS per run ≤ 225 MB; OS peak working set 1.16 GiB (NG50 stage, whole process). The OS peak was recorded only from s6b on | PARTIAL PASS (OS peak RSS missing for s1–s6) | `summary.json`, `ledger.json` runs |
| P8 | SG13G2, GF180, imported profiles incl. invalid layers | Same unlabelled explorer_bus geometry in all three profiles: discovery identical (38 accepted, 169 rejected with reasons), 8-candidate exhaustive M pilots with full classification and ranking. GF180 real fixtures (s1/s2). A request for a layer absent from the profile → `LAYER_NOT_CONDUCTOR_IN_PROFILE`. Layer 999/0 is never meshed and never a candidate layer. Unknown thickness: not exercised | PASS (unknown thickness NOT RUN) | `s3.json` explorer_bus_gf180 / _synthetic |

Additional checks: a production-identical OPEN on drain_bus marker 9002 (source finger, connected only through the
transistor). The NMOS_NG1 and PS_NG10 nets are separate passive components: 33 of 45 and 95 of 120 pairs are
DISCONNECTED and never ranked.

## 3. M / F / S comparison and recommended backend

Same contact semantics, same pairs, same common mesh. Times are single runs on one Windows workstation (indicative,
not a benchmark). "rows" = operator rows after via-landing contraction.

| Fixture (rows) | M: pairs, total s, s/pair | F: contact rows (= RHS), setup s, s/query, Z MB, fill | S: config, setup s, s/query, retained, nnz(K) |
|---|---|---|---|
| GF180 three-cuts (3 094) | 36, 0.80, 0.018 | 1 858, 1.32, 0.121, 27.6, 3.0 | x4: 0.26, 0.140, 1 894, 1.0e6 |
| explorer_bus SG13G2 (7 409) | 65, 2.95, 0.040 | 1 116 (10 of 12 cand.), 2.20, 0.010, 10.0, 3.9 | x8: 1.13, 0.58, 3 232, 3.1e6; x1: 4.04, 1.56, 2 978, 8.9e6 |
| drain_bus (8 551) | 34, 1.06, 0.023 | 963, 0.98, 0.008, 7.4, 2.5 | x4: 0.87, 0.073, 1 444, 9.2e5 |
| NMOS_NG1 (19 368) | 12, 0.51, 0.032 | 936 (4 of 10), 1.13, 0.371, 7.0, 3.0 | — |
| PS_NG10 (29 042) | 25, 2.40, 0.084 | 1 673 (13 of 16), 3.45, 0.082, 22.4, 4.9 | x4: 8.35, 0.124, 3 846, 5.5e6 |
| PS_NG50 map (48 555) | 3 checks, 0.20 s each | 3 312 (55 of 64), 19.7, 0.477, 87.8, 4.5 | — |

Findings:
1. **M is fastest at every measured size.** F's setup is dominated by RHS columns, which scale with contact rows. Its
   query cost is a dense bordered LU of order |A|+|B|, cubic, because patch-level condensation is not permitted. On
   NG50, 63 map queries cost 19.7 + 15.8 s with F, against about 0.2 s per pair with M (≈ 13 s for 63).
2. **Contact rows, not candidates, drive F.** Electrode refinement gives about 20·A/h² rows per µm² of footprint
   (measured on GF180). With the 5,000-row cap, 2 µm marker footprints (≈ 3,200 rows each at h = 0.15) cannot enter
   F. Those pairs were evaluated by M (rule recorded per run: `F_contact_set`).
3. **S is exact but never cheaper.** Dense interface Schur blocks (up to 71 MB) and one reduced factorisation per pair
   cost more than one monolithic factorisation, as CP1 predicted.
4. Grounded-operator conditioning: the all-ones probe residual grows with mesh size (8e-11 → 1.1e-9 on NG50); the
   backward residual stays ≤ 2.1e-16.

**Recommended backend: M** (direct pair solve on the common mesh) as the default for passive exploration at the
measured sizes (≤ 50k rows, ≤ 120 queries per mesh). **F** is an opt-in only for many queries against a small total
contact set on large meshes, always with M spot checks and the bordered residual/condition gate. **S** remains a
verified research path and is not recommended as a backend. No speed-up is claimed.

## 4. Real-layout workflow example (generation → verified ranking → field reconstruction)

PS_NG10 passive (s6 + s6b):
- **Generation.** Discovery placed 4 manual 0.8 µm pad-centre squares and a 3 µm grid of 0.3 µm squares on Metal3
  and Metal2, with access sets A (drain pad area) and B (lower half). Result: 45 accepted, 223 rejected with reasons;
  16 selected deterministically, and 29 unselected candidates were recorded as `NOT_SELECTED_CANDIDATE_CAP`.
- **Common mesh.** One common mesh was assembled (29,042 rows, 77,253 triangles, 107 vias, 4 components) and the
  footprint conformity of all 16 candidates was checked.
- **Pairs.** The exhaustive set has 120 pairs (M truth plus F), with 27 role-restricted A×B queries.
- **Ranking.** 25 verified pairs were ranked, with 3 near-tie groups at the stated tolerance; 95 OPEN pairs are kept
  apart.
- **Selection.** The selected pair is drain pad D to G7, R = 0.0721964876 Ω.
- **Field reconstruction.** The field was reconstructed from F (operator reused from the verified cache): one extra
  solve, 0.49 s. It agrees with M to 6.9e-14 in R and 4.5e-12 V in potential, with KCL 9.8e-14 and energy 9.8e-14.
- **Exports.** Sheet-current/loss raw export (`validation/sa011/fields/ps_ng10_passive_workflow_F.npz`, git-ignored,
  SHA-256 in `s6b.json`), per-layer losses, slice losses, raw maxima flagged "not converged at singular points".

The production manual extraction of the same pair on the derived copy gives 0.0721964791 Ω, a relative difference of
1.2e-7 (the common mesh differs).

The PS_NG50 map (s7) ran after s6 and a preflight estimate of 1.9 GiB against the 6 GiB cap:
- **Candidates and mesh.** Discovery accepted 84 candidates and 64 were selected. 48,555 rows were meshed. Two
  components hold candidates; the other two contain no candidate and cannot affect any queried pair.
- **Map.** 63 queries were run from the drain pad: 35 VALID_DISTINCT (54 by F, 9 by M outside the F contact set) and
  28 DISCONNECTED (source-net Metal3).
- **Ranking.** The best is G46 at 0.0816 Ω; 1 near-tie group.

## 5. Discovery coverage (decision s.6)

Exercised on real geometry:
- Cell and hierarchy selection; label positions through a rot90 plus mirror instance.
- Finite footprints and stable IDs (content-only; manual records win over duplicates).
- Manual, marker, label and grid sources.
- Systematic sampling without labels.
- Layer filters and access sets; minimum separation (KLayout isotropic sizing).
- Exclusion masks; exact containment against holes and the 45° chamfer.
- Reasoned rejection (`FOOTPRINT_LEAVES_ROI`, `NOT_INSIDE_CONDUCTOR`, `EXCLUDED`, `MIN_SEPARATION`, `DUPLICATE`,
  `LAYER_NOT_CONDUCTOR_IN_PROFILE`, `NOT_SELECTED_CANDIDATE_CAP`) and an explicit unsearched record.

No semiconductor role and no net is inferred. Overlapping footprints (marker 9001 against the PAD label square) are
classified OVERLAPPING and refused. The ROI never crops the electrical domain: every component holding a candidate
is meshed whole.

## 6. Resource ledger (hard caps; failed and aborted attempts included)

| Item | Used / cap |
|---|---|
| Common-mesh assemblies | 21 / 24 |
| Direct pair factorisations | 340 / 600 |
| Reduced pair factorisations | 286 / 1 000 |
| Contact-response RHS solves | 24 788 / 25 000 |
| Production manual comparisons | 22 / 40 (≤ 8 per fixture) |
| Refined monolithic references | 3 / 3 (all three were aborted attempts) |
| Independent FVM cases | 3 / 3 |
| Map candidates / queries | 64 / 64, 63 / 63 |
| Role-restricted queries | 27 / 256 |
| Pair sets per fixture/mesh | exhaustive pilots of 9, 12, 8, 8, 12, 10, 16 candidates (8–16 cap); 4-candidate FVM fixtures; ≤ 120 pairs |
| Max mesh nodes per assembly | 107 048 / 2 000 000 |
| Max unique contact rows per F run | 3 312 / 5 000 (one refusal at 6 747) |
| Mesh levels per fixture | ≤ 2 / 3 |
| Partition configurations per mesh | ≤ 8 / 8 |
| Preflight estimate | 1.9 GiB / 6 GiB; peak additional RSS ≪ 8 GiB |
| Compute | 442 s / 4 h; longest fixture run 171 s / 30 min |

Aborted attempts:
1. s1 at h = 0.052: 6,747 unique contact rows > 5,000, refused before any RHS (RESOURCE_STOP).
2. s1 rerun: grounded factorisation at h = 0.052 rejected by the production all-ones probe (2.96e-10 > 1e-10),
   FAILED.
3. s2 at h = 0.052: the same rejection (2.93e-10), FAILED.

These three attempts together with the successful parts of those runs, consumed 9 assemblies, about 10,000 RHS and all 3 refined-reference charges. Reruns reused the
verified operator cache (no further assembly charges). The remaining budget of contact-response RHS (212) and
assemblies (3) is too small for any further F campaign in CP2.

## 7. Updated SA-011 acceptance matrix (original directive s.9)

| Test | Status after CP2 | Basis |
|---|---|---|
| A — Baseline | PARTIAL PASS | No production module changed; targeted production regressions 159/159 (section 9). Full suite not run (decision: do not repeat at this checkpoint). No tag moved |
| B — Analytical networks | PASS | CP1 N1–N6 (unchanged) |
| C — Exact slicing | PASS | CP1 R1–R9 on constructed fixtures and CP2 P1/P2 on real layouts: 1/2/4/8 × x/y, cross-interface vias and landing patches, reconstructed fields and slice losses |
| D — Physical contacts and independent reference | PARTIAL PASS | FVM 3 cases ≤ 0.19 % at h = 0.104 with unused candidates present. Per-cut currents and slice-loss sums verified. Refined FEM study RESOURCE STOP (SA-009-C1 cited). Contact-size sensitivity NOT RUN |
| E — Generality and refusal | PARTIAL PASS | Unlabelled SG13G2, GF180 and imported-profile fixtures; invalid layer, overlapping and OPEN cases. Inaccessible regions only on synthetic fixtures (CP1/CP2 unit tests). Unknown thickness, capability gates for EM/MOS and wrong-profile limitations NOT RUN |
| F — Candidate coverage and ranking | PASS (CP2 scope) | 9 exhaustive pilots with M truth, stable IDs, reciprocity, near ties, OPEN/invalid/unsearched apart, manual pair retained. Coarse-to-fine recall not used |
| G — Performance | PARTIAL PASS | Equal-semantics M/F/S cost tables, NG50 map. No speed-up claimed (M fastest). Streaming cancellation test NOT RUN; OS peak RSS only for s6b/s7 |
| H — GUI and handoff | NOT RUN | Requirements prepared (section 8); GUI changes not authorised |
| I — Conditional nonlinear | NOT RUN | Not authorised |
| J — Conditional ML | NOT RUN | Not authorised |
| K — Final regression | NOT RUN | Not authorised at this checkpoint |

## 8. Prepared GUI integration requirements (no GUI change made)

1. **Two modes on one screen.** The manual extraction stays the reference mode; the explorer is a separate mode, and
   a result always states its port semantics (PAIR_EQUIPOTENTIAL) and contact model (interface resistance
   NOT_MODELLED).
2. **Inputs.**
   - Required: cell, profile and value set, mesh size, footprint side and pitch, ROI, exclusion masks, minimum
     separation, access sets A/B and conductor layers.
   - Optional: markers and labels.
   - Show the predicted contact rows (≈ 20·A/h² per µm², measured) and the ledger-style caps before a run.
3. **Preflight.** Estimate memory and time and refuse above the configured caps, with reasons. A refused run is a
   result, not an error dialog.
4. **Candidate table.**
   - Columns: stable ID, origin, layer, status (VALID / INVALID / INACCESSIBLE) with reason, conformity, contact
     rows, access set.
   - The rejected and unsearched records are viewable, never hidden.
5. **Pair table and ranking.**
   - Pair class and status, R, method used (M / F / M fallback), and residual and condition for F.
   - Tie groups with the tolerance basis.
   - OPEN, OVERLAPPING and INVALID records go in a separate list that is never ranked.
   - Where production names a semiconductor path, show the production-style diagnosis instead of a bare
     DISCONNECTED; the explorer does not do this yet.
6. **Map view.** R from a reference candidate to every candidate, drawn on the layout, with OPEN points marked.
7. **Selection and handoff.** A selected pair is re-verified by the production manual extraction on a derived copy
   (footprints as marker layers), with the difference shown and labelled as discretisation. The field reconstruction
   of the selected pair only (one extra solve) reuses the production field viewer, flags and singularity warnings.
8. **Stale result refusal.** Any change of GDS hash, cell, profile digest, value set, mesh parameters, candidate
   footprints or code digest invalidates cached operators and results (`StaleOperator`). Original GDS files are only
   read.
9. **Backend default.** M, with F as an option (section 3). The F contact-set rule (budgeted greedy set, other pairs
   by M) should move from the campaign script into `explorer.engine` before GUI use.
10. **Cancel.** Long runs must be cancellable between pair solves; the campaign has no cancellation path yet.

## 9. Tests

- `tests/test_sa011_cp2_explorer.py`: 13 tests, including the new backward-probe/conditioning regression.
- Targeted run, with KLAYOUT_HOME set to an empty temp folder (`targeted_junit.xml`, hostname redacted): 159
  passed, 0 failed, 0 skipped. It covered:
  - all SA-011 tests (CP1 nodal, partition and discovery; CP2);
  - the production solver regressions `test_physical_network`, `test_sa002_probe_extraction`, `test_sa004_fields`,
    `test_sa005_sparse`, `test_sa008_footprint`, `test_sa009_generality`, `test_sa009_gf180_profile`,
    `test_sa009_synthetic_stack` and `test_published_field_energy`;
  - `test_source_layout`.
- The layout and packaging tests passed earlier in this checkpoint (8 tests).
- The full repository regression was not repeated (decision).

## 10. Limitations

- **No refined FEM study in CP2.** The cap was exhausted by aborted attempts. The FVM comparisons use one explorer mesh
  level; convergence evidence is cited from SA-009-C1 through the exact equivalence.
- **Common-mesh vs production differences** (≤ 5.4e-4) are attributed to the mesh difference, not verified by
  refinement. The ranking tolerance is that observed difference (floor 1e-3), not a converged error bound.
- **Small footprints only.** Contact rows scale steeply with footprint area, so the CP2 candidates are small
  (0.2–0.8 µm squares on NG10/NG50; marker-size footprints were evaluated by M). Results for pad-size candidates rest
  on M.
- **Missing semiconductor-path diagnosis.** The explorer reports DISCONNECTED where production reports
  OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH. Passive only: MOS conduction is not modelled, and nothing is rescaled.
- **Unmeshed components.** Components without candidates are not meshed. This never changes a queried pair, but maps
  cover only meshed components.
- **Conditioning.** The all-ones probe residual of the single-node grounded operator exceeds the production tolerance
  on fine or large meshes (up to 1.1e-9), so F relies on the backward probe plus M verification.
- **Timing and memory evidence.** Timings are single runs on one machine. Peak RSS is sampled; the OS peak was
  recorded only for s6b/s7.
- **Code location.** The F contact-set rule and the cost bookkeeping live in `tools/sa011/cp2_campaign.py`, not in the
  package.
- **Private fixture.** `drain_bus_probes` is private-repository-only evidence.
- **Remaining budget.** CP2 has almost no RHS budget left (212); any further F work needs a new authorisation.

## 11. Changed files (against a203784) and commits

- **c0c8df0, 3a8efd4 (CP1).**
  - `explorer/{__init__,contract,nodal,partition,discovery,fixtures}.py`
  - CP1 tests, evidence and reports.
- **1b0d15e.** Directive record and STATUS.
- **23fa1ac.**
  - `explorer/{assembly,engine,layout_discovery,ledger,operator}.py` (new) and `explorer/partition.py` (refactor)
  - `tests/test_sa011_cp2_explorer.py`
  - `tools/sa011/make_cp2_fixtures.py`
  - `Examples/sa011/{sg13g2,gf180,synthetic}/explorer_bus.gds` and `Examples/sa011/generation.json`
- **6686a6d.**
  - `explorer/engine.py` (backward probe)
  - `tests/test_sa011_cp2_explorer.py` (+1 test)
  - `tools/sa011/cp2_campaign.py` and `tools/sa011/cp2_summary.py`
  - `docs/SA-011/checkpoint2/*`
- **This report and STATUS** are committed after 6686a6d.

Reproduce (the ledger accumulates; a rerun is charged and is refused once a cap is exhausted):
`python tools/sa011/cp2_campaign.py s1 s2 s3 s4 s5 s6 s6b s7`, then `python tools/sa011/cp2_summary.py`.
