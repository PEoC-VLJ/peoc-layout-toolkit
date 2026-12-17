"""Element-level view of one assembled passive operator (SA-011 Checkpoint 2).

The same object describes a CP1 constructed discretisation and a real-layout sparse_fem.SparseSystem, so that
ownership, condensation, reconstruction and loss partitions use one code path. Every P1 triangle keeps its own
3 x 3 element matrix G_e = (A_e/R_s) B_e^T B_e on GLOBAL operator rows; rows may be contracted ideal nodes (via-landing
patches of the production network), in which case a triangle may touch one row several times. Every lumped via cut is
one (row_i, row_j, g) entry with its cut position. Nothing is approximated: matrix() reproduces the assembled operator.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from ..resistance.sparse_fem import element_matrices


@dataclass
class ElementOperator:
    n: int
    blocks: list                         # dict(tid, rows (M,3), ge (M,3,3), area, bx, by, rs, layer, centroid (M,2))
    vias: list = field(default_factory=list)   # dict(i, j, g, xy, record)
    source: str = ''

    @property
    def n_tri(self):
        return int(sum(len(b['tid']) for b in self.blocks))

    def matrix(self, tri_mask=None, via_mask=None):
        """Assembled operator; optional ownership masks select a subset of contributions (global tid / via index)."""
        rows, cols, vals = [], [], []
        for b in self.blocks:
            sel = slice(None) if tri_mask is None else tri_mask[b['tid']]
            r = b['rows'][sel]
            if not len(r):
                continue
            rows.append(np.repeat(r, 3, axis=1).ravel()); cols.append(np.tile(r, (1, 3)).ravel())
            vals.append(b['ge'][sel].reshape(len(r), 9).ravel())
        for k, v in enumerate(self.vias):
            if via_mask is not None and not via_mask[k]:
                continue
            i, j, g = v['i'], v['j'], v['g']
            rows.append(np.array([i, j, i, j])); cols.append(np.array([i, j, j, i])); vals.append(np.array([g, g, -g, -g]))
        m = sp.coo_matrix((np.concatenate(vals) if vals else np.zeros(0),
                           (np.concatenate(rows) if rows else np.zeros(0, int),
                            np.concatenate(cols) if cols else np.zeros(0, int))), shape=(self.n, self.n)).tocsr()
        m.sum_duplicates()
        return m

    def centroids(self):
        out = np.zeros((self.n_tri, 2))
        for b in self.blocks:
            out[b['tid']] = b['centroid']
        return out

    def via_xy(self):
        return np.array([v['xy'] for v in self.vias], dtype=float).reshape(len(self.vias), 2)

    def element_power(self, v):
        """Per-triangle (indexed by global tid) and per-via dissipation of a potential vector v (W)."""
        p_tri = np.zeros(self.n_tri)
        for b in self.blocks:
            ve = v[b['rows']]
            ve = ve - ve[:, [0]]                       # gauge-invariant differences (PITFALLS: energy precision)
            gx = np.einsum('ij,ij->i', b['bx'], ve); gy = np.einsum('ij,ij->i', b['by'], ve)
            p_tri[b['tid']] = b['area'] * (gx * gx + gy * gy) / b['rs']
        p_via = np.array([(v[x['i']] - v[x['j']]) ** 2 * x['g'] for x in self.vias]) if self.vias else np.zeros(0)
        return p_tri, p_via


def _block(tid, rows, xy_local, tri_local, rs, layer):
    _, _, vals, area, bx, by = element_matrices(xy_local, tri_local, rs)
    c = np.asarray(xy_local, float)[np.asarray(tri_local)].mean(axis=1)
    return dict(tid=np.asarray(tid, np.int64), rows=np.asarray(rows, np.int64), ge=vals.reshape(len(tri_local), 3, 3),
                area=area, bx=bx, by=by, rs=float(rs), layer=layer, centroid=c)


def from_discretisation(d):
    """CP1 constructed discretisation (explorer.partition.Discretisation); tid = index in d.tri."""
    blocks = []
    for li, key in enumerate(d.layers):
        sel = np.flatnonzero(d.tri_layer == li)
        if len(sel):
            blocks.append(_block(sel, d.tri[sel], d.xy, d.tri[sel], d.sheet[key], key))
    vias = [dict(i=int(a), j=int(b), g=1.0 / r, xy=tuple(d.xy[a]), record=dict(lower_node=int(a), upper_node=int(b)))
            for a, b, r in d.vias]
    return ElementOperator(len(d.xy), blocks, vias, 'constructed_discretisation')


def from_system(system):
    """Real-layout sparse_fem.SparseSystem: rows are contracted network nodes (via landings ideal), tid = running index
    over element blocks in system order, vias = system.lumped in order (cut centre from the via record)."""
    blocks, off = [], 0
    for blk in system.element_blocks:
        m = len(blk['tri'])
        b = _block(np.arange(off, off + m), blk['map'][blk['tri']], blk['xy'], blk['tri'], blk['sheet_rho'], blk['layer'])
        b['pid'] = blk['pid']
        blocks.append(b); off += m
    vias = [dict(i=int(i), j=int(j), g=float(g), xy=tuple(rec.get('center_um', (np.nan, np.nan))), record=rec)
            for i, j, g, rec in system.lumped]
    return ElementOperator(int(system.matrix.shape[0]), blocks, vias, 'sparse_fem.SparseSystem')
