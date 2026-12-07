"""SA-012 corrective contract: exact per-net Metal3 matching (optimisation/exact_area.py). Geometry only, no solve."""
from pathlib import Path

import pytest

from klayout_power_switch_extractor.optimisation import geometry as G, exact_area as X

ROOT = Path(__file__).resolve().parents[1]
O50 = ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'
O25 = ROOT / 'Examples/sa012/SA12_NG50_O25x10.gds'
O25C = ROOT / 'Examples/sa012/SA12_NG50_O25x10_V2CAP.gds'


@pytest.fixture(scope='module')
def anchor():
    s = G.recognise(O50)
    return s, X.exact_targets(s)


def test_targets_are_integer_dbu2_from_the_anchor_polygons(anchor):
    s, T = anchor
    assert T == {'S': 328295000, 'D': 328295000}
    assert all(isinstance(v, int) for v in T.values())
    assert X.header_targets_dbu2(s, T) == {'S': 155000000, 'D': 155000000}


def test_exact_builder_reproduces_the_historical_uniform_geometry(anchor):
    s, T = anchor
    c = X.build(s, T, X.uniform_heights(s, T), floors=X.via_landing_floor(s)['floor_um'])
    assert c.status == 'GENERATED' and c.geometry_hash.startswith('8b380b496919')   # pilot A geometry hash


@pytest.mark.parametrize('path', [O25, O25C])
@pytest.mark.parametrize('kind', ['uniform', 'taper'])
def test_o25_per_net_metal3_matches_the_anchor_exactly(anchor, path, kind, tmp_path):
    s50, T = anchor
    s = G.recognise(path)
    fl = X.via_landing_floor(s)
    h = X.uniform_heights(s, T) if kind == 'uniform' else X.taper_heights(s, T, fl['floor_um'])[0]
    c = X.build(s, T, h, floors=fl['floor_um'])
    assert c.status == 'GENERATED', c.reasons
    assert all(v == 0 for v in c.area_error_by_net.values())
    gds = tmp_path / 'c.gds'
    G.write_gds(X.matched_struct(s, T), c, gds)
    inv = G.check_invariants(X.matched_struct(s, T), gds, family=X.FAMILY_EXACT)
    assert inv['ok'], [k for k, v in inv['checks'].items() if not v['ok']]
    import klayout.db as db
    ly = db.Layout(); ly.read(str(gds))
    reg = db.Region(ly.top_cell().begin_shapes_rec(ly.layer(*G.M3))).merged()
    assert X.net_area_dbu2(reg, s) == T                      # independent re-read of the written polygons
    for net in ('S', 'D'):                                   # Via2 landing floor honoured on every station
        assert all(hv >= max(G.H_MIN_UM, f) - 1e-9 for hv, f in zip(c.design.h[net], fl['floor_um'][net]))


def test_via2_landing_floor_only_where_cuts_lie_in_the_header_band(anchor):
    assert X.via_landing_floor(anchor[0])['cuts_in_band'] == {'S': 0, 'D': 0}
    fl = X.via_landing_floor(G.recognise(O25))
    assert fl['cuts_in_band'] == {'S': 0, 'D': 120} and max(fl['floor_um']['D']) == pytest.approx(1.88)


def test_unrepresentable_target_is_refused_not_relaxed(anchor):
    s, T = anchor
    big = {k: v + 400 * 31_000_000 for k, v in T.items()}  # header would need > H_MAX everywhere
    c = X.build(s, big, X.uniform_heights(s, big))
    assert c.status == 'REJECTED' and any('outside' in r for r in c.reasons)
