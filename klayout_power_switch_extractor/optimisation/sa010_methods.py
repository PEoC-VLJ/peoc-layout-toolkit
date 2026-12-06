"""SA-010 search methods on the common 20-station family (sa010-common-20/1).

A: the SA-006 opportunistic pattern search (search.PatternSearch, unchanged) on the common space.
B: physics-guided metal reallocation. One solve gives the header current profile I(s) of both nets (the Metal3 section
   cuts of the EM description, already computed by every evaluation); the station weight q_k = int_station I^2 ds
   (both nets, pad-relative, symmetric family) gives the separable header loss R_s sum q_k / h_k. Step: the exact
   discrete optimum of that separable model (physics_reference.proportional_allocation), damped if it does not improve,
   then ranked pairwise transfers and extension moves. The model is exact only for the 1-D separable bus; in the coupled
   problem it is a heuristic and EVERY step is solved.
C: B + a local Gaussian process (scikit-learn, isolated environment, separate process; see gp_service.py) with expected
   improvement over admissible candidates, one exploration proposal in four, exact geometry check and geometry-hash
   de-duplication before every solve, deterministic fallback to B.

All three use the same ledger (search.PatternSearch.try_point): identical geometry checks, cache, budget accounting
(a solver call that is not a cache hit consumes budget, failed calls included), duplicate and rejection logging.
PREDICTED values are never reported as results: every reported R comes from a solve.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from . import analytic
from . import geometry as G
from .physics_reference import proportional_allocation
from .search import MetalSpace, better

FAMILY20 = G.Family(stations=20, groups=('near', 'mid', 'far'), symmetric=True)
H_STEPS, E_STEPS = (1.0, 0.5, 0.25, 0.125), (0.4, 0.2, 0.1, 0.05)
METAL3 = '30/0'


# ----------------------------------------------------------------------------- spaces
class CommonSpace(MetalSpace):
    """MetalSpace on the common family, plus what B and C need: the header mean height implied by the extensions, and
    the variable bounds used to normalise GP inputs."""

    def __init__(self, struct, family=FAMILY20):
        super().__init__(struct, family, h_steps=H_STEPS, e_steps=E_STEPS)
        self.edges = G.station_edges(struct, family)
        self.emax = G.e_max(struct)

    def header_mean(self, vec):
        ext = sum(self.a_g[g] * vec[self.n + k] for k, g in enumerate(self.family.groups))
        return (self.struct.header_area_by_net['S'] - ext) / self.struct.wa

    def bounds(self):
        return [(G.H_MIN_UM, G.H_MAX_UM)] * self.n + [(0.0, self.emax)] * len(self.family.groups)


class SyntheticSpace:
    """Analytical replay space (no layout): n equal stations, exact area in grid quanta, repair on the last station."""

    def __init__(self, n=20, mean=5.0, hmin=G.H_MIN_UM, hmax=G.H_MAX_UM, grid=G.GRID_UM, length=31.0):
        self.n, self.mean, self.hmin, self.hmax, self.grid = n, mean, hmin, hmax, grid
        self.levels = [(h, 0.0) for h in H_STEPS]
        self.L = [length / n] * n
        self.edges = [length * j / n for j in range(n + 1)]
        self.family = G.Family(stations=n, groups=())

    def names(self):
        return [f'h{i + 1}' for i in range(self.n)]

    def header_mean(self, vec):
        return self.mean

    def bounds(self):
        return [(self.hmin, self.hmax)] * self.n

    def materialise(self, vec, label=''):
        k = [int(round((v - self.hmin) / self.grid)) for v in vec]
        k[-1] += int(round((self.mean - self.hmin) * self.n / self.grid)) - sum(k)
        h = tuple(round(self.hmin + x * self.grid, 6) for x in k)
        ok = all(self.hmin - 1e-12 <= v <= self.hmax + 1e-12 for v in h)
        return dict(status='GENERATED' if ok else 'REJECTED', vec=h, geometry_hash='syn:' + ','.join(f'{v:.3f}' for v in h),
                    reasons=[] if ok else ['bounds after area repair'])

    def moves(self, vec, level):
        dh = self.levels[level][0]
        out = []
        for i in range(self.n - 1):
            for j in range(i + 1, self.n):
                for sgn in (+1, -1):
                    v = list(vec); v[i] = G.snap(v[i] + sgn * dh); v[j] = G.snap(v[j] - sgn * dh)
                    out.append((f'h{i + 1}{"+" if sgn > 0 else "-"}h{j + 1}', v))
        return out


# ----------------------------------------------------------------------------- physics weights and predictor
def header_profile(rec, struct, point=0):
    """Pad-relative step profile of the header current per net from the solved Metal3 column-centre cuts:
    net -> [(s0, s1, |I|)]. Raises KeyError/ValueError if the record has no usable cuts."""
    secs = rec['points'][point]['em']['metal3_sections']
    prof = {}
    for net in ('S', 'D'):
        segs = []
        for s in secs:
            if s.get('part') != 'header' or s.get('kind') != 'column_centre' or s.get('net') != net or s.get('I_a') is None:
                continue
            a, b = s['segment']
            if net == 'D':
                a, b = struct.wa - b, struct.wa - a
            segs.append((float(a), float(b), abs(float(s['I_a']))))
        if not segs:
            raise ValueError(f'no header cuts for net {net}')
        prof[net] = sorted(segs)
    return prof


def _step_fn(segs):
    mids = np.array([0.5 * (a + b) for a, b, _ in segs]); cur = np.array([i for _, _, i in segs])
    lo = np.array([a for a, _, _ in segs]); hi = np.array([b for _, b, _ in segs])

    def f(s):
        s = np.asarray(s, float)
        inside = (s[:, None] >= lo[None, :]) & (s[:, None] <= hi[None, :])
        d = np.where(inside, -1.0, np.minimum(np.abs(s[:, None] - lo[None, :]), np.abs(s[:, None] - hi[None, :])))
        return cur[np.argmin(d, axis=1)]
    return f


def station_weights(rec, struct, family=FAMILY20, point=0):
    """q_k = int_station I(s)^2 ds summed over both nets (A^2 um). Header loss model: R_s sum_k q_k / h_k."""
    edges = G.station_edges(struct, family)
    prof = header_profile(rec, struct, point)
    q = np.zeros(family.stations)
    for net in ('S', 'D'):
        q += analytic.station_q(edges, _step_fn(prof[net]), n_sub=401)
    return q


def separable_delta_r(q, h_ref, h, scale):
    """Predicted change of R (energy-equivalent) when the header heights change from h_ref to h, weights fixed."""
    q = np.asarray(q, float)
    return float(scale * np.sum(q * (1.0 / np.asarray(h, float) - 1.0 / np.asarray(h_ref, float))))


def b_proposal(space, vec, q, alpha=1.0):
    """Exact discrete optimum of the separable header model at fixed extensions, damped by alpha (alpha = 1: full step)."""
    n = space.n
    h_star, _ = proportional_allocation(list(q), space.header_mean(vec), G.H_MIN_UM, G.H_MAX_UM, G.GRID_UM)
    h = [G.snap((1 - alpha) * vec[i] + alpha * h_star[i]) for i in range(n)]
    h = [min(max(v, G.H_MIN_UM), G.H_MAX_UM) for v in h]
    return h + list(vec[n:])


# ----------------------------------------------------------------------------- shared bookkeeping
class Run:
    """Wraps the ledger (a PatternSearch used only for try_point/accounting) for B and C."""

    def __init__(self, ledger, space, weights, scale, point=0):
        self.L, self.space, self.weights, self.scale, self.point = ledger, space, weights, scale, point
        self.inc = None                      # (vec, score, rec)
        self.train = []                      # [(vec, R)] valid solved points (no held-out data)
        self.diag = []                       # per proposal diagnostics
        self.tried = set()

    def R(self, rec):
        return float(rec['points'][self.point]['R_DS_on_ohm'])

    def start(self, vec, origin='start'):
        sc, e, rec = self.L.try_point(vec, origin=origin, level=0)
        if sc is None or not sc.valid:
            return False
        self.inc = (list(vec), sc, rec); e['accepted'] = True
        self.train.append((list(vec), self.R(rec)))
        self.tried.add(tuple(round(v, 6) for v in vec))
        return True

    def attempt(self, vec, origin, info=None):
        """-> 'BUDGET' | 'SKIP' (duplicate vector, rejected or duplicate geometry: no solve) | 'SOLVED_BETTER' | 'SOLVED'"""
        key = tuple(round(v, 6) for v in vec)
        if key in self.tried:
            return 'SKIP'
        self.tried.add(key)
        h_inc = self.inc[0][:self.space.n]
        pred = None
        try:
            pred = separable_delta_r(self.weights(self.inc[2]), h_inc, vec[:self.space.n], self.scale(self.inc[2]))
        except Exception:
            pass
        sc, e, rec = self.L.try_point(vec, origin=origin, level=0)
        if sc is None:
            return 'BUDGET'
        d = dict(seq=e['seq'], origin=origin, status=e['status'], predicted_separable_dR_ohm=pred, **(info or {}))
        if e['status'] in ('REJECTED_GEOMETRY', 'DUPLICATE_GEOMETRY'):
            self.diag.append(d)
            return 'SKIP'
        if sc.valid:
            r = self.R(rec)
            d.update(R_ohm=r, observed_dR_ohm=r - self.R(self.inc[2]))
            self.train.append((list(vec), r))
        self.diag.append(d)
        if better(sc, self.inc[1], **self.L.tol):
            e['accepted'] = True
            self.inc = (list(vec), sc, rec)
            return 'SOLVED_BETTER'
        return 'SOLVED'


def b_iteration(run, labels='B'):
    """One B cycle from the incumbent: full step, damped steps, ranked transfers, extension moves.
    Returns 'IMPROVED' | 'BUDGET' | 'NO_IMPROVING_MOVE'."""
    sp = run.space
    q = run.weights(run.inc[2])
    for a in (1.0, 0.5, 0.25):
        st = run.attempt(b_proposal(sp, run.inc[0], q, a), f'{labels}:realloc a={a}')
        if st == 'BUDGET':
            return 'BUDGET'
        if st == 'SOLVED_BETTER':
            return 'IMPROVED'
    h_inc = run.inc[0][:sp.n]
    b = sp.bounds()
    inb = lambda v: all(lo - 1e-9 <= x <= hi + 1e-9 for x, (lo, hi) in zip(v, b))
    for level in range(len(sp.levels)):
        moves = [(nm, v) for nm, v in sp.moves(run.inc[0], level) if inb(v)]
        ranked = sorted(((separable_delta_r(q, h_inc, v[:sp.n], run.scale(run.inc[2])), nm, v) for nm, v in moves if nm.startswith('h')),
                        key=lambda t: t[0])
        ext = [(None, nm, v) for nm, v in moves if nm.startswith('e_')]
        # best predicted transfers first (also when none is predicted to improve: stall), then extension moves, then the rest
        for pr, nm, v in ranked[:6] + ext + ranked[6:]:
            st = run.attempt(v, f'{labels}:{"ext" if pr is None else "transfer"} {nm} L{level}')
            if st == 'BUDGET':
                return 'BUDGET'
            if st == 'SOLVED_BETTER':
                return 'IMPROVED'
    return 'NO_IMPROVING_MOVE'


def run_b(ledger, space, start_vec, weights, scale, *, point=0, max_cycles=1000):
    run = Run(ledger, space, weights, scale, point)
    if not run.start(start_vec, 'start:common'):
        return dict(termination='NO_VALID_START'), run
    term = None
    for _ in range(max_cycles):
        r = b_iteration(run)
        if r != 'IMPROVED':
            term = 'BUDGET_EXHAUSTED' if r == 'BUDGET' else r
            break
    return dict(termination=term or 'CYCLE_LIMIT'), run


# ----------------------------------------------------------------------------- method C
def normalise(space, vecs):
    b = space.bounds()
    return [[(v - lo) / (hi - lo) if hi > lo else 0.0 for v, (lo, hi) in zip(vec, b)] for vec in vecs]


def c_candidates(space, vec, q, rng, *, n_random=160):
    """Admissible-by-construction local candidates (vector level; the exact geometry check follows before a solve)."""
    out = [(f'B a={a}', b_proposal(space, vec, q, a)) for a in (0.25, 0.5, 0.75, 1.0, 1.25)]
    allm = []
    for level in range(len(space.levels)):
        allm += [(f'{nm} L{level}', v) for nm, v in space.moves(vec, level)]
    idx = rng.permutation(len(allm))[:n_random]
    out += [allm[i] for i in sorted(idx)]
    b = space.bounds()
    ok = []
    for nm, v in out:
        if all(lo - 1e-9 <= x <= hi + 1e-9 for x, (lo, hi) in zip(v, b)):
            ok.append((nm, v))
    return ok


def _phi(z):
    return math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)


def _Phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def expected_improvement(mu, sd, best):
    if sd <= 0:
        return max(best - mu, 0.0)
    z = (best - mu) / sd
    return (best - mu) * _Phi(z) + sd * _phi(z)


def run_c(ledger, space, start_vec, weights, scale, gp, *, mode='residual', seed=20261203, point=0, explore_every=4,
          min_train=3, max_cycles=200):
    """gp(X, y, Xc, seed) -> dict(status, mean, std, ...) on normalised inputs (see gp_service)."""
    run = Run(ledger, space, weights, scale, point)
    run.gp_log = []
    if not run.start(start_vec, 'start:common'):
        return dict(termination='NO_VALID_START'), run
    rng = np.random.default_rng(seed)
    it, term = 0, None
    for _ in range(max_cycles):
        if len(run.train) < min_train:
            r = b_iteration(run, 'C-fallback(B, <min_train)')
            if r == 'BUDGET':
                term = 'BUDGET_EXHAUSTED'; break
            if r == 'NO_IMPROVING_MOVE' and len(run.train) < min_train:
                term = 'NO_IMPROVING_MOVE'; break
            continue
        it += 1
        explore = it % explore_every == 0
        inc_vec, inc_rec = run.inc[0], run.inc[2]
        q = weights(inc_rec); s = scale(inc_rec); r_inc = run.R(inc_rec); n = space.n
        cands = [(nm, v) for nm, v in c_candidates(space, inc_vec, q, rng) if tuple(round(x, 6) for x in v) not in run.tried]
        base = lambda v: r_inc + separable_delta_r(q, inc_vec[:n], v[:n], s) if mode == 'residual' else 0.0
        X = normalise(space, [v for v, _ in run.train]); y = [r - base(v) for v, r in run.train]
        Xc = normalise(space, [v for _, v in cands])
        t = time.time()
        res = gp(X, y, Xc, seed + it) if cands else dict(status='NO_CANDIDATES')
        log = dict(iteration=it, explore=explore, train=len(X), candidates=len(cands), status=res.get('status'), wall_s=time.time() - t,
                   kernel=res.get('kernel'), log_marginal_likelihood=res.get('log_marginal_likelihood'), mode=mode,
                   warnings=res.get('warnings'))
        if res.get('status') != 'OK':
            log['fallback'] = 'B'
            run.gp_log.append(log)
            r = b_iteration(run, 'C-fallback(B)')
            if r == 'BUDGET':
                term = 'BUDGET_EXHAUSTED'; break
            if r == 'NO_IMPROVING_MOVE':
                term = 'NO_IMPROVING_MOVE'; break
            continue
        best = min(r for _, r in run.train)
        scored = []
        for (nm, v), m, sd in zip(cands, res['mean'], res['std']):
            mu = base(v) + m
            scored.append((sd if explore else expected_improvement(mu, sd, best), mu, sd, nm, v))
        scored.sort(key=lambda t: -t[0])
        solved = None
        for a, mu, sd, nm, v in scored:
            st = run.attempt(v, f'C:{"explore" if explore else "EI"} {nm}', dict(predicted_R_ohm=mu, predicted_sd_ohm=sd, acquisition=a))
            if st == 'BUDGET':
                term = 'BUDGET_EXHAUSTED'; break
            if st in ('SOLVED', 'SOLVED_BETTER'):
                solved = dict(name=nm, mu=mu, sd=sd, acq=a, observed=run.diag[-1].get('R_ohm'))
                break
        log['chosen'] = solved
        run.gp_log.append(log)
        if term:
            break
        if solved is None:
            r = b_iteration(run, 'C-fallback(B, no novel candidate)')
            if r == 'BUDGET':
                term = 'BUDGET_EXHAUSTED'; break
            if r == 'NO_IMPROVING_MOVE':
                term = 'NO_IMPROVING_MOVE'; break
    return dict(termination=term or 'CYCLE_LIMIT'), run


# ----------------------------------------------------------------------------- GP client (isolated environment)
GP_SERVICE = Path(__file__).with_name('gp_service.py')


def gp_python():
    p = os.environ.get('PEOC_GP_PYTHON')
    if p:
        return p
    root = Path(__file__).resolve().parents[2]
    return str(root / 'validation/sa010/gp_env/Scripts/python.exe')


def gp_subprocess(X, y, Xc, seed, *, timeout=600, **opts):
    """Fit + predict in the pinned scikit-learn environment (separate process, -I, single thread). Never raises."""
    with tempfile.TemporaryDirectory(prefix='peoc_gp_') as td:
        fi, fo = Path(td) / 'in.json', Path(td) / 'out.json'
        fi.write_text(json.dumps(dict(X=X, y=y, Xc=Xc, seed=int(seed), **opts)), encoding='utf8')
        env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
        try:
            p = subprocess.run([gp_python(), '-I', str(GP_SERVICE), str(fi), str(fo)], capture_output=True, text=True, timeout=timeout, env=env)
        except Exception as exc:
            return dict(status='GP_PROCESS_FAILED', error=f'{type(exc).__name__}: {exc}')
        if p.returncode != 0 or not fo.is_file():
            return dict(status='GP_PROCESS_FAILED', error=(p.stderr or '')[-800:])
        return json.loads(fo.read_text(encoding='utf8'))
