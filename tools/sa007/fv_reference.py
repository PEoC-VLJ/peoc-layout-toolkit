"""SA-007 WP2A: independent passive reference - vertex-centred finite volume on a uniform square grid.

Independent of the project FEM: numpy/scipy only, no project import, own geometry rasterisation, assembly,
terminal/via treatment, post-processing. Same MODEL DEFINITION as the FEM (declared in
docs/SA-007/evidence/experimental_declaration.md):
  * sheet conductors on a set of layers, conductor = union of axis-aligned rectangles (grid aligned);
  * terminal = equipotential node set (all grid nodes in the closed footprint rectangle on its layer);
  * via cut = equipotential landing patch on the lower and on the upper layer (nodes in the closed cut
    rectangle), joined by a lumped resistance R_via.
Discretisation: nodes at (i h, j h); cell (i, j) = [i h, (i+1) h] x [j h, (j+1) h] belongs to a layer if its
centre lies in one of the layer's rectangles. The conductance of the edge between neighbouring nodes is
(1/Rs) * (number of the two cells adjacent to the edge that belong to the layer) / 2 (5-point FV stencil).
"""
from __future__ import annotations
import math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


class FVLayer:
    def __init__(self, name, rects, rs, h):
        self.name, self.rs, self.h = name, rs, h
        xs = [r[0] for r in rects] + [r[2] for r in rects]; ys = [r[1] for r in rects] + [r[3] for r in rects]
        self.x0, self.y0 = min(xs), min(ys)
        self.nx = int(round((max(xs) - self.x0) / h)); self.ny = int(round((max(ys) - self.y0) / h))
        cx = self.x0 + (np.arange(self.nx) + 0.5) * h; cy = self.y0 + (np.arange(self.ny) + 0.5) * h
        X, Y = np.meshgrid(cx, cy, indexing='ij')
        cell = np.zeros((self.nx, self.ny), bool)
        for (a, b, c, d) in rects:
            cell |= (X > a) & (X < c) & (Y > b) & (Y < d)
        self.cell = cell
        node = np.zeros((self.nx + 1, self.ny + 1), bool)
        node[:-1, :-1] |= cell; node[1:, :-1] |= cell; node[:-1, 1:] |= cell; node[1:, 1:] |= cell
        self.node = node

    def xy(self, i, j):
        return self.x0 + i * self.h, self.y0 + j * self.h

    def nodes_in(self, rect, tol=1e-9):
        a, b, c, d = rect
        i0 = max(0, math.ceil((a - self.x0) / self.h - tol)); i1 = min(self.nx, math.floor((c - self.x0) / self.h + tol))
        j0 = max(0, math.ceil((b - self.y0) / self.h - tol)); j1 = min(self.ny, math.floor((d - self.y0) / self.h + tol))
        out = [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1) if self.node[i, j]]
        return out


class FVProblem:
    """layers: {name: (rects, Rs)}; terminals: {'A': (layer, rect), 'B': (layer, rect)};
    vias: [(lower, upper, rect, R)]. Solves V_A = 1, V_B = 0."""

    def __init__(self, layers, terminals, vias, h):
        self.h = h
        self.L = {n: FVLayer(n, r, rs, h) for n, (r, rs) in layers.items()}
        off = 0; self.off = {}
        for n, l in self.L.items():
            self.off[n] = off; off += (l.nx + 1) * (l.ny + 1)
        self.n = off
        parent = np.arange(self.n)

        def find(a):
            r = a
            while parent[r] != r:
                r = parent[r]
            while parent[a] != r:
                parent[a], a = r, parent[a]
            return r

        def union(ids):
            r = find(ids[0])
            for k in ids[1:]:
                parent[find(k)] = r
            return r
        self.gid = lambda n, i, j: self.off[n] + i * (self.L[n].ny + 1) + j
        self.term = {}
        for t, (ln, rect) in terminals.items():
            ids = [self.gid(ln, i, j) for i, j in self.L[ln].nodes_in(rect)]
            if not ids:
                raise ValueError(f'terminal {t} has no node')
            self.term[t] = ids
        self.via_ids = []
        for lo, up, rect, R in vias:
            a = [self.gid(lo, i, j) for i, j in self.L[lo].nodes_in(rect)]; b = [self.gid(up, i, j) for i, j in self.L[up].nodes_in(rect)]
            if not a or not b:
                raise ValueError('via landing without nodes')
            self.via_ids.append((a, b, 1.0 / R))
        for ids in list(self.term.values()) + [x for v in self.via_ids for x in v[:2]]:
            union(ids)
        root = np.array([find(k) for k in range(self.n)])
        self.root = root
        U, Vv, Gg = [], [], []

        def add(u, v, g):
            U.append(np.atleast_1d(u)); Vv.append(np.atleast_1d(v)); Gg.append(np.atleast_1d(g).astype(float))
        self.edges = {}
        for n, l in self.L.items():
            c = l.cell.astype(float)
            # horizontal edges (i,j)-(i+1,j): adjacent cells (i, j-1), (i, j)
            cnt = np.zeros((l.nx, l.ny + 1)); cnt[:, :-1] += c; cnt[:, 1:] += c
            gh = cnt / 2 / l.rs
            cnt = np.zeros((l.nx + 1, l.ny)); cnt[:-1, :] += c; cnt[1:, :] += c
            gv = cnt / 2 / l.rs
            self.edges[n] = (gh, gv)
            I, J = np.nonzero(gh)
            add(self.gid(n, I, J), self.gid(n, I + 1, J), gh[I, J])
            I, J = np.nonzero(gv)
            add(self.gid(n, I, J), self.gid(n, I, J + 1), gv[I, J])
        for a, b, g in self.via_ids:
            add(a[0], b[0], g)
        u = root[np.concatenate(U)]; w = root[np.concatenate(Vv)]; g = np.concatenate(Gg)
        keep = (u != w) & (g != 0); u, w, g = u[keep], w[keep], g[keep]
        K = sp.csr_matrix((np.concatenate([g, g, -g, -g]), (np.concatenate([u, w, u, w]), np.concatenate([u, w, w, u]))),
                          shape=(self.n, self.n))
        used = np.unique(root[np.nonzero(np.asarray(abs(K).sum(axis=1)).ravel())[0]])
        ra, rb = root[self.term['A'][0]], root[self.term['B'][0]]
        unk = np.setdiff1d(used, [ra, rb])
        v = np.zeros(self.n); v[ra] = 1.0
        rhs = -(K[unk][:, [ra]].toarray().ravel())
        v[unk] = spla.spsolve(K[unk][:, unk].tocsc(), rhs)
        self.v = v[root]
        self.K = K
        flow = K @ v
        self.I = float(flow[ra])
        self.kcl_rel = float(np.max(np.abs(flow[unk]))) / abs(self.I)
        self.R = 1.0 / self.I
        self.n_unknowns = len(unk)

    def V(self, n):
        l = self.L[n]
        return self.v[self.off[n]:self.off[n] + (l.nx + 1) * (l.ny + 1)].reshape(l.nx + 1, l.ny + 1)

    def flux_x(self, n, xc, y0, y1):
        """Current in +x through x = xc (a node line), y in [y0, y1]; average of the two dual faces
        xc -/+ h/2, each face split into the half-cells it crosses (exact selection of [y0, y1])."""
        l = self.L[n]; V = self.V(n); h = self.h
        i = int(round((xc - l.x0) / h))
        tot = []
        for ii in (i - 1, i):                         # edge (ii, j) - (ii+1, j)
            s = 0.0
            for j in range(l.ny + 1):
                y = l.y0 + j * h
                dv = V[ii, j] - V[ii + 1, j]
                for jc, ylo, yhi in ((j - 1, y - h / 2, y), (j, y, y + h / 2)):
                    if 0 <= jc < l.ny and l.cell[ii, jc] and ylo >= y0 - 1e-9 and yhi <= y1 + 1e-9:
                        s += dv / l.rs / 2
            tot.append(s)
        return 0.5 * (tot[0] + tot[1]), tot

    def cell_K(self, n):
        l = self.L[n]; V = self.V(n); h = self.h
        dx = ((V[1:, :-1] - V[:-1, :-1]) + (V[1:, 1:] - V[:-1, 1:])) / (2 * h)
        dy = ((V[:-1, 1:] - V[:-1, :-1]) + (V[1:, 1:] - V[1:, :-1])) / (2 * h)
        return -dx / l.rs, -dy / l.rs

    def box_average(self, n, rect):
        l = self.L[n]; kx, ky = self.cell_K(n)
        a, b, c, d = rect
        cx = l.x0 + (np.arange(l.nx) + 0.5) * self.h; cy = l.y0 + (np.arange(l.ny) + 0.5) * self.h
        X, Y = np.meshgrid(cx, cy, indexing='ij')
        m = (X > a) & (X < c) & (Y > b) & (Y < d) & l.cell
        return dict(mean_abs_K=float(np.hypot(kx, ky)[m].mean()), mean_K=[float(kx[m].mean()), float(ky[m].mean())], cells=int(m.sum()))

    def via_currents(self):
        return [g * (self.v[a[0]] - self.v[b[0]]) for a, b, g in self.via_ids]


def richardson(vals, ratio=2.0):
    """vals at h, h/2, h/4 -> (extrapolated, observed order p, |extrapolated - finest|)."""
    a, b, c = vals
    d1, d2 = b - a, c - b
    if d2 == 0 or d1 == 0 or (d1 / d2) <= 0:
        return c, None, 0.0
    p = math.log(d1 / d2) / math.log(ratio)
    ext = c + d2 / (ratio ** p - 1)
    return ext, p, abs(ext - c)
