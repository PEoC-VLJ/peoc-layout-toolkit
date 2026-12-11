"""SA-013 WP2: exact sensitivities of the two-terminal resistance of a passive linear resistive network.

Formulation (fixed passive network, fixed current excitation I between an ideal source electrode and a grounded sink)
    G(theta) v = I b,  R = b^T v / I = V_source / I.
G is SPD on the free nodes. Because G is symmetric, the adjoint of R is v / I itself, so for any parameter theta_k
    dR/dtheta_k = -v^T (dG/dtheta_k) v / I^2                                                   (1)
where v is the full potential vector (terminal values included). With P_k the power dissipated by the conductance
contribution G_k (P_k = v^T G_k v):

  quantity scaled                                        derivative                    unit
  conductance of a group by s_k (G_k -> s_k G_k)         dR/ds_k     = -P_k / (s_k I^2)   ohm (per unit factor)
  resistivity of a group by a_k (G_k -> G_k / a_k)       dR/da_k     = +P_k / (a_k I^2)   ohm (per unit factor)
  logarithmic resistivity, at a_k = 1                    dR/dln a_k  = +P_k / I^2         ohm
  one lumped resistor r_k carrying i_k                   dR/dr_k     = (i_k / I)^2        ohm/ohm (dimensionless)
  sheet resistance R_s of a sheet (all its elements)     dR/dR_s     = P_sheet/(R_s I^2)  ohm/(ohm/sq) = sq

Exact consistency identities used as checks
  energy        sum_k P_k = I^2 R  (= V I)                     (Tellegen / energy balance of the passive network)
  homogeneity   sum_k dR/dln a_k = R  (R is homogeneous of degree 1 in all resistivities: Euler)
  sign          dR/dln a_k >= 0, dR/ds_k <= 0 for every passive group (P_k >= 0 since G_k is PSD)
  scaling       R and every derivative above are independent of I

These are resistance-value (material / lumped-element) sensitivities on a FIXED mesh and topology. They are not
geometric shape derivatives: moving a boundary or a via changes the network itself. Applied to fields of the nonlinear
FEM-PSP operating point they are frozen-current screening indicators, not derivatives of R_DS(on) (see WP4).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from ..resistance import sparse_fem as SF

SOLVE_COUNTER = dict(solves=0)          # every linear solve of this module (resource ledger)


@dataclass
class Group:
    """One conductance contribution G_k with its own parameter (a sheet, a region, an element, a via or a via group).
    rows/cols/vals are COO triplets of the contribution at nominal value (siemens)."""
    name: str
    kind: str                     # sheet | region | element | resistor | via | via_group
    layer: str | None
    rows: np.ndarray
    cols: np.ndarray
    vals: np.ndarray
    meta: dict = field(default_factory=dict)


class Network:
    """Passive linear network: n nodes, conductance groups. G(scales) = sum_k scale_k G_k."""

    def __init__(self, n):
        self.n = int(n)
        self.groups: list[Group] = []

    def add_resistor(self, i, j, r, name=None, kind='resistor', layer=None, **meta):
        if not r > 0:
            raise ValueError('resistance must be positive')
        g = 1.0 / r
        self.groups.append(Group(name or f'R{len(self.groups)}', kind, layer, np.array([i, j, i, j]), np.array([i, j, j, i]),
                                 np.array([g, g, -g, -g]), dict(meta, i=int(i), j=int(j), r=float(r))))
        return self.groups[-1]

    def add_sheet(self, xy, triangles, node_map, sheet_resistance, name, layer=None, per_element=False, kind='sheet', **meta):
        """P1 triangles of a sheet, element matrices from the production FEM (sparse_fem.element_matrices)."""
        r, c, v, area, _bx, _by = SF.element_matrices(xy, triangles, sheet_resistance)
        m = np.asarray(node_map, dtype=np.int64)
        if per_element:
            for e in range(len(triangles)):
                s = slice(9 * e, 9 * e + 9)
                self.groups.append(Group(f'{name}[{e}]', 'element', layer, m[r[s]], m[c[s]], v[s].copy(),
                                         dict(meta, sheet=name, element=e, area_um2=float(area[e]), rs=float(sheet_resistance))))
        else:
            self.groups.append(Group(name, kind, layer, m[r], m[c], v.copy(),
                                     dict(meta, elements=len(triangles), area_um2=float(area.sum()), rs=float(sheet_resistance))))

    def matrix(self, scales=None):
        rows, cols, vals = [], [], []
        for k, g in enumerate(self.groups):
            s = 1.0 if scales is None else float(scales[k])
            rows.append(g.rows); cols.append(g.cols); vals.append(g.vals * s)
        m = sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(self.n, self.n)).tocsr()
        m.sum_duplicates()
        return m


@dataclass
class Solution:
    R: float
    I: float
    v: np.ndarray                 # potentials at current I (sink = 0 V)
    kcl_max_relative: float
    residual: float


def solve(net, source, sink, current=1.0, scales=None):
    """Two-terminal resistance at fixed current: Dirichlet solve (source 1 V, sink 0 V), then linear rescaling to I
    (exact for a passive linear network)."""
    m = net.matrix(scales)
    sol = SF.solve_dirichlet(m, {'src': (list(source), 1.0), 'snk': (list(sink), 0.0)})
    SOLVE_COUNTER['solves'] += 1
    if sol.status != 'SOLVED':
        raise RuntimeError(f'solve status {sol.status}')
    i1 = sol.terminal_currents['src']
    v = np.where(np.isnan(sol.potentials), 0.0, sol.potentials) * (current / i1)
    inj = m @ v
    term = set(source) | set(sink)
    free = np.array([k for k in range(net.n) if k not in term], dtype=np.int64)
    kcl = float(np.max(np.abs(inj[free])) / abs(current)) if len(free) else 0.0
    return Solution(R=1.0 / i1, I=float(current), v=v, kcl_max_relative=kcl, residual=float(sol.relative_residual or 0.0))


def group_power(net, v, scales=None):
    """P_k = v^T G_k v per group (W at the solution's current)."""
    out = np.empty(len(net.groups))
    for k, g in enumerate(net.groups):
        s = 1.0 if scales is None else float(scales[k])
        out[k] = s * float(np.sum(g.vals * v[g.rows] * v[g.cols]))
    return out


def sensitivities(net, sol, scales=None):
    """Exact sensitivities at the solution. Returns one row per group plus aggregates and consistency checks."""
    P = group_power(net, sol.v, scales)
    I2 = sol.I ** 2
    rows = []
    for k, g in enumerate(net.groups):
        row = dict(name=g.name, kind=g.kind, layer=g.layer, P_w=P[k], dR_dln_resistivity_ohm=P[k] / I2,
                   dR_dln_conductance_ohm=-P[k] / I2)
        if g.kind in ('resistor', 'via'):
            i, j, r = g.meta['i'], g.meta['j'], g.meta['r']
            r_eff = r / (1.0 if scales is None else float(scales[k]))
            ik = (sol.v[i] - sol.v[j]) / r_eff
            row.update(i_a=ik, dR_dr=(ik / sol.I) ** 2, r_ohm=r_eff)
        if 'rs' in g.meta:
            rs = g.meta['rs'] / (1.0 if scales is None else float(scales[k]))
            row.update(dR_dRs_sq=P[k] / (rs * I2))
        rows.append(row)
    by_layer = {}
    for r in rows:
        key = r['layer'] or '(none)'
        by_layer[key] = by_layer.get(key, 0.0) + r['dR_dln_resistivity_ohm']
    total = float(P.sum())
    checks = dict(energy_relative=abs(total - I2 * sol.R) / (I2 * sol.R),
                  homogeneity_relative=abs(sum(r['dR_dln_resistivity_ohm'] for r in rows) - sol.R) / sol.R,
                  min_P_w=float(P.min()) if len(P) else 0.0, kcl_max_relative=sol.kcl_max_relative)
    return dict(R=sol.R, I=sol.I, groups=rows, by_layer=by_layer, checks=checks)


def finite_difference(net, source, sink, k, delta, mode='ln_resistivity', scales=None):
    """Central finite difference of R with respect to group k, by independent re-solves.
    mode 'ln_resistivity': a_k = exp(+-delta) (conductance / a_k); 'resistor_value': r_k -> r_k +- delta * r_k."""
    base = np.ones(len(net.groups)) if scales is None else np.array(scales, dtype=float)
    up, dn = base.copy(), base.copy()
    if mode == 'ln_resistivity':
        up[k] /= np.exp(delta); dn[k] /= np.exp(-delta)
        h = 2 * delta
    elif mode == 'resistor_value':
        r = net.groups[k].meta['r']
        up[k] *= r / (r * (1 + delta)); dn[k] *= r / (r * (1 - delta))
        h = 2 * delta * r
    else:
        raise ValueError(mode)
    return (solve(net, source, sink, 1.0, up).R - solve(net, source, sink, 1.0, dn).R) / h


def from_sparse_system(system, granularity='layer'):
    """Network from the production SparseSystem (sparse_fem.assemble_network): identical element matrices and lumped vias.
    granularity: 'layer' (one group per sheet layer and one per via), or 'element' (one group per triangle)."""
    net = Network(len(system.node_ids))
    for b in system.element_blocks:
        net.add_sheet(b['xy'], b['tri'], b['map'], b['sheet_rho'], name=f"{b['layer']}:{b['pid']}", layer=b['layer'],
                      per_element=granularity == 'element')
    for i, j, g, rec in system.lumped:
        net.add_resistor(i, j, 1.0 / g, name=rec.get('id', f'via{len(net.groups)}'), kind='via',
                         layer=rec.get('cut_layer') or rec.get('layer'), record=rec)
    return net
