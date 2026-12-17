"""SA-010 checkpoint 1: analytical / discrete reference problems (WP2 test B fixtures). Pure numpy, no electrical solver."""
import math

import numpy as np
import pytest

from klayout_power_switch_extractor.optimisation import analytic as A
from klayout_power_switch_extractor.optimisation import physics_reference as P


def test_continuous_bus_25_percent_bus_loss_reduction_reused_from_sa006():
    c = A.uniform_injection_closed_form(0.088, 31.0, 155.0, 0.03)
    assert c['reduction'] == pytest.approx(0.25, abs=1e-15)


@pytest.mark.parametrize('n, hmin, hmax, g, mean', [(4, 1.0, 9.0, 0.5, 5.0), (5, 1.0, 6.0, 0.25, 3.0), (3, 0.5, 4.0, 0.5, 2.0)])
def test_greedy_is_the_exact_discrete_optimum(n, hmin, hmax, g, mean):
    q = P.uniform_injection_q(n)
    hg = P.greedy_optimum(q, mean, hmin, hmax, g); hb = P.brute_force(q, mean, hmin, hmax, g)
    assert P.loss(q, hg) == pytest.approx(P.loss(q, hb), rel=1e-12)
    assert sum(hg) == pytest.approx(mean * n)


def test_active_upper_bound_is_handled():
    q = [100.0, 1.0, 1.0, 1.0]                                # station 0 wants far more than hmax
    h = P.greedy_optimum(q, 3.0, 1.0, 4.0, 0.5)
    assert h[0] == 4.0 and sum(h) == pytest.approx(12.0) and P.loss(q, h) == pytest.approx(P.loss(q, P.brute_force(q, 3.0, 1.0, 4.0, 0.5)))


@pytest.mark.parametrize('n', [4, 10, 20])
def test_pairwise_transfer_reaches_the_known_optimum_from_uniform(n):
    q = P.uniform_injection_q(n); hmin, hmax, g, mean = 1.0, 9.0, 0.25, 5.0
    h, st = P.pairwise_transfer(q, [mean] * n, hmin, hmax, g, steps=[8, 4, 2, 1])
    ho = P.greedy_optimum(q, mean, hmin, hmax, g)
    assert P.loss(q, h) == pytest.approx(P.loss(q, ho), rel=1e-12)
    assert sum(h) == pytest.approx(mean * n, abs=1e-9)            # no area slack: exact area preserved by every transfer
    # accounting: every evaluation is a distinct admissible geometry (no duplicates re-evaluated)
    assert st['accepted'] > 0 and st['evaluations'] == 1 + st['proposals'] - st['rejected_bounds'] - st['duplicates']


def test_pairwise_transfer_rejects_bound_violations_and_duplicates():
    q = [10.0, 1.0]; g = 0.5
    h, st = P.pairwise_transfer(q, [1.0, 1.0], 1.0, 1.5, g)          # station 1 at hmin: no transfer out of it is admissible
    assert h == [1.0, 1.0] and st['rejected_bounds'] >= 1 and st['accepted'] == 0
    h2, st2 = P.pairwise_transfer([1.0, 1.0, 1.0], [2.0, 2.0, 2.0], 1.0, 3.0, g)   # symmetric optimum: no improving move
    assert h2 == [2.0, 2.0, 2.0] and st2['accepted'] == 0


def test_discrete_optimum_beats_uniform_and_approaches_the_continuous_taper():
    n = 20; q = P.uniform_injection_q(n)
    ho = P.greedy_optimum(q, 5.0, 0.25, 20.0, 0.005 * 4)
    red = 1 - P.loss(q, ho) / P.loss(q, [5.0] * n)
    assert 0.2 < red < 0.25                                     # discrete stations: below the ideal continuous 25 %


@pytest.mark.parametrize('seed', [0, 1, 2])
def test_passive_sensitivity_identities_match_finite_differences(seed):
    edges, r = P.random_network(seed)
    R0, rows = P.network_sensitivities(12, edges, r, 0, 11)
    assert R0 > 0
    for x in rows:
        assert x['analytic_dR_dr'] == pytest.approx(x['fd_dR_dr'], rel=1e-6, abs=1e-10)
        assert x['analytic_dR_dg'] == pytest.approx(x['fd_dR_dg'], rel=1e-6, abs=1e-10)
    assert sum(x['analytic_dR_dr'] * ri for x, ri in zip(rows, r)) == pytest.approx(R0, rel=1e-10)   # Euler: R is degree-1 homogeneous in r


@pytest.mark.parametrize('n', [4, 10, 20])
def test_one_shot_proportional_reallocation_is_within_one_quantum_of_the_optimum(n):
    """Method B core: one reallocation step from ONE set of station losses (separable case) instead of thousands of transfers."""
    q = P.uniform_injection_q(n); hmin, hmax, g, mean = 1.0, 9.0, 0.25, 5.0
    h, hc = P.proportional_allocation(q, mean, hmin, hmax, g)
    ho = P.greedy_optimum(q, mean, hmin, hmax, g)
    assert sum(h) == pytest.approx(mean * n) and all(hmin <= x <= hmax for x in h)
    assert P.loss(q, h) == pytest.approx(P.loss(q, ho), rel=1e-12)            # grid projection by marginal gain = exact optimum
    assert P.loss(q, hc) <= P.loss(q, ho) + 1e-12                              # the continuous relaxation is a lower bound
