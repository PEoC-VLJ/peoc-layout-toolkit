"""SA-013 final adjoint verification (decision docs/directives/SA-013_pilot_assessment_and_wp6_authorisation.md s.4).

    python tools/sa013/pilot_adjoint_verify.py

Purpose of the two corrective attempts (recorded in the ledger before they run): re-solve the O25 corrected reference at
30 mA on the identical fine mesh with Metal1 sheet resistance scaled by exp(+0.05) and exp(-0.05), this time with the
perturbation applied consistently to the solver operator, the post-solve audit and the field object
(klayout_power_switch_extractor.multilayer.perturbation.perturbed_sheet; synthetic tests tests/test_sa013_perturbation.py),
and with the perturbed states retained, so that the perturbed nonlinear residual, actual drain current, recovered KCL,
passive power with perturbed conductances, four-terminal energy conservation are verified under the production criteria.
Charged: attempt 1 -> 'adjoint' (3rd of 3), attempt 2 -> 'diagnostic' (1 of 1); cumulative 41 of 41. Nothing else is charged:
prepare (mesh/assembly) and isolated PSP stamp evaluations are not operating-point solves (same practice as the pilot).
Unchanged: geometry (O25 REF GDS), mesh settings (h 0.075, contacts), perturbation parameterisation (ln rho_Metal1 +/-0.05),
official PSP runtime, solver tolerances (production defaults). The original pilot records (adjoint.json, ledger events) are
not modified. Output docs/SA-013/pilot/adjoint_verification.json; states in validation/sa013/pilot/fields/.
"""
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.append(str(Path(__file__).parent))
import pilot_run as PR  # noqa: E402
from klayout_power_switch_extractor.multilayer.perturbation import perturbed_sheet  # noqa: E402
from klayout_power_switch_extractor.resistance.partitioned_newton import IsolatedPspEvaluator  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_coupled import _passive_power  # noqa: E402

DELTA = 0.05
I = 0.030
OUT = PR.EVID / 'adjoint_verification.json'
CRIT = dict(kcl_and_power_rel_tol=1e-6, newton_res_rel=1e-8, newton_step_v=1e-7, setpoint_rel=1e-6,
            adjoint_vs_fd_rel=0.01, source='production defaults (mos_coupled rel_tol 1e-6; partitioned_newton tol_rel 1e-8, tol_v 1e-7); '
            'pilot target <= 1 % with absolute floor')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def stamps(x, v, tag, fd):
    devs = x.problem.fingers
    rows = x.problem.reduction.port_index
    pd = np.array([rows[f.pins['D']] for f in devs]); ps = np.array([rows[f.pins['S']] for f in devs])
    pe = IsolatedPspEvaluator(x.runtime, devs, corner=x.setup.corner, temperature_c=x.setup.temperature_c,
                              workdir=PR.WORK / 'adjoint_verify' / tag, delta_v=1e-5)
    ev, _ = pe.evaluate(v[pd], v[ps], 1.2, 0.0, fd=fd, tag=tag)
    return pd, ps, ev


def residual(x, K, v, tag):
    """F(v) = K v + i_dev(v) - i_ext on the unknown set (external S = gauge), from a fresh isolated PSP evaluation."""
    red = x.problem.reduction; rows = red.port_index; ext = x.problem.external
    pd, ps, ev = stamps(x, v, tag, fd=False)
    iD = np.array([ev[k]['D'] for k in range(len(pd))]); iS = np.array([ev[k]['S'] for k in range(len(pd))])
    inj = np.zeros(K.shape[0]); np.add.at(inj, pd, iD); np.add.at(inj, ps, iS)
    b = np.zeros(K.shape[0]); b[rows[ext['D']]] = I
    unk = red.active.copy(); unk[rows[ext['S']]] = False
    F = (K @ v + inj - b)[unk]
    return dict(residual_max_abs_a=float(np.max(np.abs(F))), residual_relative=float(np.max(np.abs(F))) / I,
                drain_current_from_operator_a=float((K @ v)[rows[ext['D']]] + inj[rows[ext['D']]]),
                note='fresh isolated PSP evaluation (no FD copies) at the retained/converged pin voltages')


def audit(x, K, v, p_ext=None):
    """Passive power with the CURRENT block sheet resistances, quadratic form with K, recovered interior KCL."""
    layers, vias = _passive_power(x.problem, v)
    q = float(v @ (K @ v))
    red = x.problem.reduction
    res = K @ v
    return dict(P_metal_by_layer_w=layers, P_vias_w=vias, P_passive_w=sum(layers.values()) + vias, P_quadratic_w=q,
                passive_vs_quadratic_relative=abs(sum(layers.values()) + vias - q) / q,
                recovered_interior_kcl_max_abs_a=float(np.max(np.abs(res[red.interior]))) if len(red.interior) else 0.0)


def main():
    import psutil
    L = PR.PilotLedger.open()
    rem = dict(adjoint=L.remaining('adjoint'), diagnostic=L.remaining('diagnostic'),
               total=L.data['caps']['operating_points_total'] - L.data['operating_points_total'],
               campaign_wall_s=L.data['caps']['campaign_wall_s'] - L.data['campaign_wall_s'])
    pre = dict(remaining=rem, available_memory_bytes=psutil.virtual_memory().available, free_disk_bytes=shutil.disk_usage(ROOT).free)
    print('preflight', pre, flush=True)
    if rem['adjoint'] < 1 or rem['diagnostic'] < 1 or rem['total'] < 2 or rem['campaign_wall_s'] < 600:
        raise SystemExit(f'allocations not available: {rem}')
    if pre['available_memory_bytes'] < PR.MIN_MEM or pre['free_disk_bytes'] < PR.MIN_DISK:
        raise SystemExit('memory/disk reserve not available')
    out = dict(schema='peoc.sa013.adjoint_verification/1', decision='docs/directives/SA-013_pilot_assessment_and_wp6_authorisation.md s.4',
               purpose=__doc__.strip().split('\n\n')[1], criteria=CRIT, preflight=pre,
               original_records=dict(adjoint_json_sha256=sha(PR.EVID / 'adjoint.json'), ledger_note='original 39 events unchanged'))
    # --- extraction object for the reference (identical GDS + settings as the fine reference record)
    ref_rec = json.loads((PR.EVID / 'records/fine/O25_taper_REF.json').read_text())
    from klayout_power_switch_extractor.optimisation.evaluate import EvalSettings
    s = EvalSettings(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in ref_rec['settings'].items()})
    c = PR.cands()['O25_taper']['candidates']['REF']
    gds = ROOT / c['gds']; assert sha(gds) == c['gds_sha256'] == ref_rec['gds_sha256']
    ev = PR.evaluator('O25_taper', s)
    t0 = time.time()
    x = ev._extraction(gds, 'adjoint_verify', s)
    prep = x.prepare()
    assert prep['status'] == 'PREPARED', prep
    out['prepare'] = dict(wall_s=time.time() - t0, triangles=prep['numerics']['triangles'], record_triangles=ref_rec['mesh']['triangles'],
                          same_mesh=prep['numerics']['triangles'] == ref_rec['mesh']['triangles'], fingerprints_equal=ev.fp == ref_rec['fingerprints'])
    assert out['prepare']['same_mesh'] and out['prepare']['fingerprints_equal'], out['prepare']
    assert x.problem.system is x.system, "problem.system and FieldSolution system differ"
    sysm = x.problem.system
    K0 = x.problem.reduction.matrix.tocsr()
    # --- reference reconstruction from the retained state (no solve)
    st = np.load(PR.FIELDS / 'O25_taper_REF_30mA.state.npz')
    v0 = np.nan_to_num(st['v'])
    assert len(v0) == K0.shape[0]
    adj0 = json.loads((PR.EVID / 'adjoint.json').read_text())
    a0 = audit(x, K0, v0)
    r0 = residual(x, K0, v0, 'ref')
    p_ext0 = ref_rec['points'][0]['P_all_terminals_w']
    out['reference_from_retained_state'] = dict(state=str((PR.FIELDS / 'O25_taper_REF_30mA.state.npz').relative_to(ROOT)).replace('\\', '/'),
                                                state_sha256=sha(PR.FIELDS / 'O25_taper_REF_30mA.state.npz'), audit=a0, residual=r0,
                                                P_terminals_record_w=p_ext0,
                                                energy_balance_relative=abs(p_ext0 - (a0['P_passive_w'] + ref_rec['points'][0]['P_devices_w'])) / p_ext0,
                                                R_record_ohm=ref_rec['points'][0]['R_DS_on_ohm'])
    # adjoint-system residual re-derived at the retained reference state (fresh FD stamps)
    red = x.problem.reduction; rows = red.port_index; ext = x.problem.external
    pd, ps, evs = stamps(x, v0, 'ref_fd', fd=True)
    dD = np.array([evs[k]['dD'] for k in range(len(pd))]); dS = np.array([evs[k]['dS'] for k in range(len(pd))])
    unk = np.where(red.active & (np.arange(K0.shape[0]) != rows[ext['S']]))[0]
    pos = -np.ones(K0.shape[0], np.int64); pos[unk] = np.arange(len(unk))
    rr = np.concatenate([pd, pd, ps, ps]); cc = np.concatenate([pd, ps, pd, ps]); vv = np.concatenate([dD[:, 0], dD[:, 1], dS[:, 0], dS[:, 1]])
    keep = (pos[rr] >= 0) & (pos[cc] >= 0)
    J = (K0[unk][:, unk] + sp.coo_matrix((vv[keep], (pos[rr[keep]], pos[cc[keep]])), shape=(len(unk), len(unk)))).tocsc()
    e = np.zeros(len(unk)); e[pos[rows[ext['D']]]] = 1.0
    lam = spla.splu(J, permc_spec='COLAMD').solve(e, trans='T')
    lam_full = np.zeros(K0.shape[0]); lam_full[unk] = lam
    from klayout_power_switch_extractor.multilayer.perturbation import layer_matrix
    G1, _ = layer_matrix(sysm, '8/0')
    adj = float(lam_full @ (G1 @ v0)) / I
    out['adjoint_rederived'] = dict(adjoint_residual_max_abs=float(np.max(np.abs(J.T @ lam - e))), dR_dln_rho_ohm=adj,
                                    pilot_value_ohm=adj0['sensitivities']['Metal1']['adjoint_dR_dln_rho_ohm'],
                                    relative_difference_to_pilot=abs(adj - adj0['sensitivities']['Metal1']['adjoint_dR_dln_rho_ohm']) / abs(adj),
                                    frozen_ohm=float(v0 @ (G1 @ v0)) / I ** 2,
                                    sign_convention='dK/dln rho = -G_Metal1; dR/dln rho = lam^T G v / I')
    print('reference', r0['residual_relative'], a0['passive_vs_quadratic_relative'], out['adjoint_rederived']['dR_dln_rho_ohm'], flush=True)
    # --- two corrective attempts
    runs = {}
    for k, (sgn, cat) in enumerate(((+1, 'adjoint'), (-1, 'diagnostic'))):
        label = f'adjoint_verify:O25_taper:REF:Metal1 ln rho {sgn * DELTA:+g} (consistent perturbation, corrective attempt {k + 1}/2)'
        L = PR.PilotLedger.open()
        idx = L.charge(cat, 1, label, purpose='corrective verification of the pilot FD point (s.4); original failed record preserved',
                       perturbation=dict(parameter='ln rho Metal1', value=sgn * DELTA), preflight=dict(
                           available_memory_bytes=psutil.virtual_memory().available, free_disk_bytes=shutil.disk_usage(ROOT).free))
        t = time.time(); stat = 'EVALUATION_FAILED'; row = {}
        try:
            with perturbed_sheet(x.problem, sysm, '8/0', math.exp(sgn * DELTA)) as info:
                K = info['operator']
                p = x.solve_fixed_current(I, 1.2, 0.0, keep_fields=True, check_reachable=False, label=f'verify_{"p" if sgn > 0 else "m"}')
                stat = p.get('status')
                fs = p.get('_field')
                v = np.nan_to_num(np.array(fs.v, float)) if fs is not None else None
                row = dict(status=stat, R_ohm=p.get('R_DS_on_ohm'), current_setpoint=p.get('current_setpoint'),
                           kcl=p.get('kcl'), power=p.get('power'), diagnostics=p.get('diagnostics'),
                           newton=PR.newton_summary(p), operator_check_max_abs=info['check'])
                if v is not None:
                    row['energy_check_field'] = fs.energy_check()
                    row['audit_with_perturbed_conductances'] = audit(x, K, v)
                    row['perturbed_nonlinear_residual'] = residual(x, K, v, f'res_{"p" if sgn > 0 else "m"}')
                    stem = f'O25_taper_REF_30mA_M1{"p" if sgn > 0 else "m"}005'
                    head = fs.export_raw_npz(PR.FIELDS / f'{stem}.raw.npz')
                    np.savez_compressed(PR.FIELDS / f'{stem}.state.npz', v=fs.v)
                    row['retained'] = {f: sha(PR.FIELDS / f) for f in (f'{stem}.raw.npz', f'{stem}.state.npz')}
                    row['vias_total'] = len(head.get('vias', []))
                p.pop('_field', None)
        except Exception as exc:
            row = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}')
        wall = time.time() - t
        PR.PilotLedger.open().complete(idx, status=row.get('status'), wall_s=wall, R_ohm=row.get('R_ohm'),
                                       newton_iterations=(row.get('newton') or {}).get('iterations'))
        row['wall_s'] = wall; row['ledger_event'] = idx
        runs['plus' if sgn > 0 else 'minus'] = row
        print(label, row.get('status'), row.get('R_ohm'), f'{wall:.0f}s', flush=True)
    out['runs'] = runs
    # --- verdict
    checks = {}
    for k, r in runs.items():
        sp_ = r.get('current_setpoint') or {}
        nw = r.get('newton') or {}
        ad = r.get('audit_with_perturbed_conductances') or {}
        pw = r.get('power') or {}
        kc = r.get('kcl') or {}
        checks[k] = dict(
            production_status_OK=r.get('status') == 'OK',
            newton_converged=(nw.get('final_residual_relative') or 1) < CRIT['newton_res_rel'],
            perturbed_residual_relative=(r.get('perturbed_nonlinear_residual') or {}).get('residual_relative'),
            drain_current_a=sp_.get('achieved_a'), setpoint_ok=(sp_.get('relative_error') or 1) < CRIT['setpoint_rel'],
            recovered_kcl_relative=kc.get('max_relative'), kcl_ok=(kc.get('max_relative') or 1) <= CRIT['kcl_and_power_rel_tol'],
            power_balance_relative=pw.get('balance_relative'), energy_ok=(pw.get('balance_relative') or 1) <= CRIT['kcl_and_power_rel_tol'],
            passive_vs_quadratic_relative=ad.get('passive_vs_quadratic_relative'))
        checks[k]['all_ok'] = all(checks[k][q] for q in ('production_status_OK', 'newton_converged', 'setpoint_ok', 'kcl_ok', 'energy_ok'))
    out['checks'] = checks
    if all(c['all_ok'] for c in checks.values()):
        Rp, Rm = runs['plus']['R_ohm'], runs['minus']['R_ohm']
        fd = (Rp - Rm) / (2 * DELTA)
        floor = adj0['finite_difference']['absolute_floor_ohm']
        out['comparison'] = dict(R_plus_ohm=Rp, R_minus_ohm=Rm, R_reference_ohm=ref_rec['points'][0]['R_DS_on_ohm'],
                                 fd_dR_dln_rho_ohm=fd, fd_formula='(R(+0.05) - R(-0.05)) / 0.1', adjoint_ohm=adj,
                                 frozen_ohm=out['adjoint_rederived']['frozen_ohm'],
                                 relative_discrepancy=abs(adj - fd) / abs(fd), absolute_discrepancy_ohm=abs(adj - fd), absolute_floor_ohm=floor,
                                 signs_agree=bool(np.sign(adj) == np.sign(fd)),
                                 vs_pilot_recovered=dict(R_plus=adj0['finite_difference']['runs']['plus'].get('R_recovered_ohm'),
                                                         R_minus=adj0['finite_difference']['runs']['minus'].get('R_recovered_ohm')))
        ok = abs(adj - fd) <= CRIT['adjoint_vs_fd_rel'] * abs(fd) and abs(fd) > floor
        out['verdict'] = 'VERIFIED' if ok else 'NOT_VERIFIED'
    else:
        out['verdict'] = 'PROVISIONAL (verification incomplete: a production check failed)'
    out['status_statement'] = ('VERIFIED: local numerically approximated nonlinear derivative of R_DS(on) w.r.t. ln(Metal1 sheet resistance) '
                               'at the O25 corrected reference, 30 mA; single perturbation bracket; not a geometric shape derivative.'
                               if out['verdict'] == 'VERIFIED' else 'PROVISIONAL')
    out['limitations'] = ['single central-difference bracket (+/-0.05): O(delta^2) truncation not separated',
                          'numerical (FD) PSP stamps in the adjoint Jacobian', 'one parameter, one operating point, one layout',
                          'not a geometric shape derivative']
    L = PR.PilotLedger.open()
    out['ledger_after'] = dict(totals=L.data['totals'], operating_points_total=L.data['operating_points_total'],
                               campaign_wall_h=L.data['campaign_wall_s'] / 3600)
    OUT.write_text(json.dumps(out, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    shutil.rmtree(PR.WORK / 'adjoint_verify', ignore_errors=True)
    print('verdict', out['verdict'], out.get('comparison', {}).get('relative_discrepancy'), flush=True)


if __name__ == '__main__':
    main()
