# SA-013 checkpoint 1: physics-guided multilayer metallisation and via co-design

Directive: `docs/directives/SA-013_physics_guided_multilayer_directive.md`. Branch `sa013-multilayer-via-codesign`
(local only) from develop `551a9ca`. Stopped at the scientific review gate: no real-device evaluation, push, merge,
tag or release.

## 1. Deliverables

| # | Deliverable | Verdict | Measured value / note | Evidence |
|---|---|---|---|---|
| 1 | Original PLAN.md unchanged | PASS | byte-identical to `PLAN_original.md` (sha256 5a73d251…8747), no diff vs develop | `docs/SA-013/PLAN.md` |
| 2 | Revised plan | PASS | arms, interactions, EM handling, budget, architecture note | `docs/SA-013/PLAN_revised.md`, `checkpoint1/wp5/protocol.json` |
| 3 | CHECKPOINT1.md | PASS | this file | — |
| 4 | Reference geometry and resource audit | PASS | both references re-verified (sha, R 3.2727543685 / 3.0189775353 Ω, frozen device identity, envelope); per-net per-layer areas and cut counts; Via1/Via2 saturated | `checkpoint1/wp1/` |
| 5 | Frozen resource contracts | PASS | Contract A (exact per-net areas and cuts), Contract B (accounted expansion) | `checkpoint1/wp1/contracts.json` |
| 6 | Sensitivity derivations and implementation | PASS | dR/dθ = −vᵀ(dG/dθ)v/I², energy and homogeneity identities < 1e-10 | `multilayer/sensitivity.py`, `tests/test_sa013_sensitivity*.py` |
| 7 | Analytical and FD verification | PASS | 124 FD rows, worst best-step relative error 9.07e-9; production adapter operator ≤ 1e-12; independent re-extraction FD < 1e-5 | `checkpoint1/wp2/sensitivity_fd.json` |
| 8 | SA-012 evidence post-processing and maps | PARTIAL PASS | layer split, frozen-current indicators, exact via bound, Metal3 section maps, EM summaries. Full 2-D maps and the per-cut Via1/Via2 split are UNAVAILABLE: element fields and per-cut currents are not archived | `checkpoint1/wp2/postprocess.json`, `maps_*.png` |
| 9 | Analytical metal and via allocation | PASS | strip, two-net split and integer via allocation match SLSQP / brute force (rel. 1e-14 for integer); frozen-current via reallocation lowers the re-solved R of a synthetic network | `multilayer/allocation.py`, `tests/test_sa013_allocation.py` |
| 10 | Legal proposal examples | PASS | 10 proposals per reference incl. the reconstruction: generator rebuilds both references exactly; LEGAL 8 / REJECTED 2 (O50), LEGAL 6 / REJECTED 4 (O25), each rejection with stated reasons; byte-reproducible | `checkpoint1/wp3/proposals_*.json`, `wp3/layouts/` |
| 11 | Adjoint audit and synthetic reference | PASS | exact discrete adjoint feasible for fixed-mesh BEOL parameters without solver change (not run on the real device); synthetic adjoint vs central FD ≤ 1e-6 | `checkpoint1/wp4/ADJOINT_AUDIT.md`, `adjoint_ref.json` |
| 12 | Ablation / interaction matrix | PASS | via-only arms NOT_REPRESENTABLE; M1×V1 NOT_REPRESENTABLE, M2×V2 PARTIAL (conditional gain), M3×V2 planned | `checkpoint1/wp5/protocol.json` |
| 13 | Proposed real-device budget | PASS | 37 points (cap 41), 1.24 h estimate (cap 2.5 h), 6 DRC/LVS bundles; previous proposal 98 / 24 / 6 h not exceeded | `PLAN_revised.md` s.5 |
| 14 | Targeted tests and resource ledger | PASS | 85/85 SA-013 + root layout tests, 60/60 SA-012 regression tests; ledger s.3 | `checkpoint1/tests/junit_*.xml` |
| 15 | Source-change inventory and commits | PASS | s.4 | — |

## 2. Scientific findings

1. **Via saturation.** Every strap holds its maximum Via1 column (O50: 5, O25: 12) and every Metal3 stripe its
   maximum Via2 array. Under Contract A there is no via-only degree of freedom: every via change is coupled to Metal2.
2. **Exact via bound** (equal sharing, R_cut = 9 Ω). R_vias exceeds the bound by 0.0127 Ω (O50, 5.0 %) and
   0.0213 Ω (O25, 13.3 %). This caps any fixed-count via redistribution.
3. **Contract A ceiling.** The best legal coupled proposal (analytic split constrained by site capacity) is predicted at
   −0.09 mΩ (O50) and −0.03 mΩ (O25) by the frozen-current 1-D model. The unconstrained optimum gains Metal2 but loses
   via sites and is predicted worse. The model reproduces only 32 % / 19 % of the recorded Metal2 loss, so these values
   only rank proposals.
4. **Contract B levers.** Bus extension of 1 µm per net predicts −37 mΩ (O50) / −10 mΩ (O25) for +61.9 µm² Metal2 and
   +120 / +108 Via2 cuts. Metal1 widening to 0.30 µm predicts −1.4 / −3.9 mΩ for +13.75 / +15.0 µm². These are
   resource expansions, not equal-resource improvements.
5. **Frozen-current indicator bias** (synthetic nonlinear reference). Source-side groups are under-estimated by 10.7 %
   on average (channel debiasing), drain-side groups are within 1 %, rank correlation is 0.976. In the linear limit the
   indicator equals the exact derivative (1e-10).

## 3. Resource ledger

| Item | Count / time | Note |
|---|---|---|
| Dedicated synthetic passive solves outside unit tests | **0** of 50 | — |
| Dedicated scientific compute for reference experiments | < 2 min of 30 | geometry generation and post-processing only |
| Linear synthetic solves inside unit tests (FD evidence run) | 1523 | routine unit tests (interpretation flagged for the assessor) |
| Nonlinear synthetic solves inside unit tests (adjoint evidence run) | 58 | routine unit tests |
| Failed attempts | 1 adjoint unit-test run (12 tests: Newton non-convergence, the synthetic β could not carry the 30 mA in the linear region; β rescaled); 1 proposal-script run aborted (KeyError on a shorted net; turned into a rejection reason) | no real-device attempt |
| Proposal-generation runs (geometry only, both references) | 11, incl. the aborted one | no electrical solve |
| Real-device FEM–PSP evaluations, PSP campaign, NG200/NG1000, GP/ML, DRC/LVS campaign | 0 | not authorised |
| Full repository regression | not run | directive |

## 4. Source-change inventory

Only new files, no existing source modified (`git diff --stat develop..HEAD` outside docs: 18 files added, 2503 lines).

| Commit | Work package | Files |
|---|---|---|
| `5ea48e4` | WP1 | directive record, `PLAN_original.md`, `multilayer/resources.py`, `tools/sa013/{geometry_probe,wp1_audit}.py`, `tests/test_sa013_resources.py`, `checkpoint1/wp1/` |
| `ba17772` | WP2 | `multilayer/{sensitivity,synthetic}.py`, `tests/test_sa013_sensitivity{,_production}.py` |
| `77eb1f1` | WP2.3 | `tools/sa013/wp2_postprocess.py`, `checkpoint1/wp2/` |
| `1f6de25` | WP3 | `multilayer/{allocation,proposals}.py`, `tests/test_sa013_{allocation,proposals}.py`, `tools/sa013/wp3_proposals.py`, `checkpoint1/wp3/` |
| `9600b53` | WP4 | `multilayer/adjoint_ref.py`, `tests/test_sa013_adjoint_ref.py`, `checkpoint1/wp4/`, `wp2/sensitivity_fd.json` |
| `132a8cd` | WP5 | `tools/sa013/wp5_protocol.py`, `checkpoint1/wp5/`, `PLAN_revised.md` |
| (this commit) | checkpoint | `CHECKPOINT1.md`, `checkpoint1/tests/`, `checkpoint1/MANIFEST.sha256`, STATUS |

## 5. Limitations

- **Approximated.** All proposal predictions are FROZEN_CURRENT_1D_MODEL indicators: equal strap and stripe currents,
  1-D bus flow and equal via sharing. They capture 19–32 % of the recorded Metal2 loss. No proposal has been verified
  electrically.
- **Unsupported.** Shape derivatives (re-meshing), adjoint for the coupled ngspice backend, per-cut via currents and
  full 2-D fields of archived records.
- **Rule checks** are construction-level checks of the rules the generator relies on. The pinned KLayout DRC/LVS deck
  was not run on the proposals.
- **Synthetic adjoint** uses an analytic channel law, not PSP. Its error figures describe mechanisms only.
- **Singularity-sensitive.** Archived peak fields and EM other-layer checks: 1614 / 1795 UNRESOLVED and excluded from
  the declared scope, unchanged from SA-012.
- **Budget** times are extrapolated from measured SA-012 per-point costs, not measured for the new geometries.

## 6. Decisions requested

1. Accept the frozen-current interpretation of the solve caps (unit-test solves counted separately).
2. Authorise or amend the 37-point budget (`PLAN_revised.md` s.5), including the gate that stops Contract A arms
   if the remeshing noise floor exceeds the predicted gain.
3. Decide whether a real-device adjoint check (1 solve + 2 FD solves) should be added.

## 7. Addendum after the assessor decision of 2026-12-11 (sections 1–6 above unchanged)

Decision: `docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md`.

**7.1 Erratum: O25 Metal3 (reference consistency gate, `docs/SA-013/pilot/gate.json`, `tools/sa013/pilot_gate.py`).**
A progress summary stated that CM_O25_taper "retains a ±34.25 µm² per-net Metal3 shift". This was a reporting error. The
±34,250,000 DBU² entry in `checkpoint1/wp1/references.json` (`O25_taper.delta_vs_organisation_source`) is the difference
between the corrected CM_O25_taper and its organisation source `Examples/sa012/SA12_NG50_O25x10.gds`.
CM_O25_taper itself has 328,295,000 DBU² of Metal3 per net (S and D), equal to the O50 anchor. Two independent area
methods give this result: the union of Metal3 connected to each pad, and netlist extraction. No geometry or
measurement error was involved. WP1 resources, Contract A targets and WP3 proposals all used the corrected GDS
(sha256 b666aebf…f8d2), so no audit or proposal record changes. The gate also verifies, for both references:
- GDS hashes and recorded R.
- That the archived fine cache R equals the record.
- Pads, labels and envelope, against the organisation source.
- The frozen device identity.
- That every non-Metal3 layer is XOR-identical to the organisation source.

**7.2 What the 12.7 mΩ / 21.3 mΩ numbers bound.** The quantity is the energy-equivalent via dissipation P_vias/I² at the
archived operating point, not R_ON. For each via plane p (Via1_S, Via1_D, Via2_S, Via2_D) with N_p cuts of identical
resistance R_c = 9 Ω, carrying the total current I that crosses the plane once:
Σ_c R_c i_c² ≥ R_c I² / N_p (Cauchy–Schwarz), with equality only for equal sharing. Hence
P_vias/I² ≥ Σ_p R_c/N_p = 0.252 Ω (O50) / 0.160 Ω (O25). The recorded P_vias/I² exceeds this by 12.7 mΩ / 21.3 mΩ.
Assumptions: fixed total current, unchanged cut count and cut resistance per plane, single crossing per plane, free
redistribution of the cut currents. Under these assumptions it bounds the via-dissipation reduction obtainable by
current sharing alone. It is not a bound on the change of external R_ON of the nonlinear transistor: any geometry that
changes sharing also changes metal paths and channel debiasing, which can move R_ON either way.

**7.3 Status of the 1-D model.** The frozen-current 1-D Metal2 model reproduces about 32 % (O50) and 19 % (O25) of the
recorded Metal2 loss. Its predictions (for example −0.09 / −0.03 mΩ for A6) are low-confidence screening estimates. They do
not establish that fixed-resource improvement is negligible; that question is answered only by the full nonlinear evaluations
of the pilot. The via saturation finding holds within the audited single-row family and routing recipe. Via
modifications that change landing geometry are classified as coupled modifications.

**7.4 Ledger.** The 1,523 linear and 58 nonlinear unit-test solves and the two failed attempts in s.3 are kept unchanged and
accepted as separate from the dedicated allowance. The pilot keeps its own ledger.
