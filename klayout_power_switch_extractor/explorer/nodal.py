"""Effective resistance on a fixed passive nodal operator (SA-011 Checkpoint 1 reference).

Mathematics (decision of 2026-12-07, s.3; SA-011 s.2.2)
    G is the symmetric positive semidefinite nodal conductance operator (Laplacian of a passive network or of the
    assembled P1 FEM + lumped-via operator). Its null space is spanned by the indicator vectors of the connected
    components. For nodes i, j in ONE component and unit injection b = e_i - e_j (zero net current in that
    component):
        G v = b,     R_ij = b^T v = b^T G^+ b.
    The system is solved by GROUNDING one reference node r per component (deleting its row and column, which fixes
    the gauge v_r = 0) and factorising the grounded block with a sparse LU (resistance.sparse_fem.factorize_spd).
    b^T v does not depend on the gauge because the entries of b sum to zero. No dense pseudoinverse is formed.
    For i and j in different components the pair is OPEN: no finite resistance is returned.

    Fixed port response: for node ports p of one component, Z_pq = v_p for a unit injection at q extracted at r
    (grounded inverse restricted to the ports). Inactive ports carry ZERO net external current (open ports); they
    are ordinary free nodes. Then R_ab = Z_aa + Z_bb - Z_ab - Z_ba, exactly as b^T v.

    Weighted injection (screening only): normalised weights w_a, w_b >= 0, each summing to 1 over its footprint
    nodes; b = w_a - w_b; R_w = b^T G^+ b, and the energy-conjugate measured voltage is w_a^T v - w_b^T v.

    Pair-specific equipotential electrodes (manual-probe semantics): all nodes of footprint A at 1 V, all of B at
    0 V, every other node free with zero injection. Two exact methods:
      direct     resistance.sparse_fem.solve_dirichlet with only A and B fixed (the accepted manual solve);
      reusable   one grounded factorisation per component, cached solution columns for every candidate footprint
                 node, then per pair the bordered system
                     [ Z_FF  1 ] [ i_F ]   [ t ]
                     [ 1^T   0 ] [  c  ] = [ 0 ],   t = 1 on A nodes, 0 on B nodes,
                 with F = A u B, Z_FF the grounded inverse on F and c the gauge offset; I_A = sum(i_F over A).
                 Unused candidates are NOT shorted (their nodes keep zero injection), so this equals the direct solve.
"""
from __future__ import annotations

import math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph

from ..resistance.sparse_fem import factorize_spd, solve_dirichlet
from .contract import ContractError


def connected_components(g):
    pat = sp.csr_matrix(g, copy=True)
    pat.data = np.abs(pat.data)
    pat = pat - sp.diags(pat.diagonal())
    pat.eliminate_zeros()
    return csgraph.connected_components(pat, directed=False)


class GroundedOperator:
    """One sparse factorisation per connected component (reference node = lowest index of the component)."""

    def __init__(self, g, components=None):
        self.g = sp.csr_matrix(g, dtype=float)
        n = self.g.shape[0]
        asym = abs(self.g - self.g.T)
        if asym.nnz and asym.max() > 1e-12 * (abs(self.g).max() or 1.0):
            raise ContractError('passive operator must be symmetric')
        self.ncomp, self.labels = connected_components(self.g)
        self.components = components          # optional subset of component labels to factorise
        self.ref = {}
        self._solve = {}
        self._rows = {}
        self.stats = dict(factorisations=0, rhs_solves=0, nodes=n, nnz=int(self.g.nnz))

    def _factor(self, comp):
        if comp in self._solve:
            return
        rows = np.flatnonzero(self.labels == comp)
        r = int(rows[0])
        keep = rows[1:]
        self.ref[comp] = r
        self._rows[comp] = keep
        if len(keep):
            blk = self.g[keep][:, keep]
            solve, info = factorize_spd(blk)
            self._solve[comp] = solve
            self.stats.setdefault('factor_nnz', 0)
            self.stats['factor_nnz'] += int(info['factor_nnz'])
        else:
            self._solve[comp] = None
        self.stats['factorisations'] += 1

    def solve(self, b):
        """Potentials for an injection b with zero net current in every component (NaN on components where b = 0
        and nothing was requested). The gauge is v_ref = 0 per component."""
        b = np.asarray(b, dtype=float)
        v = np.full(len(b), np.nan)
        for comp in np.unique(self.labels[np.flatnonzero(b)]) if np.any(b) else []:
            rows = np.flatnonzero(self.labels == comp)
            net = float(b[rows].sum())
            scale = float(np.abs(b[rows]).sum()) or 1.0
            if abs(net) > 1e-12 * scale:
                raise ContractError(f'net injection {net:.3e} A into component {comp}: no steady state (floating/OPEN)')
            self._factor(comp)
            v[rows] = 0.0
            keep = self._rows[comp]
            if len(keep):
                v[keep] = self._solve[comp](b[keep])
                self.stats['rhs_solves'] += 1
        return v

    def same_component(self, nodes_a, nodes_b):
        ca = {int(self.labels[k]) for k in nodes_a}; cb = {int(self.labels[k]) for k in nodes_b}
        if len(ca) != 1 or len(cb) != 1:
            return None                          # a footprint spanning several components: refused by the caller
        return ca == cb

    def effective_resistance(self, i, j):
        """R_ij = b^T G^+ b, b = e_i - e_j. Returns (status, R)."""
        if i == j:
            return 'TRIVIAL_ZERO', 0.0
        if self.labels[i] != self.labels[j]:
            return 'OPEN', None
        b = np.zeros(self.g.shape[0]); b[i] = 1.0; b[j] = -1.0
        v = self.solve(b)
        return 'OK', float(b @ np.nan_to_num(v))

    def port_response(self, ports):
        """Grounded port response Z (ports of ONE component); inactive ports carry zero net current."""
        comps = {int(self.labels[p]) for p in ports}
        if len(comps) != 1:
            raise ContractError('a port response matrix is defined per connected component')
        comp = comps.pop(); self._factor(comp)
        r = self.ref[comp]
        z = np.zeros((len(ports), len(ports)))
        for q, pq in enumerate(ports):
            if pq == r:
                continue                          # injecting at the reference: column of zeros
            b = np.zeros(self.g.shape[0]); b[pq] = 1.0; b[r] -= 1.0
            v = self.solve(b)
            z[:, q] = v[list(ports)]
        return z

    def weighted_resistance(self, wa: dict, wb: dict):
        """Weighted current injection with energy-conjugate weighted voltage (screening quantity)."""
        b = np.zeros(self.g.shape[0])
        for w, sign in ((wa, 1.0), (wb, -1.0)):
            tot = float(sum(w.values()))
            if tot <= 0 or any(x < 0 for x in w.values()):
                raise ContractError('weights must be nonnegative with a positive sum')
            for k, x in w.items():
                b[k] += sign * x / tot
        nodes_a, nodes_b = list(wa), list(wb)
        same = self.same_component(nodes_a, nodes_b)
        if same is None:
            raise ContractError('a weighted footprint spans several connected components')
        if not same:
            return 'OPEN', None, None
        v = np.nan_to_num(self.solve(b))
        va = sum(x * v[k] for k, x in wa.items()) / sum(wa.values())
        vb = sum(x * v[k] for k, x in wb.items()) / sum(wb.values())
        return 'OK', float(b @ v), float(va - vb)


def r_from_z(z, a, b):
    """R_ab = Z_aa + Z_bb - Z_ab - Z_ba for a fixed, compatible port response matrix."""
    return float(z[a, a] + z[b, b] - z[a, b] - z[b, a])


def pair_equipotential_direct(g, nodes_a, nodes_b, method='direct'):
    """Manual-probe semantics with the accepted solver: footprint nodes A at 1 V, B at 0 V, all else free."""
    if set(nodes_a) & set(nodes_b):
        return dict(status='REFUSED_OVERLAP', R=None)
    sol = solve_dirichlet(sp.csr_matrix(g), {'A': (list(nodes_a), 1.0), 'B': (list(nodes_b), 0.0)}, method=method)
    if sol.status == 'OPEN':
        return dict(status='OPEN', R=None)
    if sol.status != 'SOLVED':
        return dict(status=sol.status, R=None)
    ia = sol.terminal_currents['A']
    return dict(status='OK', R=1.0 / ia, I_A=ia, I_B=sol.terminal_currents['B'], v=sol.potentials,
                free=sol.n_free, floating_nodes=sol.floating_nodes)


class FootprintSchur:
    """Exact reusable pair-specific equipotential solves: one grounded factorisation per component and one cached
    solution column per candidate footprint node (zero net injection everywhere else)."""

    def __init__(self, g, candidates: dict):
        self.op = GroundedOperator(g)
        self.candidates = {k: sorted(set(int(n) for n in v)) for k, v in candidates.items()}
        self._col = {}

    def _column(self, node):
        if node not in self._col:
            comp = int(self.op.labels[node]); self.op._factor(comp)
            r = self.op.ref[comp]
            if node == r:
                self._col[node] = None            # zero column: injecting at the reference node
            else:
                b = np.zeros(self.op.g.shape[0]); b[node] = 1.0; b[r] -= 1.0
                self._col[node] = self.op.solve(b)
        return self._col[node]

    def pair(self, a, b):
        fa, fb = self.candidates[a], self.candidates[b]
        if set(fa) & set(fb):
            return dict(status='REFUSED_OVERLAP', R=None)
        same = self.op.same_component(fa, fb)
        if same is None:
            return dict(status='REFUSED_INVALID', R=None, reason='footprint spans several components')
        if not same:
            return dict(status='OPEN', R=None)
        f = fa + fb
        z = np.zeros((len(f), len(f)))
        for q, node in enumerate(f):
            col = self._column(node)
            if col is not None:
                z[:, q] = np.nan_to_num(col[f])
        m = len(f)
        k = np.zeros((m + 1, m + 1)); k[:m, :m] = z; k[:m, m] = 1.0; k[m, :m] = 1.0
        t = np.zeros(m + 1); t[:len(fa)] = 1.0
        x = np.linalg.solve(k, t)
        ia = float(x[:len(fa)].sum())
        return dict(status='OK', R=1.0 / ia, I_A=ia, bordered_dim=m + 1, bordered_condition=float(np.linalg.cond(k)))

    @property
    def stats(self):
        return dict(self.op.stats, cached_columns=len(self._col))


def contract_footprints(g, footprints: dict):
    """Fixed multiport with EVERY candidate footprint shorted into one node (P^T G P). This is NOT the manual-probe
    semantics when unused candidates exist; it is kept to demonstrate the difference (decision s.4)."""
    n = g.shape[0]
    target = np.arange(n)
    owner = {}
    for name, nodes in footprints.items():
        nodes = sorted(set(nodes))
        for k in nodes:
            if k in owner:
                raise ContractError(f'overlapping footprints {owner[k]} and {name} cannot both be ideal electrodes')
            owner[k] = name
        target[nodes] = nodes[0]
    uniq, new = np.unique(target, return_inverse=True)
    p = sp.csr_matrix((np.ones(n), (np.arange(n), new)), shape=(n, len(uniq)))
    gc = (p.T @ sp.csr_matrix(g) @ p).tocsr()
    port = {name: int(new[sorted(set(nodes))[0]]) for name, nodes in footprints.items()}
    return gc, port


def route_resistance(edges: dict, path):
    """Sum of positive resistor values along an explicit path of an explicit resistor network (ROUTE_RESISTANCE).
    edges: {(u, v): R_ohm}. Not an effective resistance."""
    total = 0.0
    for u, v in zip(path, path[1:]):
        r = edges.get((u, v), edges.get((v, u)))
        if r is None or not (r > 0 and math.isfinite(r)):
            raise ContractError(f'no positive resistor edge {u}-{v}')
        total += r
    return total


def laplacian(n, resistors):
    """Nodal conductance matrix from [(u, v, R_ohm)]."""
    rows, cols, vals = [], [], []
    for u, v, r in resistors:
        g = 1.0 / r
        rows += [u, v, u, v]; cols += [u, v, v, u]; vals += [g, g, -g, -g]
    return sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
