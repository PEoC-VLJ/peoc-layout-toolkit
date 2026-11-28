"""SA-004 acceptance tests B-G, I (passive) and K (robustness): analytical references."""
import json
import math

import numpy as np
import pytest

from sa004_fixtures import (M1, M2, V1, PA, PB, write_polys, canonical, no_data_stack, rectangle, solve, ladder_reference, via_strip,
                            l_shape)
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec, extract_probe_resistance
from klayout_power_switch_extractor.resistance.field_analysis import (FieldSolution, NonlinearScalingError, identify_sections,
                                                                      IDEAL, SINGULAR, FLOATING, EQUIPOTENTIAL)
from klayout_power_switch_extractor.resistance import em_screening as em
from klayout_power_switch_extractor.resistance import field_display as fd
from klayout_power_switch_extractor.resistance.sparse_fem import assemble_network, solve_dirichlet
from klayout_power_switch_extractor.resistance.mos_coupled import reduce_passive


def patch(x0, y0, x1, y1):
    return ((((x0, y0), (x1, y0), (x1, y1), (x0, y1)), ()),)


def resolved(e):
    return (e['flags'] & (IDEAL | FLOATING)) == 0


# ----------------------------------------------------------------------------- Test B
@pytest.mark.parametrize('L,W,exc', [(10.0, 1.0, {'current_a': 1e-3}), (20.0, 0.5, {'current_a': 5e-3}), (5.0, 2.0, {'voltage_v': 0.1})])
def test_b_uniform_sheet(tmp_path, L, W, exc):
    st = canonical(); rs = st.conductors['Metal1'].sheet_resistance_ohm_sq; t = st.conductors['Metal1'].thickness_um
    r, fs = solve(rectangle(tmp_path, L, W), st, h=0.25, excitation=exc)
    leff = L - 1.0                                          # between the inner edges of the two 0.5 um ideal end patches
    R = rs * leff / W
    assert abs(r['resistance']['R_eff_ohm'] / R - 1) < 1e-9
    I = exc.get('current_a') or exc['voltage_v'] / R
    for e in fs.elements():
        ok = resolved(e)
        assert np.max(np.abs(e['Kmag'][ok] / (I / W) - 1)) < 1e-9                 # |K| = I / W
        assert np.max(np.abs(e['K'][ok, 1])) < 1e-9 * I / W                      # direction: along x only
        assert np.all(e['K'][ok, 0] < 0)                                          # from A (x = L, high) to B (x = 0)
        assert np.max(np.abs(np.hypot(*e['J'][ok].T) / (I / (W * t)) - 1)) < 1e-9   # |J| = I / (W t)
        assert np.max(np.abs(e['q'][ok] / (rs * (I / W) ** 2) - 1)) < 1e-9          # q = R_s (I/W)^2
        assert np.max(np.abs(e['E'][ok, 0] - e['K'][ok, 0] * rs)) < 1e-15            # E = R_s K
    en = fs.energy_check()
    assert abs(en['P_field_integrated_w'] / (I * I * R) - 1) < 1e-9
    assert en['field_vs_quadratic_relative'] < 1e-12 and en['terminals_vs_quadratic_relative'] < 1e-9


# ----------------------------------------------------------------------------- Test C
CASES_C = [('Metal1', M1, 0.15, None), ('Metal1', M1, 0.16, ('IMAXM1', 0.36)), ('Metal1', M1, 0.30, ('IMAXM1', 0.36)),
           ('Metal1', M1, 0.35, ('IMAXM1', 0.36)), ('Metal1', M1, 0.36, ('IMAXM1', 0.36)), ('Metal1', M1, 0.37, ('JMAXM1', 0.37)),
           ('Metal1', M1, 1.0, ('JMAXM1', 1.0)), ('Metal2', M2, 0.19, None), ('Metal2', M2, 0.20, ('IMAXM2', 0.6)),
           ('Metal2', M2, 0.29, ('IMAXM2', 0.6)), ('Metal2', M2, 0.30, ('IMAXM2', 0.6)), ('Metal2', M2, 0.31, ('JMAXM2', 0.62)),
           ('Metal2', M2, 2.0, ('JMAXM2', 4.0))]


@pytest.mark.parametrize('name,gds,w,expect', CASES_C)
def test_c_straight_conductor_rules(tmp_path, name, gds, w, expect):
    st = canonical()
    lim = em.metal_limit(st.conductors[name], w)
    if expect is None:
        assert lim['status'] == em.UNKNOWN
    else:
        assert lim['rule'] == expect[0] and abs(lim['limit_mA'] - expect[1]) < 1e-12
        assert lim['kind'] == ('B_current_per_line' if expect[0].startswith('IMAX') else 'A_current_per_width')
    limit = expect[1] if expect else 0.5
    for f, want in ((0.9, em.PASS), (1.0, em.PASS), (1.1, em.FAIL)):
        gdsfile = rectangle(tmp_path, 6.0, w, layer=gds, name=f'{name}_{w}_{f}')
        r, fs = solve(gdsfile, st, h=min(0.1, w / 2), excitation={'current_a': f * limit * 1e-3},
                      a=ProbeSpec(PA, name), b=ProbeSpec(PB, name))
        rep = em.screen(fs)
        mids = [s for s in rep['sections'] if 1.0 <= s['position_um'] <= 5.0]
        assert mids, 'no identified mid cross-section'
        for s in mids:
            assert abs(s['conductor_width_um'] - w) < 1e-9
            assert abs(abs(s['I_consistent_a']) / (f * limit * 1e-3) - 1) < 1e-9
            assert s['status'] == (want if expect else em.UNKNOWN), (s['status'], s['utilisation'])
            if expect:
                assert abs(s['utilisation'] - f) < 1e-9
        assert rep['status'] != em.PASS or expect is not None


def test_c_rule_parsing_and_missing_limits():
    st = canonical()
    tm = em.metal_limit(st.conductors['TopMetal1'], 3.0)
    assert tm['rule'] == 'JMAXM6' and abs(tm['limit_mA'] - 45.0) < 1e-12 and 'no width condition' in tm['applies_when']
    assert em.metal_limit(no_data_stack().conductors['Metal1'], 1.0)['status'] == em.UNKNOWN
    assert em.metal_limit(st.conductors['Metal1'], None)['status'] == em.UNKNOWN
    assert em.classify(1e-3, dict(status=em.UNKNOWN))['status'] == em.UNKNOWN
    assert em.via_limit(no_data_stack().cuts['Via1'])['status'] == em.UNKNOWN
    assert em.via_limit(st.cuts['TopVia2'])['limit_mA'] == 10


# ----------------------------------------------------------------------------- Test D
def test_d_equal_potential_array(tmp_path):
    st = canonical(); rv = st.cuts['Via1'].resistance_ohm
    cuts = [(0.5 + 0.6 * i, 0.5 + 0.6 * j, 0.69 + 0.6 * i, 0.69 + 0.6 * j) for i in range(3) for j in range(3)]
    gds = write_polys(tmp_path / 'arr.gds', {M1: [(0, 0, 2.5, 2.5)], M2: [(0, 0, 2.5, 2.5)], V1: cuts,
                                             PA: [(-0.1, -0.1, 2.6, 2.6)], PB: [(-0.1, -0.1, 2.6, 2.6)]})
    va = 3e-3
    r, fs = solve(gds, st, h=0.25, excitation={'voltage_v': va}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    rep = em.screen(fs)
    assert len(rep['vias']) == 9
    for v in rep['vias']:
        assert abs(abs(v['current_a']) / (va / rv) - 1) < 1e-12
        assert abs(v['power_w'] / (va * va / rv) - 1) < 1e-12
        assert abs(v['utilisation'] - va / rv * 1e3 / 0.4) < 1e-12
    (a,) = rep['arrays']
    assert a['n_cuts'] == 9 and a['nonuniformity']['spread_over_mean'] < 1e-12 and a['n_exceeding'] == 0


def test_d_asymmetric_landing_network(tmp_path):
    st = canonical(); rs = st.conductors['Metal1'].sheet_resistance_ohm_sq; rv = st.cuts['Via1'].resistance_ohm
    gds, gaps, cuts = via_strip(tmp_path, n=6, gap=4.0)
    v0, i_via, i_seg = ladder_reference(gaps, 0.19, rs, rv, 1.0)
    va = 0.5e-3 / i_via.max()                              # nearest cut at 0.5 mA (> 0.4 mA limit)
    r, fs = solve(gds, st, h=0.095, excitation={'voltage_v': va}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    rep = em.screen(fs, gap_um=5.0)                        # the six cuts on one landing pair form one array
    order = np.argsort([v['center_um'][0] for v in rep['vias']])
    fem = np.array([rep['vias'][k]['current_a'] for k in order])
    ref = i_via * va
    assert np.max(np.abs(np.abs(fem) / ref - 1)) < 1e-9                       # every cut vs independent circuit
    for k, idx in enumerate(order):
        v = rep['vias'][idx]
        assert abs(v['power_w'] / (ref[k] ** 2 * rv) - 1) < 1e-9
        assert abs(v['utilisation'] - ref[k] * 1e3 / 0.4) < 1e-9
    (a,) = rep['arrays']
    assert a['average_based_utilisation'] < 1.0 < a['max_utilisation']        # acceptable average hides an overloaded cut
    assert a['n_exceeding'] >= 1 and a['status'] == em.FAIL and rep['status'] == em.FAIL
    assert abs(a['total_current_a'] / (ref.sum() * np.sign(fem[0])) - 1) < 1e-9


# ----------------------------------------------------------------------------- Test E
def test_e_cross_sections_simple_and_distributed(tmp_path):
    st = canonical(); rs = st.conductors['Metal1'].sheet_resistance_ohm_sq; rv = st.cuts['Via1'].resistance_ohm
    # (1) rectangle: every cut carries the terminal current
    r, fs = solve(rectangle(tmp_path, 10.0, 1.0), st, h=0.2, excitation={'current_a': 2e-3})
    for x in (1.3, 4.0, 7.77):
        cs = fs.cross_section(M1, (x, -0.1), (x, 1.1))
        assert abs(abs(cs['I_line_a']) / 2e-3 - 1) < 1e-9 and abs(abs(cs['I_consistent_a']) / 2e-3 - 1) < 1e-9
        assert abs(cs['conductor_width_um'] - 1.0) < 1e-12
    # (2) distributed: strip with via injections between the cuts (known from the independent circuit)
    gds, gaps, cuts = via_strip(tmp_path, n=6, gap=4.0)
    v0, i_via, i_seg = ladder_reference(gaps, 0.19, rs, rv, 1.0)
    r, fs = solve(gds, st, h=0.095, excitation={'voltage_v': 0.01}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    for k in range(len(cuts)):
        x = cuts[k][0] - 1.3                               # inside gap k (between patch k-1 and cut k)
        cs = fs.cross_section(M1, (x, -0.05), (x, 0.24))
        expect = i_seg[k] * 0.01                           # = sum of via currents at and beyond cut k
        assert abs(abs(cs['I_consistent_a']) / abs(expect) - 1) < 1e-9
        assert abs(abs(cs['I_line_a']) / abs(expect) - 1) < 1e-9     # uniform strip between full-width patches: P1 exact
        assert abs(abs(expect) - 0.01 * i_via[k:].sum()) < 1e-15
    assert all(abs(i_seg[k] - i_seg[k + 1] - i_via[k]) < 1e-15 for k in range(len(cuts) - 1))


def test_e_tapered_smooth_conductor(tmp_path):
    st = canonical()
    trap = [(0, 0), (10, -1), (10, 2), (0, 1)]
    gds = write_polys(tmp_path / 'trap.gds', {M1: [trap], PA: [(9.5, -2, 11, 3)], PB: [(-1, -1, 0.5, 2)]})
    rows = []
    for h in (0.2, 0.1):
        r, fs = solve(gds, st, h=h, excitation={'current_a': 1e-3})
        for x in (2.0, 5.0, 8.0):
            y0, y1 = -x / 10 - 0.05, 1 + x / 10 + 0.05
            cs = fs.cross_section(M1, (x, y0), (x, y1))
            rows.append((h, x, cs['I_line_a'], cs['I_consistent_a'], cs['conductor_width_um']))
            assert abs(abs(cs['I_consistent_a']) / 1e-3 - 1) < 1e-9                 # algebraic (KCL) exactness
            assert abs(abs(cs['I_line_a']) / 1e-3 - 1) < 5e-3                      # discretisation error < 0.5 %
            assert abs(cs['conductor_width_um'] - (1 + 2 * x / 10)) < 1e-9
    err = {h: max(abs(abs(i) / 1e-3 - 1) for hh, _, i, _, _ in rows if hh == h) for h in (0.2, 0.1)}
    assert err[0.1] <= err[0.2] + 1e-12


# ----------------------------------------------------------------------------- Test F
def test_f_sharp_corner(tmp_path):
    st = canonical()
    out = []
    for h in (0.2, 0.1, 0.05):
        r, fs = solve(l_shape(tmp_path, name=f'l{h}'), st, h=h, excitation={'current_a': 1e-3})
        far = fs.region_average(M1, [(2.0, 0.0), (3.0, 0.0), (3.0, 1.0), (2.0, 1.0)])
        near = fs.region_average(M1, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)])
        mx = fs.raw_maxima()[M1]
        out.append(dict(h=h, R=r['resistance']['R_eff_ohm'], P=fs.energy_check()['P_field_integrated_w'], kmax=mx['K_a_per_um'],
                        flags=mx['flags'], at=mx['centroid_um'], far=far['mean_of_magnitude_K_a_per_um'],
                        near=near['mean_of_magnitude_K_a_per_um']))
    R = [o['R'] for o in out]; K = [o['kmax'] for o in out]
    assert abs(R[2] / R[1] - 1) < 5e-3 and abs(R[2] / R[1] - 1) < abs(R[1] / R[0] - 1)       # global convergence
    assert K[2] > K[1] > K[0]                                                                # raw peak keeps growing
    assert all('SINGULARITY_NEIGHBOURHOOD' in o['flags'] for o in out)                       # and is flagged
    assert all(math.hypot(o['at'][0] - 1, o['at'][1] - 1) < 0.25 for o in out)               # at the re-entrant corner
    assert abs(out[2]['far'] / out[1]['far'] - 1) < 5e-3                                     # fixed-region average converges
    assert abs(out[2]['near'] / out[1]['near'] - 1) < 2e-2
    # rounded-corner sensitivity (separate geometric experiment, radius not from technology data)
    kr = []
    for h in (0.1, 0.05):
        r, fs = solve(l_shape(tmp_path, fillet=0.25, name=f'f{h}'), st, h=h, excitation={'current_a': 1e-3})
        kr.append(fs.raw_maxima()[M1]['K_a_per_um'])
    assert abs(kr[1] / kr[0] - 1) < abs(K[2] / K[1] - 1)


# ----------------------------------------------------------------------------- Test G
def test_g_schur_recovery_and_power(tmp_path):
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import build_network, ElectrodeGroup
    st = canonical()
    plate = [(0, 0), (6, 0), (6, 4), (0, 4)]
    hole = (2.0, 1.4, 3.2, 2.6)
    gds = write_polys(tmp_path / 'g.gds', {M1: [plate], M2: [(4.5, 0.5, 8.0, 3.5)], V1: [(4.8, 0.8, 4.99, 0.99), (4.8, 2.8, 4.99, 2.99)]})
    import klayout.db as db
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell()
    m1 = ly.layer(8, 0); r = db.Region(top.begin_shapes_rec(m1)) - db.Region(db.DBox(*hole).to_itype(ly.dbu))
    top.shapes(m1).clear(); top.shapes(m1).insert(r); ly.write(str(gds))
    el = st.electrical()
    snap = extract_geometry(str(gds), el['layers'], [b['cut'] for b in el['bridges']])
    el['bridges'] = [b for b in el['bridges'] if b['cut'] == V1]
    eS = ElectrodeGroup(M1, patch(0, 0, 0.3, 4), 'S')
    eD = ElectrodeGroup(M2, patch(7.7, 0.5, 8.0, 3.5), 'D')
    extra = {'P3': ElectrodeGroup(M1, patch(2.5, 0.0, 2.8, 0.3), 'P3'), 'P4': ElectrodeGroup(M1, patch(2.5, 3.7, 2.8, 4.0), 'P4')}
    net = build_network(snap, el, eS, eD, 0.2, extra_electrodes=extra)
    sysm = assemble_network(net)
    ports = {nm: sysm.index[net.external_ports[nm]] for nm in ('D', 'S', 'P3', 'P4')}
    red = reduce_passive(sysm.matrix, ports)
    assert red.checks['original_positive_off_diagonals'] >= 0 and red.checks['passive']
    assert red.checks['unreduced_verification']['max_port_current_relative'] < 1e-9
    vp = np.array([0.1, 0.0, 0.03, 0.07])
    v_rec = red.recover(vp)
    sol = solve_dirichlet(sysm.matrix, {nm: ([ports[nm]], float(x)) for nm, x in zip(red.ports, vp)})
    v_dir = sol.potentials
    assert np.max(np.abs(v_rec - v_dir)) / 0.1 < 1e-10
    i_red = red.k_red @ vp
    i_dir = np.array([sol.terminal_currents[nm] for nm in red.ports])
    assert np.max(np.abs(i_red - i_dir)) / np.max(np.abs(i_dir)) < 1e-9
    fs_rec = FieldSolution(net, sysm, v_rec, st, 'passive_linear', dict(kind='voltage'), ports)
    fs_dir = FieldSolution(net, sysm, v_dir, st, 'passive_linear', dict(kind='voltage'), ports)
    p_red = float(vp @ i_red)
    e_rec, e_dir = fs_rec.energy_check(), fs_dir.energy_check()
    assert abs(e_rec['P_field_integrated_w'] / p_red - 1) < 1e-9 and abs(e_dir['P_field_integrated_w'] / p_red - 1) < 1e-9
    assert e_rec['field_vs_quadratic_relative'] < 1e-12
    k_rec = np.concatenate([e['K'] for e in fs_rec.elements()]); k_dir = np.concatenate([e['K'] for e in fs_dir.elements()])
    assert np.max(np.abs(k_rec - k_dir)) / np.max(np.abs(k_dir)) < 1e-8


# ----------------------------------------------------------------------------- Test I (passive part + guard)
def test_i_passive_scaling(tmp_path):
    st = canonical()
    gds = rectangle(tmp_path, 8.0, 1.0)
    _, f1 = solve(gds, st, h=0.25, excitation={'voltage_v': 0.2})
    _, f2 = solve(gds, st, h=0.25, excitation={'voltage_v': 0.4})
    r3, f3 = solve(gds, st, h=0.25, excitation={'current_a': 3e-3})
    # independent direct solve at 0.4 V (no scaling path)
    sysm, net = f2.system, f2.network
    ia, ib = f2.terminals['A'], f2.terminals['B']
    sol = solve_dirichlet(sysm.matrix, {'A': ([ia], 0.4), 'B': ([ib], 0.0)})
    fd_ = FieldSolution(net, sysm, sol.potentials, st, 'passive_linear', dict(kind='voltage', V_AB_v=0.4), f2.terminals)
    k1 = np.concatenate([e['K'] for e in f1.elements()]); k2 = np.concatenate([e['K'] for e in f2.elements()])
    kd = np.concatenate([e['K'] for e in fd_.elements()])
    assert np.max(np.abs(k2 - kd)) / np.max(np.abs(kd)) < 1e-12
    assert np.max(np.abs(k2 - 2 * k1)) / np.max(np.abs(k2)) < 1e-12                               # linear in V
    p1, p2 = f1.energy_check()['P_field_integrated_w'], f2.energy_check()['P_field_integrated_w']
    assert abs(p2 / p1 - 4) < 1e-12                                                               # quadratic power
    assert abs(f3.energy_check()['P_terminals_w'] / (3e-3 ** 2 * r3['resistance']['R_eff_ohm']) - 1) < 1e-9
    assert f1.scaled(2.0, excitation=dict(kind='voltage', V_AB_v=0.4)).energy_check()['P_field_integrated_w'] == pytest.approx(p2, rel=1e-12)
    mos_like = FieldSolution(net, sysm, sol.potentials, st, 'mos_nonlinear', dict(kind='operating_point'), f2.terminals)
    with pytest.raises(NonlinearScalingError):
        mos_like.scaled(2.0, excitation={})


def test_i_normalised_solution_is_not_physical(tmp_path):
    st = canonical()
    r, fs = solve(rectangle(tmp_path, 8.0, 1.0), st, h=0.25)
    assert fs.excitation['kind'] == 'normalised' and not fs.physical
    rep = em.screen(fs)
    assert rep['status'] == em.NOT_APPLICABLE and not rep['vias'] and not rep['sections']


# ----------------------------------------------------------------------------- Test K (robustness)
def test_k_missing_thickness_and_limits(tmp_path):
    r, fs = solve(rectangle(tmp_path, 6.0, 1.0), no_data_stack(), h=0.25, excitation={'current_a': 1e-3})
    assert all(e['J'] is None for e in fs.elements())
    vals = fd.element_values(fs, 'volume_current')
    assert all((s == 'unknown').all() for _, _, s in vals)
    rep = em.screen(fs)
    assert rep['counts'].get(em.PASS, 0) == 0 and rep['status'] in (em.UNKNOWN,) and rep['counts'].get(em.UNKNOWN, 0) > 0


def test_k_unsupported_width_and_zero_excitation(tmp_path):
    st = canonical()
    r, fs = solve(rectangle(tmp_path, 6.0, 0.15), st, h=0.05, excitation={'current_a': 1e-6})
    rep = em.screen(fs)
    assert rep['counts'].get(em.PASS, 0) == 0 and rep['status'] == em.UNKNOWN
    r, fs = solve(rectangle(tmp_path, 6.0, 1.0, name='z'), st, h=0.25, excitation={'current_a': 0.0})
    assert fs.zero_excitation
    assert em.screen(fs)['status'] == 'ZERO_EXCITATION'


def test_k_unresolved_contacts_and_ideal_regions(tmp_path):
    st = canonical()
    r, fs = solve(rectangle(tmp_path, 6.0, 1.0), st, h=0.25, excitation={'current_a': 1e-3})
    rep = em.screen(fs, contact_groups=[dict(name='finger D', current_a=1e-3, n_cuts=4)])
    assert rep['contacts']['status'] == em.NOT_MODELLED
    assert rep['contacts']['separate_approximation']['groups'][0]['status'] == em.NOT_MODELLED
    # cuts through the ideal end patches are UNRESOLVED, never PASS
    ends = [s for s in rep['sections'] if s['position_um'] <= 0.5 + 1e-9 or s['position_um'] >= 5.5 - 1e-9]
    assert ends and all(s['status'] == em.UNRESOLVED for s in ends)


def test_k_ambiguous_layer(tmp_path):
    st = canonical()
    gds = write_polys(tmp_path / 'amb.gds', {M1: [(0, 0, 4, 1)], M2: [(0, 0, 4, 1)], PA: [(3.5, 0, 4, 1)], PB: [(0, 0, 0.5, 1)]})
    r = extract_probe_resistance(str(gds), st, ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=0.25, keep_fields=True,
                                 excitation={'current_a': 1e-3})
    assert r['status'] == 'AMBIGUOUS_LAYER' and '_field' not in r


def test_k_floating_structure(tmp_path):
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import build_network, ElectrodeGroup
    st = canonical()
    gds = write_polys(tmp_path / 'fl.gds', {M1: [(0, 0, 6, 1), (0, 3, 6, 4)]})
    el = st.electrical(); el['bridges'] = []
    snap = extract_geometry(str(gds), el['layers'], [])
    net = build_network(snap, el, ElectrodeGroup(M1, patch(0, 0, 0.5, 1), 'S'), ElectrodeGroup(M1, patch(5.5, 0, 6, 1), 'D'), 0.25)
    sysm = assemble_network(net)
    sol = solve_dirichlet(sysm.matrix, {'D': ([sysm.index[net.drain]], 0.01), 'S': ([sysm.index[net.source]], 0.0)})
    assert sol.floating_nodes > 0
    fs = FieldSolution(net, sysm, sol.potentials, st, 'passive_linear', dict(kind='voltage', V_AB_v=0.01),
                       {'D': sysm.index[net.drain], 'S': sysm.index[net.source]})
    fl = [e for e in fs.elements() if (e['flags'] & FLOATING).all()]
    assert fl and all(e['net'] == 'FLOATING' for e in fl)
    rep = em.screen(fs)
    floating_cuts = [s for s in rep['sections'] if s['p0_um'][1] > 2]
    assert floating_cuts and all(s['status'] == em.UNRESOLVED for s in floating_cuts)
    vals = fd.element_values(fs, 'sheet_current')
    assert any((s == 'floating').any() for _, _, s in vals)


def test_k_hotspot_flag_and_stale_overlay(tmp_path):
    from klayout_power_switch_extractor.resistance.bottlenecks import bottleneck_report
    st = canonical()
    r, fs = solve(l_shape(tmp_path), st, h=0.1, excitation={'current_a': 1e-3})
    mx = fs.raw_maxima()[M1]
    assert 'SINGULARITY_NEIGHBOURHOOD' in mx['flags']
    rep = em.screen(fs)
    b = bottleneck_report(fs, rep, reference_current_a=1e-3)
    tiles = b['rankings']['region_averaged_sheet_current']['items']
    assert tiles and all(t['resolved'] for t in tiles)
    ov = fd.OverlayState(fs.field_id, 'abc', 'key1', 'sheet_current')
    assert ov.check(field_id=fs.field_id, gds_sha256='abc', inputs_key='key1')[0] == 'VALID'
    st2, why = ov.check(field_id='other', gds_sha256='abd', inputs_key='key2', layout_dirty=True)
    assert st2 == 'STALE' and len(why) == 4


# ----------------------------------------------------------------------------- display / export integrity
def test_display_and_analysis_layout_do_not_change_numerics(tmp_path):
    from klayout_power_switch_extractor.resistance.field_layout_export import write_analysis_layout
    st = canonical()
    gds, gaps, cuts = via_strip(tmp_path, n=4, gap=2.0)
    r, fs = solve(gds, st, h=0.095, excitation={'voltage_v': 0.01}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    before = fs.export_raw(include_elements=True)
    rep = em.screen(fs)
    maps = {}
    for nb in (8, 32):
        maps[nb] = write_analysis_layout(fs, 'sheet_current', tmp_path / f'a{nb}.gds', nbins=nb, em_report=rep,
                                         lyd25_path=tmp_path / f'a{nb}.lyd25', mapping_path=tmp_path / f'a{nb}.json')
    after = fs.export_raw(include_elements=True)
    assert json.dumps(before, sort_keys=True, default=str) == json.dumps(after, sort_keys=True, default=str)
    for nb, m in maps.items():
        metal = [L for L in m['layers'] if L['kind'] != 'via']
        tot = sum(L['mesh_area_um2'] for L in metal)
        assert abs(tot - sum(float(e['area'].sum()) for e in fs.elements())) < 1e-9
        for L in metal:
            assert abs(L['layout_area_um2'] - L['mesh_area_um2']) < 1e-6 * max(L['mesh_area_um2'], 1e-3)
        assert sum(L['n_cuts'] for L in m['layers'] if L['kind'] == 'via') == len(fs.vias())
    rec = fd.display_records(fs, 'sheet_current', nbins=8)
    e = rec['scale'].edges
    for x in rec['records']:
        if x['status'] == 'ok' and not x['clipped']:
            assert e[x['bin']] - 1e-12 <= x['value'] <= e[x['bin'] + 1] + 1e-12
    text = (tmp_path / 'a8.lyd25').read_text()
    assert 'z(input(' in text and 'zstart: 0.64' in text and 'd25-dsl-xml' in text
    fixed = fd.ColourScale(0.0, 1e-4, False, 8, 'mA/um', fixed=True)
    clipped = fd.display_records(fs, 'sheet_current', fixed)
    assert clipped['counts']['clipped_high'] > 0
