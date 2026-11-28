"""Exact sparse static condensation of the passive FEM operator (SA-005, WP4 option C).

Why
    The SA-003 global Schur complement onto all ports is dense: n_ports^2 couplings and an
    n_ports^2 / 2 element netlist (Test F measurements, docs/SA-005). With contact-row
    segmentation n_ports = 11 * 14 * units + 2, so NG200 (3082 ports) already needs a
    4.7M element multiport and NG1000 (15402 ports) is out of reach.

What
    Interior nodes are eliminated in levels. Each level picks an INDEPENDENT set E of
    low-degree interior nodes (no two adjacent), so K_EE is diagonal and the exact Schur
    complement onto the remaining nodes R is
        K'_RR = K_RR - K_RE diag(K_EE)^-1 K_ER,
    computed with sparse products (no approximation, nothing dropped). Fill is controlled by
    the degree cap: a node of degree d adds at most d(d-1)/2 couplings among its
    neighbours. Levels stop when the eliminable fraction becomes small or the nonzero
    count would grow beyond a factor. The retained set = all ports + the interior nodes not
    eliminated; it keeps EXPLICIT SPARSE GLOBAL CONNECTIVITY (each retained node couples to
    its geometric neighbourhood only).

    Exactness: the reduced operator has the same Schur complement onto the ports as the
    unreduced matrix (Gaussian elimination in another order). This is checked against the
    unreduced system with an independent factorisation (port currents, energy) and, for
    small cases, against the SA-003 dense Schur complement (Test C).

    Signed couplings are kept (positive off-diagonals of obtuse P1 triangles and of the
    eliminated levels are counted, never clipped). The diagonal policy of SA-003 is applied
    and audited per row: the netlist is pairwise (diagonal = -sum of off-diagonals) and the
    implied diagonal change must stay below REDUCTION_BUDGET relative to the row's
    cancellation scale.

    Recovery: eliminated node potentials are recovered level by level in reverse,
    v_E = -diag(K_EE)^-1 K_ER v_R, which is exact; FieldSolution additionally re-solves the
    ORIGINAL K_II system with an independent factorisation (SA-004 recovery check).
"""
from __future__ import annotations
from dataclasses import dataclass, field
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import scipy.sparse.linalg as spla

from .mos_coupled import REDUCTION_BUDGET, _pairwise_energy


@dataclass
class SparseReduction:
    ports: list                 # retained circuit node names (true ports first, then kept interior 'n<row>')
    port_index: dict            # retained name -> row of the full matrix
    k_red: sp.csr_matrix        # sparse reduced operator on the retained nodes (order of `ports`)
    levels: list                # [(E_rows, K_ER (|E| x n_full, original columns), d)] in elimination order
    interior: np.ndarray        # eliminated rows (full matrix), all levels
    excluded: np.ndarray        # rows of floating components (no port)
    matrix: object              # full CSR operator
    true_ports: list            # names of the electrical ports (external + device access)
    checks: dict = field(default_factory=dict)
    timings_s: dict = field(default_factory=dict)
    kind: str = 'sparse_static_condensation'

    def recover(self, v_retained):
        """Full potential vector from the retained-node potentials (NaN on floating rows)."""
        v = np.full(self.matrix.shape[0], np.nan)
        r = np.array([self.port_index[p] for p in self.ports])
        v[r] = v_retained
        for e_rows, k_er, d in reversed(self.levels):
            v[e_rows] = -(k_er @ np.nan_to_num(v)) / d
        return v

    def port_schur(self):
        """Dense Schur complement onto the true ports (small cases / Test C only)."""
        names = self.ports
        np_ = len(self.true_ports)
        k = self.k_red.tocsc()
        if len(names) == np_:
            return k.toarray()
        kpp = k[:np_, :np_].toarray(); kpi = k[:np_, np_:]; kii = k[np_:, np_:]
        lu = spla.splu(kii.tocsc())
        return kpp - kpi @ lu.solve(kpi.T.toarray())


def _independent_set(adj, cand, deg):
    """Deterministic maximal-ish independent set among candidate rows: a candidate is taken if
    its key (degree, row) is smaller than the key of every candidate neighbour."""
    n = adj.shape[0]
    key = np.where(cand, deg.astype(np.float64) * n + np.arange(n), np.inf)
    # min key over candidate neighbours
    a = adj.tocsr()
    nb_min = np.full(n, np.inf)
    if a.nnz:
        rows = np.repeat(np.arange(n), np.diff(a.indptr))
        vals = key[a.indices]
        np.minimum.at(nb_min, rows, vals)
    return cand & (key < nb_min)


def reduce_sparse(matrix, port_rows: dict, *, degree_cap=10, max_levels=40, min_fraction=0.01, max_nnz_growth=2.5,
                  verify=True, n_random=6, seed=0):
    """Exact multilevel independent-set condensation onto ports + kept interior nodes."""
    t = {}
    t0 = time.perf_counter()
    m = sp.csr_matrix(matrix, dtype=float)
    n = m.shape[0]
    rows = list(port_rows.values())
    if len(set(rows)) != len(rows):
        raise ValueError('Two ports share one ideal node (short)')
    pattern = m.copy(); pattern.data = np.abs(pattern.data); pattern.eliminate_zeros()
    ncomp, labels = csgraph.connected_components(pattern, directed=False)
    port_comps = {int(labels[r]) for r in rows}
    active = np.isin(labels, list(port_comps))
    excluded = np.where(~active)[0]
    act_rows = np.where(active)[0]
    offm = (m - sp.diags(m.diagonal())).tocsr(); offm.eliminate_zeros()
    checks = dict(full_nodes=int(n), retained_ports=len(rows), excluded_floating_nodes=int(len(excluded)),
                  excluded_floating_components=int(ncomp - len(port_comps)), port_components=len(port_comps),
                  original_positive_off_diagonals=int((offm.data > 0).sum() // 2), original_off_diagonals=int(offm.nnz // 2),
                  original_nnz=int(m.nnz), degree_cap=degree_cap,
                  original_operator_note='positive off-diagonal couplings (obtuse triangles) are kept: not assumed an M-matrix')
    # work on the active sub-matrix; `orig` maps working index -> full row
    orig = act_rows.copy()
    k = m[act_rows][:, act_rows].tocsr()
    protected = np.isin(orig, rows)
    levels = []
    nnz0 = k.nnz
    lvl_rec = []
    t['partition_s'] = time.perf_counter() - t0
    t0 = time.perf_counter()
    for level in range(max_levels):
        off = k - sp.diags(k.diagonal()); off.eliminate_zeros()
        deg = np.diff(off.indptr)
        cand = (~protected) & (deg <= degree_cap) & (k.diagonal() > 0)
        if not cand.any():
            break
        sel = _independent_set(off, cand, deg)
        ne = int(sel.sum())
        eliminable = int((~protected).sum())
        if ne == 0 or ne < min_fraction * max(eliminable, 1):
            break
        e = np.flatnonzero(sel); r = np.flatnonzero(~sel)
        d = k.diagonal()[e]
        k_re = k[r][:, e]; k_er = k[e][:, r]
        k_rr = k[r][:, r]
        k_new = (k_rr - k_re @ sp.diags(1.0 / d) @ k_er).tocsr()
        if k_new.nnz > max_nnz_growth * nnz0:
            break
        k_new.sum_duplicates()
        # record for recovery with ORIGINAL column numbering
        ker_full = sp.csr_matrix((k_er.data, orig[r][k_er.indices], k_er.indptr), shape=(ne, n))
        levels.append((orig[e].copy(), ker_full, d.copy()))
        lvl_rec.append(dict(level=level, eliminated=ne, remaining=int(len(r)), nnz=int(k_new.nnz)))
        k = k_new; orig = orig[r]; protected = protected[r]
    t['elimination_s'] = time.perf_counter() - t0
    # order: true ports first (in port_rows order), then kept interior
    pos = {int(o): i for i, o in enumerate(orig)}
    names = list(port_rows)
    perm = [pos[int(port_rows[nm])] for nm in names]
    kept = [i for i, o in enumerate(orig) if not protected[i]]
    perm += kept
    names += [f'n{int(orig[i])}' for i in kept]
    k = k[perm][:, perm].tocsr()
    orig = orig[perm]
    scale = float(np.max(np.abs(k.diagonal()))) or 1.0
    asym = float(abs(k - k.T).max()) / scale if k.nnz else 0.0
    k = (0.5 * (k + k.T)).tocsr()
    diag = k.diagonal()
    offk = (k - sp.diags(diag)).tocsr(); offk.eliminate_zeros()
    rowsum = np.asarray(k.sum(axis=1)).ravel()
    canc = np.abs(diag) + np.asarray(abs(offk).sum(axis=1)).ravel()
    per_row = float(np.max(np.abs(rowsum) / np.where(canc > 0, canc, 1.0)))
    correction = float(np.max(np.abs(rowsum))) / scale
    new_diag = -np.asarray(offk.sum(axis=1)).ravel()
    k_pol = (offk + sp.diags(new_diag)).tocsr()
    b = REDUCTION_BUDGET
    interior = np.concatenate([lv[0] for lv in levels]) if levels else np.zeros(0, np.int64)
    checks.update(levels=lvl_rec, retained_nodes=int(len(names)), retained_internal_nodes=int(len(kept)),
                  eliminated_nodes=int(len(interior)), reduced_nnz=int(k_pol.nnz), reduced_off_diagonals=int(offk.nnz // 2),
                  reduced_positive_off_diagonals=int((offk.data > 0).sum() // 2),
                  asymmetry_relative=asym, diagonal_roundoff_correction_relative=correction,
                  diagonal_correction_vs_cancellation_scale_max=per_row,
                  diagonal_policy='pairwise netlist: diagonal = -(sum of off-diagonals); change recorded and bounded per row by '
                                  'the row cancellation scale (|K_ii| + sum_j |K_ij|)',
                  error_budget=dict(b), operator_scale_s=scale, symmetrised=True,
                  method='multilevel independent-set static condensation (exact Schur complement, sparse, nothing dropped)')
    if asym > b['asymmetry_vs_operator_scale'] or correction > b['diagonal_correction_vs_operator_scale'] \
            or per_row > b['diagonal_correction_vs_cancellation_scale']:
        raise ArithmeticError(f'Sparse reduction failed checks: asym {asym:.2e}, diagonal correction {correction:.2e} '
                              f'(per-row {per_row:.2e})')
    red = SparseReduction(names, {nm: int(o) for nm, o in zip(names, orig)}, k_pol, levels, interior, excluded, m,
                          list(port_rows), checks, t)
    if verify:
        t0 = time.perf_counter()
        red.checks['unreduced_verification'] = verify_sparse(red, n_random=n_random, seed=seed)
        t['verification_s'] = time.perf_counter() - t0
        v = red.checks['unreduced_verification']
        if v['max_port_current_relative'] > b['port_current_vs_unreduced'] or v['max_energy_relative'] > b['energy_vs_unreduced']:
            raise ArithmeticError(f"Sparse reduction exceeds the error budget against the unreduced system: port current "
                                  f"{v['max_port_current_relative']:.2e}, energy {v['max_energy_relative']:.2e}")
        passive = v.get('min_energy_w_per_v2', 0.0) >= 0
        red.checks['passive'] = passive
    return red


def _dirichlet_currents(k, port_idx, vp):
    """Port currents and energy with ports fixed, all other rows of k free."""
    n = k.shape[0]
    free = np.setdiff1d(np.arange(n), port_idx)
    v = np.zeros(n); v[port_idx] = vp
    if len(free):
        kff = k[free][:, free].tocsc(); kfp = k[free][:, port_idx]
        lu = spla.splu(kff, permc_spec='COLAMD')
        v[free] = lu.solve(-(kfp @ vp))
    cur = k[port_idx] @ v
    return cur, v


def verify_sparse(red, *, n_random=6, seed=0):
    """Port currents / energy of the reduced vs the UNREDUCED operator for representative port
    vectors (unit excitations of the first and last port and random vectors), with separate
    factorisations of the two systems."""
    rng = np.random.default_rng(seed)
    np_ = len(red.true_ports)
    full_ports = np.array([red.port_index[p] for p in red.true_ports])
    active = np.setdiff1d(np.arange(red.matrix.shape[0]), red.excluded)
    kf = red.matrix[active][:, active].tocsr()
    pos = {int(a): i for i, a in enumerate(active)}
    fp = np.array([pos[int(r)] for r in full_ports])
    vecs = []
    e0 = np.zeros(np_); e0[0] = 1.0; vecs.append(e0)
    e1 = np.zeros(np_); e1[-1] = 1.0; vecs.append(e1)
    vecs += [rng.standard_normal(np_) for _ in range(n_random)]
    up = sp.triu(kf, k=1).tocoo()
    worst_i = worst_e = 0.0; emin = np.inf
    opscale = red.checks['operator_scale_s']
    cg, _ = _dirichlet_currents(red.k_red, np.arange(np_), np.ones(np_))
    gauge = float(np.max(np.abs(cg))) / opscale
    for vp in vecs:
        cf, vfull = _dirichlet_currents(kf, fp, vp)
        cr, vred = _dirichlet_currents(red.k_red, np.arange(np_), vp)
        sc = max(float(np.max(np.abs(cf))), opscale * float(np.max(np.abs(vp))))
        worst_i = max(worst_i, float(np.max(np.abs(cf - cr))) / sc)
        ef = _pairwise_energy(up, vfull)
        ur = sp.triu(red.k_red, k=1).tocoo()
        er = _pairwise_energy(ur, vred)
        emin = min(emin, ef)
        worst_e = max(worst_e, abs(ef - er) / (abs(ef) or 1.0))
    return dict(vectors=len(vecs), max_port_current_relative=worst_i, max_energy_relative=worst_e, min_energy_w_per_v2=emin,
                gauge_mode_max_current_relative=gauge,
                normalisation='current error / max(max|I_full|, operator scale x max|v|); energies in the pairwise form',
                method='Dirichlet solves of the reduced and the unreduced operator with separate SuperLU COLAMD factorisations')


def sparse_multiport_netlist(k_red, node_names, prefix='PEX'):
    """Pairwise exact SPICE representation of a sparse reduced Laplacian (as multiport_netlist)."""
    up = sp.triu(k_red, k=1).tocoo()
    lines, nres, nvccs = [], 0, 0
    for i, j, kij in zip(up.row.tolist(), up.col.tolist(), up.data.tolist()):
        g = -kij
        if g == 0.0:
            continue
        a, b = node_names[i], node_names[j]
        if g > 0:
            lines.append(f'R{prefix}{i}_{j} {a} {b} {1.0 / g:.17g}'); nres += 1
        else:
            lines.append(f'G{prefix}{i}_{j} {a} {b} {a} {b} {g:.17g}'); nvccs += 1
    return lines, dict(resistors=nres, signed_vccs=nvccs,
                       representation='pairwise exact (sparse): K_ij = -g -> R = 1/g (g > 0) or self-controlled VCCS gm = g (g < 0)')


def parse_sparse_multiport(lines, node_names, prefix='PEX'):
    idx = {nm: i for i, nm in enumerate(node_names)}
    r, c, v = [], [], []
    for line in lines:
        f = line.split()
        if f[0].startswith('R' + prefix):
            g = 1.0 / float(f[3])
        elif f[0].startswith('G' + prefix):
            if f[1:3] != f[3:5]:
                raise ValueError('VCCS must be self-controlled')
            g = float(f[5])
        else:
            continue
        a, b = idx[f[1]], idx[f[2]]
        r += [a, b, a, b]; c += [a, b, b, a]; v += [g, g, -g, -g]
    n = len(node_names)
    return sp.csr_matrix((v, (r, c)), shape=(n, n))
