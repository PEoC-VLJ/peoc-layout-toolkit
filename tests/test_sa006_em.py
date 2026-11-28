"""SA-006 Test E: EM coverage with known flux and widths (passive Metal3 fixtures, physical
current excitation): straight vs staircase, a short neck the SA-005 straight-piece detector
misses, parallel branches of one net, a via overload, an unsupported width, and the rule that
losing a check can never improve a candidate."""
from pathlib import Path

import pytest

from sa004_fixtures import write_polys, solve, canonical, PA, PB
from klayout_power_switch_extractor.optimisation import em_scope
from klayout_power_switch_extractor.optimisation.search import Problem, better
from klayout_power_switch_extractor.resistance.field_analysis import identify_sections
from klayout_power_switch_extractor.resistance import em_screening as em

M3 = '30/0'
J = 2.0e-3                       # A/um, Metal3 rule A (width > 0.30 um)


def conductor(tmp, name, polys, L):
    return write_polys(Path(tmp) / f'{name}.gds', {M3: polys, PA: [(L - 0.5, -1.0, L + 0.5, 3.0)], PB: [(-0.5, -1.0, 0.5, 3.0)]})


def spec(sid, x, y0, y1, w):
    return dict(id=sid, layer=M3, p0=(x, y0 - em_scope.EPS), p1=(x, y1 + em_scope.EPS), expected_width_um=w)


def test_straight_and_staircase_known_flux(tmp_path):
    st = canonical()
    I = 3e-3
    r, fs = solve(conductor(tmp_path, 'straight', [(0, 0, 10, 2)], 10), st, h=0.1, excitation={'current_a': I})
    row = em_scope.classify_section(fs, spec('mid', 5.0, 0, 2, 2.0), st)
    assert row['status'] == em.PASS and row['width_um'] == pytest.approx(2.0, abs=1e-9)
    assert abs(row['I_a']) == pytest.approx(I, rel=1e-9) and row['utilisation'] == pytest.approx(I / (J * 2.0), rel=1e-9)
    stair = [(0, 0), (10, 0), (10, 1), (5, 1), (5, 2), (0, 2)]
    r, fs = solve(conductor(tmp_path, 'stair', [stair], 10), st, h=0.1, excitation={'current_a': I})
    wide = em_scope.classify_section(fs, spec('wide', 5 - em_scope.STEP_OFFSET, 0, 2, 2.0), st)
    narrow = em_scope.classify_section(fs, spec('narrow', 5 + em_scope.STEP_OFFSET, 0, 1, 1.0), st)
    assert abs(wide['I_a']) == pytest.approx(I, rel=1e-9) and abs(narrow['I_a']) == pytest.approx(I, rel=1e-9)
    assert wide['status'] == em.PASS and narrow['status'] == em.FAIL
    assert narrow['utilisation'] == pytest.approx(I / (J * 1.0), rel=1e-9)


def test_staircase_header_coverage_complete_where_straight_piece_detector_loses_it(tmp_path):
    """Replica of the SA-005 PS_NG50_TAPER artefact: a staircase header (3/2/1 um, tall at the
    pad) with stripes attached. The SA-005 straight-piece detector finds no header section on
    the pieces x in (2, 6); the described cuts cover every free piece with the exact width, and
    their fluxes follow KCL (known currents)."""
    st = canonical()
    I = 6e-3
    hdr = [(0, -3, 3, 0), (3, -2, 6, 0), (6, -1, 9, 0)]
    stripes = [(1, 0, 2, 4), (4, 0, 5, 4), (7, 0, 8, 4)]
    gds = write_polys(Path(tmp_path) / 'stairhdr.gds', {M3: hdr + stripes + [(-3, -3, 0, 0)], PA: [(0.5, 3.5, 8.5, 4.5)],
                                                        PB: [(-3.5, -3.5, -1.0, 0.5)]})
    r, fs = solve(gds, st, h=0.08, excitation={'current_a': I})
    secs, _ = identify_sections(fs, pitch_um=0.1)
    assert not [s for s in secs if s['axis'] == 'x' and 2.0 < s['position_um'] < 6.0]      # coverage lost by the old detector
    rows = {x: em_scope.classify_section(fs, dict(id=f'x{x}', layer=M3, p0=(x, -w - em_scope.EPS), p1=(x, em_scope.EPS),
                                                  expected_width_um=w), st)
            for x, w in ((0.5, 3.0), (2.5, 3.0), (3.5, 2.0), (5.5, 2.0), (6.5, 1.0))}
    assert all(r_['status'] in (em.PASS, em.FAIL) for r_ in rows.values())
    assert abs(rows[0.5]['I_a']) == pytest.approx(I, rel=1e-9)                                # whole net current next to the pad
    assert rows[2.5]['I_a'] == pytest.approx(rows[3.5]['I_a'], rel=1e-9)                     # same free segment, both sides of a step
    assert rows[5.5]['I_a'] == pytest.approx(rows[6.5]['I_a'], rel=1e-9)
    s2 = fs.cross_section(M3, (4.5 + 0.7, 2.0), (4.5 - 0.7, 2.0))['I_consistent_a']           # stripe 2
    s3 = fs.cross_section(M3, (7.5 + 0.7, 2.0), (7.5 - 0.7, 2.0))['I_consistent_a']           # stripe 3
    assert abs(rows[3.5]['I_a']) == pytest.approx(abs(s2 + s3), rel=1e-6)                     # header flux = downstream stripes
    assert rows[3.5]['utilisation'] == pytest.approx(abs(rows[3.5]['I_a']) / (J * 2.0), rel=1e-9)


def test_parallel_branches_are_not_one_width(tmp_path):
    st = canonical()
    I = 2e-3
    # one net, two parallel branches (y 0..1 and 2..3) joined at both ends
    gds = write_polys(Path(tmp_path) / 'branches.gds', {M3: [(0, 0, 10, 1), (0, 2, 10, 3), (0, 0, 1, 3), (9, 0, 10, 3)],
                                                       PA: [(9.5, -0.5, 10.5, 3.5)], PB: [(-0.5, -0.5, 0.5, 3.5)]})
    r, fs = solve(gds, st, h=0.1, excitation={'current_a': I})
    both = em_scope.classify_section(fs, dict(id='both', layer=M3, p0=(5.0, -em_scope.EPS), p1=(5.0, 3 + em_scope.EPS),
                                              expected_width_um=2.0), st)
    assert both['status'] == em.UNKNOWN                          # chord crosses a gap: not one cross-section
    lo = em_scope.classify_section(fs, dict(id='lo', layer=M3, p0=(5.0, -em_scope.EPS), p1=(5.0, 1 + em_scope.EPS), expected_width_um=1.0), st)
    hi = em_scope.classify_section(fs, dict(id='hi', layer=M3, p0=(5.0, 2 - em_scope.EPS), p1=(5.0, 3 + em_scope.EPS), expected_width_um=1.0), st)
    assert lo['status'] in (em.PASS, em.FAIL) and hi['status'] in (em.PASS, em.FAIL)
    assert abs(lo['I_a'] + hi['I_a']) == pytest.approx(I, rel=1e-6)                     # branch fluxes add up to the total
    assert lo['width_um'] == pytest.approx(1.0) and hi['width_um'] == pytest.approx(1.0)


def test_via_overload_and_unsupported_width(tmp_path):
    from sa004_fixtures import via_strip
    st = canonical()
    gds, gaps, cuts = via_strip(tmp_path, n=4, gap=1.0)
    lim = em.via_limit(st.cuts['Via1'])['limit_mA'] * 1e-3
    from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec
    r, fs = solve(gds, st, h=0.05, excitation={'current_a': 8 * lim}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))   # 2 x limit/cut
    rows = em_scope.via_rows(fs, st)
    assert len(rows) == 4 and any(v['status'] == em.FAIL for v in rows)
    summ = em_scope.summarise([], [], rows, [], [])
    assert summ['status'] == 'EM_FAIL' and summ['max_via_utilisation'] > 1.0
    r, fs = solve(conductor(tmp_path, 'thin', [(0, 0, 10, 0.15)], 10), st, h=0.05, excitation={'current_a': 1e-5})
    row = em_scope.classify_section(fs, spec('thin', 5.0, 0, 0.15, 0.15), st)
    assert row['status'] == em.UNKNOWN                           # below every published Metal3 width range: never PASS


def test_losing_a_check_never_improves():
    fail = dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=1.00, em=dict(status='EM_FAIL', max_violation=0.5))])
    lost = dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=0.90, em=dict(status='EM_UNKNOWN', max_violation=None))])
    ok = dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=1.10, em=dict(status='EM_PASS_IN_DECLARED_SCOPE', max_violation=0.0))])
    P = Problem('E')
    a, b, c = P.score(fail), P.score(lost), P.score(ok)
    assert better(a, b) and not better(b, a)                     # an unevaluable required check ranks below any evaluated failure
    assert better(c, a) and better(c, b)
    s = em_scope.summarise([dict(id='x', status=em.UNKNOWN, reason='COVERAGE'), dict(id='y', status=em.FAIL, utilisation=2.0)], [], [], [], [])
    assert s['status'] == 'EM_UNKNOWN'                           # a known failure plus a missing check is never reported as complete
