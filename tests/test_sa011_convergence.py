"""SA-011 final passive acceptance s.2: Richardson extrapolation on synthetic sequences with a known limit and order."""
import math

import pytest

from klayout_power_switch_extractor.explorer.convergence import richardson


@pytest.mark.parametrize('r_inf, c, p, sign', [(2.0, 0.3, 2.0, 1), (0.36, 0.05, 1.16, -1), (2.2627, 0.8, 1.4849, -1),
                                               (1.0, 1e-3, 1.0, 1)])
def test_recovers_known_limit_and_order(r_inf, c, p, sign):
    hs = (0.104, 0.052, 0.026)
    lv = [(h, r_inf + sign * c * h ** p) for h in hs]          # exact asymptotic model R(h) = R_inf + C h^p
    out = richardson(lv)
    assert out['status'] == 'EXTRAPOLATED'
    assert out['observed_order'] == pytest.approx(p, rel=1e-9)
    assert out['R_extrapolated'] == pytest.approx(r_inf, rel=1e-12, abs=1e-14)
    # the extrapolation moves beyond the finest level, in the direction of convergence
    fine, med = lv[-1][1], lv[-2][1]
    assert math.copysign(1, out['R_extrapolated'] - fine) == math.copysign(1, fine - med)


def test_assessor_reference_values_cp3():
    three = [(0.104, 2.258959881571963), (0.052, 2.261167202193093), (0.026, 2.2619558232882597)]
    lpath = [(0.104, 0.35895253139927485), (0.052, 0.3593306272899474), (0.026, 0.35950003307334477)]
    a, b = richardson(three), richardson(lpath)
    assert a['observed_order'] == pytest.approx(1.4848919940491634, rel=1e-12)
    assert a['R_extrapolated'] == pytest.approx(2.2623941988712217, rel=1e-12)
    assert b['observed_order'] == pytest.approx(1.1582690413779282, rel=1e-12)
    assert b['R_extrapolated'] == pytest.approx(0.3596375495077516, rel=1e-12)


def test_unresolved_cases():
    assert richardson([(0.1, 1.0), (0.05, 1.1)])['status'] == 'UNRESOLVED'
    assert richardson([(0.1, 1.0), (0.05, 1.1), (0.025, 1.05)])['status'] == 'UNRESOLVED'      # non-monotone
    assert richardson([(0.1, 1.0), (0.05, 1.1), (0.025, 1.3)])['status'] == 'UNRESOLVED'       # not contracting
    assert richardson([(0.1, 1.0), (0.05, 1.1), (0.02, 1.15)])['status'] == 'UNRESOLVED'       # ratio not constant
