"""Pair queries on one common model: methods M, F, S at identical PAIR_EQUIPOTENTIAL semantics (SA-011 CP2).

M  repeated direct pair solve: resistance.sparse_fem.solve_dirichlet on the common operator with the A rows at 1 V and
   the B rows at 0 V (node lists, no contraction), every other row free. One sparse factorisation per pair.
F  reusable monolithic method: one grounded sparse factorisation per connected component, then the contact response
   block Z_UU = (G_g^-1)[U, U] for the deduplicated contact rows U of all valid candidates, computed by streamed
   bounded RHS batches (only the U rows of each solution batch are kept). Per pair the exact bordered system
       [ Z_FF  1 ] [ i_F ]   [ t ]
       [ 1^T   0 ] [  c  ] = [ 0 ],  F = A u B, t = 1 on A rows, 0 on B rows,   I_A = sum_A i_F,  R = 1 / I_A
   is solved densely (LU) with a residual check and a 1-norm condition estimate. Unused candidates stay free nodes.
   If the residual exceeds BORDER_RESIDUAL_TOL or the condition estimate exceeds BORDER_COND_MAX the pair is re-solved
   with M (verified fallback, counted).
S  exact spatial reduction (explorer.partition.SpatialReduction on the element operator of the same system, every
   candidate row retained), pair solve on the reduced operator; one reduced factorisation per pair.
No dense global inverse or pseudoinverse is formed by any method.
"""
from __future__ import annotations

import itertools
import math
import time

import numpy as np
import scipy.linalg as sla
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph

from ..resistance.sparse_fem import factorize_spd, solve_dirichlet
from .contract import PAIR_STATUS, QuantityResult
from .ledger import BudgetExceeded
from .operator import from_system
from .partition import SpatialReduction, assign_slices

BORDER_RESIDUAL_TOL = 1e-10
BORDER_COND_MAX = 1e12
RHS_BATCH_BYTES = 256 * 2 ** 20


def components(matrix):
    pat = matrix.copy(); pat.data = np.abs(pat.data); pat.eliminate_zeros()
    return csgraph.connected_components(pat, directed=False)[1]


# ================================================================================================ classification
def classify(model, a, b, labels):
    """Pair class in the fixed order INVALID, INACCESSIBLE, OVERLAPPING, ELECTRICALLY_EQUIVALENT, DISCONNECTED,
    VALID_DISTINCT (contract.PAIR_CLASSES). a, b: BoundCandidate."""
    from .assembly import candidate_region
    def out(cls, why):
        return cls, PAIR_STATUS[cls], why
    for c in (a, b):
        if c.status == 'INVALID':
            return out('INVALID', f'{c.cand.stable_id}: {c.reason}')
    for c in (a, b):
        if c.status == 'INACCESSIBLE':
            return out('INACCESSIBLE', f'{c.cand.stable_id}: {c.reason}')
    if a.gds == b.gds:
        ra, rb = candidate_region(a.cand), candidate_region(b.cand)
        if not (ra & rb).is_empty() or not ra.interacting(rb).is_empty():
            return out('OVERLAPPING', 'footprints on one conductor overlap or touch')
    if np.intersect1d(a.rows, b.rows).size:
        return out('ELECTRICALLY_EQUIVALENT', 'footprints share an ideal equipotential node (e.g. one via landing patch)')
    if labels[a.rows[0]] != labels[b.rows[0]]:
        return out('DISCONNECTED', 'different electrical components')
    return out('VALID_DISTINCT', '')


# ================================================================================================ method M
def direct_pair(model, a, b, ledger=None, fixture=None, keep_potential=False):
    if ledger is not None:
        ledger.charge('direct_pair_factorisations', fixture=fixture)
    t0 = time.perf_counter()
    sol = solve_dirichlet(model.system.matrix, {'A': (a.rows.tolist(), 1.0), 'B': (b.rows.tolist(), 0.0)})
    dt = time.perf_counter() - t0
    if sol.status != 'SOLVED':
        return dict(status=sol.status, R=None, time_s=dt)
    ia = sol.terminal_currents['A']
    out = dict(status='OK', R=1.0 / ia, I_A=ia, I_B=sol.terminal_currents['B'], time_s=dt,
               residual=sol.relative_residual, factor_nnz=sol.timings_s.get('factor_nnz'), n_free=sol.n_free,
               timings_s={k: v for k, v in sol.timings_s.items() if k != 'factor_nnz'})
    if keep_potential:
        out['v'] = np.where(sol.active, sol.potentials, np.nan)
        out['active'] = sol.active
    return out


# ================================================================================================ method F
class ContactResponse:
    """Streamed contact-response storage for the reusable monolithic method F."""

    def __init__(self, model, bound=None, ledger=None, fixture=None, batch_bytes=RHS_BATCH_BYTES):
        t_all = time.perf_counter()
        self.model = model
        g = model.system.matrix.tocsr()
        self.labels = components(g)
        bs = model.valid() if bound is None else bound
        self.U = model.unique_contact_rows(bs)                    # deduplicated contact rows
        if ledger is not None:
            ledger.check_contact_nodes(len(self.U))
        self.upos = {int(r): k for k, r in enumerate(self.U)}
        self.Z = np.zeros((len(self.U), len(self.U)))
        self.stats = dict(unique_contact_rows=int(len(self.U)), factorisations=0, rhs_solves=0, factor_nnz=0,
                          batches=0, z_bytes=int(self.Z.nbytes), fallbacks=0, bordered_systems=0)
        self.timings_s = dict(factorise=0.0, rhs=0.0)
        self.ref = {}
        self._solvers = {}
        for comp in np.unique(self.labels[self.U]):
            rows = np.flatnonzero(self.labels == comp)
            u_c = self.U[self.labels[self.U] == comp]
            free = np.setdiff1d(rows, u_c, assume_unique=True)
            ref = int(free[0]) if len(free) else int(u_c[0])
            self.ref[int(comp)] = ref
            keep = rows[rows != ref]
            pos = np.searchsorted(keep, u_c)                        # positions of U rows in the grounded block
            ok = (pos < len(keep)) & (keep[np.minimum(pos, len(keep) - 1)] == u_c)
            t0 = time.perf_counter()
            gk = g[keep][:, keep].tocsc()
            # Backward-error probe b = G_g r (r fixed pseudo-random): the production default probe (all-ones RHS)
            # measures forward accuracy amplified by cond(G_g), which for a single-node ground on fine meshes exceeds
            # FACTOR_RESIDUAL_TOL although the factorisation is backward stable (SA-011 CP2 finding). The ones-probe
            # residual is still computed and reported; F is verified against M (P1) and by the bordered residual.
            r = np.random.default_rng(12345).standard_normal(gk.shape[0])
            solve, info = factorize_spd(gk, rhs_check=gk @ r)
            x1 = solve(np.ones(gk.shape[0]))
            self.stats.setdefault('grounded_factorisations', []).append(dict(
                component=int(comp), n=int(gk.shape[0]), ordering=info['ordering'], fallback=info['fallback'],
                backward_probe_relative_residual=float(np.linalg.norm(gk @ solve(gk @ r) - gk @ r) / np.linalg.norm(gk @ r)),
                ones_probe_relative_residual=float(np.linalg.norm(gk @ x1 - 1.0) / math.sqrt(gk.shape[0])),
                ones_probe_solution_inf_norm=float(np.max(np.abs(x1)))))
            self._solvers[int(comp)] = (solve, keep, rows)
            self.timings_s['factorise'] += time.perf_counter() - t0
            self.stats['factorisations'] += 1; self.stats['factor_nnz'] += int(info['factor_nnz'])
            cols = u_c[ok]; cpos = pos[ok]
            step = max(1, int(batch_bytes // (8 * max(1, len(keep)))))
            if ledger is not None:
                ledger.charge('contact_response_rhs', len(cols), fixture=fixture, note=f'component {comp}')
            t0 = time.perf_counter()
            for c0 in range(0, len(cols), step):
                cc = cpos[c0:c0 + step]
                rhs = np.zeros((len(keep), len(cc)))
                rhs[cc, np.arange(len(cc))] = 1.0                    # unit injection at the column row, extraction at ref
                x = solve(rhs)
                x = x.reshape(len(keep), len(cc))
                zi = np.array([self.upos[int(r)] for r in cols[c0:c0 + step]])
                zr = np.array([self.upos[int(r)] for r in u_c[ok]])
                self.Z[np.ix_(zr, zi)] = x[cpos]
                self.stats['rhs_solves'] += len(cc); self.stats['batches'] += 1
            self.timings_s['rhs'] += time.perf_counter() - t0
            # row of the reference (if it is a contact row) stays zero: potential gauge v_ref = 0
        self.symmetry = float(np.linalg.norm(self.Z - self.Z.T) / (np.linalg.norm(self.Z) or 1.0))
        self.timings_s['total'] = time.perf_counter() - t_all

    def pair(self, a, b, ledger=None, fixture=None):
        t0 = time.perf_counter()
        f = np.concatenate([a.rows, b.rows])
        idx = np.array([self.upos[int(r)] for r in f])
        m = len(f)
        k = np.zeros((m + 1, m + 1)); k[:m, :m] = self.Z[np.ix_(idx, idx)]; k[:m, m] = 1.0; k[m, :m] = 1.0
        t = np.zeros(m + 1); t[:len(a.rows)] = 1.0
        lu, piv = sla.lu_factor(k)
        x = sla.lu_solve((lu, piv), t)
        res = float(np.linalg.norm(k @ x - t) / np.linalg.norm(t))
        anorm = float(np.abs(k).sum(axis=0).max())
        rcond = float(sla.lapack.dgecon(lu, anorm)[0]) if anorm > 0 else 0.0
        cond = 1.0 / rcond if rcond > 0 else math.inf
        self.stats['bordered_systems'] += 1
        ia = float(x[:len(a.rows)].sum())
        out = dict(status='OK', R=1.0 / ia, I_A=ia, bordered_dim=m + 1, bordered_residual=res,
                   bordered_cond_1norm_est=cond, time_s=time.perf_counter() - t0, method='F')
        if not (res <= BORDER_RESIDUAL_TOL and cond <= BORDER_COND_MAX and ia > 0):
            self.stats['fallbacks'] += 1
            d = direct_pair(self.model, a, b, ledger, fixture)
            d.update(method='F->M fallback', fallback_reason=dict(residual=res, cond=cond, I_A=ia))
            return d
        return out

    def potentials(self, a, b, pair_result):
        """Full potential field of a VERIFIED pair: one extra grounded solve with the pair's contact currents."""
        g = self.model.system.matrix.tocsr()
        f = np.concatenate([a.rows, b.rows]); idx = np.array([self.upos[int(r)] for r in f]); m = len(f)
        k = np.zeros((m + 1, m + 1)); k[:m, :m] = self.Z[np.ix_(idx, idx)]; k[:m, m] = 1.0; k[m, :m] = 1.0
        t = np.zeros(m + 1); t[:len(a.rows)] = 1.0
        x = np.linalg.solve(k, t)
        inj = np.zeros(g.shape[0]); np.add.at(inj, f, x[:m])
        comp = int(self.labels[a.rows[0]])
        solve, keep, rows = self._solvers[comp]                     # reuse the component factorisation
        v = np.full(g.shape[0], np.nan); v[rows] = 0.0
        v[keep] = solve(inj[keep])
        self.stats['rhs_solves'] += 1
        # gauge: the bordered system fixes V_A = 1, V_B = 0 up to the constant c; shift so that V_B = 0
        v[rows] -= float(np.mean(v[b.rows]))
        return v


# ================================================================================================ method S
class Reduced:
    def __init__(self, model, axis, n_slices, bound=None, ledger=None, fixture=None):
        t0 = time.perf_counter()
        if ledger is not None:
            ledger.charge_partition_configuration(model.identity[:16])
        self.op = from_system(model.system)
        bs = model.valid() if bound is None else bound
        t_own, v_own = assign_slices(self.op, axis, n_slices)
        self.red = SpatialReduction(self.op, t_own, v_own, retained_extra=model.unique_contact_rows(bs))
        self.axis, self.n_slices = axis, n_slices
        self.setup_s = time.perf_counter() - t0

    def pair(self, a, b, ledger=None, fixture=None, reconstruct=False):
        if ledger is not None:
            ledger.charge('reduced_pair_factorisations', fixture=fixture)
        t0 = time.perf_counter()
        r = self.red.pair_equipotential(a.rows, b.rows, reconstruct=reconstruct)
        r['time_s'] = time.perf_counter() - t0; r['method'] = f'S[{self.axis}{self.n_slices}]'
        return r


# ================================================================================================ queries and ranking
def pair_list(model, kind='exhaustive', reference=None, a_set=None, b_set=None, ids=None):
    bs = [b for b in model.bound if ids is None or b.cand.stable_id in ids]
    if kind == 'exhaustive':
        return list(itertools.combinations(bs, 2))
    if kind == 'map':
        ref = model.candidate(reference)
        return [(ref, b) for b in bs if b is not ref]
    if kind == 'role':
        aa = [b for b in bs if b.cand.access_set == 'A']; bb = [b for b in bs if b.cand.access_set == 'B']
        return [(x, y) for x in aa for y in bb]
    raise ValueError(kind)


def run_pairs(model, pairs, method, *, engine=None, ledger=None, fixture=None):
    """Classify every pair and evaluate VALID_DISTINCT pairs with method 'M', 'F' (engine=ContactResponse) or 'S'
    (engine=Reduced). Returns a list of records."""
    labels = components(model.system.matrix)
    out = []
    for a, b in pairs:
        cls, status, why = classify(model, a, b, labels)
        rec = dict(a=a.cand.stable_id, b=b.cand.stable_id, pair_class=cls, status=status, reason=why, method=method)
        if cls == 'VALID_DISTINCT':
            if method == 'M':
                r = direct_pair(model, a, b, ledger, fixture)
            elif method == 'F':
                r = engine.pair(a, b, ledger, fixture)
            else:
                r = engine.pair(a, b, ledger, fixture)
            r.pop('v', None); r.pop('active', None); r.pop('active_retained', None)
            rec.update({k: v for k, v in r.items() if k not in ('status',)})
            rec['status'] = 'OK' if r['status'] == 'OK' else r['status']
            if r['status'] == 'OK':
                QuantityResult('PASSIVE_EFFECTIVE', 'PAIR_EQUIPOTENTIAL', r['R'], 'OK', pair=(rec['a'], rec['b']))
        elif cls == 'ELECTRICALLY_EQUIVALENT':
            rec['R'] = 0.0
        out.append(rec)
    return out


def rank(records, rel_uncertainty):
    """Rank OK records (one semantics) by R; adjacent entries whose difference is within the combined uncertainty
    rel_uncertainty * (R_i + R_j) are marked as an UNRESOLVED_ORDER group (near ties)."""
    ok = sorted([r for r in records if r['status'] == 'OK'], key=lambda r: r['R'])
    groups, g = [], 0
    for i, r in enumerate(ok):
        if i and abs(r['R'] - ok[i - 1]['R']) > rel_uncertainty * (r['R'] + ok[i - 1]['R']):
            g += 1
        r = dict(r, rank=i + 1, tie_group=g)
        groups.append(r)
    sizes = {}
    for r in groups:
        sizes[r['tie_group']] = sizes.get(r['tie_group'], 0) + 1
    for r in groups:
        r['order_resolved'] = sizes[r['tie_group']] == 1
    not_ranked = {}
    for r in records:
        if r['status'] != 'OK':
            not_ranked.setdefault(r['status'], []).append((r['a'], r['b']))
    return dict(ranked=groups, not_ranked=not_ranked, rel_uncertainty=rel_uncertainty,
                near_tie_groups=sum(1 for s in sizes.values() if s > 1))


# ================================================================================================ fields
def contracted_view(model, a, b):
    """Production-style view of the common system with ONLY the selected A and B footprints contracted (exactly the
    production electrode model), for field analysis with resistance.field_analysis.FieldSolution."""
    from ..resistance import physical_network as pn
    from ..resistance.sparse_fem import SparseSystem, SortedIndex
    sys0 = model.system
    n = sys0.matrix.shape[0]
    target = np.arange(n)
    target[a.rows] = a.rows[0]; target[b.rows] = b.rows[0]
    uniq, new = np.unique(target, return_inverse=True)
    p = sp.csr_matrix((np.ones(n), (np.arange(n), new)), shape=(n, len(uniq)))
    mat = (p.T @ sys0.matrix @ p).tocsr()
    blocks = [dict(blk, map=new[blk['map']]) for blk in sys0.element_blocks]
    lumped = [(int(new[i]), int(new[j]), g, rec) for i, j, g, rec in sys0.lumped if new[i] != new[j]]
    view = SparseSystem(mat, uniq, SortedIndex(uniq), blocks, lumped, 0.0)
    net0 = model.network
    na, nb = int(uniq[new[a.rows[0]]]), int(uniq[new[b.rows[0]]])
    vb = []
    for v in net0.provenance.get('via_branches', []):
        i, j = sys0.index[int(v['lower_node'])], sys0.index[int(v['upper_node'])]
        vb.append(dict(v, lower_node=int(uniq[new[i]]), upper_node=int(uniq[new[j]])))
    net = pn.ResistiveNetwork({}, set(uniq.tolist()), nb, na, net0.meshes, dict(net0.provenance, via_branches=vb),
                              {}, {'A': na, 'B': nb}, {}, net0.domains,
                              {'A': (a.gds, tuple(a.pieces), na), 'B': (b.gds, tuple(b.pieces), nb)})
    return net, view, new


def field_solution(model, a, b, v_full, stack, current_a=None):
    """FieldSolution of a verified pair (production field analysis, flags and singularity warnings retained)."""
    from ..resistance.field_analysis import FieldSolution
    net, view, new = contracted_view(model, a, b)
    v = np.full(view.matrix.shape[0], np.nan)
    v[new] = v_full
    ia = float((view.matrix @ np.nan_to_num(v))[new[a.rows[0]]])
    scale = 1.0 if current_a is None else current_a / ia
    exc = (dict(kind='normalised', V_AB_v=1.0, note='1 V numerical normalisation') if current_a is None
           else dict(kind='current', I_A_a=float(current_a), V_AB_v=scale, scale_from_1V=scale))
    return FieldSolution(net, view, v * scale, stack, 'passive_linear', exc, {'A': int(new[a.rows[0]]), 'B': int(new[b.rows[0]])},
                         dict(mode='PASSIVE', explorer='SA-011 CP2 common mesh', net_names={'A': 'A-B component'})), ia


def conservation_checks(model, a, b, v):
    """Normalised residuals of one pair solution on the common operator. Normalisation: KCL = max free-row
    |G v| / I_A; terminal = |I_A + I_B| / I_A; energy = |P_elements + P_vias - V_AB I_A| / (V_AB I_A), with the
    gauge-invariant element form. Absolute floor: eps * max|G| * V_AB (reported)."""
    g = model.system.matrix
    vv = np.nan_to_num(v)
    inj = g @ vv
    fixed = np.zeros(g.shape[0], bool); fixed[a.rows] = True; fixed[b.rows] = True
    act = ~np.isnan(v)
    ia = float(inj[a.rows].sum()); ib = float(inj[b.rows].sum())
    kcl = float(np.max(np.abs(inj[act & ~fixed]))) / abs(ia) if np.any(act & ~fixed) else 0.0
    op = from_system(model.system)
    p_tri, p_via = op.element_power(vv)
    vab = float(np.mean(vv[a.rows]) - np.mean(vv[b.rows]))
    p = float(p_tri.sum() + p_via.sum())
    floor = float(np.finfo(float).eps * abs(g).max() * abs(vab))
    return dict(I_A=ia, I_B=ib, kcl_free_rows_normalised=kcl, terminal_balance=abs(ia + ib) / abs(ia),
                energy_residual_relative=abs(p - vab * ia) / abs(vab * ia), power_w=p, V_AB=vab,
                absolute_floor_A=floor, p_tri=p_tri, p_via=p_via)
