"""Final delivery: the directional current visualisation follows the computed field (reference cases).

Arrows come from field_display.current_vectors, i.e. the element sheet-current vectors K of the SAME FieldSolution that
gives R; nothing is normalised for appearance except the documented linear arrow-length scale."""
from pathlib import Path

import numpy as np
import pytest

from sa002_fixtures import write_gds, sg13g2, M1, M2, V1, PA, PB
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.resistance import field_display as fd

I0 = 1e-3
L1, L2 = '8/0', '10/0'
ROOT = Path(__file__).resolve().parents[1]


def solve(path, a=ProbeSpec(PA), b=ProbeSpec(PB), h=0.2):
    r = extract_probe_resistance(str(path), sg13g2(), a, b, mesh_size_um=h, keep_fields=True, excitation={'current_a': I0})
    assert r['status'] == 'OK', r['diagnostics']
    return r, r['_field']


def interior(vec, x0, x1):
    return [a for a in vec['arrows'] if x0 < a['x'] < x1]


def test_straight_conductor_direction_and_magnitude(tmp_path):
    p = write_gds(tmp_path / 's.gds', {M1: [(0, 0, 10, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    _, fs = solve(p)
    v = fd.current_vectors(fs, L1, pitch_um=0.5)
    arr = interior(v, 1.0, 9.0)
    assert len(arr) > 20
    for a in arr:                                                     # A (1 V side) -> B: conventional current along +x
        assert a['dx'] > 0 and abs(a['dy']) < 1e-9 * abs(a['dx']) + 1e-15
        assert a['K_a_per_um'] == pytest.approx(I0 / 2.0, rel=1e-6)   # |K| = I / W
    assert all(a['x'] > 0.5 and a['x'] < 9.5 for a in v['arrows'])     # none inside the ideal terminal patches


def test_reversed_excitation_reverses_arrows(tmp_path):
    p = write_gds(tmp_path / 's.gds', {M1: [(0, 0, 10, 2)], PA: [(9.5, -0.5, 10.5, 2.5)], PB: [(-0.5, -0.5, 0.5, 2.5)]})
    _, fs = solve(p)
    arr = interior(fd.current_vectors(fs, L1, pitch_um=0.5), 1.0, 9.0)
    assert arr and all(a['dx'] < 0 for a in arr)


def test_width_transition_current_crowding(tmp_path):
    p = write_gds(tmp_path / 'w.gds', {M1: [(0, 0, 5, 4), (5, 1, 10, 3)], PA: [(-0.5, -0.5, 0.5, 4.5)], PB: [(9.5, 0.5, 10.5, 3.5)]})
    _, fs = solve(p, h=0.1)
    v = fd.current_vectors(fs, L1, pitch_um=0.25)
    wide = [a['K_a_per_um'] for a in v['arrows'] if 1.0 < a['x'] < 3.0]
    narrow = [a['K_a_per_um'] for a in v['arrows'] if 7.0 < a['x'] < 9.0]
    assert np.mean(wide) == pytest.approx(I0 / 4.0, rel=0.02) and np.mean(narrow) == pytest.approx(I0 / 2.0, rel=0.02)
    for x in (2.0, 8.0):                                              # conservation through both sections
        cs = fs.cross_section(L1, (x, -0.5), (x, 4.5))
        assert cs['cut_status'] == 'COMPLETE' and cs['I_selected_a'] == pytest.approx(I0, rel=1e-9)
    # display reference p95: linear below the reference, capped (and flagged) above it; K values and directions unchanged
    q = fd.current_vectors(fs, L1, pitch_um=0.25, length_ref='p95')
    assert q['kref_a_per_um'] <= q['kmax_a_per_um'] and len(q['arrows']) == len(v['arrows'])
    full = 0.85 * 0.25
    for a, b in zip(q['arrows'], v['arrows']):
        assert a['K_a_per_um'] == b['K_a_per_um'] and a['dx'] * b['dx'] + a['dy'] * b['dy'] > 0
        L = np.hypot(a['dx'], a['dy'])
        assert L == pytest.approx(full * min(a['K_a_per_um'], q['kref_a_per_um']) / q['kref_a_per_um'], rel=1e-9)
        assert a['capped'] == (a['K_a_per_um'] > q['kref_a_per_um'])
    assert q['n_capped'] == sum(a['capped'] for a in q['arrows'])
    with pytest.raises(ValueError):
        fd.current_vectors(fs, L1, pitch_um=0.25, length_ref='median')


def test_unloaded_branch_carries_no_arrows(tmp_path):
    p = write_gds(tmp_path / 't.gds', {M1: [(0, 0, 10, 2), (4, 2, 6, 6)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    _, fs = solve(p, h=0.1)
    v = fd.current_vectors(fs, L1, pitch_um=0.25)
    # dead-end stub (y 2..6): genuine spreading current near the junction decays within about one stub width;
    # deeper than that |K| < 2 % of the maximum, so no arrow is drawn there
    assert not [a for a in v['arrows'] if a['y'] > 4.0]
    assert v['skipped']['below_threshold'] > 0
    for x in (2.0, 8.0):
        cs = fs.cross_section(L1, (x, -0.5), (x, 2.5))
        assert cs['I_selected_a'] == pytest.approx(I0, rel=1e-9)
    stub = fs.cross_section(L1, (3.5, 4.0), (6.5, 4.0))
    assert abs(stub['I_selected_a']) < 1e-12 * I0 + 1e-15


def test_multilayer_via_layer_specific_fields(tmp_path):
    p = write_gds(tmp_path / 'v.gds', {M1: [(0, 0, 10, 2)], M2: [(9, 0, 25, 2)], V1: [(9, 0, 10, 2)],
                                        PA: [(24.5, -0.5, 25.5, 2.5)], PB: [(-0.5, -0.5, 0.5, 2.5)]})
    _, fs = solve(p, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    m1 = interior(fd.current_vectors(fs, L1, pitch_um=0.5), 1.0, 8.5)
    m2 = interior(fd.current_vectors(fs, L2, pitch_um=0.5), 10.5, 24.0)
    assert m1 and m2 and all(a['dx'] < 0 for a in m1 + m2)            # from A (Metal2, right) to B (Metal1, left)
    assert all(a['K_a_per_um'] == pytest.approx(I0 / 2.0, rel=1e-6) for a in m1 + m2)
    # the via carries all current; via current is signed lower -> upper (Metal1 -> Metal2), here it flows Metal2 -> Metal1
    assert sum(v['current_a'] for v in fs.vias()) == pytest.approx(-I0, rel=1e-9)
    assert not [a for a in fd.current_vectors(fs, L1, pitch_um=0.5)['arrows'] if 9.0 < a['x'] < 10.0]   # no field in the via landing


def test_passive_demo_only_the_probe_b_finger_carries_metal1_current():
    """Explains the user's screenshot: in drain_bus_probes only the Metal1 finger holding probe B carries current."""
    import klayout.db as db
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    _, fs = solve(src, a=ProbeSpec('9000/0', 'Metal2'), b=ProbeSpec('9001/0', 'Metal1'), h=0.1)
    ly = db.Layout(); ly.read(str(src)); top = ly.top_cell()
    bbox = db.Region(top.begin_shapes_rec(ly.find_layer(9001, 0))).bbox()
    yb0, yb1 = bbox.bottom * ly.dbu, bbox.top * ly.dbu
    v = fd.current_vectors(fs, L1, pitch_um=0.1)
    assert v['arrows']
    assert all(yb0 - 0.2 <= a['y'] <= yb1 + 0.2 for a in v['arrows'])   # every Metal1 arrow lies on the probe-B finger row
    summary = fd.layer_summary(fs)
    assert summary[L1]['kmax_a_per_um'] == pytest.approx(6.46e-3, rel=0.01)
    # a single-layer legend counts only that layer: per-layer counts add up to the totals
    rec = fd.display_records(fs, 'sheet_current', fd.ColourScale(0.0, 3.0, False, 12, 'mA/um', fixed=True))   # 0..3 mA/um
    for k, n in rec['counts'].items():
        assert sum(c[k] for c in rec['counts_by_layer'].values()) == n
    assert set(rec['counts_by_layer']) >= {L1, L2}
    assert 0 < rec['counts_by_layer'][L1]['clipped_high'] <= rec['counts']['clipped_high']     # Metal1 peaks 6.46 mA/um > 3


def test_log_scale_marks_zero_separately(tmp_path):
    p = write_gds(tmp_path / 't.gds', {M1: [(0, 0, 10, 2), (4, 2, 6, 6)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    _, fs = solve(p)
    vals = fd.element_values(fs, 'sheet_current')
    sc = fd.auto_scale_log(vals, 'sheet_current')
    rec = fd.display_records(fs, 'sheet_current', sc)
    assert sc.log and sc.vmin > 0 and rec['legend']['log'] is True
    assert rec['counts']['zero'] + rec['counts']['clipped_low'] > 0       # the dead stub is not drawn as a small value
    with pytest.raises(ValueError):
        fd.auto_scale_log(fd.element_values(fs, 'potential'), 'potential')


# ---- rc4: element-aware sampling (narrow conductors at full-layout zoom), shared scale, arrows kept inside the metal
def test_cells_sampling_uniform_field_and_fixed_reference(tmp_path):
    p = write_gds(tmp_path / 'n.gds', {M1: [(0, 0, 10, 0.3)], PA: [(-0.5, -0.5, 0.5, 0.8)], PB: [(9.5, -0.5, 10.5, 0.8)]})
    _, fs = solve(p, h=0.1)
    grid = fd.current_vectors(fs, L1, pitch_um=1.0)                    # grid points at y = 0.5 miss the 0.3 um wide strip
    assert not grid['arrows']
    v = fd.current_vectors(fs, L1, pitch_um=1.0, sampling='cells', length_ref=2 * I0 / 0.3, keep_inside=True)
    arr = interior(v, 1.0, 9.0)
    assert len(arr) >= 7                                               # one per 1 um cell along the strip
    for a in arr:
        assert 0.0 <= a['y'] <= 0.3 and a['dx'] > 0
        assert a['K_a_per_um'] == pytest.approx(I0 / 0.3, rel=1e-6)      # area-weighted mean of a uniform field = I / W
        assert np.hypot(a['dx'], a['dy']) == pytest.approx(0.85 * 1.0 * 0.5, rel=1e-9)   # fixed reference: half of full length
        assert not a['capped'] and not a['shortened']
    assert v['kref_a_per_um'] == pytest.approx(2 * I0 / 0.3) and v['sampling'] == 'cells'
    with pytest.raises(ValueError):
        fd.current_vectors(fs, L1, pitch_um=1.0, sampling='cells', length_ref=0.0)
    with pytest.raises(ValueError):
        fd.current_vectors(fs, L1, pitch_um=1.0, sampling='streamlines')


def test_cells_sampling_passive_demo_full_view_has_finger_arrows_inside_metal():
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    _, fs = solve(src, a=ProbeSpec('9000/0', 'Metal2'), b=ProbeSpec('9001/0', 'Metal1'), h=0.1)
    grid = fd.current_vectors(fs, L1, pitch_um=0.83)                   # the user's full-view spacing: no grid point on the finger
    v = fd.current_vectors(fs, L1, pitch_um=0.83, sampling='cells', length_ref='p95', keep_inside=True)
    assert len(v['arrows']) > len(grid['arrows']) and len(v['arrows']) >= 5
    e = [x for x in fs.elements() if x['layer'] == L1]
    tri = np.concatenate([x['xy'] for x in e])
    for a in v['arrows']:
        ends = [(a['x'] - a['dx'] / 2, a['y'] - a['dy'] / 2), (a['x'] + a['dx'] / 2, a['y'] + a['dy'] / 2), (a['x'], a['y'])]
        assert fd._point_in_triangles(tri, ends, 0.83).all()             # anchor, tail and tip inside Metal1
        assert a['K_a_per_um'] >= v['threshold_a_per_um']
    assert v['skipped']['ideal_or_equipotential'] > 0                   # the probe patches are excluded, not drawn
