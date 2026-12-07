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
        from .operator import from_discretisation
        return from_discretisation(self).element_power(v)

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
def _as_operator(d):
    from .operator import ElementOperator, from_discretisation
    return d if isinstance(d, ElementOperator) else from_discretisation(d)


def assign_slices(d, axis='x', n_slices=1, bounds=None):
    """Owner partition of every triangle (by centroid) and every via (by cut position); each exactly once.
    d: a CP1 Discretisation or an operator.ElementOperator (real layouts)."""
    op = _as_operator(d)
    coord = 0 if axis == 'x' else 1
    cen = op.centroids()[:, coord]
    vxy = op.via_xy()[:, coord] if op.vias else np.zeros(0)
    if bounds:
        lo, hi = bounds
    else:
        allc = np.concatenate([cen, vxy])
        lo, hi = float(allc.min()), float(allc.max())
        hi = hi + 1e-9 * max(1.0, abs(hi))
    pitch = (hi - lo) / n_slices
    t_own = np.clip(np.floor((cen - lo) / pitch).astype(int), 0, n_slices - 1)
    v_own = np.clip(np.floor((vxy - lo) / pitch).astype(int), 0, n_slices - 1) if len(vxy) else np.zeros(0, int)
    return t_own, v_own


BATCH_BYTES = 256 * 2 ** 20          # temporary dense block per condensation batch


class SpatialReduction:
    """Exact local condensation per partition, global assembly on retained nodes, reconstruction.

    d: CP1 Discretisation or operator.ElementOperator. Rows of the operator are the global ids; contracted ideal nodes
    (via-landing patches) are single rows and become interface rows automatically when their patch spans partitions,
    so each permanent constraint is represented once."""

    def __init__(self, d, t_own, v_own, retained_extra=(), batch_bytes=BATCH_BYTES):
        t0 = time.perf_counter()
        self.d = _as_operator(d)
        op = self.d
        self.full = op.matrix()
        n = op.n
        t_own = np.asarray(t_own, int); v_own = np.asarray(v_own, int)
        if len(t_own) != op.n_tri or len(v_own) != len(op.vias):
            raise ContractError('ownership must assign every triangle and every via exactly once')
        self.n_parts = int(max(t_own.max(initial=0), v_own.max(initial=0))) + 1
        self.t_own, self.v_own = t_own, v_own
        # rows touched by each partition (vectorised): unique (row, part) pairs
        pairs = [np.stack([b['rows'].ravel(), np.repeat(t_own[b['tid']], 3)], axis=1) for b in op.blocks]
        if op.vias:
            iv = np.array([[v['i'], v['j']] for v in op.vias]); pairs.append(np.stack([iv.ravel(), np.repeat(v_own, 2)], axis=1))
        pairs = np.unique(np.concatenate(pairs), axis=0)
        cnt = np.bincount(pairs[:, 0], minlength=n)
        self.interface = np.flatnonzero(cnt > 1).astype(np.int64)
        retained = np.union1d(self.interface, np.asarray(list(retained_extra), dtype=np.int64))
        self.retained = retained.astype(np.int64)
        self.rpos = {int(k): i for i, k in enumerate(self.retained)}
        self._is_ret = np.zeros(n, bool); self._is_ret[self.retained] = True
        self.batch_bytes = batch_bytes
        self.parts, self.floating = [], []
        self.stats = dict(local_factorisations=0, condensation_rhs_columns=0, local_factor_nnz=0, dense_schur_bytes=0)
        rows, cols, vals = [], [], []
        part_nodes = {s: pairs[pairs[:, 1] == s, 0] for s in range(self.n_parts)}
        for s in range(self.n_parts):
            part = self._local(s, part_nodes[s])
            self.parts.append(part)
            if part['S'] is not None and len(part['b']):
                bpos = np.searchsorted(self.retained, part['b'])
                rr, cc = np.meshgrid(bpos, bpos, indexing='ij')
                rows.append(rr.ravel()); cols.append(cc.ravel()); vals.append(part['S'].ravel())
        m = len(self.retained)
        self.K = sp.coo_matrix((np.concatenate(vals) if vals else np.zeros(0),
                                (np.concatenate(rows) if rows else np.zeros(0, int),
                                 np.concatenate(cols) if cols else np.zeros(0, int))), shape=(m, m)).tocsr()
        self.K.sum_duplicates()
        self.timings_s = dict(reduction=time.perf_counter() - t0)
        self.ownership = self._ownership_record()

    def _local(self, s, nodes):
        op = self.d
        own_t = self.t_own == s
        own_v = self.v_own == s
        nt, nv = int(own_t.sum()), int(own_v.sum())
        if not len(nodes):
            return dict(s=s, b=np.zeros(0, np.int64), i=np.zeros(0, np.int64), S=None, triangles=nt, vias=nv, lu=None)
        nodes = np.asarray(nodes, dtype=np.int64)
        gl = op.matrix(own_t, own_v)[nodes][:, nodes].tocsr()           # OWNED contributions only
        is_b = self._is_ret[nodes]
        bi, ii = np.flatnonzero(is_b), np.flatnonzero(~is_b)
        part = dict(s=s, b=nodes[bi], i=nodes[ii], triangles=nt, vias=nv, G=gl, bi=bi, ii=ii, floating=np.zeros(0, np.int64))
        if len(ii):
            # interior sub-components without coupling to any retained node are floating (excluded, reported)
            pat = gl.copy(); pat.data = np.abs(pat.data); pat.eliminate_zeros()
            _, lab = csgraph.connected_components(pat, directed=False)
            float_mask = ~np.isin(lab[ii], np.unique(lab[bi]))
            if float_mask.any():
                part['floating'] = nodes[ii[float_mask]]
                self.floating.extend(part['floating'].tolist())
                ii = ii[~float_mask]; part['ii'] = ii; part['i'] = nodes[ii]
        gbb = gl[bi][:, bi].toarray()
        if len(ii):
            gii = gl[ii][:, ii].tocsc()
            solve, info = factorize_spd(gii)
            gib = gl[ii][:, bi].tocsc(); gbi = gl[bi][:, ii].tocsr()
            step = max(1, int(self.batch_bytes // (8 * max(1, len(ii)))))
            S = gbb.copy()
            for c0 in range(0, len(bi), step):
                blk = gib[:, c0:c0 + step].toarray()
                if not blk.any():
                    continue
                S[:, c0:c0 + step] -= gbi @ solve(blk)
                self.stats['condensation_rhs_columns'] += blk.shape[1]
            S = 0.5 * (S + S.T)                                          # symmetric by construction; remove round-off
            part.update(lu=_Solver(solve), gii_nnz=int(gii.nnz), factor_nnz=int(info['factor_nnz']), ordering=info['ordering'])
            self.stats['local_factorisations'] += 1
            self.stats['local_factor_nnz'] += int(info['factor_nnz'])
        else:
            S = gbb
            part.update(lu=None, gii_nnz=0, factor_nnz=0)
        part['S'] = S
        self.stats['dense_schur_bytes'] += int(S.nbytes)
        return part

    def _ownership_record(self):
        op = self.d
        k = self.K
        off = k - sp.diags(k.diagonal())
        return dict(triangles=op.n_tri, triangles_owned=int(sum(p['triangles'] for p in self.parts)),
                    vias=len(op.vias), vias_owned=int(sum(p['vias'] for p in self.parts)),
                    partitions=self.n_parts, interface_nodes=int(len(self.interface)), retained_nodes=int(len(self.retained)),
                    interior_nodes=int(sum(len(p['i']) for p in self.parts)), floating_nodes=len(self.floating),
                    empty_partitions=int(sum(1 for p in self.parts if p['S'] is None)),
                    reduced_nnz=int(k.nnz), reduced_positive_off_diagonals=int((off > 1e-300).sum() // 2),
                    max_partition_retained=int(max((len(p['b']) for p in self.parts), default=0)), **self.stats)

    # -------------------------------------------------------------------------------------------- RHS and recovery
    def reduce_rhs(self, f):
        """f_r = f_b - sum_s G_bi^s (G_ii^s)^-1 f_i^s. Retained injections enter once (global ids); interior
        injections are condensed exactly. An injection on a floating interior node is refused."""
        f = np.asarray(f, dtype=float)
        if self.floating and np.any(f[self.floating]):
            raise ContractError('current injected into a floating sub-component: no steady state')
        fr = f[self.retained].astype(float)
        for p in self.parts:
            if p.get('lu') is not None and len(p['i']):
                fi = f[p['i']]
                if np.any(fi):
                    corr = p['G'][p['bi']][:, p['ii']] @ p['lu'].solve(fi)
                    fr[np.searchsorted(self.retained, p['b'])] -= corr
        return fr

    def recover(self, v_r, f=None):
        v = np.full(self.d.n, np.nan)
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
    def pair_equipotential(self, nodes_a, nodes_b, reconstruct=True):
        """Pair-specific equipotential electrodes on the reduced operator (footprint nodes must be retained). One
        reduced factorisation per call (solve_dirichlet on K)."""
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
        out = dict(status='OK', R=1.0 / ia, I_A=ia, I_B=sol.terminal_currents['B'], active_retained=sol.active,
                   reduced_residual=sol.relative_residual, reduced_free=sol.n_free, timings_s=sol.timings_s)
        if reconstruct:
            v_r = np.where(sol.active, sol.potentials, np.nan)
            v = self.recover(np.nan_to_num(v_r))
            v[self.retained[~sol.active]] = np.nan
            out['v'] = v
        return out

    def slice_losses(self, v):
        """Per-partition dissipation of one solution (owned elements + owned vias)."""
        vv = np.nan_to_num(v)
        p_tri, p_via = self.d.element_power(vv)
        out = np.zeros(self.n_parts)
        np.add.at(out, self.t_own, p_tri)
        if len(p_via):
            np.add.at(out, self.v_own, p_via)
        return out


class _Solver:
    def __init__(self, solve):
        self.solve = solve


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
