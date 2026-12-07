# SA-011 WP5: nonlinear extension, proposal only

Date: 2026-12-07. Decision s.9: this is a concise proposal only. Nothing here is implemented, run or authorised.

## Why passive ranking does not give the lowest R_ON

The Resistance Explorer ranks PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL resistances between ideal equipotential footprints on
the BEOL. The device on-resistance of a power switch, R_DS(on) = V_DS / I_D at a bias point, is a different quantity:

- **The channel dominates.** In the SA-003/SA-005 benchmarks, the PSP103 channel and its local bias carry most of the
  on-resistance. The metal resistance between two footprints is only one part of it.
- **The current distribution is set by the device.** Each finger conducts according to its local V_GS and V_DS, which
  the metal drops themselves change (debiasing). A passive solve imposes equipotential footprints and has no fingers.
- **Footprints are not terminals.** A candidate pair is not a drain/source pair. The Explorer does no MOS role
  inference (decision s.4), and the semiconductor path is reported as OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
- **The model is nonlinear.** R_DS(on) depends on V_GS, V_DS, temperature and the corner, so it cannot be rescaled from
  a passive value (integrity rule).

So the lowest passive resistance is a hypothesis about where to place pads, taps or straps. It is not a prediction of
the lowest R_ON.

## Proposed method, for a future directive

1. **Candidate shortlist (passive, existing).** The Explorer ranks D-side × S-side candidate pairs on the bus metals.
   Only the top-k pairs (k ≤ 5) and one reference pair go forward. The shortlist is explicitly a passive screen.
2. **Nonlinear verification (existing production path).** Each shortlisted pair becomes a derived layout copy with the
   pair as the drain/source pad markers. The production MOSFET mode runs on it (SA-003/SA-005 coupled metal + PSP103
   finger solve, pinned ngspice/PSP runtime, official model cards untouched) at a declared bias set: V_GS, V_DS (or I_D),
   temperature and corner. It reports R_DS(on) per bias point with its convergence and finger-current spread.
3. **Comparison.** Report the passive rank and the nonlinear R_DS(on) rank side by side, with Kendall τ and the
   rank-1 agreement. Expect disagreement where the metal share of R_ON is small or the debiasing is strong. Disagreement
   is a result, not an error.
4. **Separate reporting.** Passive and nonlinear values are never mixed in one ranking. Each result carries its mode
   (PASSIVE_LINEAR or MOSFET_NONLINEAR), its bias point and its model-card provenance.

## Preconditions and budget, for the assessor

- Nonlinear runs are expensive: SA-005 NG50 took minutes per bias point. A campaign therefore needs its own ledger:
  pairs, bias points, total time and memory, with failed attempts counted.
- No PSP parameter, RSW1 or contact resistance may be fitted. The contact-interface resistance stays NOT_MODELLED, and
  each nonlinear result has to state that.
- No silicon-validation claim. An S540/S542 comparison stays exploratory.
- EM and thermal limits are out of scope unless a directive adds them.

## Deferred

- **Machine learning.** Deferred (decision s.9). A surrogate would need a training set of nonlinear solves far larger
  than any authorised budget, and it would add a model-error term that the integrity rules require us to quantify first.
- **Layout optimisation from the ranking.** Requires a directive. SA-010 method C stays experimental.
