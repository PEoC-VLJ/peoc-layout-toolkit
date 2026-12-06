"""Independent finite-volume reference for rectilinear passive layouts (SA-009 WP2, test C).

Written separately from the project's mesher, network assembly and solver: only numpy/scipy, a uniform square grid
and its own assembly. It implements the SAME physical model as the production extractor (stated, not inferred):
  - each conductor is a thin sheet with sheet resistance R_s (2-D, insulating outer edges);
  - every via cut is a lumped resistor R_cut between two ideal equipotential landing patches (the cut footprint on the
    lower and on the upper conductor);
  - each terminal is an ideal equipotential patch (marker footprint on its conductor);
  - A at 1 V, B at 0 V; R = 1 / I_A.
Discretisation: cell-centred, square cells of size d. Two free neighbours are joined by 1/R_s; a free cell next to an
equipotential patch by 2/R_s (the patch boundary is the shared cell edge, half a cell from the free centre). Every
rectangle coordinate must be a multiple of d (checked). Second-order for smooth fields; corner singularities reduce
the observed order, so results are reported per level and Richardson-extrapolated.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


def _check_grid(v, d):
    k = v / d
    if abs(k - round(k)) > 1e-6:
        raise ValueError(f'coordinate {v} is not a multiple of the cell size {d}')
    return int(round(k))


def solve(layers, cuts, term_a, term_b, d):
    """layers: {name: (R_s, [(x0, y0, x1, y1), ...])}; cuts: [(lower, upper, rect, R_cut)];
    term_a / term_b: (layer, rect). Returns dict(R, I_A, cut_currents, n_unknowns)."""
    rects = [r for _, rs in layers.values() for r in rs]
    X0 = min(r[0] for r in rects); Y0 = min(r[1] for r in rects)
    X1 = max(r[2] for r in rects); Y1 = max(r[3] for r in rects)
    for r in rects + [c[2] for c in cuts] + [term_a[1], term_b[1]]:
        for v in r:
            _check_grid(v, d)
    nx, ny = _check_grid(X1 - X0, d), _check_grid(Y1 - Y0, d)

    def cells(rect):
        i0, j0 = _check_grid(rect[0] - X0, d), _check_grid(rect[1] - Y0, d)
        i1, j1 = _check_grid(rect[2] - X0, d), _check_grid(rect[3] - Y0, d)
        return i0, j0, i1, j1

    names = list(layers)
    cov = {}
    for n in names:
        m = np.zeros((nx, ny), bool)
        for r in layers[n][1]:
            i0, j0, i1, j1 = cells(r); m[i0:i1, j0:j1] = True
        cov[n] = m
    # cell ids
    ids = {}; offset = 0
    for n in names:
        idx = -np.ones((nx, ny), np.int64); k = int(cov[n].sum())
        idx[cov[n]] = np.arange(offset, offset + k); ids[n] = idx; offset += k
    parent = np.arange(offset)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a

    patch_of = -np.ones(offset, np.int64)
    patches = []

    def make_patch(layer, rect):
        i0, j0, i1, j1 = cells(rect)
        sub = ids[layer][i0:i1, j0:j1]
        if (sub < 0).any():
            raise ValueError(f'patch {rect} on {layer} is not fully covered by the conductor')
        flat = sub.ravel()
        root = flat[0]
        for c in flat[1:]:
            ra, rb = find(root), find(int(c))
            if ra != rb:
                parent[rb] = ra
        patches.append(root)
        patch_of[flat] = len(patches) - 1
        return root

    pa = make_patch(*term_a); pb = make_patch(*term_b)
    cut_nodes = [(make_patch(lo, rect), make_patch(up, rect), rc) for lo, up, rect, rc in cuts]
    rows, cols, vals = [], [], []

    def link(a, b, g):
        rows.extend([a, b]); cols.extend([b, a]); vals.extend([g, g])

    for n in names:
        rs = layers[n][0]; idx = ids[n]
        for di, dj in ((1, 0), (0, 1)):
            a = idx[:nx - di, :ny - dj]; b = idx[di:, dj:]
            ok = (a >= 0) & (b >= 0)
            for u, v in zip(a[ok], b[ok]):
                pu, pv = patch_of[u] >= 0, patch_of[v] >= 0
                if pu and pv:
                    if find(int(u)) != find(int(v)):
                        raise ValueError('two different equipotential patches touch; not supported by this reference')
                    continue
                link(int(u), int(v), (2.0 if (pu or pv) else 1.0) / rs)
    for lo, up, rc in cut_nodes:
        link(int(lo), int(up), 1.0 / rc)
    # contract merged nodes
    root = np.array([find(i) for i in range(offset)])
    uniq, node = np.unique(root, return_inverse=True)
    r = node[np.array(rows)]; c = node[np.array(cols)]; g = np.array(vals)
    keep = r != c
    n_nodes = len(uniq)
    G = sp.coo_matrix((-g[keep], (r[keep], c[keep])), shape=(n_nodes, n_nodes)).tocsr()
    G = G + sp.diags(-np.asarray(G.sum(axis=1)).ravel())
    na, nb = node[find(int(pa))], node[find(int(pb))]
    V = np.zeros(n_nodes); V[na] = 1.0
    free = np.setdiff1d(np.arange(n_nodes), [na, nb])
    rhs = -G[free][:, [na]].toarray().ravel()
    V[free] = spla.spsolve(G[free][:, free].tocsc(), rhs)
    I = G[na] @ V
    I_a = float(I[0]) if np.ndim(I) else float(I)
    cut_i = [(V[node[find(int(lo))]] - V[node[find(int(up))]]) / rc for lo, up, rc in cut_nodes]
    return dict(R=1.0 / I_a, I_A=I_a, cut_currents=[float(x) for x in cut_i], n_unknowns=int(len(free)), d=d)


def richardson(levels):
    """levels: [(d, R)] with d halving. Returns (R_extrapolated, observed_order) from the last three levels."""
    (d0, r0), (d1, r1), (d2, r2) = levels[-3:]
    num, den = r1 - r0, r2 - r1
    if den == 0 or num == 0 or num / den <= 0:
        return r2, None
    p = np.log(abs(num / den)) / np.log(d0 / d1)
    return r2 + (r2 - r1) / ((d1 / d2) ** p - 1), float(p)
