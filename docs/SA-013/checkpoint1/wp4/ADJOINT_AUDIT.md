# SA-013 WP4: nonlinear adjoint feasibility audit

Scope: whether an exact derivative of the nonlinear fixed-current R_DS(on) with respect to BEOL parameters can be
obtained from the production stack without changing the production nonlinear solver or the PSP model. No real-device
solve was run for this audit; the timings below come from the archived SA-012 fine records.

## 1. Production path audited

| Item | Finding | Source |
|---|---|---|
| Backend used for SA-012 fine records | Partitioned Newton (`resistance/partitioned_newton.py`), fixed-current control (`current_drive={'D': I}`), 700 (O50 B) / 725 (O25) PSP segment instances | `optimisation/evaluate.py:256`; records `control: fixed_current` |
| Unknowns | Potentials of the original assembled FEM operator K (all active rows); Dirichlet only at the external source row | `solve_partitioned` |
| Residual | F(v) = K v + i_dev(v) − i_ext | module docstring |
| Jacobian exposure | J = K_uu + Σ_k S_k is assembled every iteration as a scipy CSC matrix and factorised with `splu`; it is a local variable, not returned | lines 228–238 |
| Device derivatives | Forward differences of isolated PSP evaluations, δ = 1e-5 V, evaluation reltol 1e-7; currents read from the ngspice raw output | `IsolatedPspEvaluator._run_chunk` |
| Final evaluation | At the converged point **without** FD stamps (`fd=False`) | line 257 |
| Analytic PSP derivatives | Not used. ngspice exposes PSP operating-point variables through `show`, but only with 6 significant digits and at the intrinsic instance; the wrapper `sg13_lv_nmos` terminal derivatives are not available from that output | `PspRuntime.run`, `parse_show_opvars` |
| Transpose solves | SuperLU supports `solve(b, trans='T')`: one transpose solve per objective on the same factorisation | scipy |
| Current-root differentiation | Not needed: fixed current is a source term in the same Newton system, so dR/dθ = (1/I) dv_D/dθ follows from J^T λ = e_D without differentiating a root-finding loop | derivation in `multilayer/adjoint_ref.py` |
| Gauge | Source external row Dirichlet (0 V); the adjoint uses the same unknown set | |
| Coupled ngspice backend (`mos_coupled.solve_operating_point`) | Jacobian internal to ngspice (Sparse 1.3); not accessible; reduced multiport netlist. Adjoint would need a sensitivity analysis inside ngspice: not pursued | `mos_coupled.py` |
| Remeshing | Every geometry candidate is re-meshed (`MosOnResistanceExtraction.prepare`). A derivative w.r.t. a fixed-mesh parameter (sheet resistance of a region, conductance of a via group) is exact on the discrete problem; a derivative w.r.t. a shape coordinate needs a mesh/shape derivative that does not exist in the code base | `optimisation/evaluate.py:_solve` |
| Archived state | SA-012 records keep R, powers by layer and EM summaries, not the potential vector nor the per-device FD stamps: an adjoint on an archived point needs a new solve of that point | WP2 `postprocess.json` (unavailable list) |

## 2. Adjoint formula (exact for the discrete production problem)

With K(θ) = Σ_k s_k G_k (per-layer or per-region groups, `multilayer.sensitivity.from_sparse_system`) and the
converged root v:

    J^T λ = e_D          (J = K_uu + Σ device stamps at v)
    dR/d ln ρ_k = + λ^T G_k v / I        (passive parameters do not enter i_dev)
    frozen-current indicator: P_k / I^2 = v^T G_k v / I^2   (equal to the derivative only if λ = v / I, i.e. linear)

Cost per operating point on top of a production solve: one FD device evaluation at the converged point (the final
evaluation currently uses `fd=False`), one sparse LU of J (or reuse), one transpose solve, and one sparse
matrix-vector product per parameter group. From the SA-012 records (O50 B / O25): device evaluation 13.5 / 16.1 s and
linear solves 5.0 / 5.5 s over all Newton iterations of one point, out of 58.9 / 72.0 s solve and 224 / 242 s total
candidate wall time (1.55 M / 1.86 M triangles). The adjoint therefore costs well under one Newton iteration (an
estimate, not measured on the real device).

## 3. Synthetic reference (evidence: `adjoint_ref.json`, tests `tests/test_sa013_adjoint_ref.py`)

Synthetic network (`multilayer.adjoint_ref.power_switch`): 8 channel elements with an analytic MOS-like linear-region
law (source-side debiasing included, NOT PSP), drain/source rails, via and strap groups, external D and S at opposite
corners, fixed current 30 mA.

| Check | Result |
|---|---|
| Device law derivatives vs central FD | rel. 1e-7 |
| Root KCL residual; all channels in model validity region | < 1e-13 relative; yes |
| Linear limit (channels → resistors): adjoint = frozen-current indicator, λ = v/I | rel. 1e-10 |
| Adjoint vs central FD (7 groups, best of δ ∈ {1e-3, 1e-4, 1e-5}) | ≤ 1e-6 relative |
| Frozen-current indicator vs exact derivative (32 groups) | max relative error 11.4 %; source-side groups under-estimated by 10.7 % on average (debiasing), drain-side within 1 %; Spearman rank correlation 0.976 |
| Adjoint on a forward-difference device Jacobian (δ = 1e-5 V), evaluation noise 0 / 1e-9 / 1e-7 relative | max gradient error 1e-6 / 3.4e-5 / 3.5e-3 relative |

The synthetic network quantifies mechanisms; its numbers are not transferable to the PSP device. 58 small nonlinear
solves were run, all inside the unit tests.

## 4. Verdict

| Question | Verdict |
|---|---|
| Exact discrete adjoint for fixed-mesh BEOL parameters (per-layer sheet resistance, per-region scale, per-via-group conductance) | FEASIBLE without changing the solver: a post-processing module that takes the converged v, re-evaluates the FD stamps once and solves J^T λ = e_D. Requires exposing v and the device list (both already available on `FullOperator` / `problem`). Implementation and a real-device check need a directive (new real-device evaluations are not authorised in SA-013). |
| Accuracy limit | Set by the FD Jacobian of the PSP stamps and the evaluation tolerance (synthetic: 3.5e-3 relative at 1e-7 noise). A real-device central-FD check on 1–2 parameters would be required before use. |
| Shape derivatives (widths, boundaries, via positions) | NOT AVAILABLE: re-meshing changes the discrete topology; no mesh/shape derivative exists. Shape decisions stay with the allocation rules (WP3) and explicit re-solves. |
| Frozen-current indicator | Usable for screening/ranking (synthetic Spearman 0.976) but biased low on source-side metal by about the debiasing ratio; it must stay labelled as an indicator. |
| Coupled ngspice backend adjoint | NOT FEASIBLE without ngspice-internal sensitivity analysis; not proposed. |
