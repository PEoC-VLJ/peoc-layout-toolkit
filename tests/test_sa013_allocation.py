"""SA-013 WP3: analytical metal and via allocation against closed forms, brute force, a generic optimiser and a
synthetic electrical network (frozen-current prediction vs re-solved network)."""
import itertools

import numpy as np
import pytest
from scipy.optimize import minimize

from klayout_power_switch_extractor.multilayer import allocation as A, sensitivity as S


def test_unconstrained_strip_is_proportional_to_current():
    I = np.array([1.0, 2.0, 3.0, 4.0]); L = np.ones(4)
    r = A.strip_allocation(I, L, area=5.0, rs=0.088, w_min=1e-6, w_max=1e6)
    assert r['w'] / I == pytest.approx(np.full(4, r['w'][0] / I[0]), rel=1e-12)
    assert r['P'] == pytest.approx(r['P_unconstrained_opt'], rel=1e-12)
    assert r['P'] <= A.strip_power(I, L, np.full(4, 5.0 / 4), 0.088)


@pytest.mark.parametrize('seed', range(5))
def test_bounded_strip_matches_generic_optimiser(seed):
    rng = np.random.default_rng(seed)
    n = 6; I = rng.uniform(0.1, 3.0, n); L = rng.uniform(0.5, 2.0, n)
    wmin, wmax = 0.4, 1.6; area = float(np.sum(L)) * 0.9
    r = A.strip_allocation(I, L, area, 0.1, wmin, wmax)
    ref = minimize(lambda w: A.strip_power(I, L, w, 0.1), np.full(n, area / L.sum()), method='SLSQP',
                   bounds=[(wmin, wmax)] * n, constraints=[dict(type='eq', fun=lambda w: L @ w - area)], options=dict(ftol=1e-15, maxiter=500))
    assert r['P'] <= ref.fun * (1 + 1e-9)
    assert float(L @ r['w']) == pytest.approx(area, rel=1e-12)
    assert np.all(r['w'] >= wmin - 1e-12) and np.all(r['w'] <= wmax + 1e-12)


def test_strip_infeasible_area_reported():
    assert A.strip_allocation([1, 1], [1, 1], 10.0, 0.1, 0.2, 1.0)['status'] == 'INFEASIBLE'


def test_exact_area_snapping():
    w = np.array([1003.7, 2001.2, 2995.1]); L = np.array([100, 100, 100])
    target = int(round(float(L @ w) / 500)) * 500
    r = A.snap_widths_exact_area(w, L, target, 5, I=[1, 2, 3])
    assert r['status'] == 'EXACT' and int(L @ r['w_dbu']) == target and np.all(r['w_dbu'] % 5 == 0)


@pytest.mark.parametrize('case', [dict(IS=[1, 2, 3, 2], ID=[3, 2, 1, 2]), dict(IS=[1, 1, 1], ID=[1, 1, 1]), dict(IS=[0.5, 4, 0.2], ID=[2, 0.1, 3])])
def test_split_matches_generic_optimiser(case):
    IS, ID = np.array(case['IS'], float), np.array(case['ID'], float); L = np.ones(len(IS)); H = 4.7
    aS = 0.5 * H * len(IS)
    r = A.split_allocation(IS, ID, L, H, aS, 0.088, 0.6, 0.6)
    f = lambda h: 0.088 * np.sum(L * (IS ** 2 / h + ID ** 2 / (H - h)))
    ref = minimize(f, np.full(len(IS), H / 2), method='SLSQP', bounds=[(0.6, H - 0.6)] * len(IS),
                   constraints=[dict(type='eq', fun=lambda h: L @ h - aS)], options=dict(ftol=1e-15, maxiter=500))
    assert r['P'] <= ref.fun * (1 + 1e-9)
    assert float(L @ r['h_S']) == pytest.approx(aS, rel=1e-10)
    if case['IS'] == case['ID']:
        assert r['h_S'] == pytest.approx(np.full(len(IS), H / 2), rel=1e-9)


def test_via_continuous_formula_and_weighting():
    I = np.array([1.0, 2.0, 4.0]); R = np.array([9.0, 9.0, 4.0])
    r = A.via_allocation_continuous(I, R, budget=70.0)
    w = I * np.sqrt(R)
    assert r['N'] == pytest.approx(70.0 * w / w.sum(), rel=1e-12)
    assert r['P'] == pytest.approx(r['P_min_formula'], rel=1e-12)
    eq = A.via_allocation_continuous(I, 9.0, budget=70.0)['N']
    assert eq == pytest.approx(70.0 * I / I.sum(), rel=1e-12)       # identical cuts: N_j proportional to |I_j|


@pytest.mark.parametrize('seed', range(6))
def test_via_integer_greedy_is_optimal_by_brute_force(seed):
    rng = np.random.default_rng(seed)
    g = 4; I = rng.uniform(0.1, 2.0, g); R = rng.choice([9.0, 6.0, 12.0], g)
    budget = 11; nmin = np.array([1, 2, 1, 1]); nmax = np.array([5, 6, 4, 6])
    r = A.via_allocation_integer(I, R, budget, nmin, nmax)
    best = min(A.via_power(I, n, R) for n in itertools.product(*[range(a, b + 1) for a, b in zip(nmin, nmax)]) if sum(n) == budget)
    assert r['status'] == 'OK' and r['P'] == pytest.approx(best, rel=1e-14)
    assert r['N'].sum() == budget and np.all(r['N'] >= nmin) and np.all(r['N'] <= nmax)


def test_via_integer_infeasibility_reasons():
    assert 'connectivity' in A.via_allocation_integer([1, 1], 9.0, 5, n_min=[0, 1])['reason']
    assert 'legal sites' in A.via_allocation_integer([1, 1], 9.0, 10, n_min=1, n_max=[3, 3])['reason']
    assert 'exceed' in A.via_allocation_integer([1, 1], 9.0, 3, n_min=[2, 2])['reason']


def test_bus_currents_conservation():
    x = np.linspace(0, 10, 11)
    i = A.bus_currents([0.5, 2.5, 4.5, 6.5, 8.5], [1] * 5, [3.0, 9.0], [0.5, 0.5], x)
    assert i[1] == pytest.approx(1.0) and i[3] == pytest.approx(-0.5) and abs(i[-1]) < 1e-12


def _grouped_ladder(counts, seg=0.4, r_cut=9.0):
    """Two strips with via groups at 4 stations; group j has counts[j] parallel cuts (lumped as r_cut / counts[j])."""
    n = len(counts)
    net = S.Network(2 * n)
    for k in range(n - 1):
        net.add_resistor(k, k + 1, seg, layer='lower'); net.add_resistor(n + k, n + k + 1, seg, layer='upper')
    for k, c in enumerate(counts):
        net.add_resistor(k, n + k, r_cut / c, kind='via', layer='via', name=f'G{k}')
    return net, [0], [2 * n - 1]


def test_frozen_current_via_allocation_improves_the_re_solved_network():
    """Uniform allocation -> group currents -> integer optimum -> re-solve: R decreases; record predicted vs actual."""
    budget, n = 24, 4
    uni = [budget // n] * n
    net, s, t = _grouped_ladder(uni)
    sn = S.sensitivities(net, S.solve(net, s, t))
    Ig = np.array([g['i_a'] for g in sn['groups'] if g['kind'] == 'via'])
    opt = A.via_allocation_integer(Ig, 9.0, budget, n_min=1, n_max=budget)
    predicted = A.via_power(Ig, opt['N'], 9.0) - A.via_power(Ig, uni, 9.0)       # frozen-current change of via loss
    net2, s2, t2 = _grouped_ladder(list(opt['N']))
    actual = S.solve(net2, s2, t2).R - sn['R']
    assert list(opt['N']) != uni and actual < 0 and predicted < 0
    # the frozen-current estimate is first-order: same sign, magnitude within a factor of 2 here (recorded, not assumed)
    assert 0.5 < actual / predicted < 2.0
