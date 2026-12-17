# SA-012 Checkpoint 1: audited contract (WP1)

Date: 2026-12-07. Branch `sa012-joint-device-metallisation` from `develop` 7c17b748 (`docs/SA-012/baseline.json`).
Decision: `docs/directives/SA-012_plan_acceptance.md`. **WP1 gate: PASS** (items in section 6).

## 1. Baseline and dependency digests

`docs/SA-012/baseline.json` records:
- the baseline revision 7c17b748ba1a46e06a7ca9224c4632343fa985f3;
- the PDK commit 5e6d592;
- the vendored PCell tree digest 7d99a424…a6d4 (104 files) and the PCell `sg13g2_tech.json` hash;
- the canonical profile Rev. 1.2 hash;
- the PSP/ngspice runtime manifest and the pinned hashes (`verify_psp_runtime.py` exit 0, AVAILABLE);
- the historical PS_NG50/PS_NG10 hashes, the SA-010 archive hash and the optimisation/extraction source hashes.

## 2. Semantics audit (official PCell `nmos`, unmodified PSP)

Evidence: `docs/SA-012/checkpoint1/pcell_audit.json` (KLayout batch generation per (w, ng), `tools/sa012/klayout_audit_pcell.py`).

| Organisation (N_f × W_f) | Unit cell (w, ng) × cells | Active (w × h, µm) | Contacts per S/D stripe |
|---|---|---|---|
| 50 × 5 (incumbent) | (50u, 10) × 5 | 5.4 × 5.0 | 14 |
| 25 × 10 | (50u, 5) × 5 | 2.85 × 10.0 | 29 |
| 100 × 2.5 | (50u, 20) × 5 | 10.5 × 2.5 | 7 |
| 125 × 2 | (50u, 25) × 5 | 13.05 × 2.0 | 6 |

**PCell facts**
- `w` is the total width of the PCell instance and `ng` is the number of gate fingers, so W_f = w/ng.
- Gate pitch 0.51 µm; active width = 0.51·ng + 0.3 µm; one active region per instance, so S/D diffusions are shared.
- `m` = 1 throughout.
- Limits (`sg13g2_tech.json`): nmos maxW per finger 10 µm, maxNG 100, minL 0.13 µm, minW 0.15 µm. All four candidates respect them.
- The PSP model card has no L/W bounds other than wmin. The model card is not modified.

**LVS (official deck)**
- The deck merges the parallel fingers into one device with W = 250 µm and L = 0.13 µm.
- AS/AD/PS/PD follow the diffusion sharing:
  - NG50: 51.25 p / 295.5 µm;
  - O25: 55 p / 311 µm.
- This difference is intrinsic to the organisation, not discretionary.

**Extractor**
- The FEM–PSP evaluator uses one `sg13_lv_nmos` instance per LVS finger, with ng = 1, m = 1 and the finger's own LVS AS/AD/PS/PD.
- Width segmentation k gives k instances with m = 1/k, each attached to the Contact landings of its 1/k of the width (`mos_extraction.py`).

## 3. Legality and the admissible set (decided before any electrical result)

The fixed constraints:
- envelope = the historical PS_NG50 bounding box (−11.5, −13; 42.5, 18) µm;
- array span WA = 31 µm;
- identical S/D Metal3 pads and G/B Metal2 pads, at the same positions;
- the SA-005 single-row, five-unit-cell feed;
- ≥ 1 µm between unit cells.

| Candidate | Status | Reason |
|---|---|---|
| 50 × 5 (O50) | ADMISSIBLE | historical anchor, used unchanged as the external incumbent |
| 25 × 10 (O25) | ADMISSIBLE | five (50u, 5) cells spread over WA = 31 µm; DRC/LVS clean (Checkpoint 2) |
| 100 × 2.5 | EXCLUDED | a 10.5 µm active needs ≥ 56.5 µm of array length > WA = 31 µm |
| 125 × 2 | EXCLUDED | a 13.05 µm active needs ≥ 69.25 µm > 31 µm |

Making 100 × 2.5 or 125 × 2 fit needs a longer array or a second row. Either way the pads, the feed and the envelope change, and the decision excludes both.

**Two admissible organisations, fewer than the target of three:**
- The claims are restricted to a 25 × 10 versus 50 × 5 comparison.
- No finger-count trend, and no optimum N, is claimed from the FEM.
- The envelope was not expanded.

## 4. Resource contract (preregistered: `docs/SA-012/checkpoint1/preregistration.json`, sha256 caac869f…23af)

The preregistration was committed (b231222) before any WP3 attempt.

**Within an organisation**
- Uniform, taper and optimised designs share the per-net Metal3 area (`CommonSpace`). All non-Metal3 geometry is invariant.

**Between organisations**
- Pads, markers, labels, Metal3 headers and the comb x-geometry are identical (XOR empty).
- Total Metal3 is equal: 656.59 µm².
- **Per-net Metal3 differs by ±34.25 µm²** (O25: S +34.25 / D −34.25). The comb stripes follow the taller device.
  - Equalising per net would need an asymmetric header change, which the symmetric FAMILY20 / Method B parametrisation cannot represent.
  - Disclosed as a contract deviation of the equal-Metal3 comparison.

**Lower-layer resources** (determined by the recipe, given the device height; O25 vs O50)

| Layer | O25 vs O50 |
|---|---|
| Metal1 | +6.25 µm² |
| Metal2 | +156.32 µm² (+45 %, the bus follows the device height) |
| Via1 | +85 |
| Via2 | +300 (2×) |
| Cont | +65 |

- Cont and Metal1 are intrinsic (the PCell).
- The Metal2 bus area follows the active height.
- The Via2 count is discretionary.
- **The resource-matched sensitivity variant O25V2CAP** caps Via2 at the anchor count (300 = 150/150).
- A strict equal-all-metal comparison is not representable: the Metal2 bus is tied to the device height. It is reported as NOT_REPRESENTABLE, never as approximately equal.
- **Interpretation rule (preregistered).** If O25 wins only with its extra Metal2/Via2, the claim is restricted to "with recipe-determined lower-layer resources". If O25 loses, the result is robust to the resource bias.

**Other contract items**
- Grid 5 nm.
- No extra layer, feed, pad or via class for any organisation.
- The limits are frozen.

## 5. Analytical references (decision s.5)

`klayout_power_switch_extractor/optimisation/finger_model.py`, `tests/test_sa012_analytic.py` (15 passed):

**Collector loss**
- Uniform R = R_s L²/(3A); triangular R = R_s L²/(4A) (−25 %).
- Checked against quadrature and against an independent ladder network.

**Reduced finger-count model**
- R(N) = α/N² + βN², with α = R_s,f W_tot/(3a) and β = R_s,b p²/(kA_b).
- N* = (α/β)^¼ and R* = 2√(αβ), checked by a grid search.
- Discrete and boundary optima, including the monotone case.
- An explicit nodal finger-array network reproduces α/N² and βN² to O(1/N²), and its discrete optimum lies within ±1 of the model's.

**Width-constrained taper**
- The clipped-proportional KKT solution is checked against SLSQP: from a uniform start it never beats KKT, from a warm start it does not improve it, and 300 random area-preserving moves never decrease the loss.
- With the bounds inactive the result is the unconstrained triangle (−25 %); infeasible areas are refused.

The model is an illustrative design heuristic, not a calibrated SG13G2 prediction. It is not used to rank the organisations; the FEM–PSP is.

## 6. Operating points, budgets and gate

**Operating points**
- Primary: I_D = 30 mA (matched current, full FEM–PSP), V_GS 1.2 V, V_BS 0 V, 27 °C, mos_tt, canonical profile Rev. 1.2.
- EM low: 3.75 mA, an actual nonlinear solve.

**Numerics**
- h = 0.15 / 0.075 µm; segmentation one per Contact row; checks at 1.0 and 2.5 µm per segment; repeat tolerance 1e-5.

**Budgets and ceilings**
- The s.9 caps are enforced by `tools/sa012/ledger.py`, charged before each attempt, failed attempts included.
- DRC/LVS bundles: 10 initial / 8 finalist.
- Ceilings: 6 h, 30 min per attempt, 24 GB, one worker.

**WP1 gate items**

| Item | Result |
|---|---|
| Semantics audited (PCell, LVS, extractor mapping) | PASS |
| Legality and resource contract recorded | PASS (2 admissible; exclusions and restrictions recorded) |
| Analytics pass the independent checks | PASS (15/15) |
| Operating points and budgets preregistered | PASS |

## 7. Reconciliation with `docs/SA-012/PLAN.md`

The plan is superseded where the decision is narrower:
- the candidates are 25 × 10, 50 × 5, 100 × 2.5 and 125 × 2;
- NG50 only;
- Method B is the inner search, with no new Method C;
- the s.9 caps replace the plan's section 8.

The plan's NG10 debugging stays at ≤ 3 smoke attempts; 2 were used.
