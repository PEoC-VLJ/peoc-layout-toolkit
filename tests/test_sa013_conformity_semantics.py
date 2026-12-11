"""SA-013 s.5: synthetic diagnostics of the FOOTPRINT_MISMATCH mechanism (no production change; gate unchanged).

Mechanism found in the O25 A6/CTRL failure: a via landing is the union of all lower-layer mesh nodes inside the cut outline
(closed membership, 1e-9 um tolerance; physical_network.patch_nodes). A landing that overlaps one finger contact-group patch
and touches the next one (zero-width shared edge) contracts both groups and the landing into ONE ideal node; the per-group
conformity gate then sees a represented patch larger than each intended group -> FOOTPRINT_MISMATCH (fail closed)."""
import numpy as np

from klayout_power_switch_extractor.geometry.conforming import _closed_member
from klayout_power_switch_extractor.resistance import footprint_conformity as fpc


def _grid(dx=0.01, x1=0.40, y1=0.10):
    nx, ny = int(round(x1 / dx)) + 1, int(round(y1 / dx)) + 1
    xy = np.array([(i * dx, j * dx) for j in range(ny) for i in range(nx)], float)
    tri = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i; b = a + 1; c = a + nx; d = c + 1
            tri += [(a, b, d), (a, d, c)]
    return xy, np.array(tri, np.int64)


class _Sys:
    def __init__(self, xy, tri, rowmap):
        self.element_blocks = [dict(layer='8/0', map=rowmap, tri=tri, xy=xy)]


def _rows(xy, merged):
    """Group 1 = x <= 0.10, group 2 = x >= 0.30; landing 0.10..0.30 merged with both when `merged`."""
    rows = np.arange(len(xy)) + 10
    g1 = xy[:, 0] <= 0.10 + 1e-12; g2 = xy[:, 0] >= 0.30 - 1e-12
    if merged:
        rows[g1 | g2 | ((xy[:, 0] > 0.10) & (xy[:, 0] < 0.30))] = 0
    else:
        rows[g1] = 0; rows[g2] = 1
    return rows


def _terms(r1, r2):
    sq = lambda x0, x1: [((x0, 0.0), (x1, 0.0), (x1, 0.10), (x0, 0.10))]
    return {'g1': dict(row=r1, layer='8/0', pieces=[(p, ()) for p in sq(0.0, 0.10)]),
            'g2': dict(row=r2, layer='8/0', pieces=[(p, ()) for p in sq(0.30, 0.40)])}


def test_separate_groups_conform():
    xy, tri = _grid()
    conf = fpc.check(_Sys(xy, tri, _rows(xy, merged=False)), _terms(0, 1))
    assert conf['status'] == fpc.STATUS_OK


def test_landing_bridging_two_groups_fails_closed_as_footprint_mismatch():
    xy, tri = _grid()
    conf = fpc.check(_Sys(xy, tri, _rows(xy, merged=True)), _terms(0, 0))
    assert conf['status'] in ('FOOTPRINT_MISMATCH', 'FOOTPRINT_TOPOLOGY')
    assert set(conf['failures']) == {'g1', 'g2'}
    t = conf['terminals']['g1']
    assert t['represented_area_um2'] > 3.9 * t['intended_area_um2'] * 0.99     # one shared patch 0.04 um2 vs 0.01 um2 per group


def test_zero_width_contact_is_a_member_of_the_landing():
    """Closed membership: a node exactly on the cut edge belongs to the landing (abutment = contact)."""
    cut = [((0.055, 3.340), (0.245, 3.340), (0.245, 3.530), (0.055, 3.530))]
    on_edge = _closed_member(np.array([0.15]), np.array([3.530]), [(list(cut[0]), [])])
    outside = _closed_member(np.array([0.15]), np.array([3.5301]), [(list(cut[0]), [])])
    assert bool(on_edge[0]) and not bool(outside[0])


def test_pre_mesh_landing_bridge_diagnostic_matches_the_pilot_failures():
    """Exactly the two O25 geometries rejected by the production gate are flagged; the solved ones are not."""
    import pathlib
    from klayout_power_switch_extractor.multilayer import proposals as P
    L = pathlib.Path(__file__).resolve().parents[1] / 'docs/SA-013/pilot/layouts'
    assert P.landing_bridges(L / 'O25_taper_REF.gds') == []
    assert P.landing_bridges(L / 'O50_B_A6.gds') == []
    b = P.landing_bridges(L / 'O25_taper_A6.gds')
    assert len(b) == 7 and b[0]['relation'] == ['overlapping', 'abutting']
    assert len(P.landing_bridges(L / 'O25_taper_CTRL.gds')) == 10
