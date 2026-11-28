"""SA-006 Test C: geometry invariants of the parameterised Metal3 generator, incl. deliberately
invalid proposals and corrupted layouts (each must be caught by an independent check)."""
from pathlib import Path

import klayout.db as db
import pytest

from klayout_power_switch_extractor.optimisation import geometry as G

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'Examples/sa005_benchmarks'
FAM2 = G.Family(stations=4, groups=('near', 'mid', 'far'))
FAM1 = G.Family(stations=4)


@pytest.fixture(scope='module')
def ng50():
    return G.recognise(BENCH / 'PS_NG50.gds')


def _stage2_design(s, scale=None):
    e = {'near': G.e_max(s), 'mid': 0.8, 'far': 0.3}
    c0 = G.generate(s, FAM2, G.Design({'S': (5,) * 4, 'D': (5,) * 4}, {'S': e, 'D': e}))
    f = sum(c0.design.h['S']) / 20.0
    h = tuple(v * f for v in (7, 6, 4, 3))
    return G.Design({'S': h, 'D': h}, {'S': e, 'D': e}, 'stage2_test')


def _write(s, cand, tmp, name):
    p = Path(tmp) / f'{name}.gds'
    G.write_gds(s, cand, p)
    return p


def _mutate(src, dst, fn):
    ly = db.Layout(); ly.read(str(src)); top = ly.top_cell()
    fn(ly, top)
    ly.write(str(dst))
    return dst


def failed(inv):
    return {k for k, v in inv['checks'].items() if not v['ok']}


def test_recognition_family():
    for n, (wa, rows) in dict(PS_NG10=(5.4, 1), PS_NG50=(31.0, 1), PS_NG200=(31.0, 4)).items():
        s = G.recognise(BENCH / f'{n}.gds')
        assert s.wa == pytest.approx(wa) and s.rows == rows
        assert [t.net for t in s.stripes] == ['S', 'D'] * (len(s.stripes) // 2)
        assert s.metal3_area_by_net['S'] == pytest.approx(s.metal3_area_by_net['D'])
    t = G.recognise(BENCH / 'PS_NG50_TAPER.gds')
    assert len(t.headers['S']) == 10 and len(t.headers['D']) == 10       # staircase taper recognised, not representable on 4 stations
    with pytest.raises(G.UnsupportedLayout):
        G.uniform_design(t, FAM1)
    with pytest.raises(G.UnsupportedLayout):
        G.recognise(ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds')     # arbitrary geometry: refused, not optimised


def test_uniform_design_reproduces_source_exactly(ng50, tmp_path):
    c = G.generate(ng50, FAM2, G.uniform_design(ng50, FAM2))
    assert c.status == 'GENERATED' and not c.reasons
    ly = db.Layout(); ly.read(str(BENCH / 'PS_NG50.gds'))
    src = G._region(ly, ly.top_cell(), G.M3).merged()
    assert (src ^ c.region).is_empty()
    inv = G.check_invariants(ng50, _write(ng50, c, tmp_path, 'uni'), family=FAM2)
    assert inv['ok'], failed(inv)


def test_stage2_candidate_satisfies_all_invariants(ng50, tmp_path):
    c = G.generate(ng50, FAM2, _stage2_design(ng50))
    assert c.status == 'GENERATED', c.reasons
    assert all(abs(e) <= c.area_tol_um2 for e in c.area_error_by_net.values())
    assert len(c.ext_boxes) == 18                    # near: 1 side (envelope x >= 0 / x <= WA), mid/far: 2 sides, x 2 nets
    p = _write(ng50, c, tmp_path, 's2')
    inv = G.check_invariants(ng50, p, family=FAM2)
    assert inv['ok'], failed(inv)
    assert G.sha256(BENCH / 'PS_NG50.gds') == ng50.gds_sha256
    with pytest.raises(ValueError):
        G.write_gds(ng50, c, BENCH / 'PS_NG50.gds')     # never the source in place


def test_snapping_and_exact_area_preserving_moves(ng50):
    d = G.Design({'S': (6.0012, 5.0, 4.9988, 4.0), 'D': (6.0012, 5.0, 4.9988, 4.0)}, label='offgrid')
    c = G.generate(ng50, FAM1, d)
    assert c.snapping and all(abs(v / G.GRID_UM - round(v / G.GRID_UM)) < 1e-9 for v in c.design.h['S'])
    assert c.status == 'GENERATED' and all(abs(e) <= c.area_tol_um2 for e in c.area_error_by_net.values())
    pair = G.generate(ng50, FAM1, G.Design({'S': (5.5, 4.5, 5, 5), 'D': (5.5, 4.5, 5, 5)}))     # equal stations: exact transfer
    assert pair.area_error_by_net['S'] == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize('case', ['extension_too_wide', 'header_too_high', 'negative_extension', 'area_repair_out_of_bounds'])
def test_invalid_proposals_rejected(ng50, case):
    em = G.e_max(ng50)
    d = dict(
        extension_too_wide=G.Design({'S': (5,) * 4, 'D': (5,) * 4}, {n: {'near': em + 0.2, 'mid': 0, 'far': 0} for n in 'SD'}),
        header_too_high=G.Design({'S': (9.5, 5, 5, 0.5), 'D': (9.5, 5, 5, 0.5)}, {n: {'near': 0, 'mid': 0, 'far': 0} for n in 'SD'}),
        negative_extension=G.Design({'S': (5,) * 4, 'D': (5,) * 4}, {n: {'near': -0.2, 'mid': 0, 'far': 0} for n in 'SD'}),
        area_repair_out_of_bounds=G.Design({'S': (5,) * 4, 'D': (5,) * 4}, {n: {'near': em, 'mid': em, 'far': em} for n in 'SD'}),
    )[case]
    c = G.generate(ng50, FAM2, d)
    assert c.status == 'REJECTED' and c.reasons


def _m3(ly):
    return ly.find_layer(30, 0)


@pytest.mark.parametrize('case,expect', [
    ('extra_floating_metal', {'two_nets_no_floating_metal'}),
    ('short_S_to_D', {'no_short', 'two_nets_no_floating_metal'}),
    ('area_above_cap', {'per_net_area_budget'}),
    ('off_grid_vertex', {'grid_5nm'}),
    ('via2_moved', {'non_metal3_xor_empty'}),
    ('via2_deleted', {'non_metal3_xor_empty', 'via2_count'}),
    ('metal1_changed', {'non_metal3_xor_empty'}),
    ('pad_trimmed', {'pads_unchanged', 'protected_pads_and_stripes_present'}),
    ('stripe_narrowed_over_vias', {'via2_enclosure_Vn.c', 'protected_pads_and_stripes_present'}),
    ('spacing_violation', {'prefilter_space_0.24_(>=Mn.b,Mn.e)'}),
    ('outside_envelope', {'inside_routing_envelope'}),
])
def test_corrupted_layouts_detected(ng50, tmp_path, case, expect):
    uni = _write(ng50, G.generate(ng50, FAM1, G.uniform_design(ng50, FAM1)), tmp_path, 'base')
    s0 = ng50.stripes[0]

    def fn(ly, top):
        m3 = top.shapes(_m3(ly))
        if case == 'extra_floating_metal':
            m3.insert(db.Box(G.to_dbu(10), G.to_dbu(-12), G.to_dbu(11), G.to_dbu(-11)))
        elif case == 'short_S_to_D':
            m3.insert(db.Box(G.to_dbu(s0.x1), G.to_dbu(2.0), G.to_dbu(s0.x1 + 0.4), G.to_dbu(3.0)))
        elif case == 'area_above_cap':
            m3.insert(db.Box(G.to_dbu(10), G.to_dbu(-8.5), G.to_dbu(11), G.to_dbu(-8)))         # attached to the S header bottom
        elif case == 'off_grid_vertex':
            m3.insert(db.Box(10001, G.to_dbu(-8.2), 11001, G.to_dbu(-7.9)))
        elif case in ('via2_moved', 'via2_deleted'):
            v = top.shapes(ly.find_layer(29, 0))
            sh = next(iter(v.each()))
            if case == 'via2_moved':
                v.insert(sh.box.moved(0, 10)); v.erase(sh)
            else:
                v.erase(sh)
        elif case == 'metal1_changed':
            top.shapes(ly.find_layer(8, 0)).insert(db.Box(0, -12000, 500, -11500))
        elif case == 'pad_trimmed':
            r = db.Region(m3) - db.Region(db.Box(G.to_dbu(-10), G.to_dbu(-13), G.to_dbu(-9), G.to_dbu(-12)))
            m3.clear(); m3.insert(r)
        elif case == 'stripe_narrowed_over_vias':
            r = db.Region(m3) - db.Region(db.Box(G.to_dbu(s0.x1 - 0.1), G.to_dbu(s0.y0), G.to_dbu(s0.x1), G.to_dbu(s0.y1)))
            m3.clear(); m3.insert(r)
        elif case == 'spacing_violation':
            m3.insert(db.Box(G.to_dbu(s0.x1), G.to_dbu(2.0), G.to_dbu(s0.x1 + 0.25), G.to_dbu(3.0)))    # 0.15 um to stripe 1
        elif case == 'outside_envelope':
            m3.insert(db.Box(G.to_dbu(-2.0), G.to_dbu(-3.0), G.to_dbu(0.0), G.to_dbu(-1.0)))           # stripe 0 widened left of x = 0

    bad = _mutate(uni, tmp_path / f'{case}.gds', fn)
    inv = G.check_invariants(ng50, bad, family=FAM1)
    assert not inv['ok']
    assert expect <= failed(inv), (case, failed(inv))
