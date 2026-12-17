# SA-013 revised plan (checkpoint 1, for assessor review)

`PLAN.md` is kept unchanged (byte copy `PLAN_original.md`). This revision replaces its sections 4–8 with a protocol
derived from the verified WP1–WP4 findings. Machine-readable matrix and budget: `checkpoint1/wp5/protocol.json`
(`tools/sa013/wp5_protocol.py`). Nothing in this plan is authorised to run until the review gate is passed.

## 1. Findings that change the original plan

1. **Vias are saturated in both references** (WP1). Every strap holds its maximum Via1 column and every Metal3 stripe
   its maximum Via2 array. Via-only experiments under Contract A are NOT_REPRESENTABLE: any via change is coupled to
   Metal2 (bus split) or to Metal3/Metal2 landing.
2. **Bound on any fixed-count via redistribution** (WP2, exact equal-sharing bound): the via non-uniformity excess is
   0.0127 Ω (O50 B, 5.0 % of R_vias) and 0.0213 Ω (O25, 13.3 %). No via rearrangement at fixed cut counts can gain more.
3. **Contract A coupled bus moves have a negligible predicted ceiling** (WP3, frozen-current 1-D model): the best legal
   proposal (A6, analytic two-net split with Via1/Via2 site capacity) predicts −0.09 mΩ (O50) and −0.03 mΩ (O25). The
   unconstrained analytic split loses Via1/Via2 sites and is predicted worse (+1.1 mΩ O50; O25 rejected). The 1-D model
   reproduces only 32 % (O50) / 19 % (O25) of the recorded Metal2 loss, so these numbers are indicators, not predictions
   of the real gain.
4. **Contract B levers are measurable**: Metal2 bus extension by 1 µm per net (+61.9 µm² Metal2, +120 / +108 Via2 cuts)
   predicts −37 mΩ (O50) / −10 mΩ (O25); Metal1 widening to the legal 0.30 µm (+13.75 / +15.0 µm²) predicts −1.4 / −3.9 mΩ.
   Both are resource expansions and are never reported as equal-resource improvements.
5. **Frozen-current indicators are biased on source-side metal** (WP4 synthetic reference: −10.7 % on average, ranking
   Spearman 0.976). An exact discrete adjoint is feasible without changing the solver but needs new real-device solves;
   it is not part of this plan's budget.

## 2. Arms (per organisation, Contract A unless stated)

| Arm | Status | New coarse points per org |
|---|---|---|
| Baseline | archived records + 1 regenerated-geometry repeat (remeshing noise floor) | 1 |
| Metal1-only (A1, non-uniform straps; negative control) | LEGAL | 1 |
| Metal2-only | NOT_REPRESENTABLE under A (moves via sites); under B: extension with fixed counts | 0 (A) / 1 (B) |
| Metal3-only | exact historical reference (SA-012 method C records) | 0 |
| Via1-only, Via2-only | NOT_REPRESENTABLE (saturated) | 0 |
| Coupled M2×V1×V2, analytical allocation (A6) | LEGAL both | 1 |
| Coupled M2×V1×V2, heuristic interlock (A2) | LEGAL O50, REJECTED O25 (Via1 sites) | 1 / 0 |
| Sensitivity-guided legal proposals (top 2 of a generated pool) | to generate | 2 |
| Non-sensitivity-guided control (3 seeded random legal splits, same generator and contract; plus archived SA-012 search) | to generate | 3 |
| Coupled M2×V2 (B2), Contract B | LEGAL both | 1 |
| Metal1 widening (B3), Contract B | LEGAL both | 1 |
| Joint A6 + B2 + B3, Contract B | to generate | 1 |
| M3×V2 interaction pair | to generate | 1 |

Interactions (Interaction_AB = R_AB − R_A − R_B + R_0, identical operating conditions and contracts):
- Metal1 × Via1: NOT_REPRESENTABLE (Via1 cannot vary independently); the Metal1 term is reported alone.
- Metal2 × Via2: PARTIAL. R_B (Via2-only) is not representable, so the conditional gain R_AB − R_A is reported instead.
- Metal3 × Via2: R_0 and R_A are archived (pre-method-C and method C); R_B and R_AB are new.
- Superposition of single-arm gains is never assumed.

## 3. Evaluation protocol

1. Generate all proposals on copies (WP3 generator); reject on rules, contract, frozen device identity, envelope,
   connectivity and site capacity before any solve.
2. Coarse 30 mA (h = 0.15 µm) for every arm. First the baseline repeat: if the regenerated-geometry noise floor exceeds
   the largest predicted Contract A gain, report the Contract A arms as NOT_RESOLVED and stop spending points on them.
3. Finalists: up to 2 per organisation (best Contract A, best Contract B), fine 30 mA (h = 0.075 µm) and fine 3.75 mA
   for EM; segmentation bracket on the final pair; DRC/LVS bundle on the finalists and the baseline reconstructions.
4. Methodology metrics: predicted vs actual ΔR per proposal (sign agreement, rank correlation), the number of
   evaluations each arm needs to reach its best legal result (guided vs random control vs archived deterministic search),
   and resource-normalised marginal gains for Contract B (Ω/µm², Ω/cut). The guided method is not assumed superior.
5. Reported quantities stay separated: equipotential device reference, distributed excess, energy-equivalent
   layer/via/device losses, predicted (model) change, actual nonlinear change.

## 4. EM objective

R_ON and scoped EM stay separate objectives. Per candidate, at 3.75 mA from its own fine solve (never by scaling the
30 mA solution): maximum applicable utilisation, violation count and location, unresolved required checks, per-cut via
currents where exported, Metal3 cross-section limits. A candidate with unresolved required checks is not EM-feasible.
Reference state (WP2): O50 B max utilisation 0.24, O25 0.43 (Metal1 the bottleneck in both); Metal3 required checks
66/66 and 68/68 PASS; 1614 / 1795 other-layer checks UNRESOLVED and excluded from the declared scope. Cut-capacity bounds are
recomputed per topology; the historical O50 fixed-topology infeasibility proof is not transferred. Pareto rankings
only within one contract, operating point and verification scope.

## 5. Proposed real-device budget (requires authorisation)

| Category | Points |
|---|---|
| Coarse 30 mA (both organisations, all arms) | 27 |
| Fine 30 mA finalists | 4 |
| Fine 3.75 mA EM | 4 |
| Segmentation bracket | 2 |
| **Total** | **37** (cap 41 incl. 4 for failed/aborted attempts) |
| Estimated wall time | 1.24 h (cap 2.5 h, 30 min per point) |
| DRC/LVS bundles | 6 |

Down from the previous proposal (98 points, 24 bundles, 6 h): Contract A arms are fewer because of the negligible predicted
ceiling, and via-only arms are not representable. Ledger, memory (2 GB) and disk (3 GB) reserves as in SA-012. Not included:
a real-device adjoint check (1 solve + 2 central-FD solves) unless separately authorised.

## 6. Future architecture (note only; nothing implemented)

- **Reduced passive multiport export**: the per-group operator split used by `multilayer.sensitivity` (K = Σ s_k G_k)
  already gives a parameterised passive network. An exact Schur reduction onto device ports (as `mos_coupled.reduce_passive`)
  can be exported per parameter set.
- **Verified distributed PSP netlist export**: the partitioned Newton keeps the original operator and isolated PSP
  instances. A netlist export would reuse the coupled backend's multiport writer with the SA-003 verification.
- **Bias-dependent small-signal models**: the adjoint audit shows that J = K + device stamps is available at the converged
  point. Its port reduction is a DC small-signal conductance model, not a dynamic one.
- **Dynamic RC extraction**: needs capacitances (not extracted) and frequency-dependent verification. A DC reduced network is
  not a validated frequency-dependent device model.
- **Converter-aware optimisation**: would replace static R_ON by converter losses. Out of scope until an averaging model
  is authorised.
- **Design assistance**: allocation rules, legality-by-construction and frozen-current ranking give interpretable proposals
  with reasons and rejections. They are a natural interface for guided engineering tools.
