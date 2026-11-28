"""Sparse P1 FEM assembly and Dirichlet solve for passive resistive networks (SA-002).

Operator
    Each triangle e of a sheet with resistance R_s contributes
        G_e = (A_e / R_s) * B_e^T B_e,
    where B_e (2x3) holds the gradients of the three linear shape functions.
    Each lumped resistor R between nodes i, j contributes
        G_ii += 1/R, G_jj += 1/R, G_ij -= 1/R, G_ji -= 1/R.
    Entries are collected as COO triplets and summed into CSR.

Boundary conditions
    Terminal nodes carry prescribed potentials. They are eliminated:
        G_ff v_f = -G_fc v_c,
    and the terminal currents are recovered from the full operator, I = G v.
    Nodes in components that contain no terminal are floating: they are reported
    and removed. No conductance to ground is added anywhere.

Solvers
    'direct'  sparse LU (SuperLU) of the SPD reduced matrix; the numerical reference.
    'pcg'     conjugate gradient with Jacobi preconditioner (scipy), for the
              passive SPD system only. A future nonlinear Jacobian need not be SPD
              and must not be routed here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import time

import numpy as np
import scipy
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import scipy.sparse.linalg as spla


def _peak_memory_bytes():
    try:
        import psutil
        info = psutil.Process().memory_info()
        return int(getattr(info, 'peak_wset', 0) or getattr(info, 'rss', 0))
    except Exception:  # psutil is optional
        return None


def element_matrices(xy, triangles, sheet_resistance):
    """Return (rows, cols, values, areas) of all G_e = A_e/R_s B_e^T B_e, vectorised.

    xy: (N,2) node coordinates in um; triangles: (M,3) local node indices.
    The operator is dimensionless in geometry (um cancel), so G is in siemens.
    """
    xy = np.asarray(xy, dtype=float)
    tri = np.asarray(triangles, dtype=np.int64)
    a, b, c = (xy[tri[:, i]] for i in range(3))
    twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    if np.any(twice <= 0):
        # Orientation is irrelevant for G_e, degeneracy is not.
        if np.any(np.abs(twice) <= 1e-30):
            raise ValueError('Degenerate triangle in mesh')
    area = 0.5 * np.abs(twice)
    # Shape-function gradients: grad N_i = (y_j - y_k, x_k - x_j) / (2A_signed)
    bx = np.stack([b[:, 1] - c[:, 1], c[:, 1] - a[:, 1], a[:, 1] - b[:, 1]], axis=1) / twice[:, None]
    by = np.stack([c[:, 0] - b[:, 0], a[:, 0] - c[:, 0], b[:, 0] - a[:, 0]], axis=1) / twice[:, None]
    ge = (area / float(sheet_resistance))[:, None, None] * (bx[:, :, None] * bx[:, None, :] + by[:, :, None] * by[:, None, :])
    rows = np.repeat(tri, 3, axis=1)
    cols = np.tile(tri, (1, 3))
    return rows.ravel(), cols.ravel(), ge.reshape(len(tri), 9).ravel(), area, bx, by


@dataclass
class SparseSystem:
    """Assembled operator on contracted network node ids."""
    matrix: sp.csr_matrix
    node_ids: np.ndarray          # index -> network node id
    index: dict                   # network node id -> index
    element_blocks: list          # per mesh: dict(pid, layer, sheet_rho, map, area, bx, by, tri)
    lumped: list                  # (i_idx, j_idx, conductance, record)
    assembly_s: float
    provenance: dict = field(default_factory=dict)


class SortedIndex:
    """network node id -> matrix row for sorted unique ids (SA-005: same mapping as the
    former {node: row} dictionary, without one Python entry per node)."""
    def __init__(self, ids):
        self.ids = np.asarray(ids, dtype=np.int64)

    def rows(self, nodes):
        nodes = np.asarray(nodes, dtype=np.int64)
        r = np.searchsorted(self.ids, nodes)
        if len(nodes) and (np.any(r >= len(self.ids)) or np.any(self.ids[np.minimum(r, len(self.ids) - 1)] != nodes)):
            raise KeyError('node id not in the network')
        return r

    def __getitem__(self, node):
        r = int(np.searchsorted(self.ids, int(node)))
        if r >= len(self.ids) or int(self.ids[r]) != int(node):
            raise KeyError(node)
        return r

    def get(self, node, default=None):
        try:
            return self[node]
        except KeyError:
            return default

    def __contains__(self, node):
        return self.get(node) is not None

    def __len__(self):
        return len(self.ids)

    def items(self):
        return ((int(n), i) for i, n in enumerate(self.ids))

    def keys(self):
        return (int(n) for n in self.ids)


def assemble_network(network):
    """Assemble the FEM + lumped-via operator of a ResistiveNetwork as CSR.

    Uses the meshes and contracted node maps produced by build_network, so terminal
    and via-landing contraction is identical to the original edge-based path.
    """
    t0 = time.perf_counter()
    ids = np.array(sorted(network.nodes), dtype=np.int64)
    index = SortedIndex(ids)
    rows, cols, vals, blocks = [], [], [], []
    for pid, mesh in network.meshes.items():
        gmap = index.rows(network.mesh_node_map[pid])
        r, c, v, area, bx, by = element_matrices(mesh.nodes, mesh.triangles, mesh.sheet_rho)
        rows.append(gmap[r]); cols.append(gmap[c]); vals.append(v)
        blocks.append(dict(pid=pid, layer=mesh.provenance.get('layer'), sheet_rho=float(mesh.sheet_rho),
                           map=gmap, tri=np.asarray(mesh.triangles, dtype=np.int64), area=area, bx=bx, by=by,
                           xy=np.asarray(mesh.nodes, dtype=float)))
    lumped = []
    for record in network.provenance.get('via_branches', []):
        i, j, g = index[int(record['lower_node'])], index[int(record['upper_node'])], float(record['conductance_s'])
        if not math.isfinite(g) or g <= 0:
            raise ValueError('Lumped conductance must be finite and positive')
        if i == j:
            continue  # both landings contracted into one ideal node: carries no current
        rows.append(np.array([i, j, i, j])); cols.append(np.array([i, j, j, i])); vals.append(np.array([g, g, -g, -g]))
        lumped.append((i, j, g, record))
    n = len(ids)
    matrix = sp.coo_matrix((np.concatenate(vals) if vals else np.zeros(0),
                            (np.concatenate(rows) if rows else np.zeros(0, int),
                             np.concatenate(cols) if cols else np.zeros(0, int))), shape=(n, n)).tocsr()
    matrix.sum_duplicates()
    return SparseSystem(matrix, ids, index, blocks, lumped, time.perf_counter() - t0)


def matrix_from_edges(network):
    """CSR Laplacian built from network.edges (the original solver's operator)."""
    ids = np.array(sorted(network.nodes), dtype=np.int64)
    index = {int(n): i for i, n in enumerate(ids)}
    keys = list(network.edges)
    u = np.array([index[k[0]] for k in keys], dtype=np.int64)
    v = np.array([index[k[1]] for k in keys], dtype=np.int64)
    g = np.array([network.edges[k] for k in keys], dtype=float)
    n = len(ids)
    rows = np.concatenate([u, v, u, v]); cols = np.concatenate([u, v, v, u]); vals = np.concatenate([g, g, -g, -g])
    return sp.coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr(), ids, index


@dataclass
class DirichletSolution:
    status: str                      # SOLVED | OPEN | SHORT | NOT_CONVERGED
    potentials: np.ndarray | None    # full-length vector (NaN on floating nodes)
    terminal_currents: dict          # name -> current into the network [A]
    method: str
    converged: bool
    iterations: int | None
    relative_residual: float | None
    n_free: int
    nnz_reduced: int
    floating_nodes: int
    floating_components: int
    timings_s: dict
    peak_memory_bytes: int | None
    active: np.ndarray | None = None
    notes: list = field(default_factory=list)


FACTOR_RESIDUAL_TOL = 1e-10


def factorize_spd(a, rhs_check=None):
    """Sparse LU for a symmetric positive (semi)definite passive operator.

    First choice (SA-002): SuperLU symmetric mode, MMD on A^T + A, no pivoting
    (diag_pivot_thresh = 0) -- fast and exact for SPD matrices. It is only valid for
    SPD input, so it is verified: the relative residual of a probe solve must be below
    FACTOR_RESIDUAL_TOL and the factor finite. Otherwise SuperLU is re-run with its
    default COLAMD ordering and partial pivoting, and the fallback is recorded.
    Returns (solve, info)."""
    a = a.tocsc()
    n = a.shape[0]
    probe = np.ones(n) if rhs_check is None else rhs_check
    bnorm = float(np.linalg.norm(probe)) or 1.0
    reason = None
    try:
        lu = spla.splu(a, permc_spec='MMD_AT_PLUS_A', diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
        x = lu.solve(probe)
        res = float(np.linalg.norm(a @ x - probe) / bnorm)
        if not np.all(np.isfinite(x)) or not res < FACTOR_RESIDUAL_TOL:
            reason = f'no-pivot symmetric LU rejected (relative residual {res:.3e})'
    except RuntimeError as exc:  # exactly singular pivot
        reason = f'no-pivot symmetric LU failed ({exc})'
    if reason is None:
        return lu.solve, dict(factor_nnz=lu.L.nnz + lu.U.nnz, ordering='MMD_AT_PLUS_A/no-pivot', fallback=None)
    lu = spla.splu(a)  # COLAMD + partial pivoting
    x = lu.solve(probe)
    res = float(np.linalg.norm(a @ x - probe) / bnorm)
    if not np.all(np.isfinite(x)) or not res < FACTOR_RESIDUAL_TOL:
        raise ArithmeticError(f'{reason}; partial-pivot LU also failed (relative residual {res:.3e})')
    return lu.solve, dict(factor_nnz=lu.L.nnz + lu.U.nnz, ordering='COLAMD/partial-pivot',
                          fallback=reason + '; used COLAMD + partial pivoting')


def check_pcg_applicable(a):
    """Jacobi-PCG needs a symmetric matrix and an SPD preconditioner (positive diagonal).
    The reduced passive operator of a connected network with Dirichlet terminals is SPD;
    anything else is refused rather than iterated."""
    asym = abs(a - a.T)
    scale = float(abs(a).max()) or 1.0
    if asym.nnz and float(asym.max()) > 1e-12 * scale:
        raise ArithmeticError('PCG refused: operator is not symmetric')
    if np.any(a.diagonal() <= 0):
        raise ArithmeticError('PCG refused: non-positive diagonal (Jacobi preconditioner not SPD)')


def solve_dirichlet(matrix, terminals, *, method='direct', rtol=1e-12, maxiter=None):
    """Solve G v = 0 on free nodes with prescribed terminal potentials.

    terminals: dict name -> (list of node indices, potential V). Each list is one
    ideal electrode; normally a single contracted node.
    """
    t = {}
    n = matrix.shape[0]
    fixed = {}
    for name, (nodes, volt) in terminals.items():
        for k in nodes:
            if k in fixed and fixed[k][1] != volt:
                return DirichletSolution('SHORT', None, {}, method, False, None, None, 0, 0, 0, 0, t, _peak_memory_bytes())
            fixed[int(k)] = (name, float(volt))
    t0 = time.perf_counter()
    pattern = matrix.copy(); pattern.data = np.abs(pattern.data); pattern.eliminate_zeros()
    ncomp, labels = csgraph.connected_components(pattern, directed=False)
    term_comps = {name: {int(labels[k]) for k in nodes} for name, (nodes, _) in terminals.items()}
    names = list(terminals)
    shared = set.intersection(*term_comps.values()) if term_comps else set()
    t['connectivity'] = time.perf_counter() - t0
    if not shared:
        return DirichletSolution('OPEN', None, {}, method, False, None, None, 0, 0, 0, ncomp, t, _peak_memory_bytes())
    terminal_components = set().union(*term_comps.values())
    active = np.isin(labels, list(terminal_components))
    floating = int((~active).sum())
    floating_components = ncomp - len(terminal_components)
    is_fixed = np.zeros(n, bool); vfix = np.zeros(n)
    for k, (_, volt) in fixed.items():
        is_fixed[k] = True; vfix[k] = volt
    free = np.where(active & ~is_fixed)[0]
    fixed_idx = np.where(is_fixed)[0]
    v = np.full(n, np.nan); v[fixed_idx] = vfix[fixed_idx]
    t0 = time.perf_counter()
    gff = matrix[free][:, free].tocsc() if method == 'direct' else matrix[free][:, free].tocsr()
    rhs = -(matrix[free][:, fixed_idx] @ vfix[fixed_idx])
    t['reduce'] = time.perf_counter() - t0
    iterations = None; converged = True; notes = []
    if len(free) == 0:
        x = np.zeros(0); t['factorise'] = t['solve'] = 0.0
    elif method == 'direct':
        t0 = time.perf_counter()
        solve, info = factorize_spd(gff)
        t['factorise'] = time.perf_counter() - t0
        t['factor_nnz'] = float(info['factor_nnz'])
        t0 = time.perf_counter(); x = solve(rhs); t['solve'] = time.perf_counter() - t0
        if info['fallback']:
            notes.append(info['fallback'])
    elif method == 'pcg':
        t0 = time.perf_counter()
        check_pcg_applicable(gff)
        d = gff.diagonal()
        precond = spla.LinearOperator(gff.shape, matvec=lambda r: r / d, dtype=float)
        t['factorise'] = time.perf_counter() - t0
        count = [0]
        def callback(_):
            count[0] += 1
        t0 = time.perf_counter()
        x, info = spla.cg(gff, rhs, rtol=rtol, atol=0.0, maxiter=maxiter or 20 * len(free), M=precond, callback=callback)
        t['solve'] = time.perf_counter() - t0
        iterations = count[0]; converged = info == 0
    else:
        raise ValueError(f'Unknown method {method!r}')
    bnorm = float(np.linalg.norm(rhs)) or 1.0
    residual = float(np.linalg.norm(gff @ x - rhs) / bnorm) if len(free) else 0.0
    v[free] = x
    vv = np.where(active, v, 0.0)
    injected = matrix @ vv
    currents = {name: float(sum(injected[k] for k in set(nodes))) for name, (nodes, _) in terminals.items()}
    status = 'SOLVED' if converged else 'NOT_CONVERGED'
    return DirichletSolution(status, v, currents, method, converged, iterations, residual, len(free), int(gff.nnz),
                             floating, floating_components, t, _peak_memory_bytes(), active, notes)


def conservation(system, solution, terminal_names):
    """KCL, terminal balance and two independent power totals.

    Normalisation: free-node KCL residual = max |(G v)_i| over free nodes / |I_A|;
    terminal imbalance = |sum of terminal currents| / |I_A|;
    power error = |P_metal + P_vias - dV*I_A| / (dV*I_A), with P_metal from element
    energies v_e^T G_e v_e and P_vias from g (v_i - v_j)^2.
    """
    v = np.where(solution.active, solution.potentials, 0.0)
    injected = system.matrix @ v
    names = list(terminal_names)
    ia = solution.terminal_currents[names[0]]
    terminal_nodes = set()
    for name in names:
        terminal_nodes |= set(terminal_names[name])
    free = [k for k in np.where(solution.active)[0] if k not in terminal_nodes]
    kcl = float(np.max(np.abs(injected[free])) / abs(ia)) if free else 0.0
    imbalance = abs(sum(solution.terminal_currents.values())) / abs(ia)
    layer_power = {}
    p_metal = 0.0
    for blk in system.element_blocks:
        ve = v[blk['map']][blk['tri']]
        gx = np.einsum('ij,ij->i', blk['bx'], ve); gy = np.einsum('ij,ij->i', blk['by'], ve)
        pe = blk['area'] * (gx * gx + gy * gy) / blk['sheet_rho']
        p = float(pe.sum()); p_metal += p
        layer_power[blk['layer']] = layer_power.get(blk['layer'], 0.0) + p
    p_vias = float(sum(g * (v[i] - v[j]) ** 2 for i, j, g, _ in system.lumped))
    return dict(kcl_free_node_normalised=kcl, terminal_imbalance_relative=imbalance,
                p_metal_w=p_metal, p_vias_w=p_vias, layer_power_w=layer_power)


def environment():
    import platform, sys
    return dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                platform=platform.platform(), processor=platform.processor())
