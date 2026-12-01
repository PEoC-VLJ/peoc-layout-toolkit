"""SA-008 WP1 (F-C1): cross-section estimator selection, completeness, refusals and EM scope."""
import klayout.db as db
import pytest

from sa002_fixtures import write_gds, sg13g2, M1, M2, V1, PA, PB
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.resistance.field_analysis import cut_topology
from klayout_power_switch_extractor.resistance import em_screening as em
from klayout_power_switch_extractor.resistance.presentation import format_cross_section, eng

I0 = 1e-3
L1 = '8/0'


def _fs(path, h=0.25):
    r = extract_probe_resistance(str(path), sg13g2(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=h, keep_fields=True,
                                 excitation={'current_a': I0})
    assert r['status'] == 'OK'
    return r['_field']


@pytest.fixture(scope='module')
def rect(tmp_path_factory):
    p = write_gds(tmp_path_factory.mktemp('r1') / 'r1.gds', {M1: [(0, 0, 10, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    return _fs(p)


@pytest.mark.parametrize('p0,p1,exact,status', [
    ((5, -0.5), (5, 2.5), I0, 'COMPLETE'), ((5, 2.5), (5, -0.5), -I0, 'COMPLETE'), ((4, -0.5), (6, 2.5), I0, 'COMPLETE'),
    ((5, 0.5), (5, 1.5), I0 / 2, 'PARTIAL'), ((4.5, 0.5), (5.5, 1.5), I0 / 2, 'PARTIAL'), ((5, -0.5), (5, 1.0), I0 / 2, 'PARTIAL')])
def test_rectangle_selected_current_exact(rect, p0, p1, exact, status):
    cs = rect.cross_section(L1, p0, p1)
    assert cs['cut_status'] == status
    assert cs['estimator'] == ('consistent_flux' if status == 'COMPLETE' else 'line_integral')
    assert cs['I_selected_a'] == pytest.approx(exact, rel=1e-6)
    assert cs['I_consistent_applicable'] is (status == 'COMPLETE')


def test_partial_cut_never_em_pass(rect):
    cs = rect.cross_section(L1, (5, 0.5), (5, 1.5))
    lim = em.metal_limit(rect.stack.conductor_by_gds(L1), cs['conductor_width_um'])
    assert em.classify_cut(cs, lim)['status'] == em.UNKNOWN
    full = rect.cross_section(L1, (5, -0.5), (5, 2.5))
    assert em.classify_cut(full, em.metal_limit(rect.stack.conductor_by_gds(L1), full['conductor_width_um']))['status'] in (em.PASS, em.FAIL)
    txt = format_cross_section(cs, rect)
    assert 'partial cut' in txt and 'NOT applicable' in txt and 'not evaluated' in txt


def test_terminal_patch_and_invalid_cuts(rect):
    cs = rect.cross_section(L1, (0.2, -0.5), (0.2, 2.5))
    assert cs['cut_status'] == 'COMPLETE_UNRESOLVED' and cs['I_selected_a'] is None
    for p0, p1, code in [((5, 1), (5, 1), 'ZERO_LENGTH'), ((5, 5), (5, 6), 'NO_METAL')]:
        with pytest.raises(ValueError, match=code):
            rect.cross_section(L1, p0, p1)


def test_hole_and_two_polygons(tmp_path):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    poly = db.DPolygon(db.DBox(0, 0, 10, 4)); poly.insert_hole([db.DPoint(4, 1.5), db.DPoint(6, 1.5), db.DPoint(6, 2.5), db.DPoint(4, 2.5)])
    top.shapes(ly.layer(8, 0)).insert(poly)
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(-0.5, -0.5, 0.5, 4.5)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    ly.write(str(tmp_path / 'h.gds'))
    fs = _fs(tmp_path / 'h.gds', h=0.2)
    full = fs.cross_section(L1, (5, -0.5), (5, 4.5))
    assert full['cut_status'] == 'COMPLETE' and len(full['intervals']) == 2 and full['I_selected_a'] == pytest.approx(I0, rel=1e-6)
    half = fs.cross_section(L1, (5, -0.5), (5, 2.0))           # outer edge to the hole: complete, but bypassed by the other arm
    assert half['cut_status'] == 'COMPLETE' and half['separating'] is False and 'bypass' in half['reason']
    assert half['I_selected_a'] == pytest.approx(I0 / 2, rel=1e-6)   # mirror symmetry about y = 2
    p = write_gds(tmp_path / 't2.gds', {M1: [(0, 0, 10, 2), (15, 0, 25, 2)], M2: [(9, 0, 16, 2)], V1: [(9, 0, 10, 2), (15, 0, 16, 2)],
                                        PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(24.5, -0.5, 25.5, 2.5)]})
    fs2 = _fs(p)
    with pytest.raises(ValueError, match='AMBIGUOUS_CUT'):
        fs2.cross_section(L1, (5, 1), (20, 1.2))
    land = fs2.cross_section(L1, (9.5, -0.5), (9.5, 2.5))
    assert land['cut_status'] == 'COMPLETE_UNRESOLVED' and land['I_selected_a'] is None


def test_cut_topology_rules():
    sq = dict(outer=[(0, 0), (4, 0), (4, 4), (0, 4)], holes=[[(1, 1), (3, 1), (3, 3), (1, 3)]])
    assert cut_topology(sq, (2, -1), (2, 5))['complete']                 # two intervals: outer-hole, hole-outer
    t = cut_topology(sq, (2, -1), (2, 2))                                # outer to hole only: complete, not separating
    assert t['complete'] and not t['separating'] and t['interior_ends'] == 0
    assert cut_topology(sq, (0.5, -1), (0.5, 5))['complete']             # beside the hole, outer to outer
    assert cut_topology(sq, (0.5, -1), (0.5, 2))['interior_ends'] == 1


def test_eng_format():
    assert eng(0.0123, 'A') == '12.30 mA' and eng(-5e-4, 'A', signed=True) == '-500.0 µA' and eng(None, 'A') == 'n/a'
    assert eng(-5e-7, 'A', signed=True) == '-500.0 nA' and eng(8.171, 'Ω') == '8.171 Ω'
