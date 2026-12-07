"""Exact spatial reduction on a common conforming discretisation (SA-011 s.2.1 / s.4; Checkpoint 1 reference).

Contract (decision of 2026-12-07, s.5)
    * One assembled discretisation: P1 triangles per sheet layer (element operator G_e = A_e/R_s B_e^T B_e from
      resistance.sparse_fem.element_matrices) plus lumped via cuts g = 1/R_cut between two layer nodes.
    * Slicing assigns every triangle (by centroid) and every via (by its location) to EXACTLY ONE partition. Nodes
      are never duplicated: a node touched by two partitions is an interface node with one global identifier, so
      voltage continuity is built in and the interface currents of the partitions balance (KCL).
    * Retained nodes = interface nodes + every node that carries a constraint or a candidate footprint (ideal
      patches may span partitions; their constraint is applied once, globally, on retained nodes).
    * Local exact condensation of partition s onto its retained nodes b with interior nodes i:
            S_s = G_bb - G_bi G_ii^-1 G_ib,      f_b' = f_b - G_bi G_ii^-1 f_i   (RHS reduction)
      with a sparse LU of G_ii (no dense inverse). Interior sub-components that do not couple to any retained node
      are floating: excluded and reported (no leakage, no artificial ground); a nonzero net injection on one is an
      error.
    * Global reduced operator K = sum_s S_s (scatter-add on global ids). Signed entries are kept; reduced entries
      are not physical resistor edges.
    * Reconstruction: v_i = G_ii^-1 (f_i - G_ib v_b); fields and losses are recomputed from the original elements.
    * Slice loss contribution of partition s for ONE excitation: P_s = sum of its owned element energies + owned via
      energies; sum_s P_s = P_total = V I for a two-terminal passive solve. P_s / I^2 is excitation dependent.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import scipy.sparse.linalg as spla

from ..resistance.sparse_fem import element_matrices, factorize_spd, solve_dirichlet
from .contract import ContractError


# ----------------------------------------------------------------------------------------------- common discretisation
@dataclass
class Discretisation:
    xy: np.ndarray                    # (N, 2) node coordinates in um
    node_layer: np.ndarray            # (N,) layer key index
    layers: list                      # layer keys (e.g. '8/0')
    tri: np.ndarray                   # (M, 3) global node ids
    tri_layer: np.ndarray             # (M,) layer index
    sheet: dict                       # layer key -> R_s (ohm/sq)
    vias: list = field(default_factory=list)   # (lower_node, upper_node, R_ohm)
    provenance: dict = field(default_factory=dict)

    def operator(self):
        """Monolithic assembly (reference) and per-element blocks."""
        n = len(self.xy)
        rows, cols, vals = [], [], []
        self._blocks = []
        for li, key in enumerate(self.layers):
            sel = np.flatnonzero(self.tri_layer == li)
            if not len(sel):
                continue
            t = self.tri[sel]
            r, c, v, area, bx, by = element_matrices(self.xy, t, self.sheet[key])
            rows.append(r); cols.append(c); vals.append(v)
            self._blocks.append(dict(sel=sel, tri=t, area=area, bx=bx, by=by, rs=float(self.sheet[key])))
        for a, b, r in self.vias:
            if not (r > 0 and math.isfinite(r)):
                raise ContractError('via cut resistance must be finite and positive')
            g = 1.0 / r
            rows.append(np.array([a, b, a, b])); cols.append(np.array([a, b, b, a])); vals.append(np.array([g, g, -g, -g]))
        m = sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
        m.sum_duplicates()
        return m

    def element_power(self, v):
        """Per-triangle and per-via dissipation for a potential vector v (W at the given excitation)."""
        p_tri = np.zeros(len(self.tri))
        for blk in self._blocks:
            ve = v[blk['tri']]
            gx = np.einsum('ij,ij->i', blk['bx'], ve); gy = np.einsum('ij,ij->i', blk['by'], ve)
            p_tri[blk['sel']] = blk['area'] * (gx * gx + gy * gy) / blk['rs']
        p_via = np.array([(v[a] - v[b]) ** 2 / r for a, b, r in self.vias]) if self.vias else np.zeros(0)
        return p_tri, p_via

    def nodes_in(self, layer, ring, tol=1e-9):
        """Mesh nodes of one layer inside or on a polygon ring (closed membership)."""
        li = self.layers.index(layer)
        idx = np.flatnonzero(self.node_layer == li)
        return idx[_closed_inside(self.xy[idx], ring, tol)].tolist()


def _closed_inside(pts, ring, tol):
    ring = np.asarray(ring, dtype=float)
    x, y = pts[:, 0], pts[:, 1]
    inside = np.zeros(len(pts), bool)
    on_edge = np.zeros(len(pts), bool)
    for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, axis=0)):
        cond = ((y0 > y) != (y1 > y))
        with np.errstate(divide='ignore', invalid='ignore'):
            xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
        inside ^= cond & (x < xc)
        dx, dy = x1 - x0, y1 - y0
        ln2 = dx * dx + dy * dy
        t = np.clip(((x - x0) * dx + (y - y0) * dy) / ln2, 0, 1)
        d2 = (x - (x0 + t * dx)) ** 2 + (y - (y0 + t * dy)) ** 2
        on_edge |= d2 <= tol * tol
    return inside | on_edge


def grid_layer(x_lines, y_lines, keep=lambda xc, yc: True):
    """Structured conforming triangulation of the kept cells of a tensor grid; returns (xy, tri) with only used
    nodes. Every cell is split along the same diagonal (deterministic)."""
    xs = np.asarray(x_lines, float); ys = np.asarray(y_lines, float)
    nx, ny = len(xs), len(ys)
    gid = lambda i, j: j * nx + i
    tris = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            if keep(0.5 * (xs[i] + xs[i + 1]), 0.5 * (ys[j] + ys[j + 1])):
                a, b, c, d = gid(i, j), gid(i + 1, j), gid(i + 1, j + 1), gid(i, j + 1)
                tris += [(a, b, c), (a, c, d)]
    tris = np.array(tris, dtype=np.int64)
    used = np.unique(tris)
    remap = -np.ones(nx * ny, np.int64); remap[used] = np.arange(len(used))
    xy = np.array([(xs[k % nx], ys[k // nx]) for k in used])
    return xy, remap[tris]


def build_discretisation(layers: dict, sheet: dict, vias_at=(), via_r=None, provenance=None):
    """layers: {key: (xy, tri)} meshed with grid_layer on a COMMON grid; vias_at: [(x, y, lower_key, upper_key, R)]
    connect the coincident nodes of two layers. Returns a Discretisation with global node ids."""
    keys = list(layers)
    xy_all, nl, tri_all, tl = [], [], [], []
    off = 0
    for li, key in enumerate(keys):
        xy, tri = layers[key]
        xy_all.append(xy); nl.append(np.full(len(xy), li)); tri_all.append(tri + off); tl.append(np.full(len(tri), li))
        off += len(xy)
    d = Discretisation(np.concatenate(xy_all), np.concatenate(nl), keys, np.concatenate(tri_all), np.concatenate(tl),
                       dict(sheet), [], dict(provenance or {}))
    for x, y, lo, up, r in vias_at:
        na = d.nodes_in(lo, _tiny(x, y))
        nb = d.nodes_in(up, _tiny(x, y))
        if len(na) != 1 or len(nb) != 1:
            raise ContractError(f'via at ({x}, {y}) does not land on exactly one node of {lo} and {up}')
        d.vias.append((na[0], nb[0], float(r)))
    return d


def _tiny(x, y, e=1e-7):
    return [(x - e, y - e), (x + e, y - e), (x + e, y + e), (x - e, y + e)]


# ----------------------------------------------------------------------------------------------- ownership / slicing
def assign_slices(d: Discretisation, axis='x', n_slices=1, bounds=None):
    """Owner partition of every triangle (centroid) and via (location); each exactly once."""
    coord = 0 if axis == 'x' else 1
    lo, hi = bounds if bounds else (float(d.xy[:, coord].min()), float(d.xy[:, coord].max()))
    pitch = (hi - lo) / n_slices
    cen = d.xy[d.tri].mean(axis=1)[:, coord]
    t_own = np.clip(np.floor((cen - lo) / pitch).astype(int), 0, n_slices - 1)
    v_own = np.array([min(n_slices - 1, max(0, int(math.floor((d.xy[a, coord] - lo) / pitch)))) for a, _, _ in d.vias],
                     dtype=int)
    return t_own, v_own


class SpatialReduction:
    """Exact local condensation per partition, global assembly on retained nodes, reconstruction."""

    def __init__(self, d: Discretisation, t_own, v_own, retained_extra=()):
        t0 = time.perf_counter()
        self.d = d
        self.full = d.operator()
        n = len(d.xy)
        self.n_parts = int(max(t_own.max(initial=0), v_own.max(initial=0))) + 1
        self.t_own, self.v_own = t_own, v_own
        touch = [set() for _ in range(n)]
        for e, s in enumerate(t_own):
            for k in d.tri[e]:
                touch[k].add(int(s))
        for (a, b, _), s in zip(d.vias, v_own):
            touch[a].add(int(s)); touch[b].add(int(s))
        self.interface = np.array([k for k in range(n) if len(touch[k]) > 1], dtype=np.int64)
        retained = set(self.interface.tolist()) | {int(k) for k in retained_extra}
        self.retained = np.array(sorted(retained), dtype=np.int64)
        self.rpos = {int(k): i for i, k in enumerate(self.retained)}
        self.parts = []
        self.floating = []
        rows, cols, vals = [], [], []
        for s in range(self.n_parts):
            part = self._local(s, touch)
            self.parts.append(part)
            if part['S'] is not None:
                bpos = np.array([self.rpos[int(k)] for k in part['b']])
                rr, cc = np.meshgrid(bpos, bpos, indexing='ij')
                rows.append(rr.ravel()); cols.append(cc.ravel()); vals.append(part['S'].ravel())
        m = len(self.retained)
        self.K = sp.coo_matrix((np.concatenate(vals) if vals else np.zeros(0),
                                (np.concatenate(rows) if rows else np.zeros(0, int),
                                 np.concatenate(cols) if cols else np.zeros(0, int))), shape=(m, m)).tocsr()
        self.K.sum_duplicates()
        self.timings_s = dict(reduction=time.perf_counter() - t0)
        self.ownership = self._ownership_record()

    def _local(self, s, touch):
        d = self.d
        own_t = np.flatnonzero(self.t_own == s)
        own_v = [k for k, o in enumerate(self.v_own) if o == s]
        nodes = sorted(set(d.tri[own_t].ravel().tolist()) | {x for k in own_v for x in d.vias[k][:2]})
        if not nodes:
            return dict(s=s, b=np.zeros(0, np.int64), i=np.zeros(0, np.int64), S=None, triangles=0, vias=0)
        nodes = np.array(nodes, dtype=np.int64)
        loc = {int(k): q for q, k in enumerate(nodes)}
        # local operator from OWNED contributions only
        rows, cols, vals = [], [], []
        for li, key in enumerate(d.layers):
            sel = own_t[d.tri_layer[own_t] == li]
            if len(sel):
                r, c, v, *_ = element_matrices(d.xy, d.tri[sel], d.sheet[key])
                rows.append(r); cols.append(c); vals.append(v)
        for k in own_v:
            a, b, r = d.vias[k]; g = 1.0 / r
            rows.append(np.array([a, b, a, b])); cols.append(np.array([a, b, b, a])); vals.append(np.array([g, g, -g, -g]))
        rr = np.array([loc[int(x)] for x in np.concatenate(rows)]); cc = np.array([loc[int(x)] for x in np.concatenate(cols)])
        gl = sp.coo_matrix((np.concatenate(vals), (rr, cc)), shape=(len(nodes), len(nodes))).tocsr()
        is_b = np.array([int(k) in self.rpos for k in nodes])
        bi, ii = np.flatnonzero(is_b), np.flatnonzero(~is_b)
        part = dict(s=s, b=nodes[bi], i=nodes[ii], triangles=int(len(own_t)), vias=len(own_v), G=gl, bi=bi, ii=ii,
                    floating=np.zeros(0, np.int64))
        if len(ii):
            # interior sub-components without any coupling to retained nodes are floating (excluded, reported)
            ncomp, lab = csgraph.connected_components(abs(gl) > 0, directed=False)
            b_comps = set(lab[bi].tolist())
            float_mask = np.array([lab[q] not in b_comps for q in ii])
            if float_mask.any():
                part['floating'] = nodes[ii[float_mask]]
                self.floating.extend(part['floating'].tolist())
                ii = ii[~float_mask]; part['ii'] = ii; part['i'] = nodes[ii]
        if len(ii):
            gii = gl[ii][:, ii].tocsc()
            lu = spla.splu(gii)
            gib = gl[ii][:, bi].toarray()
            x = lu.solve(gib)
            S = gl[bi][:, bi].toarray() - gl[bi][:, ii] @ x
            part.update(lu=lu, X=x, gii_nnz=int(gii.nnz), factor_nnz=int(lu.L.nnz + lu.U.nnz))
        else:
            S = gl[bi][:, bi].toarray()
            part.update(lu=None, X=None, gii_nnz=0, factor_nnz=0)
        part['S'] = S
        return part

    def _ownership_record(self):
        d = self.d
        return dict(triangles=int(len(d.tri)), triangles_owned=int(sum(p['triangles'] for p in self.parts)),
                    vias=len(d.vias), vias_owned=int(sum(p['vias'] for p in self.parts)),
                    partitions=self.n_parts, interface_nodes=int(len(self.interface)), retained_nodes=int(len(self.retained)),
                    interior_nodes=int(sum(len(p['i']) for p in self.parts)), floating_nodes=len(self.floating),
                    empty_partitions=int(sum(1 for p in self.parts if p['S'] is None)),
                    reduced_nnz=int(self.K.nnz),
                    reduced_positive_off_diagonals=int(((self.K - sp.diags(self.K.diagonal())) > 1e-300).sum() // 2))

    # -------------------------------------------------------------------------------------------- RHS and recovery
    def reduce_rhs(self, f):
        """f_r = f_b - sum_s G_bi^s (G_ii^s)^-1 f_i^s. Retained injections enter once (global ids); interior
        injections are condensed exactly. An injection on a floating interior node is refused."""
        f = np.asarray(f, dtype=float)
        if self.floating and np.any(f[self.floating]):
            raise ContractError('current injected into a floating sub-component: no steady state')
        fr = np.array([f[int(k)] for k in self.retained], dtype=float)
        for p in self.parts:
            if p.get('lu') is not None and len(p['i']):
                fi = f[p['i']]
                if np.any(fi):
                    corr = p['G'][p['bi']][:, p['ii']] @ p['lu'].solve(fi)
                    for q, k in enumerate(p['b']):
                        fr[self.rpos[int(k)]] -= corr[q]
        return fr

    def recover(self, v_r, f=None):
        v = np.full(len(self.d.xy), np.nan)
        v[self.retained] = v_r
        for p in self.parts:
            if p.get('lu') is not None and len(p['i']):
                rhs = -(p['G'][p['ii']][:, p['bi']] @ v[p['b']])
                if f is not None:
                    rhs = rhs + f[p['i']]
                v[p['i']] = p['lu'].solve(rhs)
        return v

    def solve_injection(self, f, ground):
        """Distributed injection f (zero net current, one connected component) with retained node `ground` at 0 V:
        reduced solve K v_r = f_r, then exact reconstruction of the interior."""
        f = np.asarray(f, dtype=float)
        fr = self.reduce_rhs(f)
        g = self.rpos[int(ground)]
        keep = np.array([q for q in range(len(self.retained)) if q != g])
        solve, _ = factorize_spd(self.K[keep][:, keep])
        v_r = np.zeros(len(self.retained)); v_r[keep] = solve(fr[keep])
        return self.recover(v_r, f)

    # -------------------------------------------------------------------------------------------- pair solve
    def pair_equipotential(self, nodes_a, nodes_b):
        """Pair-specific equipotential electrodes on the reduced operator (footprint nodes must be retained)."""
        miss = [k for k in list(nodes_a) + list(nodes_b) if int(k) not in self.rpos]
        if miss:
            raise ContractError(f'{len(miss)} footprint nodes are not retained; add them to retained_extra')
        ra = [self.rpos[int(k)] for k in nodes_a]; rb = [self.rpos[int(k)] for k in nodes_b]
        if set(ra) & set(rb):
            return dict(status='REFUSED_OVERLAP', R=None)
        sol = solve_dirichlet(self.K, {'A': (ra, 1.0), 'B': (rb, 0.0)})
        if sol.status == 'OPEN':
            return dict(status='OPEN', R=None)
        if sol.status != 'SOLVED':
            return dict(status=sol.status, R=None)
        ia = sol.terminal_currents['A']
        v_r = np.where(sol.active, sol.potentials, np.nan)
        v = self.recover(np.nan_to_num(v_r))
        v[self.retained[~sol.active]] = np.nan
        return dict(status='OK', R=1.0 / ia, I_A=ia, I_B=sol.terminal_currents['B'], v=v, active_retained=sol.active)

    def slice_losses(self, v):
        """Per-partition dissipation of one solution (owned elements + owned vias)."""
        vv = np.nan_to_num(v)
        p_tri, p_via = self.d.element_power(vv)
        out = np.zeros(self.n_parts)
        np.add.at(out, self.t_own, p_tri)
        if len(p_via):
            np.add.at(out, self.v_own, p_via)
        return out


def checks_against_monolithic(red: SpatialReduction, nodes_a, nodes_b):
    """Same-discretisation comparison: R, potentials, KCL and energy of the reduced vs the monolithic solve."""
    full = red.full
    ref = solve_dirichlet(full, {'A': (list(nodes_a), 1.0), 'B': (list(nodes_b), 0.0)})
    got = red.pair_equipotential(nodes_a, nodes_b)
    if ref.status != 'SOLVED' or got['status'] != 'OK':
        return dict(status_ref=ref.status, status_reduced=got['status'])
    ia_ref = ref.terminal_currents['A']; r_ref = 1.0 / ia_ref
    v_ref = np.where(ref.active, ref.potentials, np.nan)
    v = got['v']
    act = ref.active
    dv = float(np.nanmax(np.abs(v[act] - v_ref[act])))
    vv = np.where(act, v, 0.0)
    inj = full @ vv
    fixed = set(int(k) for k in nodes_a) | set(int(k) for k in nodes_b)
    free = [k for k in np.flatnonzero(act) if k not in fixed]
    kcl = float(np.max(np.abs(inj[free]))) / abs(got['I_A']) if free else 0.0
    ia_full = float(sum(inj[k] for k in set(int(x) for x in nodes_a)))
    p_tri, p_via = red.d.element_power(vv)
    p = float(p_tri.sum() + p_via.sum())
    energy = abs(p - 1.0 * got['I_A']) / (1.0 * got['I_A'])
    losses = red.slice_losses(np.where(act, v, 0.0))
    return dict(R_reduced=got['R'], R_monolithic=r_ref, R_relative_discrepancy=abs(got['R'] - r_ref) / r_ref,
                potential_max_abs_diff_V=dv, kcl_free_node_normalised=kcl,
                terminal_current_consistency=abs(ia_full - got['I_A']) / abs(got['I_A']),
                energy_residual_relative=energy, slice_loss_sum_vs_total=abs(losses.sum() - p) / p,
                slice_loss_w=losses.tolist(), power_w=p, I_A=got['I_A'])


def dense_schur(g, retained):
    """Independent dense Schur complement of the full operator onto retained nodes (small cases only), with the
    floating components excluded."""
    g = sp.csr_matrix(g)
    n = g.shape[0]
    r = np.asarray(retained); rest = np.setdiff1d(np.arange(n), r)
    grr = g[r][:, r].toarray()
    if not len(rest):
        return grr
    ncomp, lab = csgraph.connected_components(abs(g) > 0, directed=False)
    rest = rest[np.isin(lab[rest], np.unique(lab[r]))]
    gii = g[rest][:, rest].tocsc()
    x = spla.splu(gii).solve(g[rest][:, r].toarray())
    return grr - g[r][:, rest] @ x
