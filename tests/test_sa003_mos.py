"""SA-003 acceptance tests B-F and K (A = the SA-002 suite; G-J are scripted runs in tools/sa003).

References are independent of the code under test: hand-written ngspice netlists run by
tests/sa003_fixtures.hand_ngspice, analytic ladder resistances, and dense numpy algebra.
"""
import math

import numpy as np
import pytest
import scipy.sparse as sp

from sa002_fixtures import M1, write_gds
from sa003_fixtures import (HEADER, NG1, NG10, hand_ngspice, lvs_records, runtime_or_skip)
from klayout_power_switch_extractor.resistance.mos_coupled import (
    CoupledProblem, FingerDevice, multiport_netlist, parse_multiport, reduce_passive, solve_operating_point)
from klayout_power_switch_extractor.resistance.sparse_fem import factorize_spd, check_pcg_applicable, assemble_network

EXT = {'D': 'nd', 'G': 'ng', 'S': 'ns', 'B': 'nb'}
GEO1 = dict(AS=0.95, AD=0.95, PS=5.38, PD=5.38)


def laplacian(edges, names):
    ix = {n: i for i, n in enumerate(names)}
    k = np.zeros((len(names), len(names)))
    for (u, v), g in edges.items():
        i, j = ix[u], ix[v]
        k[i, i] += g; k[j, j] += g; k[i, j] -= g; k[j, i] -= g
    return k


# ----------------------------------------------------------------- unit: reduction/netlist
def test_schur_reduction_matches_dense_and_recovers_field():
    rng = np.random.default_rng(3)
    n = 30
    names = [f'n{i}' for i in range(n)]
    edges = {(f'n{i}', f'n{i + 1}'): rng.uniform(0.1, 10) for i in range(n - 1)}
    edges.update({(f'n{i}', f'n{j}'): rng.uniform(0.1, 10) for i, j in rng.integers(0, n, (40, 2)) if i < j})
    k = laplacian(edges, names)
    ports = {'a': 0, 'b': 7, 'c': 19, 'd': 29}
    red = reduce_passive(sp.csr_matrix(k), ports)
    r = np.array(list(ports.values())); i = np.setdiff1d(np.arange(n), r)
    dense = k[np.ix_(r, r)] - k[np.ix_(r, i)] @ np.linalg.solve(k[np.ix_(i, i)], k[np.ix_(i, r)])
    assert np.max(np.abs(red.k_red - dense)) < 1e-11 * np.max(np.abs(dense))
    vp = rng.normal(size=4)
    v = red.recover(vp)
    assert np.max(np.abs((k @ v)[i])) < 1e-11 * np.max(np.abs(k))
    assert red.checks['zero_modes'] == 1


def test_floating_component_is_excluded_not_grounded():
    k = laplacian({('a', 'b'): 1.0, ('b', 'c'): 2.0, ('x', 'y'): 5.0}, ['a', 'b', 'c', 'x', 'y'])
    red = reduce_passive(sp.csr_matrix(k), {'A': 0, 'C': 2})
    assert red.checks['excluded_floating_nodes'] == 2 and red.checks['excluded_floating_components'] == 1
    assert red.k_red[0, 0] == pytest.approx(1 / (1 + 0.5))   # series 1 S and 2 S, no artificial ground
    assert abs(red.k_red.sum()) < 1e-15


def test_signed_multiport_is_exported_exactly():
    k = np.array([[3.0, -2.5, 0.4, -0.9], [-2.5, 4.0, -1.2, -0.3], [0.4, -1.2, 1.5, -0.7], [-0.9, -0.3, -0.7, 1.9]])
    k -= np.diag(k.sum(axis=1))  # make rows sum to zero, keep the signed off-diagonals
    names = ['p0', 'p1', 'p2', 'p3']
    lines, rec = multiport_netlist(k, names)
    assert rec['signed_vccs'] == 1 and rec['resistors'] == 5
    assert np.max(np.abs(parse_multiport(lines, names) - k)) < 1e-14 * np.max(np.abs(k))


def test_factorisation_fallback_and_pcg_guards():
    # symmetric indefinite with tiny pivots: the no-pivot LU loses ~1e-2 relative residual
    a = sp.csc_matrix(np.array([[1e-14, 1.0, 0.0], [1.0, 1e-14, 1.0], [0.0, 1.0, 2.0]]))
    solve, info = factorize_spd(a)
    assert info['fallback'] and info['ordering'] == 'COLAMD/partial-pivot'
    assert np.allclose(a @ solve(np.array([1.0, 2.0, 3.0])), [1.0, 2.0, 3.0], rtol=1e-12)
    with pytest.raises(ArithmeticError):
        check_pcg_applicable(sp.csr_matrix(np.array([[2.0, 1.0], [0.0, 2.0]])))
    with pytest.raises(ArithmeticError):
        check_pcg_applicable(sp.csr_matrix(np.array([[-1.0, 0.0], [0.0, 2.0]])))


# ----------------------------------------------------------------- Test B
@pytest.fixture(scope='module')
def rt():
    return runtime_or_skip()


@pytest.fixture(scope='module')
def ng1_record(tmp_path_factory):
    _, _, recs = lvs_records(NG1, tmp_path_factory.mktemp('lvs1'))
    assert len(recs) == 1
    return recs[0]


@pytest.mark.parametrize('vgs', [0.8, 1.0, 1.2])
@pytest.mark.parametrize('vds', [0.01, 0.05, 0.1, 0.2])
def test_B_single_finger_matches_standalone_psp(rt, ng1_record, tmp_path, vgs, vds):
    r = ng1_record
    geo = r['parameters']
    f = FingerDevice('M1', dict(EXT), w_um=r['width_um'], l_um=r['length_um'], geometry=geo)
    out = solve_operating_point(CoupledProblem(None, [f], dict(EXT)), {'D': vds, 'G': vgs, 'S': 0.0, 'B': 0.0}, rt, tmp_path / 'x')
    ref = hand_ngspice(HEADER + f"""
VD d 0 {vds}
VG g 0 {vgs}
VS s 0 0
VB b 0 0
XM1 d g s b sg13_lv_nmos w={r['width_um']}u l={r['length_um']}u ng=1 m=1 as={geo['AS']}p ad={geo['AD']}p ps={geo['PS']}u pd={geo['PD']}u
""", ['i(vd)', 'i(vg)'], tmp_path / 'ref')
    i_ref = -ref['i(vd)']
    i_ext = out['external']['currents_into_network_a']['D']
    assert out['status'] == 'OK'
    assert abs(i_ext - i_ref) <= max(1e-3 * abs(i_ref), 1e-12)          # 0.1 % or 1 pA
    assert out['R_DS_on_ohm'] == pytest.approx(vds / i_ref, rel=1e-3)
    assert abs(out['external']['currents_into_network_a']['G'] + ref['i(vg)']) <= max(1e-3 * abs(ref['i(vg)']), 1e-15)


# ----------------------------------------------------------------- Test C
def _wrapper_geometry(w, ng, z1=0.34, z2=0.38, wmin=0.15):
    """AS/AD/PS/PD totals the official sg13_lv_nmos wrapper computes when as = 0."""
    wf = max(w / ng, wmin)
    if ng % 2:
        a = wf * (z1 + (ng - 1) / 2 * z2); p = 2 * (wf * ((ng - 1) / 2 + 1) + z1 + (ng - 1) / 2 * z2)
        return dict(AS=a, AD=a, PS=p, PD=p)
    return dict(AS=wf * (2 * z1 + max(0, (ng - 2) / 2) * z2), AD=wf * z2 / 2 * ng,
                PS=2 * (wf * (2 + max(ng - 2, 0) / 2) + 2 * z1 + max(ng - 2, 0) / 2 * z2), PD=(wf + z2) * ng)


def _id(rt, devs, bias, wd):
    o = solve_operating_point(CoupledProblem(None, devs, dict(EXT)), bias, rt, wd)
    assert o['status'] == 'OK', o['diagnostics']
    return o['external']['currents_into_network_a']


@pytest.mark.parametrize('n', [1, 2, 10])
def test_C_multifinger_decomposition(rt, tmp_path, n):
    w = 5.0 * n
    tot = _wrapper_geometry(w, n)
    split = {k: v / n for k, v in tot.items()}
    worst = 0.0
    for vgs in (0.8, 1.2):
        for vds in (0.01, 0.1, 1.0):
            b = {'D': vds, 'G': vgs, 'S': 0.0, 'B': 0.0}
            off = _id(rt, [FingerDevice('off', dict(EXT), w_um=w, l_um=0.13, ng=n)], b, tmp_path / f'o{vgs}{vds}')
            fin = _id(rt, [FingerDevice(f'f{i}', dict(EXT), w_um=w / n, l_um=0.13, geometry=split) for i in range(n)], b, tmp_path / f'f{vgs}{vds}')
            worst = max(worst, abs(fin['D'] - off['D']) / abs(off['D']))
    assert worst < 5e-3


def test_C_lvs_fingers_vs_official_instance(rt, tmp_path_factory):
    """Per-finger LVS AS/AD/PS/PD (shared diffusions split by the extractor) vs one official
    ng = 10 instance with the LVS totals; and the width-segment (m = 1/k) decomposition."""
    _, _, recs = lvs_records(NG10, tmp_path_factory.mktemp('lvs10'))
    wd = tmp_path_factory.mktemp('c10')
    tot = {k: sum(r['parameters'][k] for r in recs) for k in ('AS', 'AD', 'PS', 'PD')}
    for vgs, vds in ((0.8, 0.05), (1.2, 0.1), (1.0, 1.0)):
        b = {'D': vds, 'G': vgs, 'S': 0.0, 'B': 0.0}
        off = _id(rt, [FingerDevice('off', dict(EXT), w_um=50, l_um=0.13, ng=10, geometry=tot)], b, wd / f'o{vgs}{vds}')
        fin = _id(rt, [FingerDevice(r['device_id'], dict(EXT), w_um=r['width_um'], l_um=r['length_um'], geometry=r['parameters'])
                       for r in recs], b, wd / f'f{vgs}{vds}')
        seg = _id(rt, [FingerDevice(f"{r['device_id']}#{j}", dict(EXT), w_um=r['width_um'], l_um=r['length_um'], m=0.25,
                                    geometry=r['parameters']) for r in recs for j in range(4)], b, wd / f's{vgs}{vds}')
        assert abs(fin['D'] - off['D']) / off['D'] < 5e-3
        assert abs(seg['D'] - fin['D']) / fin['D'] < 1e-6


# ----------------------------------------------------------------- Test D / E2 ladder
LADDERS = {
    'symmetric': dict(x=[2.0, 4.0, 6.0, 8.0], g=[0.02] * 4, length=10.2, d_end='right'),
    'asymmetric': dict(x=[1.5, 2.7, 5.0, 8.4], g=[0.02, 0.035, 0.01, 0.05], length=9.0, d_end='left'),
}
RS = 0.110  # SG13G2 Metal1 target, Ohm/sq; bus width 1 um


def _ladder(tmp_path, cfg):
    """Metal1 source bus y in [0,1], drain bus y in [2,3]; full-width 0.2 um patches."""
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import Electrode, build_network
    L = cfg['length']
    gds = write_gds(tmp_path / 'ladder.gds', {M1: [(0, 0, L, 1), (0, 2, L, 3)]})
    rect = lambda x, y: ((x, y), (x + 0.2, y), (x + 0.2, y + 1), (x, y + 1))
    sx = 0.0; dx = L - 0.2 if cfg['d_end'] == 'right' else 0.0
    extra = {}
    for i, x in enumerate(cfg['x']):
        extra[f's{i}'] = Electrode(M1, rect(x, 0), f's{i}'); extra[f'd{i}'] = Electrode(M1, rect(x, 2), f'd{i}')
    el = {'layers': {M1: RS}, 'bridges': []}
    net = build_network(extract_geometry(str(gds), el['layers'], []), el, Electrode(M1, rect(sx, 0), 'S'),
                        Electrode(M1, rect(dx, 2), 'D'), 0.25, extra_electrodes=extra)
    system = assemble_network(net)
    ports = {'pD': system.index[net.drain], 'pS': system.index[net.source]}
    for nm in extra:
        ports[f'p{nm}'] = system.index[net.external_ports[nm]]
    red = reduce_passive(system.matrix, ports)
    # analytic segment resistances along each bus (between facing patch edges)
    def segs(ext_x, prefix, ext_name):
        pts = sorted([(ext_x, ext_name)] + [(x, f'{prefix}{i}') for i, x in enumerate(cfg['x'])])
        return [((a[1], b[1]), RS * (b[0] - (a[0] + 0.2)) / 1.0) for a, b in zip(pts, pts[1:])]
    analytic = segs(sx, 's', 'S') + segs(dx, 'd', 'D')
    return red, system, analytic


def _analytic_ladder(analytic, cfg, vd, finger_g=None):
    names = ['D', 'S'] + [f'{p}{i}' for i in range(len(cfg['x'])) for p in 'sd']
    edges = {}
    for (a, b), r in analytic:
        edges[(a, b)] = 1 / r
    for i, g in enumerate(finger_g or cfg['g']):
        edges[(f'd{i}', f's{i}')] = g
    k = laplacian(edges, names)
    free = list(range(2, len(names)))
    v = np.zeros(len(names)); v[0] = vd
    v[free] = np.linalg.solve(k[np.ix_(free, free)], -k[np.ix_(free, [0, 1])] @ v[:2])
    return dict(zip(names, v)), float((k @ v)[0])


@pytest.mark.parametrize('case', list(LADDERS))
def test_D_distributed_conductance_ladder(rt, tmp_path, case):
    cfg = LADDERS[case]
    red, system, analytic = _ladder(tmp_path, cfg)
    fingers = [FingerDevice(f'F{i}', {'D': f'pd{i}', 'S': f'ps{i}'}, kind='conductance', conductance_s=g) for i, g in enumerate(cfg['g'])]
    vd = 0.1
    out = solve_operating_point(CoupledProblem(red, fingers, {'D': 'pD', 'S': 'pS'}, system=system), {'D': vd, 'S': 0.0}, rt, tmp_path / 'x')
    assert out['status'] == 'OK'
    v, i_d = _analytic_ladder(analytic, cfg, vd)
    # independent circuit reference: literal resistor netlist
    lines = [f'R{a}_{b} {a} {b} {r!r}' for (a, b), r in analytic] + [f'RF{i} d{i} s{i} {1 / g!r}' for i, g in enumerate(cfg['g'])]
    ref = hand_ngspice(HEADER + f'VD D 0 {vd}\nVS S 0 0\n' + '\n'.join(lines), ['i(vd)'] + [f'v(d{i})' for i in range(4)] + [f'v(s{i})' for i in range(4)],
                       tmp_path / 'ref')
    assert -ref['i(vd)'] == pytest.approx(i_d, rel=1e-9)
    for k, f in enumerate(out['fingers']):
        assert f['pin_voltages_v']['D'] == pytest.approx(v[f'd{k}'], abs=1e-9)
        assert f['pin_voltages_v']['S'] == pytest.approx(v[f's{k}'], abs=1e-9)
        assert f['id_a'] == pytest.approx(cfg['g'][k] * (v[f'd{k}'] - v[f's{k}']), rel=1e-7)
    assert out['external']['currents_into_network_a']['D'] == pytest.approx(i_d, rel=1e-7)
    assert out['R_DS_on_ohm'] == pytest.approx(vd / i_d, rel=1e-7)
    p_bus = sum((v[a] - v[b]) ** 2 / r for (a, b), r in analytic)
    assert out['power']['P_metals_w'] == pytest.approx(p_bus, rel=1e-7)
    assert out['power']['P_devices_w'] == pytest.approx(sum(g * (v[f'd{i}'] - v[f's{i}']) ** 2 for i, g in enumerate(cfg['g'])), rel=1e-7)
    if case == 'symmetric':
        ids = [f['id_a'] for f in out['fingers']]
        assert ids[0] == pytest.approx(ids[3], rel=1e-7) and ids[1] == pytest.approx(ids[2], rel=1e-7)


# ----------------------------------------------------------------- Test E
def _e_compare(out, ref, n):
    i_ref = -ref['i(vdext)']
    assert abs(out['external']['currents_into_network_a']['D'] - i_ref) / i_ref < 1e-3
    for k in range(n):
        f = out['fingers'][k]
        assert abs(f['id_a'] - ref[f'i(vsd{k})']) / abs(ref[f'i(vsd{k})']) < 5e-3
        assert abs(f['pin_voltages_v']['D'] - ref[f'v(d{k})']) < 1e-4
        assert abs(f['pin_voltages_v']['S'] - ref[f'v(s{k})']) < 1e-4
    return i_ref


def test_E1_nonlinear_debiasing_graph(rt, tmp_path):
    """4 PSP fingers, unequal source/drain bus resistances with interior nodes; D and S at opposite ends."""
    src = [('S', 'a', 6.0), ('a', 's0', 3.0), ('s0', 's1', 4.5), ('s1', 'm', 2.0), ('m', 's2', 5.0), ('s2', 's3', 8.0)]
    drn = [('D', 'd3', 7.0), ('d3', 'x', 2.5), ('x', 'd2', 3.5), ('d2', 'd1', 9.0), ('d1', 'd0', 4.0)]
    names = ['D', 'S', 'a', 'm', 'x'] + [f'{p}{i}' for i in range(4) for p in 'sd']
    k = laplacian({(u, v): 1 / r for u, v, r in src + drn}, names)
    ports = {'D': 0, 'S': 1, **{f'{p}{i}': names.index(f'{p}{i}') for i in range(4) for p in 'sd'}}
    red = reduce_passive(sp.csr_matrix(k), ports)
    assert red.checks['interior_nodes'] == 3
    fingers = [FingerDevice(f'M{i}', {'D': f'd{i}', 'S': f's{i}', 'G': 'ng', 'B': 'nb'}, w_um=5, l_um=0.13, geometry=GEO1) for i in range(4)]
    for vgs, vds in ((1.0, 0.05), (1.2, 0.1), (0.8, 0.025)):
        out = solve_operating_point(CoupledProblem(red, fingers, {'D': 'D', 'S': 'S', 'G': 'ng', 'B': 'nb'}),
                                    {'D': vds, 'S': 0.0, 'G': vgs, 'B': 0.0}, rt, tmp_path / f'o{vgs}')
        assert out['status'] == 'OK', out['diagnostics']
        net = '\n'.join(f'R{u}_{v} {u} {v} {r}' for u, v, r in src + drn)
        dev = '\n'.join(f'VSD{i} d{i} fd{i} 0\nXM{i} fd{i} g s{i} b sg13_lv_nmos w=5u l=0.13u ng=1 m=1 as=0.95p ad=0.95p ps=5.38u pd=5.38u'
                        for i in range(4))
        ref = hand_ngspice(HEADER + f'VDEXT D 0 {vds}\nVSEXT S 0 0\nVG g 0 {vgs}\nVB b 0 0\n{net}\n{dev}',
                           ['i(vdext)'] + [f'i(vsd{i})' for i in range(4)] + [f'v(d{i})' for i in range(4)] + [f'v(s{i})' for i in range(4)],
                           tmp_path / f'r{vgs}')
        _e_compare(out, ref, 4)
        ids = [f['id_a'] for f in out['fingers']]
        assert (max(ids) - min(ids)) / np.mean(ids) > 1e-3     # unequal sharing is resolved, not imposed


def test_E2_nonlinear_debiasing_gds_ladder(rt, tmp_path):
    """GDS -> mesh -> reduction path with PSP fingers vs hand netlist with analytic bus resistors."""
    cfg = LADDERS['asymmetric']
    red, system, analytic = _ladder(tmp_path, cfg)
    fingers = [FingerDevice(f'M{i}', {'D': f'pd{i}', 'S': f'ps{i}', 'G': 'ng', 'B': 'nb'}, w_um=5, l_um=0.13, geometry=GEO1) for i in range(4)]
    out = solve_operating_point(CoupledProblem(red, fingers, {'D': 'pD', 'S': 'pS', 'G': 'ng', 'B': 'nb'}, system=system),
                                {'D': 0.05, 'S': 0.0, 'G': 1.0, 'B': 0.0}, rt, tmp_path / 'o')
    assert out['status'] == 'OK'
    net = '\n'.join(f'R{a}_{b} {a} {b} {r!r}' for (a, b), r in analytic)
    dev = '\n'.join(f'VSD{i} d{i} fd{i} 0\nXM{i} fd{i} g s{i} b sg13_lv_nmos w=5u l=0.13u ng=1 m=1 as=0.95p ad=0.95p ps=5.38u pd=5.38u'
                    for i in range(4))
    ref = hand_ngspice(HEADER + f'VDEXT D 0 0.05\nVSEXT S 0 0\nVG g 0 1.0\nVB b 0 0\n{net}\n{dev}',
                       ['i(vdext)'] + [f'i(vsd{i})' for i in range(4)] + [f'v(d{i})' for i in range(4)] + [f'v(s{i})' for i in range(4)],
                       tmp_path / 'r')
    _e_compare(out, ref, 4)


# ----------------------------------------------------------------- Test F (conservation, on Tests D/E circuits)
def test_F_conservation_definitions(rt, tmp_path):
    cfg = LADDERS['asymmetric']
    red, system, analytic = _ladder(tmp_path, cfg)
    fingers = [FingerDevice(f'M{i}', {'D': f'pd{i}', 'S': f'ps{i}', 'G': 'ng', 'B': 'nb'}, w_um=5, l_um=0.13, geometry=GEO1) for i in range(4)]
    out = solve_operating_point(CoupledProblem(red, fingers, {'D': 'pD', 'S': 'pS', 'G': 'ng', 'B': 'nb'}, system=system),
                                {'D': 0.1, 'S': 0.0, 'G': 1.2, 'B': 0.0}, rt, tmp_path / 'o')
    ext = out['external']['currents_into_network_a']
    assert abs(sum(ext.values())) / ext['D'] < 1e-6
    assert out['kcl']['max_relative'] < 1e-6 and out['power']['balance_relative'] < 1e-6
    eq = out['energy_equivalent_resistance_ohm']
    assert abs(eq['identity_residual_ohm']) < 1e-9 * out['R_DS_on_ohm']
    assert out['spice_options'] == dict(reltol=1e-9, abstol=1e-15, vntol=1e-12)


# ----------------------------------------------------------------- Test K (circuit-level parts)
def test_K_high_contrast_passive_values(rt, tmp_path):
    """Bus resistances from 1 mOhm to 100 kOhm: reduction checks hold, result matches dense algebra."""
    src = [('S', 's0', 1e-3), ('s0', 's1', 1e5), ('s1', 's2', 0.01)]
    drn = [('D', 'd2', 0.002), ('d2', 'd1', 50.0), ('d1', 'd0', 1e4)]
    names = ['D', 'S'] + [f'{p}{i}' for i in range(3) for p in 'sd']
    k = laplacian({(u, v): 1 / r for u, v, r in src + drn}, names)
    red = reduce_passive(sp.csr_matrix(k), {n: i for i, n in enumerate(names)})
    g = [0.01, 1e-4, 1.0]
    fingers = [FingerDevice(f'F{i}', {'D': f'd{i}', 'S': f's{i}'}, kind='conductance', conductance_s=gi) for i, gi in enumerate(g)]
    out = solve_operating_point(CoupledProblem(red, fingers, {'D': 'D', 'S': 'S'}), {'D': 1.0, 'S': 0.0}, rt, tmp_path / 'o')
    k2 = k.copy()
    for i, gi in enumerate(g):
        a, b = names.index(f'd{i}'), names.index(f's{i}')
        k2[a, a] += gi; k2[b, b] += gi; k2[a, b] -= gi; k2[b, a] -= gi
    free = list(range(2, len(names))); v = np.zeros(len(names)); v[0] = 1.0
    v[free] = np.linalg.solve(k2[np.ix_(free, free)], -k2[np.ix_(free, [0, 1])] @ v[:2])
    assert out['status'] == 'OK'
    assert out['external']['currents_into_network_a']['D'] == pytest.approx((k2 @ v)[0], rel=1e-6)


def test_K_nonlinear_convergence_failure_is_reported(rt, tmp_path):
    f = [FingerDevice('M', dict(EXT), w_um=5, l_um=0.13)]
    out = solve_operating_point(CoupledProblem(None, f, dict(EXT)), {'D': 0.05, 'G': 1.0, 'S': 0.0, 'B': 0.0}, rt, tmp_path / 'x',
                                options=dict(reltol=1e-30, abstol=1e-40, vntol=1e-40, itl1=5, gminsteps=0, srcsteps=0), timeout_s=60)
    assert out['status'] == 'NOT_CONVERGED' and out['R_DS_on_ohm'] is None


def test_K_off_state_gives_no_resistance(rt, tmp_path):
    f = [FingerDevice('M', dict(EXT), w_um=5, l_um=0.13)]
    out = solve_operating_point(CoupledProblem(None, f, dict(EXT)), {'D': 0.05, 'G': 0.3, 'S': 0.0, 'B': 0.0}, rt, tmp_path / 'x')
    assert out['status'] in ('NOT_ON_STATE', 'LOW_CURRENT') and out['R_DS_on_ohm'] is None
