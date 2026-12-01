"""SA-006 s.6: deterministic, bounded, area-preserving pattern (compass) search.

Method (declared before searching; NOT MADS, no convergence claim): opportunistic compass
search on snapped geometric variables. Poll directions are area-preserving: transfers between
every pair of header stations (+-; adjacent-only transfers can stall on separable problems) and, in stage 2, extension of one
stripe group against the header, distributed over the stations in proportion to their slack to the
height bound (a uniform distribution made every extension move infeasible once one station was at
its bound: defect found on the first NG50 stage-2 run, superseded), snapping residual on the
station with the largest slack.
The direction of the last success is polled first, then the fixed order. A poll succeeds on
the first candidate that is strictly better than the incumbent beyond the tolerance; after a
full unsuccessful poll the step is halved (declared step ladder). Stops on STEP_MIN_REACHED
(no improving neighbour on the finest step: a local result, never a global optimum),
BUDGET_EXHAUSTED or CANCELLED. Geometrically invalid proposals are archived with their reason
and cost no electrical evaluation; cached evaluations cost no budget.

Ranking (feasibility first, s.2 Problem E):
  invalid (evaluation failed / unreachable / rejected)  <  infeasible  <  feasible
  infeasible: smaller maximum applicable violation (EM_UNKNOWN = +inf: an unevaluable required
  check can never look better than an evaluated one), then smaller objective;
  feasible: smaller objective f = V_DS,ext / I_target.
Problem R ignores EM (feasible := valid), but EM results are archived for every candidate."""
from __future__ import annotations
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import geometry as G


@dataclass(frozen=True)
class Score:
    valid: bool
    feasible: bool
    violation: float
    f: float
    status: str = ''

    def to_json(self):
        return dict(valid=self.valid, feasible=self.feasible, violation=None if math.isinf(self.violation) else self.violation,
                    violation_infinite=math.isinf(self.violation), f=None if math.isinf(self.f) else self.f, status=self.status)


INVALID = Score(False, False, math.inf, math.inf, 'INVALID')


def better(a, b, *, f_rel_tol=1e-6, v_abs_tol=1e-6):
    """True if score a is strictly better than b beyond the tolerances."""
    if a.valid != b.valid:
        return a.valid
    if not a.valid:
        return False
    if a.feasible != b.feasible:
        return a.feasible
    if not a.feasible:
        if math.isinf(a.violation) and math.isinf(b.violation):
            return a.f < b.f * (1 - f_rel_tol)
        if a.violation < b.violation - v_abs_tol:
            return True
        if a.violation > b.violation + v_abs_tol:
            return False
    return a.f < b.f * (1 - f_rel_tol)



def write_progress(path, rec, attempts=40, wait_s=0.05):
    """Atomic write of an advisory progress JSON. On Windows a reader (the KLayout panel, file sync) can hold the target
    open: os.replace then fails with PermissionError. Retry briefly; if it still fails, keep the old file and warn."""
    import os
    path = Path(path); tmp = path.with_suffix('.tmp')
    try:
        tmp.write_text(json.dumps(rec, indent=1, default=str), encoding='utf8')
    except OSError as exc:
        print(f'warning: progress not written ({exc})', flush=True); return False
    for _ in range(attempts):
        try:
            os.replace(tmp, path); return True
        except PermissionError:
            time.sleep(wait_s)
    print(f'warning: progress file {path} busy; update skipped', flush=True)
    return False

@dataclass(frozen=True)
class Problem:
    kind: str                         # 'R' (resistance/loss) | 'E' (EM-constrained)
    point: int = 0                    # index into EvalSettings.currents_a
    em_uncertainty: float = 0.0       # a pass within this margin of 1 is borderline (reported; not used to rank)
    label: str = ''

    def score(self, rec):
        if rec.get('status') not in ('OK',):
            return Score(False, False, math.inf, math.inf, rec.get('status') or 'INVALID')
        p = rec['points'][self.point]
        if p.get('status') != 'OK' or p.get('R_DS_on_ohm') is None:
            return Score(False, False, math.inf, math.inf, p.get('status') or 'INVALID')
        f = float(p['R_DS_on_ohm'])
        if self.kind == 'R':
            return Score(True, True, 0.0, f, 'OK')
        em = p.get('em') or {}
        st = em.get('status')
        if st == 'EM_PASS_IN_DECLARED_SCOPE':
            return Score(True, True, 0.0, f, st)
        if st == 'EM_FAIL':
            return Score(True, False, float(em['max_violation']), f, st)
        return Score(True, False, math.inf, f, st or 'EM_UNKNOWN')


# ----------------------------------------------------------------------------- spaces
class MetalSpace:
    """Vector <-> Metal3 candidate for one recognised structure and family."""

    def __init__(self, struct, family, *, h_steps=(1.0, 0.5, 0.25, 0.125), e_steps=(0.4, 0.2, 0.1, 0.05)):
        self.struct, self.family = struct, family
        self.levels = list(zip(h_steps, e_steps if family.groups else [0.0] * len(h_steps)))
        edges = G.station_edges(struct, family)
        self.L = [b - a for a, b in zip(edges, edges[1:])]
        self.n = family.stations
        # extension area per unit per-side extension (um^2 / um), per group, source net (symmetric family)
        self.a_g = {}
        for g in family.groups:
            a = 0.0
            for s in struct.stripes_of('S'):
                if s.group != g or s.lead is None:
                    continue
                sides = sum(1 for xa, xb in ((s.x0 - 1e-3, s.x0), (s.x1, s.x1 + 1e-3)) if xa >= -1e-9 and xb <= struct.wa + 1e-9)
                a += sides * (s.lead[1] - s.lead[0])
            self.a_g[g] = a

    def names(self):
        return [f'h{i + 1}' for i in range(self.n)] + [f'e_{g}' for g in self.family.groups]

    def materialise(self, vec, label=''):
        d = G.design_from_vector(self.struct, self.family, vec, label)
        return G.generate(self.struct, self.family, d)

    def moves(self, vec, level):
        dh, de = self.levels[level]
        out = []
        for i in range(self.n - 1):
            for j in range(i + 1, self.n):
                for sgn in (+1, -1):
                    v = list(vec)
                    v[i] = G.snap(v[i] + sgn * dh)
                    v[j] = G.snap(v[j] - sgn * dh * self.L[i] / self.L[j])
                    out.append((f'h{i + 1}{"+" if sgn > 0 else "-"}h{j + 1}', v))
        for k, g in enumerate(self.family.groups):
            for sgn in (+1, -1):
                v = list(vec)
                j = self.n + k
                v[j] = G.snap(v[j] + sgn * de)
                dA = (v[j] - vec[j]) * self.a_g[g]            # area moved into (+) / out of (-) the extension group
                # compensate on the header stations proportionally to their slack towards the bound that the
                # change approaches (a station at its bound is not touched), then put the snapping residual on
                # the station with the largest remaining slack
                slack = [(v[i] - G.H_MIN_UM) if dA > 0 else (G.H_MAX_UM - v[i]) for i in range(self.n)]
                ws = sum(max(0.0, sl) * L for sl, L in zip(slack, self.L))
                if ws <= 0:
                    continue
                for i in range(self.n):
                    v[i] = G.snap(v[i] - dA * max(0.0, slack[i]) / ws)
                resid = dA - sum((vec[i] - v[i]) * self.L[i] for i in range(self.n))
                r = max(range(self.n), key=lambda i: (v[i] - G.H_MIN_UM) if resid > 0 else (G.H_MAX_UM - v[i]))
                v[r] = G.snap(v[r] - resid / self.L[r])
                out.append((f'e_{g}{"+" if sgn > 0 else "-"}', v))
        return out


class GridSpace:
    """Synthetic enumerable space for Test F: integer vectors with sum preserved, unit moves."""

    def __init__(self, n, lo, hi, total, levels=(2, 1)):
        self.n, self.lo, self.hi, self.total, self.levels = n, lo, hi, total, list(levels)

    def names(self):
        return [f'x{i + 1}' for i in range(self.n)]

    def materialise(self, vec, label=''):
        ok = all(self.lo <= v <= self.hi for v in vec) and sum(vec) == self.total
        return dict(status='GENERATED' if ok else 'REJECTED', vec=tuple(vec), geometry_hash=str(tuple(vec)),
                    reasons=[] if ok else ['bounds/sum'])

    def moves(self, vec, level):
        s = self.levels[level]
        out = []
        for i in range(self.n - 1):
            for j in range(i + 1, self.n):
                for sgn in (+1, -1):
                    v = list(vec); v[i] += sgn * s; v[j] -= sgn * s
                    out.append((f'x{i + 1}{"+" if sgn > 0 else "-"}x{j + 1}', v))
        return out


def _status_of(c):
    return c['status'] if isinstance(c, dict) else c.status


def _hash_of(c):
    return c['geometry_hash'] if isinstance(c, dict) else c.geometry_hash


# ----------------------------------------------------------------------------- search
class PatternSearch:
    def __init__(self, space, evaluate, problem, *, budget, archive_path=None, progress_path=None, cancel=None, name='search',
                 f_rel_tol=1e-6, v_abs_tol=1e-6, max_proposals=10000):
        self.space, self.evaluate, self.problem = space, evaluate, problem
        self.budget, self.name = budget, name
        self.archive_path = Path(archive_path) if archive_path else None
        self.progress_path = Path(progress_path) if progress_path else None
        self.cancel = cancel or (lambda: False)
        self.tol = dict(f_rel_tol=f_rel_tol, v_abs_tol=v_abs_tol)
        self.archive, self.distinct, self.seen = [], 0, {}
        self.max_proposals = max_proposals
        self.t0 = time.time()
        self.best_valid = None          # best electrical (Problem-R ranking among valid)
        self.best_feasible = None

    def _log(self, entry):
        self.archive.append(entry)
        if self.archive_path:
            self.archive_path.parent.mkdir(parents=True, exist_ok=True)
            self.archive_path.write_text(json.dumps(self.archive, indent=1, default=str), encoding='utf8')

    def _progress(self, state, incumbent, level, reason=None):
        """Advisory progress file for the GUI; a failed write never stops the search (SA-008)."""
        if not self.progress_path:
            return
        rec = dict(name=self.name, state=state, termination=reason, distinct_evaluations=self.distinct, budget=self.budget,
                   proposals=len(self.archive), level=level, wall_s=time.time() - self.t0,
                   incumbent=incumbent and dict(vec=incumbent[0], score=incumbent[1].to_json()),
                   best_feasible=self.best_feasible and dict(vec=self.best_feasible[0], score=self.best_feasible[1].to_json()),
                   history=[dict(seq=e['seq'], score=e.get('score'), accepted=e.get('accepted'), status=e.get('status'),
                                 cache=e.get('cache'), origin=e.get('origin')) for e in self.archive])
        self.progress_path.parent.mkdir(parents=True, exist_ok=True)
        write_progress(self.progress_path, rec)

    def try_point(self, vec, *, origin, level):
        """Materialise + (cached) evaluation. -> (score, entry)."""
        key0 = tuple(round(v, 9) for v in vec)
        cand = self.space.materialise(vec, label=origin)
        entry = dict(seq=len(self.archive), origin=origin, level=level, requested=list(vec), time_s=time.time() - self.t0)
        if _status_of(cand) != 'GENERATED':
            entry.update(status='REJECTED_GEOMETRY', reasons=cand['reasons'] if isinstance(cand, dict) else cand.reasons,
                         score=INVALID.to_json(), electrical=False)
            self._log(entry)
            return INVALID, entry, None
        h = _hash_of(cand)
        if h in self.seen:
            sc, rec = self.seen[h]
            entry.update(status='DUPLICATE_GEOMETRY', geometry_hash=h, score=sc.to_json(), electrical=False)
            self._log(entry)
            return sc, entry, rec
        if self.distinct >= self.budget:
            return None, None, None
        rec = self.evaluate(cand, origin)
        if rec.get('cache') != 'HIT':
            self.distinct += 1
        sc = self.problem.score(rec)
        self.seen[h] = (sc, rec)
        entry.update(status=rec.get('status'), geometry_hash=h, score=sc.to_json(), electrical=True, cache=rec.get('cache'),
                     drawn=(cand.design.to_json() if hasattr(cand, 'design') else list(cand['vec'])),
                     summary=summarise_record(rec, self.problem), distinct_index=self.distinct)
        self._log(entry)
        self._track(vec, sc, h)
        self._progress('running', getattr(self, '_inc', None), level)
        return sc, entry, rec

    def _track(self, vec, sc, h):
        if sc.valid and (self.best_valid is None or sc.f < self.best_valid[1].f * (1 - self.tol['f_rel_tol'])):
            self.best_valid = (list(vec), sc, h)
        if sc.feasible and (self.best_feasible is None or sc.f < self.best_feasible[1].f * (1 - self.tol['f_rel_tol'])):
            self.best_feasible = (list(vec), sc, h)

    def run(self, starts):
        """starts: [(label, vec)] evaluated in order; the search continues from the best."""
        inc = None
        reason = None
        for lab, v in starts:
            if self.cancel():
                reason = 'CANCELLED'; break
            sc, e, _ = self.try_point(v, origin=f'start:{lab}', level=0)
            if sc is None:
                reason = 'BUDGET_EXHAUSTED'; break
            if inc is None or better(sc, inc[1], **self.tol):
                inc = (list(v), sc, e); self._inc = inc
        if inc is not None and inc[2] is not None:
            inc[2]['accepted'] = True
        level, last_dir = 0, None
        n_levels = len(self.space.levels)
        while reason is None:
            if self.cancel():
                reason = 'CANCELLED'; break
            if inc is None or not inc[1].valid:
                reason = 'NO_VALID_START'; break
            self._progress('running', inc, level)
            moves = self.space.moves(inc[0], level)
            if last_dir is not None:
                moves.sort(key=lambda m: m[0] != last_dir)
            improved = False
            for name, v in moves:
                if self.cancel():
                    reason = 'CANCELLED'; break
                if len(self.archive) >= self.max_proposals:
                    reason = 'PROPOSAL_LIMIT'; break
                sc, e, _ = self.try_point(v, origin=f'poll:{name}', level=level)
                if sc is None:
                    reason = 'BUDGET_EXHAUSTED'; break
                if better(sc, inc[1], **self.tol):
                    e['accepted'] = True
                    self._log_update()
                    inc = (list(v), sc, e); self._inc = inc; last_dir = name; improved = True
                    break
            if reason:
                break
            if not improved:
                level += 1
                last_dir = None
                if level >= n_levels:
                    reason = 'STEP_MIN_REACHED'
        self._progress('finished', inc, min(level, n_levels - 1), reason)
        return dict(name=self.name, termination=reason, incumbent=inc and dict(vec=inc[0], score=inc[1].to_json(), seq=inc[2]['seq']),
                    best_valid=self.best_valid and dict(vec=self.best_valid[0], score=self.best_valid[1].to_json(), geometry_hash=self.best_valid[2]),
                    best_feasible=self.best_feasible and dict(vec=self.best_feasible[0], score=self.best_feasible[1].to_json(),
                                                              geometry_hash=self.best_feasible[2]),
                    distinct_evaluations=self.distinct, proposals=len(self.archive), budget=self.budget, wall_s=time.time() - self.t0,
                    rejected=sum(1 for e in self.archive if e['status'] == 'REJECTED_GEOMETRY'),
                    parameter_ranges=self.ranges(), variables=self.space.names(), levels=self.space.levels)

    def _log_update(self):
        if self.archive_path:
            self.archive_path.write_text(json.dumps(self.archive, indent=1, default=str), encoding='utf8')

    def ranges(self):
        ev = [e['requested'] for e in self.archive if e.get('electrical')]
        if not ev:
            return None
        return [dict(name=n, min=min(v[i] for v in ev), max=max(v[i] for v in ev)) for i, n in enumerate(self.space.names())]


def summarise_record(rec, problem):
    if not rec.get('points'):
        return dict(status=rec.get('status'), diagnostics=rec.get('diagnostics'))
    out = []
    for p in rec['points']:
        em = p.get('em') or {}
        out.append(dict(I_target_a=p.get('I_target_a'), status=p.get('status'), R_DS_on_ohm=p.get('R_DS_on_ohm'), P_DS_w=p.get('P_DS_w'),
                        P_metal3_w=(p.get('P_metal_by_layer_w') or {}).get('30/0'), setpoint_relative_error=p.get('setpoint_relative_error'),
                        kcl_max_relative=p.get('kcl_max_relative'), em_status=em.get('status'), em_max_utilisation=em.get('max_utilisation'),
                        em_by_layer=em.get('max_utilisation_by_layer'), em_coverage=em.get('coverage')))
    return dict(status=rec.get('status'), points=out, wall_s=rec.get('wall_s'), mesh=rec.get('mesh'))
