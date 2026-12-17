# SA-012 implementation and experimental plan (proposal, not executed)

Date: 2026-12-07. Status: **plan for assessor acceptance.**

Sources:
- Directive: `docs/directives/SA-012_directive.md`.
- Request: `docs/directives/SA-011_final_passive_acceptance.md` s.10.

Not done for this plan: no SA-012 code, no geometry, no electrical solve and no campaign. The nonlinear optimisation
campaign starts only after the assessor accepts the design space (section 3) and the budget (section 8).

## 1. Baseline reconciliation (integrated develop)

**Baseline revision**
- Branch `sa012-joint-device-metallisation` will start from `develop`, at the SA-011 merge 3fe316a or later.
- It records the full revision, the pinned PDK commit 5e6d592, the vendored PCell digest and the ngspice/PSP runtime
  digest.

| Need of the directive | Status on develop | Consequence for SA-012 |
|---|---|---|
| Official LV NMOS PCell | `third_party/ihp_sg13g2_pycell` (`nmos`: `w`, `l`, `ng`; minL 0.13 µm, minW 0.15 µm in `sg13g2_tech.json`). SA-005 uses w 50 µm, ng 10 (5 µm per finger, inside the 10 µm per-finger limit) | L_ch 0.13 µm is the PCell minimum and default. The PSP model validity at 0.13 µm is audited in WP1, not assumed |
| Array generator, DRC/LVS | `tools/sa005/make_benchmarks.py`, `klayout_make_array.py`, `drc_lvs_family.py` (PS_NG10/50/200, byte-reproducible) | WP2 generalises this generator. NG50 must be reproduced exactly, or the legacy geometry kept as an external incumbent |
| Matched-current nonlinear solve | SA-003/SA-005 FEM–PSP MOSFET mode with a fixed-current solve, verified against fixed-voltage (SA-005 §matched points, NG10/50/200) | Final ranking at a prescribed I_D, as the directive and WP5 require |
| Metal3 shape families | SA-006 constrained Metal3 optimiser (accepted with restrictions). SA-010 pilot closeout: methods A/B/C; C experimental, not default; A's best new candidate was worse than the start | Inner search: the best verified deterministic SA-006/SA-010 method, chosen in WP1 from the closeout records. C only if the assessor accepts it |
| Power accounting | SA-010: R_energy_total = R_DS_on + (P_G + P_B)/I_D² | Reported for every candidate |
| EM | SA-004 screening. SA-010: NG50 Metal3 EM **infeasible (proven) at I_ref 30 mA**, not decided at I_low 3.75 mA; Metal1 max utilisation 1.92 | A resistance-only ranking and an EM-feasibility-first ranking are kept separate. No family is assumed EM-feasible at I_ref |
| Terminal and reference planes | SA-011: passive Explorer, PASSIVE_LINEAR. Passive D–S resistance is OPEN | Not used to move terminals in the primary comparison. Terminals stay frozen at the NG50 pads |

**Reconciliation with the s.10 request.** Every s.10 item maps onto the directive:
- legal fingers, fixed W_tot and L_ch, variable N_f and W_f: s.2 and WP1;
- reference planes and resources: WP1;
- uniform, taper and joint optimisation: ablation C, D and E;
- matched-current PSP: WP4;
- mesh uncertainty, EM, area, loss and current-distribution metrics: WP4;
- budgets: §7 of the directive and section 8 here.

No conflict was found. One clarification is needed: the directive's 36-evaluation cap covers the search. Initialisation
and final refinement get separate caps (section 8).

## 2. Primary question and benchmark

At fixed W_tot = 250 µm, L_ch = 0.13 µm, bias, temperature, corner, external terminal footprints and per-net resource
budget, does joint finger organisation plus Metal3 shaping give a lower verified R_ON than Metal3 shaping alone (B)?

- **Debug fixture:** NG10-size, W_tot = 50 µm, organisations (5 × 10), (10 × 5) and (20 × 2.5) µm. Generator and
  analytics only, plus at most 3 coarse electrical smoke solves.
- **Pilot anchor:** NG50 (W_tot = 250 µm; incumbent 50 × 5 µm in 5 × 1 cells). NG200 and the L_ch track are not in this
  plan.

## 3. Design space (for acceptance)

| Item | Proposal |
|---|---|
| Organisations (N_f × W_f) at W_tot 250 µm | (25 × 10), (50 × 5, incumbent), (100 × 2.5), and (125 × 2) as a fourth if it fits the envelope. W_f is exact on the 5 nm grid; W_f ≤ 10 µm and ≥ 0.15 µm |
| Cell partition | ng per PCell × number of cells = N_f, one row, fixed feed direction (as NG50). Multi-row arrangement is a separate later experiment |
| Fixed | L_ch 0.13 µm; V_GS 1.2 V, V_BS 0, 27 °C, target value set (SA-010 nominal); I_ref 30 mA (historical) and I_low 3.75 mA (EM screen); D/S/G/B pad footprints and locations; common enclosing ROI |
| Per-net resources | Metal3 area per net fixed exactly, on the grid. Metal1/Metal2 straps and via arrays come from one deterministic recipe. Actual per-layer areas, via and contact counts are reported. Equal-Metal3-area and strict equal-all-metal results are labelled separately |
| Admissibility | Fits the envelope, PCell-legal, LVS clean (W, L, ng reconcile), scoped DRC clean. Otherwise inadmissible and recorded, never stretched |
| Metal3 family | Uniform; analytical taper w(x) ∝ \|I(x)\| under prescribed injection, legal Manhattan steps; the accepted SA-006/SA-010 representation. D and S independent |

## 4. Work packages and checkpoints

**WP1 audit and contract (Checkpoint 1)**
- PCell, LVS and PSP width/finger semantics.
- Legal candidate table with exclusions.
- Envelope, terminals and resource contract.
- NG50 reproduction check.
- Inner-method choice from the SA-006/SA-010 records.
- Preflight of run time and memory.
- Preregistration.
- Analytical test A:
  - collector loss Rs·b²/(3A) uniform vs Rs·b²/(4A) triangular;
  - R(N) = α/N² + βN², with N* = (α/β)^¼;
  - discrete and boundary optima;
  - an independent check by resistor network or quadrature.
- No electrical solve beyond the 3 NG10 smoke solves.

**WP2 generator (Checkpoint 2)**
- Deterministic layouts from manifests.
- Geometry, connectivity and resource checks before any solve.
- Pinned DRC/LVS for every admissible organisation.
- Uniform and taper Metal3 for each.
- The sources are unchanged (hash check).

**WP3 + WP4 NG50 pilot (Checkpoint 3)**
- Ablation A–E at h 0.15 µm and I_ref, with EM evaluated at I_low.
- Finalists re-solved at h 0.075 µm, paired with the incumbents.
- Segmentation at two resolutions for the two best finalists.

**WP5 GUI** (`Device + Metal3 co-design`): after headless verification only. Not part of this plan's budget.

## 5. Ablation (directive §6), all at identical final evaluation conditions

| Case | Organisation | Metal3 | Purpose |
|---|---|---|---|
| A | 50 × 5 (incumbent) | uniform | reference |
| B | 50 × 5 | best admissible SA-006/SA-010 shape (existing verified incumbent re-solved under the SA-012 contract) | metal-only baseline |
| C | each admissible alternative | uniform | organisation effect |
| D | each admissible alternative | analytical taper | coupled physical seed |
| E | best 1–2 organisations from C/D | inner search, same method and budget per organisation | joint optimisation |

A deterministic outer-grid baseline evaluates every admissible organisation with uniform and taper Metal3 (C and D).
E's gain over B is reported as a co-design benefit within this family, not as superiority of the search algorithm.
Negative outcomes are kept, and B may win.

## 6. Metrics (per candidate)

- External R_ON = (V_D − V_S)/I_D at the matched I_D.
- R_energy_total, with the gate/body correction.
- The equipotential device reference and the distributed excess.
- Finger-current distribution: min/max, spread and coefficient of variation; crowding location.
- Power per layer, via and device.
- Area:
  - full footprint including routing and pads, with R_ON·A_footprint;
  - channel area W_tot·L_ch, reported separately.
- Actual bounding box and aspect ratio.
- EM utilisation and status at I_low and I_ref: UNKNOWN or NOT_MODELLED kept; contact EM NOT_MODELLED.
- DRC/LVS status.
- Run time and peak RSS.

**Mesh uncertainty**
- Paired coarse/fine differences (h 0.15 / 0.075 µm) for the finalists and the incumbents A and B.
- An improvement is claimed only if the paired gain exceeds the paired coarse-to-fine change of the difference, and
  the ranking does not reverse at the fine level. Otherwise: no demonstrated advantage.
- Raw local peaks are reported and flagged as singular, never as converged fields.

## 7. Restrictions carried over

- Official PCells and model cards only.
- No fitting of PSP, RSW1 or contact resistance.
- No GDS stretching, and no edits to original layouts.
- Equal-width fingers only.
- No GF180 transistors.
- No thermal or capacitance solver.
- No converter-efficiency inference from static R_ON.
- No reliability or fabrication sign-off.
- No silicon claim.
- No cloud or LLM at runtime; CPU-only optional ML, and only if accepted.

## 8. Computational budget (proposal; preflight calibrates it at Checkpoint 1)

**Reference cost.** SA-005 PS_NG50 needs 62–69 s wall and 0.5–0.9 GB peak RSS per operating point at the SA-005
mesh. The fine h 0.075 µm solves are estimated from SA-005 refinement data and re-measured by preflight.

| Stage | Cap | Counted as |
|---|---|---|
| Checkpoint 1 | 0 NG50 solves; ≤ 3 NG10 coarse smoke solves | operating-point solves |
| Checkpoint 2 | DRC/LVS ≤ 2 runs per organisation (≤ 10); passive geometry checks without an electrical solve | tool runs |
| Initialisation (A, B, C, D at h 0.15, I_ref) | ≤ 10 | full FEM–PSP matched-current solves |
| Search (E, inner search, h 0.15, I_ref) | ≤ 36 (directive cap; failed solves count) | full FEM–PSP solves |
| EM screen at I_low | ≤ 1 per evaluated design (≤ 46) | operating points, reported separately |
| Final refinement (h 0.075) | ≤ 8 (A, B and up to 6 finalists) | fine solves |
| Segmentation check | ≤ 4 (2 finalists × 2 resolutions) | fine solves |

**Ceilings and stops**
- Total wall ≤ 6 h; per job ≤ 30 min; peak RSS ≤ 24 GB.
- Stop on any of:
  - an LVS or geometry inconsistency;
  - solver instability;
  - a breach of the memory or run-time ceiling;
  - an invalid EM inference.
- No automatic escalation.
- One ledger, kept like the SA-011 ledgers: failed and aborted attempts are recorded.

## 9. Decisions requested from the assessor

1. Accept the design space in section 3, including the (125 × 2) option and the single-row restriction.
2. Accept the budget in section 8, including the separate initialisation and refinement caps.
3. Confirm the inner-search method: the SA-006/SA-010 deterministic method by default; method C excluded unless
   accepted.
4. Confirm I_ref = 30 mA and I_low = 3.75 mA as the operating points. The EM-first ranking is evaluated at I_low.
