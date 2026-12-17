"""SA-012 WP1 analytical references (decision s.5): collector loss, finger-count model, discrete and boundary optima,
width-constrained taper. Every closed form is checked against an independent method (nodal resistor network, dense
quadrature or a general-purpose constrained optimiser)."""
import math

import numpy as np
import pytest

from klayout_power_switch_extractor.optimisation import analytic
from klayout_power_switch_extractor.optimisation import finger_model as fm


# ----------------------------------------------------------------------------- collector loss
@pytest.mark.parametrize('rs, L, w', [(0.11, 31.0, 5.0), (0.02, 100.0, 2.0)])
def test_uniform_and_triangular_collector_quadrature(rs, L, w):
    A = L * w
    x = np.linspace(0.0, L, 20001)
    cur = x / L                                          # one-ended uniform injection, I_total = 1
    r_uni = analytic.loss(rs, x, cur, np.full_like(x, w))
    tri = np.maximum(2 * w * x / L, 1e-300)
    r_tri = analytic.loss(rs, x[1:], cur[1:], tri[1:])   # integrand I^2/w -> finite at x = 0 (removable)
    assert r_uni == pytest.approx(rs * L ** 2 / (3 * A), rel=1e-8)
    assert r_tri == pytest.approx(rs * L ** 2 / (4 * A), rel=1e-6)
    assert r_tri / r_uni == pytest.approx(0.75, rel=1e-6)


@pytest.mark.parametrize('profile, k', [('uniform', 3.0), ('triangular', 4.0)])
def test_collector_ladder_network(profile, k):
    rs, L, w = 0.11, 31.0, 5.0
    r = fm.ladder_resistance(L, w, rs, n_seg=800, profile=profile)
    assert r == pytest.approx(rs * L ** 2 / (k * L * w), rel=2e-4)


# ----------------------------------------------------------------------------- finger-count model
def test_fourth_root_optimum_is_the_minimum():
    a, b = 3.7, 2.2e-4
    opt = fm.continuous_optimum(a, b)
    assert opt['n_star'] == pytest.approx((a / b) ** 0.25)
    grid = np.linspace(0.3 * opt['n_star'], 3 * opt['n_star'], 200001)
    r = fm.r_parasitic(grid, a, b)
    assert grid[np.argmin(r)] == pytest.approx(opt['n_star'], rel=1e-4)
    assert r.min() == pytest.approx(opt['r_star'], rel=1e-9)
    # equal split of the two terms at the optimum
    assert a / opt['n_star'] ** 2 == pytest.approx(b * opt['n_star'] ** 2)


def test_discrete_and_boundary_optima():
    a, b = 100.0, 1e-3                                   # N* = 17.78
    d = fm.discrete_optimum(a, b, [25, 50, 100, 125])
    assert d['n_star_position'] == 'below' and d['n_best'] == 25 and d['boundary']
    d = fm.discrete_optimum(a, b, [5, 10, 17, 18, 20])
    assert d['n_star_position'] == 'inside' and d['n_best'] in (17, 18) and not d['boundary']
    best = min((5, 10, 17, 18, 20), key=lambda n: fm.r_parasitic(n, a, b))
    assert d['n_best'] == best
    d = fm.discrete_optimum(a, b, [2, 3, 4])
    assert d['n_star_position'] == 'above' and d['n_best'] == 4
    d = fm.discrete_optimum(a, 0.0, [5, 10, 25])         # no collector term: R monotone, largest N
    assert d['n_star_position'] == 'monotone' and d['n_best'] == 25
    with pytest.raises(ValueError):
        fm.continuous_optimum(a, 0.0)


@pytest.mark.parametrize('n', [5, 10, 25, 50])
def test_network_matches_reduced_model(n):
    w_tot, a, rs_f, p, area_b, rs_b = 250.0, 0.25, 0.11, 0.51, 155.0, 0.02
    net = fm.finger_array_network(n, w_tot, a, rs_f, p, area_b, rs_b, m=60)
    alpha = fm.alpha_strap(rs_f, w_tot, a)
    beta = fm.beta_collector(rs_b, p, area_b)
    assert net['R_strap'] == pytest.approx(alpha / n ** 2, rel=1e-3)
    # discrete midpoint taps on the collector: R_c = beta N^2 (1 - 1/(4 N^2))... bounded by O(1/N^2)
    assert net['R_collector'] == pytest.approx(beta * n ** 2, rel=1.0 / n ** 2)
    assert net['R'] == pytest.approx(net['R_strap'] + net['R_collector'], rel=1e-9)


def test_network_optimum_close_to_fourth_root():
    w_tot, a, rs_f, p, area_b, rs_b = 250.0, 0.25, 0.11, 0.51, 155.0, 0.02
    alpha, beta = fm.alpha_strap(rs_f, w_tot, a), fm.beta_collector(rs_b, p, area_b)
    ns = fm.continuous_optimum(alpha, beta)['n_star']
    cand = range(max(2, int(ns) - 6), int(ns) + 7)
    rnet = {n: fm.finger_array_network(n, w_tot, a, rs_f, p, area_b, rs_b, m=30)['R'] for n in cand}
    best_net = min(rnet, key=rnet.get)
    best_model = fm.discrete_optimum(alpha, beta, cand)['n_best']
    assert abs(best_net - best_model) <= 1


# ----------------------------------------------------------------------------- width-constrained taper
def _profile_problem(n=401, L=31.0):
    """Odd uniform grid on [0, L]; returns x, I(x) = x/L and composite-Simpson weights q (the rule analytic.* uses)."""
    x = np.linspace(0.0, L, n)
    q = np.full(n, 2.0); q[1::2] = 4.0; q[0] = q[-1] = 1.0
    return x, x / L, q * (L / (n - 1)) / 3.0


@pytest.mark.parametrize('wlo, whi', [(1.0, 9.0), (3.0, 7.0), (0.1, 100.0)])
def test_width_constrained_taper_kkt_vs_general_optimiser(wlo, whi):
    from scipy.optimize import minimize
    x, cur, dx = _profile_problem(201)
    A = 5.0 * 31.0
    w, info = analytic.clipped_proportional(x, cur, A, wlo, whi)
    assert info['status'] == 'OK'
    f = lambda v: float(np.sum(cur ** 2 / v * dx))
    res = minimize(f, np.full_like(x, 5.0), jac=lambda v: -cur ** 2 / v ** 2 * dx, method='SLSQP',
                   bounds=[(wlo, whi)] * len(x), constraints=[dict(type='eq', fun=lambda v: float(np.sum(v * dx) - A),
                                                                  jac=lambda v: dx.copy())],
                   options=dict(maxiter=500, ftol=1e-14))
    assert res.success
    assert f(w) <= res.fun * (1 + 1e-9)                  # the general optimiser from a uniform start never beats KKT
    warm = minimize(f, w, jac=lambda v: -cur ** 2 / v ** 2 * dx, method='SLSQP', bounds=[(wlo, whi)] * len(x),
                    constraints=[dict(type='eq', fun=lambda v: float(np.sum(v * dx) - A), jac=lambda v: dx.copy())],
                    options=dict(maxiter=500, ftol=1e-15))
    assert warm.fun >= f(w) * (1 - 1e-9)                 # ... nor improves it when started there
    rng = np.random.default_rng(12)
    for _ in range(300):                                 # feasible area-preserving pair moves never decrease the loss
        i, j = rng.choice(len(x), 2, replace=False)
        d = rng.uniform(-0.2, 0.2) * min(dx[i], dx[j])
        v = w.copy(); v[i] += d / dx[i]; v[j] -= d / dx[j]
        if v[i] < wlo or v[i] > whi or v[j] < wlo or v[j] > whi:
            continue
        assert f(v) >= f(w) - 1e-12
    assert float(np.sum(w * dx)) == pytest.approx(A, rel=1e-9)
    uni = f(np.full_like(x, A / 31.0))
    assert f(w) <= uni + 1e-12
    if wlo <= 0.1 and whi >= 100:                         # bounds inactive -> unconstrained triangle, 25 % below uniform
        assert f(w) / uni == pytest.approx(0.75, rel=2e-3)
    else:
        assert f(w) / uni > 0.75                          # active bounds cost part of the ideal 25 %


def test_width_constrained_taper_infeasible_area_refused():
    x, cur, dx = _profile_problem(51)
    _, info = analytic.clipped_proportional(x, cur, 0.5 * 31.0, 1.0, 9.0)
    assert info['status'].startswith('INFEASIBLE')
