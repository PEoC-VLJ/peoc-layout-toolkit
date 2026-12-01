"""SA-008 WP2 (F-C2): terminal-footprint conformity gate, notch-free patch meshing, fail-safe statuses."""
import math
from types import SimpleNamespace

import numpy as np
import klayout.db as db
import pytest

from sa002_fixtures import write_gds, sg13g2, M1, PA, PB
from klayout_power_switch_extractor.resistance import footprint_conformity as fpc
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.geometry.conforming import _closed_member


def _system(tris_by_row):
    """Synthetic element block: {row: [triangle (3,2)]}."""
    xy, tri, mp = [], [], []
    for row, tris in tris_by_row.items():
        for t in tris:
            base = len(xy)
            xy.extend(t); tri.append([base, base + 1, base + 2]); mp.extend([row] * 3)
    return SimpleNamespace(element_blocks=[dict(layer='8/0', xy=np.asarray(xy, float), tri=np.asarray(tri), map=np.asarray(mp))])


SQ = [((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))]


def test_exact_square_conforms_and_shifted_equal_area_fails():
    sys_ = _system({5: SQ})
    ok = fpc.check(sys_, {'A': dict(row=5, layer='8/0', pieces=[(((0, 0), (1, 0), (1, 1), (0, 1)), ())])})
    assert ok['status'] == fpc.STATUS_OK and ok['terminals']['A']['max_piece_symmetric_difference_relative'] == 0
    shifted = fpc.check(sys_, {'A': dict(row=5, layer='8/0', pieces=[(((0.1, 0), (1.1, 0), (1.1, 1), (0.1, 1)), ())])})
    t = shifted['terminals']['A']
    assert shifted['status'] == 'FOOTPRINT_MISMATCH' and t['area_deficit_relative'] == pytest.approx(0, abs=1e-12)
    assert t['max_piece_symmetric_difference_relative'] == pytest.approx(0.2, rel=1e-6)   # equal area, wrong place


def test_missing_piece_and_excess_component_fail():
    sys_ = _system({5: SQ})
    two = fpc.check(sys_, {'A': dict(row=5, layer='8/0', pieces=[(((0, 0), (1, 0), (1, 1), (0, 1)), ()),
                                                                  (((3, 0), (3.01, 0), (3.01, 0.01), (3, 0.01)), ())])})
    assert two['status'] == 'FOOTPRINT_TOPOLOGY'                     # tiny missing piece: the floor does not hide it
    far = _system({5: SQ + [((5, 5), (6, 5), (6, 6))]})
    ex = fpc.check(far, {'A': dict(row=5, layer='8/0', pieces=[(((0, 0), (1, 0), (1, 1), (0, 1)), ())])})
    assert ex['status'] == 'FOOTPRINT_TOPOLOGY'


def test_model_merged_landing_is_part_of_the_intended_patch():
    tris = SQ + [((1, 0), (2, 0), (2, 1)), ((1, 0), (2, 1), (1, 1))]       # contact square + adjacent via landing, same row
    sys_ = _system({5: tris})
    term = {'A': dict(row=5, layer='8/0', pieces=[(((0, 0), (1, 0), (1, 1), (0, 1)), ())])}
    assert fpc.check(sys_, term)['status'] != fpc.STATUS_OK
    land = [dict(row=5, layer='8/0', outer=[(1, 0), (2, 0), (2, 1), (1, 1)], cut_id='v')]
    r = fpc.check(sys_, term, land)
    assert r['status'] == fpc.STATUS_OK and r['terminals']['A']['model_merged_landings'] == 1


def _ngon(r, n, c, ph):
    return [db.DPoint(c[0] + r * math.cos(2 * math.pi * k / n + ph), c[1] + r * math.sin(2 * math.pi * k / n + ph)) for k in range(n)]


def test_rotated_marker_conforms_after_root_cause_fix(tmp_path):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DBox(0, 0, 10, 4))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(_ngon(0.5, 4, (2, 2), math.radians(30))))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    ly.write(str(tmp_path / 'rot.gds'))
    r = extract_probe_resistance(str(tmp_path / 'rot.gds'), sg13g2(), ProbeSpec('9000/0'), ProbeSpec('9001/0'), mesh_size_um=0.1)
    assert r['status'] == 'OK' and r['footprint_conformity']['status'] == fpc.STATUS_OK
    assert r['footprint_conformity']['terminals']['A']['max_piece_symmetric_difference_relative'] < 1e-6


def test_mismatch_path_returns_no_quantitative_result(tmp_path, monkeypatch):
    p = write_gds(tmp_path / 'p1.gds', {M1: [(0, 0, 10, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    real = fpc.check

    def failing(system, terms, landings=()):
        out = real(system, terms, landings)
        out['terminals']['A'].update(status='FOOTPRINT_MISMATCH', max_piece_symmetric_difference_relative=0.02)
        return dict(out, status='FOOTPRINT_MISMATCH', failures=['A'])
    monkeypatch.setattr(fpc, 'check', failing)
    r = extract_probe_resistance(str(p), sg13g2(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=0.25, keep_fields=True)
    assert r['status'] == 'FOOTPRINT_MISMATCH' and 'resistance' not in r and '_field' not in r and 'fields' not in r
    assert 'axis-aligned' in ' '.join(r['diagnostics']) and 'not always help' in ' '.join(r['diagnostics'])
    d = extract_probe_resistance(str(p), sg13g2(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=0.25, diagnostic_on_mismatch=True)
    assert d['status'] == 'FOOTPRINT_MISMATCH' and 'resistance' not in d
    assert d['diagnostic_only']['label'].startswith('NOT VALID') and d['diagnostic_only']['resistance']['R_eff_ohm'] > 0


def test_terminal_pieces_1nm_apart_are_represented_separately(tmp_path):
    # SA-008 A3: the mesh refines between pieces of one contraction group (before: bridged -> FOOTPRINT_TOPOLOGY)
    p = write_gds(tmp_path / 'gap.gds', {M1: [(0, 0, 10, 4)], PA: [(1, 1, 2, 3), (2.001, 1, 3, 3)], PB: [(9.5, -0.5, 10.5, 4.5)]})
    r = extract_probe_resistance(str(p), sg13g2(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=0.2)
    assert r['status'] == 'OK' and r['footprint_conformity']['terminals']['A']['max_piece_symmetric_difference_relative'] < 1e-6


def test_closed_member_includes_contour():
    poly = [([(0, 0), (1, 0), (1, 1), (0, 1)], [])]
    m = _closed_member(np.array([0.5, 1.0, 1.0 + 1e-6, 0.0]), np.array([0.5, 0.5, 0.5, 1.0]), poly)
    assert m.tolist() == [True, True, False, True]
