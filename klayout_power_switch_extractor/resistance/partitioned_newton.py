"""Partitioned Newton solution of the distributed MOSFET (SA-005, WP4 option B with the REFERENCE model).

Why (Test F measurements, docs/SA-005/REPORT.md)
    The coupled ngspice netlist (official PSP + passive multiport) does not scale past NG200:
    ngspice's default Sparse 1.3 Markowitz reordering took 58.6 s of a 71.6 s DC analysis for
    72726 equations (NG200), KLU did not finish within 10 min on the same circuit, and the
    dense SA-003 multiport needs 9.8 GB before ngspice starts.

What
    The passive part is NOT exported to SPICE. The unknowns are the potentials of the ORIGINAL
    assembled FEM operator K (all active rows; nothing reduced, nothing dropped). Each PSP
    segment instance is evaluated by the pinned ngspice + unmodified PSP (official wrapper
    sg13_lv_nmos, same instance line as the coupled backend) as an ISOLATED, voltage-driven
    instance at the current iterate's local terminal voltages. Newton's method on
        F(v) = K v + i_dev(v) - i_ext = 0
    uses the Jacobian J = K + sum_k S_k, where S_k is the 2x2 (D, S pin) conductance stamp of
    device k from forward differences of the same PSP evaluations (step delta_v). Gate and
    body are ideal external bias nodes (fixed potentials), as in the coupled backend.

    The Jacobian only affects the iteration path; the converged point satisfies KCL with the
    PSP currents evaluated AT that point (checked with the shared SA-003 verification:
    node KCL, terminal-current sum, power balance). Device evaluation tolerance: ngspice
    reltol 1e-7 on the isolated instances (reltol <= 1e-8 makes ngspice fall back to
    gmin/source stepping on isolated PSP instances: 2171 iterations for 2800 devices; see
    report). This is a model-evaluation tolerance, not a conservation tolerance.

    This is an ACCELERATED backend and is compared with the coupled ngspice reference in
    Test C. It is not a surrogate: every current is a PSP evaluation.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import math
import os
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import scipy.sparse.linalg as spla

EVAL_OPTIONS = dict(reltol=1e-7, abstol=1e-15, vntol=1e-12)


class FullOperator:
    """Stand-in for a reduction: the original matrix with named port rows (no elimination).
    recover() returns the Newton solution itself; port_flow() gives K v at the ports."""
    kind = 'full_operator'

    def __init__(self, matrix, port_rows):
        self.matrix = sp.csr_matrix(matrix)
        self.ports = list(port_rows)
        self.true_ports = list(port_rows)
        self.port_index = dict(port_rows)
        n = self.matrix.shape[0]
        pattern = abs(self.matrix) > 0
        ncomp, labels = csgraph.connected_components(pattern, directed=False)
        comps = {int(labels[r]) for r in port_rows.values()}
        active = np.isin(labels, list(comps))
        is_port = np.zeros(n, bool); is_port[list(port_rows.values())] = True
        self.active = active
        self.interior = np.where(active & ~is_port)[0]
        self.excluded = np.where(~active)[0]
        self.k_red = None
        self._v = None
        self.checks = dict(full_nodes=int(n), retained_ports=len(port_rows), interior_nodes=int(len(self.interior)),
                           excluded_floating_nodes=int(len(self.excluded)), excluded_floating_components=int(ncomp - len(comps)),
                           method='no reduction: Newton on the original FEM operator')

    def set_solution(self, v):
        self._v = np.array(v, dtype=float)

    def recover(self, v_ports):
        r = np.array([self.port_index[p] for p in self.ports])
        if self._v is None or not np.allclose(self._v[r], v_ports, rtol=0, atol=1e-15):
            raise ValueError('FullOperator.recover: port voltages do not match the stored Newton solution')
        v = self._v.copy(); v[self.excluded] = np.nan
        return v

    def port_flow(self, v_ports):
        r = np.array([self.port_index[p] for p in self.ports])
        return (self.matrix @ np.nan_to_num(self.recover(v_ports)))[r]


def _instance_line(f, k, d, g, s, b):
    line = (f'XM{k} {d} {g} {s} {b} {f.model} w={f.w_um:.12g}u l={f.l_um:.12g}u ng={f.ng} m={f.m:.17g}')
    if f.geometry:
        gg = f.geometry
        line += (f' as={gg["AS"] * 1e-12:.17g} ad={gg["AD"] * 1e-12:.17g}'
                 f' ps={gg["PS"] * 1e-6:.17g} pd={gg["PD"] * 1e-6:.17g}')
    return line


class IsolatedPspEvaluator:
    """Evaluates PSP instances at given (V_D, V_S) with fixed V_G, V_B; optional forward-difference
    copies (+delta on D, +delta on S). Chunks run as parallel ngspice processes."""

    def __init__(self, runtime, devices, *, corner, temperature_c, workdir, options=None, chunks=None, delta_v=1e-5, timeout_s=1800):
        self.runtime, self.devices = runtime, devices
        self.corner, self.temperature_c = corner, temperature_c
        self.workdir = Path(workdir); self.workdir.mkdir(parents=True, exist_ok=True)
        self.options = dict(EVAL_OPTIONS, **(options or {}))
        n = len(devices)
        self.chunks = chunks or max(1, min(12, (os.cpu_count() or 2) // 2, math.ceil(n / 400)))
        self.delta_v = delta_v
        self.timeout_s = timeout_s
        self.calls = 0
        self.wall_s = 0.0

    def _run_chunk(self, idx, vd, vs, vg, vb, fd, tag):
        lines = [f'* PEoC SA-005 isolated PSP evaluation (official wrapper, unmodified PSP)',
                 f'.lib "cornerMOSlv.lib" {self.corner}', f'.temp {self.temperature_c:.12g}',
                 '.options ' + ' '.join(f'{k}={v}' for k, v in self.options.items()),
                 f'VGG g 0 {vg:.17g}', f'VBB b 0 {vb:.17g}']
        for k in idx:
            f = self.devices[k]
            # base copy: own gate/body sense sources (per-device gate/body currents)
            lines += [f'VD{k} d{k} 0 {vd[k]:.17g}', f'VS{k} s{k} 0 {vs[k]:.17g}',
                      f'VG{k} g g{k} 0', f'VB{k} b b{k} 0', _instance_line(f, k, f'd{k}', f'g{k}', f's{k}', f'b{k}')]
            if fd:
                lines += [f'VDa{k} da{k} 0 {vd[k] + self.delta_v:.17g}', f'VSa{k} sa{k} 0 {vs[k]:.17g}',
                          _instance_line(f, f'a{k}', f'da{k}', 'g', f'sa{k}', 'b'),
                          f'VDb{k} db{k} 0 {vd[k]:.17g}', f'VSb{k} sb{k} 0 {vs[k] + self.delta_v:.17g}',
                          _instance_line(f, f'b{k}', f'db{k}', 'g', f'sb{k}', 'b')]
        run = self.runtime.run(lines, self.workdir / f'{tag}_c{idx[0]}', timeout=self.timeout_s,
                               show_opvars=('vth', 'vgt', 'vdss', 'ids'))
        if run['status'] != 'SOLVED':
            raise RuntimeError(f'isolated PSP evaluation failed ({tag}, chunk starting {idx[0]}): {run.get("log_tail", "")[-800:]}')
        raw = run['raw']
        out = {}
        for k in idx:
            r = dict(D=-raw[f'i(vd{k})'], S=-raw[f'i(vs{k})'], G=raw[f'i(vg{k})'], B=raw[f'i(vb{k})'])
            # VG{k} g g{k}: + at g, branch current flows g -> g{k} into the device gate: current into gate = +i
            if fd:
                r['dD'] = ((-raw[f'i(vda{k})']) - r['D']) / self.delta_v, ((-raw[f'i(vdb{k})']) - r['D']) / self.delta_v
                r['dS'] = ((-raw[f'i(vsa{k})']) - r['S']) / self.delta_v, ((-raw[f'i(vsb{k})']) - r['S']) / self.delta_v
            out[k] = r
        printed = {key: val for key, val in run['printed'].items()}
        return out, printed, run['wall_s']

    def evaluate(self, vd, vs, vg, vb, *, fd=True, tag='eval'):
        t0 = time.perf_counter()
        n = len(self.devices)
        parts = np.array_split(np.arange(n), self.chunks)
        parts = [p.tolist() for p in parts if len(p)]
        self.calls += 1
        with ThreadPoolExecutor(max_workers=len(parts)) as ex:
            futs = [ex.submit(self._run_chunk, p, vd, vs, vg, vb, fd, f'{tag}{self.calls:02d}') for p in parts]
            res = [f.result() for f in futs]
        out, printed = {}, {}
        for o, pr, _ in res:
            out.update(o); printed.update(pr)
        self.wall_s += time.perf_counter() - t0
        return out, printed


def solve_partitioned(problem, op: FullOperator, bias, runtime, workdir, *, corner='mos_tt', temperature_c=27.0, current_drive=None,
                      max_iter=30, tol_rel=1e-8, tol_v=1e-7, delta_v=1e-5, chunks=None, timeout_s=1800, v0=None,
                      current_floor_a=1e-9, vgt_min_v=0.2, rel_tol=1e-6):
    """Fixed-voltage (bias['D']) or fixed-current (current_drive['D']) DC point. Returns the same result
    structure as mos_coupled.solve_operating_point (shared _postprocess)."""
    from .mos_coupled import _postprocess
    t_start = time.perf_counter()
    K = op.matrix
    n = K.shape[0]
    current_drive = dict(current_drive or {})
    ext = problem.external                                   # 'D','S','G','B' -> node names
    rows_of = op.port_index
    vg, vb = float(bias['G']), float(bias['B'])
    devs = problem.fingers
    pd_rows = np.array([rows_of[f.pins['D']] for f in devs]); ps_rows = np.array([rows_of[f.pins['S']] for f in devs])
    dirichlet = {rows_of[ext['S']]: float(bias['S'])}
    if 'D' not in current_drive:
        dirichlet[rows_of[ext['D']]] = float(bias['D'])
    active = op.active
    fixed = np.zeros(n, bool); fixed[list(dirichlet)] = True
    unk = np.where(active & ~fixed)[0]
    pos = -np.ones(n, np.int64); pos[unk] = np.arange(len(unk))
    v = np.zeros(n)
    for r, val in dirichlet.items():
        v[r] = val
    inj_ext = np.zeros(n)
    if 'D' in current_drive:
        inj_ext[rows_of[ext['D']]] = float(current_drive['D'])
    ev = IsolatedPspEvaluator(runtime, devs, corner=corner, temperature_c=temperature_c, workdir=Path(workdir) / 'eval',
                              chunks=chunks, delta_v=delta_v, timeout_s=timeout_s)
    Kuu = K[unk][:, unk].tocsc(); Kuf = K[unk][:, np.where(fixed)[0]]
    vfix = v[fixed]
    hist = []
    t_lin = 0.0
    # --- initial guess: linear network with each device replaced by its conductance at the IDEAL bias (all devices at
    #     the external terminal voltages) - in fixed-current mode the ideal bias is VDS = 0.1 V scaled later by Newton.
    if v0 is None:
        vd_ext = float(bias['D']) if 'D' not in current_drive else 0.1
        e0, _ = ev.evaluate(np.full(len(devs), vd_ext), np.zeros(len(devs)), vg, vb, fd=True, tag='init')
        v[:] = 0.0
        for r, val in dirichlet.items():
            v[r] = val
        guess_stamps = e0
    else:
        v[:] = v0; guess_stamps = None
    it = 0
    status = 'NOT_CONVERGED'
    evals = None
    while it <= max_iter:
        if guess_stamps is not None and it == 0:
            # linearised devices around the ideal bias: i ~ i0 + J0 (v - v0)
            vd_k = np.full(len(devs), float(bias['D']) if 'D' not in current_drive else 0.1); vs_k = np.zeros(len(devs))
            evals = guess_stamps
        else:
            vd_k, vs_k = v[pd_rows], v[ps_rows]
            evals, printed = ev.evaluate(vd_k, vs_k, vg, vb, fd=True, tag=f'it{it:02d}_')
        iD = np.array([evals[k]['D'] for k in range(len(devs))]); iS = np.array([evals[k]['S'] for k in range(len(devs))])
        dD = np.array([evals[k]['dD'] for k in range(len(devs))]); dS = np.array([evals[k]['dS'] for k in range(len(devs))])
        # device current into each row (leaving the network), linearised about (vd_k, vs_k)
        inj = np.zeros(n)
        np.add.at(inj, pd_rows, iD); np.add.at(inj, ps_rows, iS)
        F = K @ v + inj - inj_ext
        if guess_stamps is not None and it == 0:
            # residual of the linearised model at v (devices evaluated at the ideal bias)
            dv_lin_D = v[pd_rows] - vd_k; dv_lin_S = v[ps_rows] - vs_k
            corr = np.zeros(n)
            np.add.at(corr, pd_rows, dD[:, 0] * dv_lin_D + dD[:, 1] * dv_lin_S)
            np.add.at(corr, ps_rows, dS[:, 0] * dv_lin_D + dS[:, 1] * dv_lin_S)
            F = F + corr
        i_scale = max(float(np.max(np.abs(iD))) if len(iD) else 0.0, abs(inj_ext).max(), 1e-12)
        res_rel = float(np.max(np.abs(F[unk]))) / i_scale
        # Jacobian stamps (unknown rows/cols only)
        rr, cc, vv = [], [], []
        for prow, (a, b) in ((pd_rows, (dD[:, 0], dD[:, 1])), (ps_rows, (dS[:, 0], dS[:, 1]))):
            rr += [prow, prow]; cc += [pd_rows, ps_rows]; vv += [a, b]
        rr = np.concatenate(rr); cc = np.concatenate(cc); vv = np.concatenate(vv)
        keep = (pos[rr] >= 0) & (pos[cc] >= 0)
        Jd = sp.coo_matrix((vv[keep], (pos[rr[keep]], pos[cc[keep]])), shape=(len(unk), len(unk))).tocsc()
        J = (Kuu + Jd).tocsc()
        t1 = time.perf_counter()
        lu = spla.splu(J, permc_spec='COLAMD')
        dv = lu.solve(-F[unk])
        t_lin += time.perf_counter() - t1
        step = float(np.max(np.abs(dv))) if len(dv) else 0.0
        hist.append(dict(iteration=it, residual_relative=res_rel, max_step_v=step, linearised_start=bool(guess_stamps is not None and it == 0)))
        if not (guess_stamps is not None and it == 0) and res_rel < tol_rel and step < tol_v:
            status = 'CONVERGED'
            break
        lim = 0.2
        if step > lim and not (guess_stamps is not None and it == 0):
            dv *= lim / step
        v[unk] += dv
        it += 1
    if status != 'CONVERGED':
        res = dict(schema='peoc.mos_operating_point/1', status='NOT_CONVERGED', R_DS_on_ohm=None,
                   diagnostics=[f'Partitioned Newton did not converge in {max_iter} iterations'], newton_history=hist,
                   backend='partitioned_newton')
        return res
    # --- final evaluation AT the converged point (no linearisation) for the verification
    vd_k, vs_k = v[pd_rows], v[ps_rows]
    evals, printed = ev.evaluate(vd_k, vs_k, vg, vb, fd=False, tag='final')
    op.set_solution(v)
    raw = {}
    for name, row in rows_of.items():
        raw[f'v({name.lower()})'] = float(v[row])
    for t in ('G', 'B'):
        raw[f'v({ext[t].lower()})'] = vg if t == 'G' else vb
    # external currents INTO the network (ngspice convention: i(vext) = -current into network)
    flow = K @ v
    inj = np.zeros(n)
    np.add.at(inj, pd_rows, [evals[k]['D'] for k in range(len(devs))]); np.add.at(inj, ps_rows, [evals[k]['S'] for k in range(len(devs))])
    for t in ('D', 'S'):
        row = rows_of[ext[t]]
        raw[f'i(vext_{t.lower()})'] = -(float(flow[row]) + float(inj[row]))
    raw['i(vext_g)'] = -sum(evals[k]['G'] for k in range(len(devs)))
    raw['i(vext_b)'] = -sum(evals[k]['B'] for k in range(len(devs)))
    for k in range(len(devs)):
        for t in ('D', 'S', 'G', 'B'):
            raw[f'i(vsense_{k}_{t.lower()})'] = evals[k][t]
    pr = {}
    for key, val in printed.items():
        pr[key] = val
    res = dict(schema='peoc.mos_operating_point/1', bias_external_v=dict(bias), current_drive_a=dict(current_drive), corner=corner,
               temperature_c=temperature_c, spice_options=dict(ev.options), netlist=dict(representation='none: original FEM operator in Python'),
               simulator=dict(status='SOLVED', backend='partitioned_newton', newton='Newton on the original FEM operator with forward-'
                              f'difference PSP Jacobian (delta {delta_v} V); PSP instances evaluated isolated by the pinned ngspice',
                              iterations=it, history=hist, evaluations=ev.calls, evaluation_wall_s=ev.wall_s, chunks=ev.chunks,
                              linear_solve_s=t_lin, opvar_source='ngspice show table (6 significant digits)',
                              evaluation_tolerances=dict(ev.options)))
    out = _postprocess(problem, res, raw, pr, t_start=t_start, timings=dict(device_evaluation=ev.wall_s, linear_solves=t_lin),
                       current_floor_a=current_floor_a, vgt_min_v=vgt_min_v, rel_tol=rel_tol)
    out['circuit_size'] = dict(passive_unknowns=int(len(unk)), passive_nnz=int(K.nnz), device_instances=len(devs),
                               evaluation_instances_per_call=3 * len(devs))
    return out
