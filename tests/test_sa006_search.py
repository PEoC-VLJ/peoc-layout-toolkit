"""SA-006 Test F (search correctness) and the search-side parts of Test K, on an independent
enumerable problem: integer station widths with a fixed sum (area), separable convex loss
sum q_i / x_i, per-station EM floors (utilisation c_i / x_i)."""
import itertools
import math

import pytest

from klayout_power_switch_extractor.optimisation.search import (PatternSearch, GridSpace, Problem, Score, better, INVALID)

Q = (9.0, 4.0, 1.0, 0.25)


def make_eval(q=Q, floors=(0, 0, 0, 0), unknown_when=None, fail_when=None, calls=None):
    def ev(cand, origin):
        x = cand['vec']
        if calls is not None:
            calls.append(x)
        if fail_when and fail_when(x):
            return dict(status='EVALUATION_FAILED', points=[])
        f = sum(qi / xi for qi, xi in zip(q, x))
        u = max(c / xi for c, xi in zip(floors, x))
        if unknown_when and unknown_when(x):
            em = dict(status='EM_UNKNOWN', max_violation=None)
        elif u <= 1.0:
            em = dict(status='EM_PASS_IN_DECLARED_SCOPE', max_violation=0.0)
        else:
            em = dict(status='EM_FAIL', max_violation=u - 1.0)
        return dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=f, em=em)])
    return ev


def enumerate_best(space, q, floors, kind):
    best = None
    rng = range(space.lo, space.hi + 1)
    for x in itertools.product(rng, repeat=space.n):
        if sum(x) != space.total:
            continue
        rec = make_eval(q, floors)(dict(vec=x), '')
        sc = Problem(kind).score(rec)
        if best is None or better(sc, best[1], f_rel_tol=0, v_abs_tol=0):
            best = (x, sc)
    return best


def test_unconstrained_search_reaches_enumerated_optimum():
    sp = GridSpace(4, 1, 20, 24, levels=(4, 2, 1))
    s = PatternSearch(sp, make_eval(), Problem('R'), budget=500)
    r = s.run([('uniform', [6, 6, 6, 6])])
    xe, se = enumerate_best(sp, Q, (0, 0, 0, 0), 'R')
    assert r['termination'] == 'STEP_MIN_REACHED'
    assert tuple(r['incumbent']['vec']) == xe
    assert r['incumbent']['score']['f'] == pytest.approx(se.f, rel=1e-12)


def test_feasibility_first_reaches_enumerated_best_feasible():
    floors = (2, 2, 6, 2)                       # forces x3 >= 6 against the loss gradient
    sp = GridSpace(4, 1, 20, 24, levels=(4, 2, 1))
    s = PatternSearch(sp, make_eval(floors=floors), Problem('E'), budget=500)
    r = s.run([('start', [12, 6, 3, 3])])           # infeasible start (x3 = 3 < 6)
    xe, se = enumerate_best(sp, Q, floors, 'E')
    assert se.feasible
    assert tuple(r['incumbent']['vec']) == xe and r['incumbent']['score']['feasible']
    assert r['best_feasible']['score']['f'] == pytest.approx(se.f, rel=1e-12)


def test_infeasible_domain_classified_not_feasible():
    floors = (8, 8, 8, 8)                       # sum >= 32 > 24: no feasible point exists
    sp = GridSpace(4, 1, 20, 24, levels=(2, 1))
    s = PatternSearch(sp, make_eval(floors=floors), Problem('E'), budget=500)
    r = s.run([('uniform', [6, 6, 6, 6])])
    assert r['best_feasible'] is None and not r['incumbent']['score']['feasible']
    xe, se = enumerate_best(sp, Q, floors, 'E')
    assert not se.feasible                       # exhaustive enumeration proves infeasibility on this finite domain
    assert r['incumbent']['score']['violation'] == pytest.approx(se.violation, abs=1e-12)   # minimal max violation found


def test_budget_exhaustion_and_cache_do_not_overcount():
    calls = []
    sp = GridSpace(4, 1, 20, 24, levels=(4, 2, 1))
    s = PatternSearch(sp, make_eval(calls=calls), Problem('R'), budget=5)
    r = s.run([('uniform', [6, 6, 6, 6]), ('same', [6, 6, 6, 6])])
    assert r['termination'] == 'BUDGET_EXHAUSTED'
    assert r['distinct_evaluations'] == 5 == len(calls)
    assert any(e['status'] == 'DUPLICATE_GEOMETRY' for e in s.archive)


def test_unknown_em_never_beats_evaluated_and_losing_a_check_does_not_help():
    # the lowest-loss region would be reachable only through candidates whose EM check is unevaluable
    floors = (2, 2, 2, 2)
    unknown = lambda x: x[0] >= 12                # better loss, but coverage lost
    sp = GridSpace(4, 1, 20, 24, levels=(2, 1))
    s = PatternSearch(sp, make_eval(floors=floors, unknown_when=unknown), Problem('E'), budget=500)
    r = s.run([('uniform', [6, 6, 6, 6])])
    assert r['incumbent']['score']['feasible']
    assert r['incumbent']['vec'][0] < 12
    a = Problem('E').score(make_eval(floors=floors, unknown_when=lambda x: True)(dict(vec=(12, 6, 4, 2)), ''))
    b = Problem('E').score(make_eval(floors=(2, 2, 2, 9))(dict(vec=(6, 6, 6, 6)), ''))      # evaluated, violated
    assert a.status == 'EM_UNKNOWN' and math.isinf(a.violation)
    assert better(b, a) and not better(a, b)


def test_failures_rejections_and_cancellation():
    sp = GridSpace(4, 1, 8, 24, levels=(4, 2, 1))
    fail = lambda x: x == (8, 6, 6, 4)
    s = PatternSearch(sp, make_eval(fail_when=fail), Problem('R'), budget=200)
    r = s.run([('uniform', [6, 6, 6, 6])])
    st = {e['status'] for e in s.archive}
    assert 'REJECTED_GEOMETRY' in st                   # out-of-bounds proposals archived, not evaluated
    assert all(e['score']['valid'] is False for e in s.archive if e['status'] == 'EVALUATION_FAILED')
    assert r['termination'] == 'STEP_MIN_REACHED'
    n = []
    s2 = PatternSearch(sp, make_eval(), Problem('R'), budget=200, cancel=lambda: len(n) > 3 or n.append(1) or False)
    r2 = s2.run([('uniform', [6, 6, 6, 6])])
    assert r2['termination'] == 'CANCELLED' and r2['incumbent'] is not None
    assert not better(INVALID, Score(True, False, 1.0, 1.0))


def test_stage2_transfer_forward_and_reverse_preserves_area():
    """Interim observation 1: header -> comb (e+) and comb -> header (e-) moves are both admissible,
    area-preserving within the declared tolerance, and the reverse move restores the header."""
    from pathlib import Path
    from klayout_power_switch_extractor.optimisation import geometry as G
    from klayout_power_switch_extractor.optimisation.search import MetalSpace
    root = Path(__file__).resolve().parents[1]
    s = G.recognise(root / 'Examples/sa005_benchmarks/PS_NG50.gds')
    sp = MetalSpace(s, G.Family(4, ('near', 'mid', 'far')))
    x0 = [8.625, 6.715, 3.65, 1.005, 0.0, 0.0, 0.0]            # NG50 stage-1 result: station 4 at its lower bound
    for g in ('near', 'mid', 'far'):                            # widen every group by forward transfers first
        x0 = dict(sp.moves(x0, 0))[f'e_{g}+']
    assert sp.materialise(x0).status == 'GENERATED' and min(x0[4:]) > 0
    for level in range(len(sp.levels)):
        moves = dict(sp.moves(x0, level))
        for g in ('near', 'mid', 'far'):
            fwd, rev = moves[f'e_{g}+'], moves[f'e_{g}-']
            for v, sign in ((fwd, +1), (rev, -1)):
                c = sp.materialise(v)
                assert c.status == 'GENERATED', (g, sign, c.reasons)
                assert all(abs(e) <= c.area_tol_um2 for e in c.area_error_by_net.values())
                k = 4 + ('near', 'mid', 'far').index(g)
                assert (v[k] - x0[k]) * sign > 0                     # extension changed in the requested direction
                assert (sum(v[:4]) - sum(x0[:4])) * sign < 0          # header gave (forward) / received (reverse) area
            assert fwd[3] >= G.H_MIN_UM and rev[3] >= G.H_MIN_UM      # bound respected
