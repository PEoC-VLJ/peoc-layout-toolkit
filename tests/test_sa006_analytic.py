"""SA-006 Test B: analytical 1-D bus optimisation against independent integration / enumeration."""
import math

import numpy as np
import pytest
from scipy import integrate, optimize

from klayout_power_switch_extractor.optimisation import analytic as an

RS, L, A, IT = 0.088, 31.0, 155.0, 0.03          # Metal3-like sheet, PS_NG50 header length / area, 30 mA


def lin(x):
    return IT * np.asarray(x, float) / L


def test_uniform_injection_closed_form_and_25_percent():
    cf = an.uniform_injection_closed_form(RS, L, A, IT)
    p_uni = integrate.quad(lambda x: RS * (IT * x / L) ** 2 / (A / L), 0, L, epsabs=0, epsrel=1e-13)[0]
    assert p_uni == pytest.approx(cf['P_uniform_w'], rel=1e-12)
    x = np.linspace(0, L, 20001)
    w, info = an.unconstrained_optimum(x, lin(x), A)
    assert an._integrate(w, x) == pytest.approx(A, rel=1e-12)
    p_opt = integrate.quad(lambda s: RS * (IT * s / L) ** 2 / (2 * A * s / L ** 2) if s > 0 else 0.0, 0, L, epsrel=1e-13)[0]
    assert p_opt == pytest.approx(cf['P_ideal_w'], rel=1e-12)
    assert RS * info['P_min_over_rs'] * IT ** 2 / IT ** 2 == pytest.approx(cf['P_ideal_w'], rel=1e-9)
    assert cf['reduction'] == pytest.approx(0.25, abs=1e-15)


def test_clipped_minimum_width_matches_closed_form_and_independent_optimiser():
    wmin, wmax = 1.0, 20.0                                       # upper bound inactive here (closed form below)
    x = np.linspace(0, L, 40001)
    w, info = an.clipped_proportional(x, lin(x), A, wmin, wmax)
    assert info['active_upper'] == 0.0
    assert info['status'] == 'OK' and an._integrate(w, x) == pytest.approx(A, rel=1e-9)
    # closed form for linear I with an active lower bound on [0, x0]: c x0 IT/L = wmin and
    # wmin x0 + c IT (L^2 - x0^2) / (2 L) = A  ->  x0 = L * sqrt(1 - ... ) solved by root finding
    f = lambda x0: wmin * x0 + (wmin / x0) * (L ** 2 - x0 ** 2) / 2 - A
    x0 = optimize.brentq(f, 1e-6, L)
    c = wmin * L / (x0 * IT)
    w_cf = lambda s: max(wmin, min(wmax, c * IT * s / L))
    p_cf = integrate.quad(lambda s: RS * (IT * s / L) ** 2 / w_cf(s), 0, L, points=[x0], epsrel=1e-12)[0]
    p_num = an.loss(RS, x, lin(x), w)
    assert p_num == pytest.approx(p_cf, rel=1e-6)
    assert w_cf(L) < wmax
    # both bounds active (wmax = 9 um): clipped solution against an independent optimiser (SLSQP, N cells)
    wmax = 9.0
    w, info = an.clipped_proportional(x, lin(x), A, wmin, wmax)
    assert info['active_upper'] > 0 and info['active_lower'] > 0
    p_cf = an.loss(RS, x, lin(x), w)
    n = 200; e = np.linspace(0, L, n + 1); q = an.station_q(e, lin, n_sub=21); lc = np.diff(e)
    qs = q / q.sum()                                             # normalised objective for the optimiser
    res = optimize.minimize(lambda v: float((qs / v).sum()), np.full(n, A / L), method='SLSQP', bounds=[(wmin, wmax)] * n,
                            jac=lambda v: -qs / v ** 2,
                            constraints=[dict(type='eq', fun=lambda v: float(v @ lc) / A - 1.0, jac=lambda v: lc / A)],
                            options=dict(ftol=1e-14, maxiter=2000))
    assert res.success, res.message
    assert RS * res.fun * q.sum() == pytest.approx(p_cf, rel=2e-4)              # discretisation error of N = 200 cells only
    unc = an.uniform_injection_closed_form(RS, L, A, IT)
    red = 1 - p_cf / unc['P_uniform_w']
    assert 0 < red < 0.25                                        # constrained taper cannot reach the ideal 25 %


def test_station_optimum_against_exhaustive_grid():
    edges = np.linspace(0, L, 5)                                 # 4 stations of 7.75 um (the SA-006 header family)
    q = an.station_q(edges, lin)
    w_c, info = an.station_optimum(edges, q, A, 1.0, 9.0)
    grid = 0.25; tol = 0.5 * grid * (L / 4)
    w_e, p_e, n = an.enumerate_stations(edges, q, A, grid=grid, wlo=1.0, whi=9.0, area_tol=tol)
    assert n > 100 and w_e is not None
    assert p_e >= info['loss_over_rs'] * (1 - 1e-6)            # grid optimum never beats the continuous optimum (area within tol)
    assert np.max(np.abs(w_e - w_c)) <= 2 * grid + 1e-9          # and lies next to it
    assert p_e <= info['loss_over_rs'] * (1 + 1e-3)


def test_em_width_floor_and_infeasibility():
    x = np.linspace(0, L, 20001)
    jmax = 2.0e-3                                                # 2 mA/um
    cur = 0.5 * lin(x)                                           # 15 mA: floor |I|/Jmax <= 7.5 um < 9 um
    floor = np.maximum(0.3, np.abs(cur) / jmax)
    w, info = an.clipped_proportional(x, cur, A, floor, 9.0)
    assert info['status'] == 'OK' and np.all(w >= floor - 1e-12)
    small = an._integrate(floor, x) * 0.99
    w2, info2 = an.clipped_proportional(x, cur, small, floor, 9.0)
    assert w2 is None and info2['status'] == 'INFEASIBLE_AREA_BELOW_MINIMUM'
