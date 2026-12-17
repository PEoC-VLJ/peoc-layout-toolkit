"""SA-013 pilot s.11: bounded real-device adjoint experiment (corrected O25, 30 mA, fine mesh, Metal1 sheet-resistance scale).

Called in-process by pilot_run.phase_fine right after the O25 REF fine evaluation (reuses that converged state: same
extraction object, same mesh, same terminal constraints, same PSP runtime). Steps:
  1. converged 30 mA potentials v from the production solve (field object), operator K = FullOperator.matrix;
  2. one isolated PSP evaluation with forward-difference stamps at the converged pin voltages (the production evaluator,
     delta 1e-5 V; NOT an operating-point solve) -> primal residual F(v) and J = K_uu + device stamps (as partitioned_newton);
  3. adjoint J^T lam = e_D on the same unknown set (external source = gauge; the external drain row carries the matched
     current source, gate/body are ideal external bias nodes, so differentiating the current-root solution is exactly the
     linearised system at fixed I): dR/d ln rho_k = lam^T G_k v / I;
  4. central FD: two independent production re-solves (solve_fixed_current, check_reachable=False) with the Metal1 sheet
     conductance scaled by exp(-/+ delta) on the identical mesh (only the operator is replaced, restored afterwards).
Charged: 2 'adjoint' attempts (the reference solve is the O25 REF fine attempt). The derivative is a numerically
approximated nonlinear adjoint (numerical PSP stamps); it concerns an electrical resistivity scale, not a shape derivative.
"""
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

DELTA = 0.05
I_REF = 0.030


def _groups(x):
    """Sparse group matrices: per sheet layer (by conductor name) and per via cut layer, from the production system."""
    from klayout_power_switch_extractor.multilayer.sensitivity import Network
    system = x.system
    n = len(system.node_ids)
    nets = {}
    for b in system.element_blocks:
        name = x.stack_used.conductor_by_gds(b['layer']).name if x.stack_used.conductor_by_gds(b['layer']) else str(b['layer'])
        nets.setdefault(name, Network(n)).add_sheet(b['xy'], b['tri'], b['map'], b['sheet_rho'], name=f"{b['layer']}:{b['pid']}", layer=name)
    vias = {}
    for i, j, g, rec in system.lumped:
        lay = str(rec.get('cut_layer') or rec.get('layer'))
        vias.setdefault(lay, ([], [], []))
        r, c_, v_ = vias[lay]
        r += [i, i, j, j]; c_ += [i, j, i, j]; v_ += [g, -g, -g, g]
    out = {k: v.matrix() for k, v in nets.items()}
    for k, (r, c_, v_) in vias.items():
        out[f'via:{k}'] = sp.coo_matrix((v_, (r, c_)), shape=(n, n)).tocsr()
    return out


def experiment(ev, captured):
    from klayout_power_switch_extractor.resistance.partitioned_newton import FullOperator, IsolatedPspEvaluator
    t_all = time.time()
    sys_ = __import__('sys'); sys_.path.append(str(Path(__file__).parent))
    import pilot_run as PR
    x = ev.last_x
    c30 = captured[0]
    fs = c30['_field']
    v = np.nan_to_num(np.array(fs.v, float))
    red = x.problem.reduction
    K = red.matrix.tocsr()
    n = K.shape[0]
    prob = x.problem
    rows_of = red.port_index
    ext = prob.external
    devs = prob.fingers
    pd_rows = np.array([rows_of[f.pins['D']] for f in devs]); ps_rows = np.array([rows_of[f.pins['S']] for f in devs])
    d_row, s_row = rows_of[ext['D']], rows_of[ext['S']]
    fixed = np.zeros(n, bool); fixed[s_row] = True
    unk = np.where(red.active & ~fixed)[0]
    pos = -np.ones(n, np.int64); pos[unk] = np.arange(len(unk))
    rec = dict(schema='peoc.sa013.pilot_adjoint/1', organisation='O25_taper', candidate='REF', I_a=I_REF, mesh=dict(rows=int(n), unknowns=int(len(unk)),
               nnz=int(K.nnz), devices=len(devs)), R_reference_ohm=c30.get('R_DS_on_ohm'),
               method='numerically approximated nonlinear adjoint (forward-difference PSP stamps, delta 1e-5 V)')
    # --- 2. stamps at the converged point
    t = time.time()
    pe = IsolatedPspEvaluator(x.runtime, devs, corner=x.setup.corner, temperature_c=x.setup.temperature_c,
                              workdir=PR.WORK / 'adjoint' / 'stamps', delta_v=1e-5)
    evals, _ = pe.evaluate(v[pd_rows], v[ps_rows], 1.2, 0.0, fd=True, tag='adj')
    rec['stamp_evaluation'] = dict(wall_s=time.time() - t, kind='one isolated PSP evaluation with FD copies (not an operating-point solve)',
                                   instances=3 * len(devs))
    iD = np.array([evals[k]['D'] for k in range(len(devs))]); iS = np.array([evals[k]['S'] for k in range(len(devs))])
    dD = np.array([evals[k]['dD'] for k in range(len(devs))]); dS = np.array([evals[k]['dS'] for k in range(len(devs))])
    inj = np.zeros(n); np.add.at(inj, pd_rows, iD); np.add.at(inj, ps_rows, iS)
    b = np.zeros(n); b[d_row] = I_REF
    F = (K @ v + inj - b)[unk]
    rec['primal'] = dict(residual_max_abs_a=float(np.max(np.abs(F))), residual_relative=float(np.max(np.abs(F))) / max(float(np.max(np.abs(iD))), I_REF),
                         current_setpoint=c30.get('current_setpoint'), newton=PR.newton_summary(c30))
    rr, cc, vv = [], [], []
    for prow, (a, b_) in ((pd_rows, (dD[:, 0], dD[:, 1])), (ps_rows, (dS[:, 0], dS[:, 1]))):
        rr += [prow, prow]; cc += [pd_rows, ps_rows]; vv += [a, b_]
    rr = np.concatenate(rr); cc = np.concatenate(cc); vv = np.concatenate(vv)
    keep = (pos[rr] >= 0) & (pos[cc] >= 0)
    Jd = sp.coo_matrix((vv[keep], (pos[rr[keep]], pos[cc[keep]])), shape=(len(unk), len(unk))).tocsc()
    J = (K[unk][:, unk] + Jd).tocsc()
    # --- 3. adjoint
    t = time.time()
    lu = spla.splu(J, permc_spec='COLAMD')
    e = np.zeros(len(unk)); e[pos[d_row]] = 1.0
    lam_u = lu.solve(e, trans='T')
    rec['adjoint_solve'] = dict(wall_s=time.time() - t, residual_max_abs=float(np.max(np.abs(J.T @ lam_u - e))),
                                lambda_D_ohm=float(lam_u[pos[d_row]]),
                                note='lam_D = dV_D/dI (small-signal); R_ON = V_D/I')
    lam = np.zeros(n); lam[unk] = lam_u
    groups = _groups(x)
    sens = {}
    for k, Gk in groups.items():
        Gv = Gk @ v
        sens[k] = dict(adjoint_dR_dln_rho_ohm=float(lam @ Gv) / I_REF, frozen_current_P_over_I2_ohm=float(v @ Gv) / I_REF ** 2)
    rec['sensitivities'] = sens
    rec['operator_check'] = dict(max_abs_K_minus_sum_groups=float(abs(K - sum(groups.values())).max()), max_abs_K=float(abs(K).max()))
    # --- 4. central FD on Metal1
    G1 = groups['Metal1']
    port_rows = dict(red.port_index)
    fd = {}
    saved = x.problem.reduction
    try:
        for sgn in (+1, -1):
            L = PR.PilotLedger.open()
            idx = L.charge('adjoint', 1, f'adjoint:O25_taper:REF:Metal1 ln rho {sgn * DELTA:+g}', perturbation=dict(parameter='ln rho Metal1', value=sgn * DELTA))
            t = time.time()
            x.problem.reduction = FullOperator(K + (np.exp(-sgn * DELTA) - 1.0) * G1, port_rows)
            try:
                p = x.solve_fixed_current(I_REF, 1.2, 0.0, keep_fields=False, check_reachable=False, label=f'adj_{"p" if sgn > 0 else "m"}')
                st = p.get('status')
            except Exception as exc:
                p, st = dict(error=repr(exc)), 'EVALUATION_FAILED'
            wall = time.time() - t
            PR.PilotLedger.open().complete(idx, status=st, wall_s=wall, R_ohm=p.get('R_DS_on_ohm'),
                                           newton_iterations=PR.newton_summary(p).get('iterations'))
            fd['plus' if sgn > 0 else 'minus'] = dict(status=st, R_ohm=p.get('R_DS_on_ohm'), wall_s=wall, newton=PR.newton_summary(p),
                                                      current_setpoint=p.get('current_setpoint'), error=p.get('error'))
            p.pop('_field', None)
    finally:
        x.problem.reduction = saved
    ok = all(fd[k]['status'] == 'OK' for k in fd)
    res = dict(delta=DELTA, runs=fd)
    if ok:
        dfd = (fd['plus']['R_ohm'] - fd['minus']['R_ohm']) / (2 * DELTA)
        adj = sens['Metal1']['adjoint_dR_dln_rho_ohm']; frz = sens['Metal1']['frozen_current_P_over_I2_ohm']
        steps = [r['newton']['final_step_v'] or 0.0 for r in fd.values()] + [rec['primal']['newton']['final_step_v'] or 0.0]
        res_R = max(steps) / I_REF                          # resistance resolution of one solve from the last Newton step
        floor = 2 * res_R / (2 * DELTA)                     # FD derivative resolution
        res.update(fd_dR_dln_rho_ohm=dfd, adjoint_dR_dln_rho_ohm=adj, frozen_current_ohm=frz,
                   relative_discrepancy_adjoint_vs_fd=abs(adj - dfd) / abs(dfd), absolute_discrepancy_ohm=abs(adj - dfd),
                   frozen_vs_fd_relative=(frz - dfd) / dfd, signs_agree=bool(np.sign(adj) == np.sign(dfd) == np.sign(frz)),
                   delta_R_plus_minus_ohm=fd['plus']['R_ohm'] - fd['minus']['R_ohm'],
                   resistance_resolution_per_solve_ohm=res_R, fd_derivative_resolution_ohm=floor, absolute_floor_ohm=max(10 * floor, 1e-5),
                   target='relative discrepancy <= 1% for a well-resolved derivative (|dR| > absolute floor)',
                   well_resolved=abs(dfd) > max(10 * floor, 1e-5),
                   verdict=('PASS' if abs(adj - dfd) <= 0.01 * abs(dfd) and abs(dfd) > max(10 * floor, 1e-5) else 'FAIL'),
                   truncation_note='single central difference (O(delta^2) truncation not separated); local verification only')
    rec['finite_difference'] = res
    rec['wall_s_total'] = time.time() - t_all
    np.savez_compressed(PR.FIELDS / 'O25_taper_REF_30mA.adjoint.npz', lam=lam, unknown_rows=unk.astype(np.int32))
    import json
    (PR.EVID / 'adjoint.json').write_text(json.dumps(rec, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    print('adjoint', {k: res.get(k) for k in ('fd_dR_dln_rho_ohm', 'adjoint_dR_dln_rho_ohm', 'frozen_current_ohm', 'relative_discrepancy_adjoint_vs_fd', 'verdict')}, flush=True)
    return dict(adjoint='docs/SA-013/pilot/adjoint.json', verdict=res.get('verdict'))
