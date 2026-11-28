"""SA-005 MOSFET-mode backends, fixed-current operation and robustness on the PS_NG10 benchmark
(official PCells; needs the pinned PSP backend and KLayout LVS)."""
from pathlib import Path

import numpy as np
import pytest

from sa003_fixtures import runtime_or_skip, klayout_or_skip
from klayout_power_switch_extractor.profiles.canonical import load_canonical
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding, DOMAIN
from klayout_power_switch_extractor.geometry.conforming import MeshBudget

ROOT = Path(__file__).resolve().parents[1]
PS10 = ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds'
GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')


@pytest.fixture(scope='module')
def rt():
    return runtime_or_skip()


@pytest.fixture(scope='module')
def lvs(rt, tmp_path_factory):
    klayout_or_skip()
    wd = tmp_path_factory.mktemp('sa005_lvs')
    x = MosOnResistanceExtraction(PS10, load_canonical(), MosSetup(gate=GATE, body=BODY, mesh_size_um=0.3), workdir=wd, runtime=rt)
    assert x.prepare()['status'] == 'PREPARED'
    return x.lvs_dir


def make(rt, lvs, tmp, **kw):
    x = MosOnResistanceExtraction(PS10, load_canonical(), MosSetup(**{**dict(gate=GATE, body=BODY, mesh_size_um=0.3), **kw}),
                                  workdir=tmp, runtime=rt, lvs_bundle=lvs)
    return x, x.prepare()


@pytest.fixture(scope='module')
def three(rt, lvs, tmp_path_factory):
    out = {}
    for be in ('dense', 'sparse', 'partitioned'):
        x, p = make(rt, lvs, tmp_path_factory.mktemp(be), backend=be)
        assert p['status'] == 'PREPARED', p['diagnostics']
        out[be] = x
    return out


@pytest.mark.parametrize('vds,vgs', [(0.1, 1.2), (0.3, 0.9)])
def test_c_backends_agree(three, vds, vgs):
    res = {be: x.solve(vds, vgs, keep_fields=True) for be, x in three.items()}
    for be, r in res.items():
        assert r['status'] == 'OK', (be, r['diagnostics'])
        assert r['kcl']['max_relative'] < 1e-6 and r['power']['balance_relative'] < 1e-6          # Test E
        assert r['field_recovery']['independent_recovery_max_abs_v'] < 1e-9
    ref = res['dense']
    for be in ('sparse', 'partitioned'):
        r = res[be]
        assert abs(r['R_DS_on_ohm'] / ref['R_DS_on_ohm'] - 1) < 1e-6
        ia = np.array([f['id_a'] for f in ref['finger_totals']]); ib = np.array([f['id_a'] for f in r['finger_totals']])
        assert np.max(np.abs(ib / ia - 1)) < 1e-5
        for lay, p in ref['power']['P_metal_by_layer_w'].items():
            assert abs(r['power']['P_metal_by_layer_w'][lay] - p) <= 1e-5 * p + 1e-12
    assert res['partitioned']['simulator']['backend'] == 'partitioned_newton'


def test_g_fixed_current_matches_fixed_voltage(three):
    for be in ('dense', 'partitioned'):
        x = three[be]
        a = x.solve(0.1, 1.2)
        i = a['external']['currents_into_network_a']['D']
        c = x.solve_fixed_current(i, 1.2)
        assert c['status'] == 'OK', c.get('diagnostics')
        assert c['control'] == 'fixed_current'
        assert c['current_setpoint']['relative_error'] < 1e-3                # Test G target 0.1 %
        assert abs(c['bias']['VDS_v'] - 0.1) < 1e-6
        assert abs(c['R_DS_on_ohm'] / a['R_DS_on_ohm'] - 1) < 1e-5


def test_g_k_unreachable_and_invalid_targets(three):
    x = three['dense']
    c = x.solve_fixed_current(1.0, 1.2)                     # 1 A from a 50 um device
    assert c['status'] == 'TARGET_UNREACHABLE' and c['R_DS_on_ohm'] is None
    assert c['reachability']['vds_edge_v'] == DOMAIN['vds_v'][1]
    for bad in (0.0, -1e-3, float('nan'), float('inf')):
        assert x.solve_fixed_current(bad, 1.2)['status'] == 'INVALID_TARGET_CURRENT'


def test_h_ideal_reference_below_distributed(three, tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / 'tools/sa005'))
    from common import ideal_reference
    x = three['dense']
    p = x.solve(0.1, 1.2)
    ideal = ideal_reference(x, 0.1, 1.2, workdir=tmp_path / 'ideal')
    assert ideal['status'] == 'OK'
    assert 0 < ideal['R_ideal_ohm'] < p['R_DS_on_ohm']
    eq = p['energy_equivalent_resistance_ohm']
    assert abs(eq['identity_residual_ohm']) < 1e-6 * p['R_DS_on_ohm']


def test_k_excessive_ports_and_mesh_limit(rt, lvs, tmp_path):
    _, p = make(rt, lvs, tmp_path / 'ports', max_ports=20)
    assert p['status'] == 'EXCESSIVE_PORTS'
    _, p = make(rt, lvs, tmp_path / 'dense', backend='dense', max_dense_ports=20)
    assert p['status'] == 'EXCESSIVE_PORTS' and 'dense-Schur' in p['diagnostics'][0]
    _, p = make(rt, lvs, tmp_path / 'mesh', mesh_budget=MeshBudget(max_total_nodes=1000))
    assert p['status'] == 'MESH_RESOURCE_LIMIT' and p['diagnostic_details']['stage'] == 'network_estimate'
    _, p = make(rt, lvs, tmp_path / 'be', backend='magic')
    assert p['status'] == 'INVALID_BACKEND'


def test_k_failed_semiconductor_solve_is_diagnosed(three, rt, tmp_path):
    from klayout_power_switch_extractor.resistance.partitioned_newton import solve_partitioned
    x = three['partitioned']
    r = solve_partitioned(x.problem, x.problem.reduction, {'D': 0.1, 'S': 0.0, 'G': 1.2, 'B': 0.0}, rt, tmp_path / 'pn', max_iter=0)
    assert r['status'] == 'NOT_CONVERGED' and r['R_DS_on_ohm'] is None
    y = three['dense']
    r = y.solve(0.1, 1.2, timeout_s=1e-3)
    assert r['status'] == 'NOT_CONVERGED' and r['R_DS_on_ohm'] is None
