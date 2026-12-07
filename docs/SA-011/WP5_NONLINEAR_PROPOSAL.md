# SA-011 WP5: nonlinear extension, proposal only

Date: 2026-12-07. Decision s.9: this is a concise proposal only. Nothing here is implemented, run or authorised.

**Correction (final passive acceptance s.9).** The first version proposed a passive D-side × S-side pair resistance as
the screening metric. That is not possible. Without a semiconductor model, drain and source are separate BEOL nets: the
passive drain-to-source resistance is OPEN (OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH), not a small finite value. The method
below replaces that proposal. WP5 and ML stay deferred, and no nonlinear candidate campaign is authorised.

## Why passive ranking does not give the lowest R_ON

The Resistance Explorer ranks PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL resistances between ideal equipotential footprints on
the BEOL. The device on-resistance of a power switch, R_DS(on) = V_DS / I_D at a bias point, is a different quantity:

- **The channel dominates.** In the SA-003/SA-005 benchmarks, the PSP103 channel and its local bias carry most of the
  on-resistance. The metal resistance between two footprints is only one part of it.
- **The current distribution is set by the device.** Each finger conducts according to its local V_GS and V_DS, which
  the metal drops themselves change (debiasing). A passive solve imposes equipotential footprints and has no fingers.
- **Footprints are not terminals.** A candidate pair is not a drain/source pair, and drain and source are not passively
  connected at all. The Explorer does no MOS role inference (decision s.4), and the semiconductor path is reported as
  OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
- **The model is nonlinear.** R_DS(on) depends on V_GS, V_DS, temperature and the corner, so it cannot be rescaled from
  a passive value (integrity rule).

So the lowest passive resistance is a hypothesis about where to place pads, taps or straps. It is not a prediction of
the lowest R_ON.

## Proposed method, for a future directive

1. **Fixed reference configuration.** Keep the manual/reference configuration: the declared drain and source pads and
   physically equivalent external reference planes for every variant. A variant changes only the access metallisation,
   never the reference planes, so that its losses are comparable.
2. **Separate passive access screen.** Evaluate the drain access and the source access separately. Each is a passive
   network from its external reference plane to the finger contacts on its own net. Drive the finger contacts with an
   **explicitly prescribed finger-current distribution**: uniform, plus at least one declared non-uniform profile. Report
   the access loss P = Σ I_k·V_k (or R_eq = P / I_total²) for the drain and the source side, with the maximum
   finger-to-finger voltage spread. The prescribed distribution is an assumption and is stated with every value; it is
   not a device prediction.
3. **Matched-current nonlinear verification (existing production path).** The top-k variants (k ≤ 5) and the reference
   variant run in the full FEM-PSP MOSFET mode: SA-003/SA-005 coupled metal and PSP103 finger solve, pinned ngspice/PSP
   runtime, official model cards untouched. They run at the **same drain current I_D** (and the same V_GS, temperature
   and corner), so the variants are compared at matched current. Report R_DS(on) = V_DS / I_D, its convergence, and the
   actual finger-current spread. Compare that spread with the prescribed one from step 2.
4. **Comparison.** Report the passive access-loss rank and the nonlinear R_DS(on) rank side by side, with Kendall τ and
   the rank-1 agreement. Disagreement is a result, not an error. It is expected where the metal share of R_ON is small
   or the debiasing is strong.
5. **Separate reporting.** Passive and nonlinear values are never mixed in one ranking. Each result carries its mode
   (PASSIVE_LINEAR with the prescribed distribution, or MOSFET_NONLINEAR), its bias point and its model-card provenance.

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
