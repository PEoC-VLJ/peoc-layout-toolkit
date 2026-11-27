"""SA-003 section 11: regression for the legacy terminal-coordinate rounding fix.

The mesher keys nodes by coordinates rounded to 12 decimals. Footprints coming
from the 1e-5 um Boolean grid can carry binary round-off (3980000 * 1e-5 =
39.800000000000004). Before the fix, build_network missed the node at x = 39.8
on the terminal edge, and the 40 x 10 um strip deviated from the analytic value.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))

from sa002_fixtures import M1, write_gds  # noqa: E402
from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry  # noqa: E402
from klayout_power_switch_extractor.resistance.physical_network import Electrode, build_network, solve_network  # noqa: E402

Q = 1e-5


@pytest.mark.parametrize('h', [0.4, 0.2])
def test_full_width_terminal_with_grid_roundoff(tmp_path, h):
    rs = 0.11
    p = write_gds(tmp_path / 'strip.gds', {M1: [(0, 0, 40, 10)]})
    el = {'layers': {M1: rs}, 'bridges': []}
    snap = extract_geometry(str(p), el['layers'], [])
    x0 = 20000 * Q          # 0.2 (exact enough)
    x1 = 3980000 * Q        # 39.800000000000004: binary round-off from the Boolean grid
    assert x1 != 39.8
    s = Electrode(M1, ((0, 0), (x0, 0), (x0, 10), (0, 10)), 'S')
    d = Electrode(M1, ((x1, 0), (40, 0), (40, 10), (x1, 10)), 'D')
    net = build_network(snap, el, s, d, h)
    r = solve_network(net).passive_resistance_ohm
    exact = rs * (39.8 - 0.2) / 10
    assert abs(r - exact) / exact < 1e-9


def test_rounding_does_not_change_exact_coordinates(tmp_path):
    from klayout_power_switch_extractor.resistance.physical_network import _round_ring
    ring = [(0.1 + 0.2, 1.0), (3980000 * Q, 2.5)]
    assert _round_ring(ring) == [(0.3, 1.0), (39.8, 2.5)]
