"""SA-010 pilot methods (no electrical solve): common space, B step, ledger accounting, EI, GP service (optional env)."""
import math
from pathlib import Path

import numpy as np
import pytest

from klayout_power_switch_extractor.optimisation import geometry as G
from klayout_power_switch_extractor.optimisation import sa010_methods as M
from klayout_power_switch_extractor.optimisation.search import PatternSearch, Problem

ROOT = Path(__file__).resolve().parents[1]
Q = np.array([((1 - a) ** 3 - (1 - b) ** 3) / 3 for a, b in zip(np.linspace(0, 1, 21), np.linspace(0, 1, 21)[1:])])


def synth_eval(pre=None, gamma=0.0):
    calls = dict(n=0)

    def ev(cand, origin):
        h = np.asarray(cand['vec'])
        if pre and cand['geometry_hash'] in pre:
            return dict(pre[cand['geometry_hash']], cache='HIT')
        calls['n'] += 1
        q = Q * (h / 5.0) ** gamma
        return dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=1.0 + float(np.sum(q / h)))], q=q.tolist(), cache='MISS')
    return ev, calls


def test_common_space_seeds_and_header_mean():
    su = G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
    sp = M.CommonSpace(su)
    assert sp.n == 20 and len(sp.names()) == 23
    u = G.vector_from_design(M.FAMILY20, G.uniform_design(su, M.FAMILY20))
    assert abs(sp.header_mean(u) - 5.0) < 1e-9
    cand = sp.materialise(M.b_proposal(sp, u, Q, 1.0))
    assert cand.status == 'GENERATED' and all(abs(e) <= cand.area_tol_um2 for e in cand.area_error_by_net.values())
    hs = cand.design.h['S']
    assert hs[0] > hs[-1] and min(hs) >= G.H_MIN_UM and max(hs) <= G.H_MAX_UM


def test_b_proposal_keeps_area_bounds_and_grid():
    sp = M.SyntheticSpace()
    v = M.b_proposal(sp, [5.0] * 20, Q, 1.0)
    assert abs(sum(v) - 100.0) < 1e-9 and all(1.0 <= x <= 9.0 for x in v)
    assert all(abs(x / G.GRID_UM - round(x / G.GRID_UM)) < 1e-6 for x in v)
    vh = M.b_proposal(sp, [5.0] * 20, Q, 0.5)
    assert all(abs(a - (5.0 + 0.5 * (b - 5.0))) <= G.GRID_UM for a, b in zip(vh, v))


def test_separable_prediction_is_exact_for_the_separable_problem():
    sp = M.SyntheticSpace(); ev, _ = synth_eval()
    h0, h1 = [5.0] * 20, M.b_proposal(sp, [5.0] * 20, Q, 1.0)
    r0 = ev(sp.materialise(h0), '')['points'][0]['R_DS_on_ohm']; r1 = ev(sp.materialise(h1), '')['points'][0]['R_DS_on_ohm']
    assert abs(M.separable_delta_r(Q, h0, h1, 1.0) - (r1 - r0)) < 1e-12


def test_run_b_accounting_and_budget():
    sp = M.SyntheticSpace()
    c0 = sp.materialise([5.0] * 20)
    ev0, _ = synth_eval(gamma=0.3)
    pre = {c0['geometry_hash']: ev0(c0, '')}
    ev, calls = synth_eval(pre, gamma=0.3)
    led = PatternSearch(sp, ev, Problem('R'), budget=5, max_proposals=500)
    res, run = M.run_b(led, sp, [5.0] * 20, lambda r: np.asarray(r['q']), lambda r: 1.0)
    assert res['termination'] == 'BUDGET_EXHAUSTED' and calls['n'] == 5 == led.distinct
    assert led.archive[0]['cache'] == 'HIT'                       # the start is initialisation, not budget
    assert run.R(run.inc[2]) < pre[c0['geometry_hash']]['points'][0]['R_DS_on_ohm']


def test_expected_improvement():
    assert M.expected_improvement(1.0, 0.0, 2.0) == 1.0 and M.expected_improvement(3.0, 0.0, 2.0) == 0.0
    assert M.expected_improvement(2.0, 1.0, 2.0) == pytest.approx(1 / math.sqrt(2 * math.pi))
    assert M.expected_improvement(1.9, 0.1, 2.0) > M.expected_improvement(1.9, 0.01, 2.0)


@pytest.mark.skipif(not Path(M.gp_python()).is_file(), reason='optional SA-010 GP environment not installed (validation/sa010/gp_env)')
def test_gp_service_fits_and_is_deterministic():
    rng = np.random.default_rng(1)
    X = rng.random((12, 5)).tolist(); y = [float(np.sin(3 * x[0]) + x[1]) for x in X]; Xc = rng.random((4, 5)).tolist()
    a = M.gp_subprocess(X, y, Xc, 7); b = M.gp_subprocess(X, y, Xc, 7)
    assert a['status'] == 'OK' and a['mean'] == b['mean'] and a['std'] == b['std']
    assert a['versions']['sklearn'] == '1.9.1' and len(a['mean']) == 4 and all(s >= 0 for s in a['std'])
    assert 'Matern' in a['kernel'] and a['dims'] == 5


def test_gp_failure_is_reported_not_raised(monkeypatch):
    monkeypatch.setenv('PEOC_GP_PYTHON', str(ROOT / 'does_not_exist.exe'))
    r = M.gp_subprocess([[0.0]], [1.0], [[0.5]], 0)
    assert r['status'] == 'GP_PROCESS_FAILED'
