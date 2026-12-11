"""SA-013 WP4 (optional synthetic reference): exact discrete adjoint of a fixed-current nonlinear network.

Model (synthetic, NOT PSP): passive conductance network K(theta) (multilayer.sensitivity.Network groups) plus N
nonlinear two-terminal channel elements between a drain-side pin and a source-side pin, gate at a fixed external
potential VG (body ignored):
    i_k = beta_k [ (VG - v_s - VT) v_ds - v_ds^2 / 2 ] (1 + lam v_ds),   v_ds = v_d - v_s     (linear region)
The source-side pin potential enters v_gs, so metal drops de-bias the channel (the effect the frozen-current
indicator ignores). Fixed-current control: current I injected at the external drain node, the external source node is
the gauge (0 V). R_ON = v_D / I.

Residual F(v, theta) = K(theta) v + i_dev(v) - I e_D = 0 on the unknown nodes. At the root, for any passive parameter
theta_k with K = sum_k s_k G_k:
    J^T lam = e_D,   dR/d ln s_k = -lam^T G_k v / I,   dR/d ln rho_k = +lam^T G_k v / I
while the frozen-current indicator is P_k / I^2 = v^T G_k v / I^2 (exact only when the network is linear: lam = v / I).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from .sensitivity import Network

NONLINEAR_SOLVES = [0]


@dataclass
class Device:
    d: int
    s: int
    beta: float
    vt: float = 0.45
    lam: float = 0.1


def device_iv(dev, vd, vs, vg):
    """-> (i, di/dvd, di/dvs); i flows from the drain pin to the source pin through the channel."""
    vds = vd - vs; vov = vg - vs - dev.vt
    core = vov * vds - 0.5 * vds * vds
    f = 1.0 + dev.lam * vds
    i = dev.beta * core * f
    dcore_dvd = vov - vds; dcore_dvs = -vds - (vov - vds)        # d/dvs: d(vov)/dvs = -1, d(vds)/dvs = -1
    di_dvd = dev.beta * (dcore_dvd * f + core * dev.lam)
    di_dvs = dev.beta * (dcore_dvs * f - core * dev.lam)
    return i, di_dvd, di_dvs


@dataclass
class Problem:
    net: Network
    devices: list
    d_ext: int
    s_ext: int
    vg: float


@dataclass
class Root:
    v: np.ndarray
    R: float
    I: float
    iterations: int
    residual_relative: float
    J: sp.csc_matrix
    unk: np.ndarray


def _device_terms(prob, v):
    n = prob.net.n
    inj = np.zeros(n); rows, cols, vals = [], [], []
    for dev in prob.devices:
        i, a, b = device_iv(dev, v[dev.d], v[dev.s], prob.vg)
        inj[dev.d] += i; inj[dev.s] -= i
        rows += [dev.d, dev.d, dev.s, dev.s]; cols += [dev.d, dev.s, dev.d, dev.s]; vals += [a, b, -a, -b]
    return inj, sp.coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr()


def solve(prob, I, scales=None, v0=None, tol=1e-13, max_iter=60, jac='analytic', fd_delta=1e-5, eval_noise=0.0, seed=0):
    """Damped Newton at fixed current. jac='analytic' or 'fd' (forward-difference device stamps with optional relative
    evaluation noise, mimicking the production isolated-PSP evaluation). The root itself always satisfies KCL with the
    exact device law; the Jacobian choice only changes the iteration path and the returned J."""
    NONLINEAR_SOLVES[0] += 1
    K = prob.net.matrix(scales)
    n = prob.net.n
    unk = np.array([k for k in range(n) if k != prob.s_ext])
    b = np.zeros(n); b[prob.d_ext] = I
    v = np.zeros(n) if v0 is None else v0.copy()
    if v0 is None:                                             # linear start: devices as small-signal conductances at v = 0
        _, Jd = _device_terms(prob, v)
        v[unk] = spla.spsolve((K + Jd)[unk][:, unk].tocsc(), b[unk])
    rng = np.random.default_rng(seed)
    for it in range(max_iter):
        inj, Jd = _device_terms(prob, v)
        F = (K @ v + inj - b)[unk]
        if jac == 'fd':
            Jd = _fd_stamps(prob, v, fd_delta, eval_noise, rng)
        J = (K + Jd)[unk][:, unk].tocsc()
        res = float(np.max(np.abs(F))) / abs(I)
        if res < tol:
            return Root(v, v[prob.d_ext] / I, I, it, res, J, unk)
        dv = spla.spsolve(J, -F)
        step = float(np.max(np.abs(dv)))
        if step > 0.1:
            dv *= 0.1 / step
        v[unk] += dv
    raise RuntimeError(f'synthetic Newton did not converge (residual {res:.3e})')


def _fd_stamps(prob, v, delta, noise, rng):
    n = prob.net.n
    rows, cols, vals = [], [], []
    for dev in prob.devices:
        ev = lambda vd, vs: device_iv(dev, vd, vs, prob.vg)[0] * (1.0 + noise * rng.standard_normal())
        i0 = ev(v[dev.d], v[dev.s])
        a = (ev(v[dev.d] + delta, v[dev.s]) - i0) / delta
        b = (ev(v[dev.d], v[dev.s] + delta) - i0) / delta
        rows += [dev.d, dev.d, dev.s, dev.s]; cols += [dev.d, dev.s, dev.d, dev.s]; vals += [a, b, -a, -b]
    return sp.coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr()


def adjoint(prob, root, scales=None, J=None):
    """-> dict(dR_dln_rho per group, frozen-current indicator P_k/I^2 per group, lam)."""
    J = root.J if J is None else J
    e = np.zeros(len(root.unk)); e[list(root.unk).index(prob.d_ext)] = 1.0
    lam_u = spla.splu(J.tocsc()).solve(e, trans='T')
    lam = np.zeros(prob.net.n); lam[root.unk] = lam_u
    out_adj, out_frz = [], []
    for k, g in enumerate(prob.net.groups):
        s = 1.0 if scales is None else float(scales[k])
        Gv = np.zeros(prob.net.n); np.add.at(Gv, g.rows, s * g.vals * root.v[g.cols])
        out_adj.append(float(lam @ Gv) / root.I)
        out_frz.append(float(root.v @ Gv) / root.I ** 2)
    return dict(dR_dln_rho=np.array(out_adj), frozen_current=np.array(out_frz), lam=lam)


def finite_difference(prob, I, k, delta, root=None):
    """Central difference of R in ln rho_k (scale of group k = exp(-x))."""
    n = len(prob.net.groups)
    sc = lambda x: np.array([np.exp(-x) if j == k else 1.0 for j in range(n)])
    v0 = None if root is None else root.v
    rp = solve(prob, I, sc(+delta), v0=v0).R; rm = solve(prob, I, sc(-delta), v0=v0).R
    return (rp - rm) / (2 * delta)


def power_switch(n_dev=8, r_rail=0.08, r_via=0.6, r_strap=0.15, beta=0.066, vg=1.2, seed=0, linear=False):
    """Synthetic single-row power switch: drain and source rails (rail segments per net = group 'rail_D' / 'rail_S'),
    one via group per device and net ('via_D_k', 'via_S_k'), one strap per device and net, N channel elements.
    Node layout: rails D_k, S_k; pins pd_k, ps_k; external drain = rail D_0 end, external source = rail S_{n-1} end
    (opposite corners: maximal debiasing spread). linear=True replaces the channels by fixed resistors (check case)."""
    rng = np.random.default_rng(seed)
    idx = {}
    def node(name):
        idx.setdefault(name, len(idx)); return idx[name]
    for k in range(n_dev):
        for nm in (f'D{k}', f'S{k}', f'pd{k}', f'ps{k}', f'md{k}', f'ms{k}'):
            node(nm)
    net = Network(len(idx))
    for k in range(n_dev - 1):
        net.add_resistor(idx[f'D{k}'], idx[f'D{k+1}'], r_rail, name=f'rail_D_{k}', layer='rail_D')
        net.add_resistor(idx[f'S{k}'], idx[f'S{k+1}'], r_rail, name=f'rail_S_{k}', layer='rail_S')
    for k in range(n_dev):
        jit = 1.0 + 0.3 * rng.uniform(-1, 1)
        net.add_resistor(idx[f'D{k}'], idx[f'md{k}'], r_via * jit, name=f'via_D_{k}', kind='via', layer='via')
        net.add_resistor(idx[f'S{k}'], idx[f'ms{k}'], r_via / jit, name=f'via_S_{k}', kind='via', layer='via')
        net.add_resistor(idx[f'md{k}'], idx[f'pd{k}'], r_strap, name=f'strap_D_{k}', layer='strap')
        net.add_resistor(idx[f'ms{k}'], idx[f'ps{k}'], r_strap, name=f'strap_S_{k}', layer='strap')
    devs = []
    for k in range(n_dev):
        if linear:
            net.add_resistor(idx[f"pd{k}"], idx[f"ps{k}"], 20.0, name=f"chan_{k}", layer="channel")
        else:
            devs.append(Device(idx[f'pd{k}'], idx[f'ps{k}'], beta))
    return Problem(net, devs, idx['D0'], idx[f'S{n_dev - 1}'], vg)
