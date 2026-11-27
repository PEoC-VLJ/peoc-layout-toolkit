"""SA-002 acceptance tests A-G and I (passive probe-to-probe extraction).

Tolerances (definitions in docs/SA-002/REPORT.md):
  resistance vs analytic       < 0.5 % (test A); exact networks < 1e-9 (B, C)
  free-node KCL / |I_A|        < 1e-8
  |I_A + I_B| / |I_A|          < 1e-8
  |P_metal + P_vias - dV I_A| / (dV I_A) < 1e-6
"""
import math
import pytest
import klayout.db as db

from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.resistance.physical_network import solve_network
from klayout_power_switch_extractor.resistance.sparse_fem import (assemble_network, matrix_from_edges, solve_dirichlet)
from sa002_fixtures import M1, M2, V1, ACTIV, CONT, PA, PB, unit_stack, sg13g2, write_gds

A, B = ProbeSpec(PA), ProbeSpec(PB)


def run(path, stack, a=A, b=B, **kw):
    kw.setdefault('mesh_size_um', 0.5)
    return extract_probe_resistance(str(path), stack, a, b, **kw)


def assert_conservation(r):
    c = r['conservation']
    assert c['kcl_free_node_normalised'] < 1e-8
    assert c['terminal_imbalance_relative'] < 1e-8
    assert c['power_balance_relative'] < 1e-6
    for side in ('A', 'B'):
        assert r['footprint_check'][side]['relative_difference'] < 1e-9


def strip(tmp_path, L, W, e, name='strip.gds', **kw):
    return write_gds(tmp_path / name, {M1: [(0, 0, L, W)], PA: [(-0.5, -0.5, e, W + 0.5)], PB: [(L - e, -0.5, L + 0.5, W + 0.5)]}, **kw)


# ---------------------------------------------------------------- Test A
@pytest.mark.parametrize('L,W', [(2.0, 2.0), (10.0, 2.0), (40.0, 2.0)])
@pytest.mark.parametrize('h', [1.0, 0.5, 0.25])
def test_A_rectangle_sg13g2(tmp_path, L, W, h):
    stack = sg13g2(); rs = stack.conductors['Metal1'].sheet_resistance_ohm_sq
    assert rs == pytest.approx(0.110)
    e = 0.2
    r = run(strip(tmp_path, L, W, e), stack, mesh_size_um=h)
    assert r['status'] == 'OK' and r['probes']['A']['layer'] == 'Metal1'
    exact = rs * (L - 2 * e) / W
    assert abs(r['resistance']['R_eff_ohm'] - exact) / exact < 5e-3
    assert abs(r['resistance']['R_eff_ohm'] - exact) / exact < 1e-9  # P1 is exact for a linear potential
    assert_conservation(r)


# ---------------------------------------------------------------- Test B
def test_B_series(tmp_path):
    W, e = 2.0, 0.5
    # M1 0..10, M2 9..25, full-width via 9..10; A on M1 left end, B on M2 right end
    p = write_gds(tmp_path / 's.gds', {M1: [(0, 0, 10, W)], M2: [(9, 0, 25, W)], V1: [(9, 0, 10, W)],
                                       PA: [(-1, -1, e, W + 1)], PB: [(25 - e, -1, 26, W + 1)]})
    r = run(p, unit_stack(1.0, 0.5, 10.0), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal2'))
    exact = 1.0 * (9 - e) / W + 10.0 + 0.5 * (25 - 10 - e) / W
    assert r['status'] == 'OK'
    assert r['resistance']['R_eff_ohm'] == pytest.approx(exact, rel=1e-9)
    assert_conservation(r)


def test_B_parallel_is_not_shortest_path(tmp_path):
    L, W, e = 20.0, 2.0, 1.0
    p = write_gds(tmp_path / 'p.gds', {M1: [(0, 0, L, W)], M2: [(0, 0, L, W)], V1: [(0, 0, e, W), (L - e, 0, L, W)],
                                       PA: [(-1, -1, e, W + 1)], PB: [(L - e, -1, L + 1, W + 1)]})
    r = run(p, unit_stack(1.0, 0.25, 2.0), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal1'))
    r1 = 1.0 * (L - 2 * e) / W                  # direct Metal1 path (the shortest/lowest single path)
    r2 = 2 * 2.0 + 0.25 * (L - 2 * e) / W       # via - Metal2 - via
    exact = r1 * r2 / (r1 + r2)
    assert r['resistance']['R_eff_ohm'] == pytest.approx(exact, rel=1e-9)
    assert r['resistance']['R_eff_ohm'] < min(r1, r2) * 0.9
    assert r['conservation']['p_vias_w'] > 0
    assert_conservation(r)


# ---------------------------------------------------------------- Test C
@pytest.mark.parametrize('n', [1, 2, 5])
def test_C_via_stamp_equipotential(tmp_path, n):
    cuts = [(1 + 1.0 * i, 1, 1.5 + 1.0 * i, 1.5) for i in range(n)]
    p = write_gds(tmp_path / f'v{n}.gds', {M1: [(0, 0, n + 1.5, 2.5)], M2: [(0, 0, n + 1.5, 2.5)], V1: cuts,
                                           PA: [(-1, -1, n + 2.5, 3.5)], PB: [(-1, -1, n + 2.5, 3.5)]})
    stack = sg13g2(); rv = stack.cuts['Via1'].resistance_ohm
    assert rv == 9.0
    r = run(p, stack, a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal2'))
    assert r['status'] == 'OK'
    assert r['resistance']['R_eff_ohm'] == pytest.approx(rv / n, rel=1e-12)
    assert_conservation(r)


def test_C_via_landings_not_equipotential(tmp_path):
    # Same 5 vias, but terminals only at the strip ends: landing potentials differ, R != Rv/N
    cuts = [(2 + 2.0 * i, 0, 2.5 + 2.0 * i, 0.5) for i in range(5)]
    p = write_gds(tmp_path / 'vn.gds', {M1: [(0, 0, 12, 0.5)], M2: [(0, 0, 12, 0.5)], V1: cuts,
                                        PA: [(-1, -1, 0.5, 1.5)], PB: [(11.5, -1, 13, 1.5)]})
    r = run(p, sg13g2(), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal2'), mesh_size_um=0.25)
    assert r['status'] == 'OK'
    assert r['resistance']['R_eff_ohm'] > 9.0 / 5 * 1.05
    assert_conservation(r)


# ---------------------------------------------------------------- Test D
def test_D_disconnected_is_open(tmp_path):
    p = write_gds(tmp_path / 'o.gds', {M1: [(0, 0, 5, 1), (6, 0, 11, 1)], PA: [(0, 0, 1, 1)], PB: [(10, 0, 11, 1)]})
    r = run(p, unit_stack())
    assert r['status'] == 'OPEN' and 'resistance' not in r


def test_D_overlap_without_via_is_open(tmp_path):
    p = write_gds(tmp_path / 'ov.gds', {M1: [(0, 0, 10, 1)], M2: [(5, 0, 15, 1)], PA: [(0, 0, 1, 1)], PB: [(14, 0, 15, 1)]})
    r = run(p, unit_stack(), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal2'))
    assert r['status'] == 'OPEN'


def test_D_semiconductor_path_is_distinguished(tmp_path):
    p = write_gds(tmp_path / 'sc.gds', {M1: [(0, 0, 4, 1), (6, 0, 10, 1)], ACTIV: [(3, 0, 7, 1)],
                                        CONT: [(3.2, 0.3, 3.6, 0.7), (6.4, 0.3, 6.8, 0.7)],
                                        PA: [(0, 0, 1, 1)], PB: [(9, 0, 10, 1)]})
    r = run(p, unit_stack())
    assert r['status'] == 'OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH'


def test_D_ambiguous_layer_requires_explicit_binding(tmp_path):
    p = write_gds(tmp_path / 'amb.gds', {M1: [(0, 0, 10, 1)], M2: [(0, 0, 10, 1)], V1: [(4.5, 0.25, 5, 0.75)],
                                         PA: [(0, 0, 1, 1)], PB: [(9, 0, 10, 1)]})
    r = run(p, unit_stack())
    assert r['status'] == 'AMBIGUOUS_LAYER'
    assert r['diagnostic_details']['overlapped_layers'] == ['Metal1', 'Metal2']
    ok = run(p, unit_stack(), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal1'))
    assert ok['status'] == 'OK'
    # Metal2 in parallel through the via lowers R below the Metal1-only value but not to the two-layer short
    assert ok['resistance']['R_eff_ohm'] < 8.0


def test_D_missing_marker_and_empty_intersection(tmp_path):
    p = write_gds(tmp_path / 'm.gds', {M1: [(0, 0, 10, 1)], PA: [(0, 0, 1, 1)], PB: [(20, 0, 21, 1)]})
    assert run(p, unit_stack(), b=ProbeSpec('9002/0'))['status'] == 'MISSING_MARKER'
    assert run(p, unit_stack())['status'] == 'EMPTY_INTERSECTION'
    assert run(p, unit_stack(), a=ProbeSpec(PA, 'Metal2'))['status'] == 'EMPTY_INTERSECTION'


def test_D_multiple_islands_need_confirmation(tmp_path):
    p = write_gds(tmp_path / 'mi.gds', {M1: [(0, 0, 10, 1), (0, 2, 10, 3)], PA: [(0, 0, 1, 3)], PB: [(9, 0, 10, 3)]})
    assert run(p, unit_stack())['status'] == 'MULTIPLE_ISLANDS'
    r = run(p, unit_stack(), allow_common_terminal=True)
    assert r['status'] == 'OK'
    assert r['resistance']['R_eff_ohm'] == pytest.approx(0.5 * 8.0, rel=1e-9)  # two 8-square strips in parallel


def test_D_conflicting_footprints(tmp_path):
    p = write_gds(tmp_path / 'cf.gds', {M1: [(0, 0, 10, 1)], PA: [(0, 0, 5, 1)], PB: [(4, 0, 10, 1)]})
    assert run(p, unit_stack())['status'] == 'CONFLICTING_TERMINALS'


@pytest.mark.parametrize('e', [0.5, 2.0])
def test_D_footprint_size_and_partial_marker(tmp_path, e):
    # Marker A extends outside the metal; only the intersection is the terminal.
    p = write_gds(tmp_path / f'fp{e}.gds', {M1: [(0, 0, 10, 2)], PA: [(-3, -3, e, 5)], PB: [(10 - e, 0, 10, 2)]})
    r = run(p, unit_stack())
    assert r['probes']['A']['footprint_area_um2'] == pytest.approx(2 * e)
    assert r['resistance']['R_eff_ohm'] == pytest.approx((10 - 2 * e) / 2, rel=1e-9)


def test_D_local_footprint_placement_changes_R(tmp_path):
    # Small terminals: near the far corner gives higher R than centred; both above full-width value.
    base = {M1: [(0, 0, 10, 4)], PB: [(9.5, 1.5, 10, 2.5)]}
    p1 = write_gds(tmp_path / 'c.gds', {**base, PA: [(0, 1.5, 0.5, 2.5)]})
    p2 = write_gds(tmp_path / 'k.gds', {**base, PA: [(0, 0, 0.5, 1)]})
    r1 = run(p1, unit_stack(), mesh_size_um=0.25)['resistance']['R_eff_ohm']
    r2 = run(p2, unit_stack(), mesh_size_um=0.25)['resistance']['R_eff_ohm']
    assert 9.0 / 4 < r1 < r2


def test_D_hierarchy_and_transformations(tmp_path):
    flat = strip(tmp_path, 10.0, 2.0, 0.5)
    rf = run(flat, unit_stack())['resistance']['R_eff_ohm']
    # Same strip in a child cell, rotated 90 deg, mirrored and translated; markers at top level
    t = db.DCplxTrans(1.0, 90, True, 100.0, 50.0)
    m1 = db.DBox(0, 0, 10, 2).transformed(t)
    pa = db.DBox(-0.5, -0.5, 0.5, 2.5).transformed(t); pb = db.DBox(9.5, -0.5, 10.5, 2.5).transformed(t)
    p = write_gds(tmp_path / 'h.gds', {PA: [(pa.left, pa.bottom, pa.right, pa.top)], PB: [(pb.left, pb.bottom, pb.right, pb.top)]},
                  child={M1: [(0, 0, 10, 2)]}, instances=[(t, 1, 1, 0, 0)])
    rh = run(p, unit_stack())
    assert rh['status'] == 'OK'
    assert rh['resistance']['R_eff_ohm'] == pytest.approx(rf, rel=1e-9)
    # Arrayed instances: 3x1 array of strips side by side, one common terminal each side
    pa2 = (-0.5, -0.5, 0.5, 3 * 3 - 0.5); pb2 = (9.5, -0.5, 10.5, 3 * 3 - 0.5)
    p2 = write_gds(tmp_path / 'arr.gds', {PA: [pa2], PB: [pb2]}, child={M1: [(0, 0, 10, 2)]},
                   instances=[(db.DCplxTrans(), 1, 3, 0, 3.0)])
    ra = run(p2, unit_stack(), allow_common_terminal=True)
    assert ra['resistance']['R_eff_ohm'] == pytest.approx(rf / 3, rel=1e-9)


@pytest.mark.parametrize('dbu', [0.001, 0.0005, 0.005])
def test_D_dbu_consistency(tmp_path, dbu):
    r = run(strip(tmp_path, 10.0, 2.0, 0.5, name=f'd{dbu}.gds', dbu=dbu), unit_stack())
    assert r['layout']['dbu_um'] == dbu
    assert r['resistance']['R_eff_ohm'] == pytest.approx(9.0 / 2.0, rel=1e-9)


def test_D_gds_is_not_modified(tmp_path):
    import hashlib
    p = strip(tmp_path, 10.0, 2.0, 0.5)
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    r = run(p, unit_stack())
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before == r['layout']['sha256']


def test_D_legacy_profiles_refused_in_canonical_mode():
    from pathlib import Path
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    legacy = Path('klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json')
    with pytest.raises(ValueError, match='not a canonical'):
        load_canonical(legacy)


# ---------------------------------------------------------------- Test E
def _lshape_network(tmp_path, h):
    from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance  # noqa
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import Electrode, build_network
    p = write_gds(tmp_path / 'L.gds', {M1: [(0, 0, 10, 2), (8, 0, 10, 8)], M2: [(8, 6, 14, 8)], V1: [(8.5, 6.5, 9, 7), (9.2, 6.5, 9.7, 7)]})
    stack = sg13g2(); el = stack.electrical()
    el['bridges'] = [b for b in el['bridges'] if b['cut'] == V1]
    el['layers'] = {M1: el['layers'][M1], M2: el['layers'][M2]}
    snap = extract_geometry(str(p), el['layers'], [V1])
    return build_network(snap, el, Electrode(M1, ((0, 0), (0.3, 0), (0.3, 2), (0, 2)), 'S'),
                         Electrode(M2, ((13.7, 6), (14, 6), (14, 8), (13.7, 8)), 'D'), h)


@pytest.mark.parametrize('h', [0.5, 0.25])
def test_E_solver_equivalence_same_matrix(tmp_path, h):
    net = _lshape_network(tmp_path, h)
    legacy = solve_network(net, solver='legacy-cg')
    direct = solve_network(net, solver='sparse-direct')
    pcg = solve_network(net, solver='sparse-pcg')
    for other in (direct, pcg):
        assert abs(other.passive_resistance_ohm - legacy.passive_resistance_ohm) / legacy.passive_resistance_ohm < 1e-6
    assert abs(pcg.passive_resistance_ohm - direct.passive_resistance_ohm) / direct.passive_resistance_ohm < 1e-9
    # Element-level COO assembly equals the edge operator used by the legacy solver
    a = assemble_network(net).matrix
    b, _, _ = matrix_from_edges(net)
    assert abs(a - b).max() / abs(b).max() < 1e-12


# ---------------------------------------------------------------- Test F (representative case; full study in tools/sa002)
def test_F_mesh_convergence_local_terminals(tmp_path):
    base = {M1: [(0, 0, 10, 4)], PA: [(0, 1.5, 0.5, 2.5)], PB: [(9.5, 1.5, 10, 2.5)]}
    p = write_gds(tmp_path / 'conv.gds', base)
    rs = [run(p, unit_stack(), mesh_size_um=h)['resistance']['R_eff_ohm'] for h in (0.4, 0.2, 0.1)]
    assert abs(rs[2] - rs[1]) / rs[2] < 5e-3


# ---------------------------------------------------------------- Test G
def test_G_conservation_and_power_split(tmp_path):
    p = write_gds(tmp_path / 'g.gds', {M1: [(0, 0, 10, 2)], M2: [(8, 0, 20, 2)], V1: [(8.2, 0.2, 8.6, 0.6), (9.2, 1.2, 9.6, 1.6)],
                                       PA: [(0, 0, 0.5, 2)], PB: [(19.5, 0, 20, 2)]})
    r = run(p, sg13g2(), a=ProbeSpec(PA, 'Metal1'), b=ProbeSpec(PB, 'Metal2'), mesh_size_um=0.25)
    assert_conservation(r)
    c = r['conservation']
    assert c['p_vias_w'] > 0 and c['p_metal_w'] > 0
    assert c['p_metal_w'] + c['p_vias_w'] == pytest.approx(c['p_terminal_w'], rel=1e-6)
    assert c['p_terminal_w'] == pytest.approx(1.0 / r['resistance']['R_eff_ohm'], rel=1e-12)


def test_G_physical_excitation_scales_linearly(tmp_path):
    p = strip(tmp_path, 10.0, 2.0, 0.5)
    r = run(p, sg13g2(), excitation={'current_a': 2e-3})
    R = r['resistance']['R_eff_ohm']
    assert r['physical_excitation']['V_AB_v'] == pytest.approx(2e-3 * R)
    k = r['fields']['per_layer']['Metal1']['max_sheet_current_mA_per_um']
    assert k == pytest.approx(2e-3 / 2.0 * 1e3, rel=1e-6)  # uniform 1 mA/um in a 2 um strip
    assert r['fields']['per_layer']['Metal1']['max_current_density_MA_per_cm2'] == pytest.approx(1e-3 / 0.42 * 1e2, rel=1e-6)


# ---------------------------------------------------------------- Test I
def test_I_inverter_same_island_illustrative_gf180():
    from klayout_power_switch_extractor.profiles.canonical import illustrative_stack
    rs = 3.5e-8 / 0.57e-6  # gf180mcu_reference_v015.json values (unverified); illustrative only
    stack = illustrative_stack('gf180mcu_illustrative', {'Metal1': ('34/0', rs)}, {},
                               semiconductor={'COMP': '22/0', 'Poly2': '30/0'}, semiconductor_cuts={'Contact': '33/0'},
                               note='no verified GF180 specification table available')
    r = extract_probe_resistance('Examples/inverter.gds', stack, ProbeSpec('1000/0'), ProbeSpec('1001/0'), mesh_size_um=0.1)
    assert r['status'] == 'OK'
    assert r['connectivity']['same_island'] is True
    assert r['probes']['A']['islands'] == r['probes']['B']['islands']
    assert r['technology']['classification'] == 'ILLUSTRATIVE'
    assert any('ILLUSTRATIVE' in w for w in r['warnings'])
    assert_conservation(r)


# ---------------------------------------------------------------- WP1 canonical profile
def test_WP1_canonical_profile_values_and_traceability():
    import json
    from klayout_power_switch_extractor.profiles.canonical import load_canonical, SG13G2_PROFILE
    raw = json.loads(SG13G2_PROFILE.read_text())
    assert raw['source']['pdf_sha256'].startswith('974d5058') and raw['source']['pdk_commit'].startswith('5e6d592')
    t = load_canonical()
    expect_rs = {'Metal1': .110, 'Metal2': .088, 'Metal3': .088, 'Metal4': .088, 'Metal5': .088, 'TopMetal1': .018, 'TopMetal2': .011}
    expect_gds = {'Metal1': '8/0', 'Metal2': '10/0', 'Metal3': '30/0', 'Metal4': '50/0', 'Metal5': '67/0', 'TopMetal1': '126/0', 'TopMetal2': '134/0'}
    for n, rs in expect_rs.items():
        assert t.conductors[n].sheet_resistance_ohm_sq == pytest.approx(rs)
        assert t.conductors[n].gds == expect_gds[n]
    expect_cut = {'Via1': ('19/0', 9), 'Via2': ('29/0', 9), 'Via3': ('49/0', 9), 'Via4': ('66/0', 9), 'TopVia1': ('125/0', 2.2), 'TopVia2': ('133/0', 1.1)}
    for n, (g, r) in expect_cut.items():
        assert (t.cuts[n].gds, t.cuts[n].resistance_ohm) == (g, pytest.approx(r))
    lo, hi = load_canonical(value_set='min'), load_canonical(value_set='max')
    assert lo.cuts['Via1'].resistance_ohm == 5 and hi.cuts['Via1'].resistance_ohm == 20
    assert t.conductors['Metal1'].thickness_um == pytest.approx(0.42)
    assert raw['missing_parameters'] and 'not statistical' in raw['usage_rules']['bounds']
    # Contact/diffusion recorded but not part of the passive network
    assert '6/0' not in {b['cut'] for b in t.electrical()['bridges']}
