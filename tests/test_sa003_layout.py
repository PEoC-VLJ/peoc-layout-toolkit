"""SA-003 marker-based MOSFET workflow on the official-PCell layout, and Test K diagnostics.

Layout variants are written to tmp_path from Examples/sa003_nmos/NMOS_NG10_W5_L013.gds; the
original file is never modified (its SHA-256 is checked)."""
import hashlib
import shutil

import klayout.db as kdb
import pytest

from sa003_fixtures import EX, NG10, lvs_records, runtime_or_skip, klayout_or_skip
from klayout_power_switch_extractor.profiles.canonical import load_canonical
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec

GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


@pytest.fixture(scope='module')
def rt():
    return runtime_or_skip()


@pytest.fixture(scope='module')
def bundle(tmp_path_factory):
    out, _, _ = lvs_records(NG10, tmp_path_factory.mktemp('lvs'))
    return out


def run(tmp_path, gds, rt, bundle=None, **kw):
    setup = MosSetup(**{**dict(gate=GATE, body=BODY, mesh_size_um=0.3), **kw})
    x = MosOnResistanceExtraction(gds, load_canonical(), setup, workdir=tmp_path / 'w', runtime=rt, lvs_bundle=bundle)
    return x, x.prepare()


def variant(tmp_path, name, edit):
    ly = kdb.Layout(); ly.read(str(NG10)); top = ly.top_cell()
    edit(ly, top)
    top.name = NG10.stem   # keep the top cell name (LVS top cell)
    out = tmp_path / f'{name}.gds'
    ly.write(str(out))
    return out


def L(ly, l, d=0):
    return ly.layer(l, d)


# ----------------------------------------------------------------- realistic layout
def test_realistic_layout_on_resistance(rt, bundle, tmp_path):
    before = sha(NG10)
    x, prep = run(tmp_path, NG10, rt, bundle, width_segments=4)
    assert prep['status'] == 'PREPARED', prep['diagnostics']
    assert len(prep['fingers']) == 10 and prep['gate']['net_name'] == 'G' and prep['body']['net_name'] == 'sub!'
    assert prep['gate']['fingers_reached'] == 10 and prep['body']['fingers_reached'] == 10
    roles = [f['roles']['drain_side_lvs_pin'] for f in prep['fingers']]
    assert set(roles) == {'D', 'S'}   # LVS D/S labels alternate; roles come from connectivity
    assert prep['shared_junction_audit']['status'] == 'SHARED_JUNCTION_PARTITION_MATCHES_PHYSICAL_REGIONS'
    out = x.solve(0.05, 1.0, 0.0)
    assert out['status'] == 'OK', out['diagnostics']
    assert 15 < out['R_DS_on_ohm'] < 25
    assert out['kcl']['max_relative'] < 1e-6 and out['power']['balance_relative'] < 1e-6
    assert out['finger_current_statistics']['n'] == 10
    p = out['power']
    assert p['P_metal_by_layer_w']['8/0'] > 0 and p['P_metal_by_layer_w']['10/0'] > 0 and p['P_vias_w'] > 0
    assert sha(NG10) == before


def test_sweep_reuses_reduction(rt, bundle, tmp_path):
    x, prep = run(tmp_path, NG10, rt, bundle)
    rs = x.sweep([(0.01, 1.0), (0.1, 1.0), (0.05, 1.2)])
    assert all(r['status'] == 'OK' for r in rs)
    assert rs[2]['R_DS_on_ohm'] < rs[0]['R_DS_on_ohm']            # PSP: higher VGS, lower R at this geometry
    assert len({r['netlist']['resistors'] for r in rs}) == 1


# ----------------------------------------------------------------- Test K: configuration
def test_K_missing_gate_and_body(rt, bundle, tmp_path):
    assert run(tmp_path / 'g', NG10, rt, bundle, gate=None)[1]['status'] == 'MISSING_GATE_CONFIG'
    assert run(tmp_path / 'b', NG10, rt, bundle, body=None)[1]['status'] == 'MISSING_BODY_CONFIG'


def test_K_gate_net_name_must_exist(rt, bundle, tmp_path):
    _, p = run(tmp_path, NG10, rt, bundle, gate=NetBinding('lvs_net', net='NOPE'))
    assert p['status'] == 'GATE_NOT_CONNECTED'
    _, p = run(tmp_path / 'ok', NG10, rt, bundle, gate=NetBinding('lvs_net', net='G'), body=NetBinding('lvs_net', net='sub!'))
    assert p['status'] == 'PREPARED'


def test_K_unsupported_type_corner_temperature(rt, bundle, tmp_path):
    assert run(tmp_path / 'a', NG10, rt, bundle, device_model='sg13_lv_pmos')[1]['status'] == 'UNSUPPORTED_DEVICE_TYPE'
    assert run(tmp_path / 'b', NG10, rt, bundle, corner='mos_xx')[1]['status'] == 'UNSUPPORTED_CORNER'
    assert run(tmp_path / 'c', NG10, rt, bundle, temperature_c=200.0)[1]['status'] == 'UNSUPPORTED_TEMPERATURE'


def test_K_unsupported_geometry(rt, bundle, tmp_path):
    setup = MosSetup(gate=GATE, body=BODY)
    x = MosOnResistanceExtraction(NG10, load_canonical(), setup, workdir=tmp_path / 'w', runtime=rt, lvs_bundle=bundle)
    x._validity = lambda: {'width': [0.15, 4.0], 'length': [0.13, 10.0]}   # 5 um fingers now outside
    assert x.prepare()['status'] == 'UNSUPPORTED_GEOMETRY'


def test_K_unsupported_bias_and_off_state(rt, bundle, tmp_path):
    x, prep = run(tmp_path, NG10, rt, bundle)
    for b in ((-0.05, 1.0, 0.0), (0.05, 1.5, 0.0), (0.05, 1.0, 0.2), (0.0, 1.0, 0.0)):
        r = x.solve(*b)
        assert r['status'] == 'UNSUPPORTED_BIAS' and r['R_DS_on_ohm'] is None
    r = x.solve(0.05, 0.45, 0.0)
    assert r['status'] in ('NOT_ON_STATE', 'LOW_CURRENT') and r['R_DS_on_ohm'] is None


def test_K_convergence_failure_in_workflow(rt, bundle, tmp_path):
    x, _ = run(tmp_path, NG10, rt, bundle)
    r = x.solve(0.05, 1.0, 0.0, options=dict(reltol=1e-30, abstol=1e-40, vntol=1e-40, itl1=5, gminsteps=0, srcsteps=0))
    assert r['status'] == 'NOT_CONVERGED' and r['R_DS_on_ohm'] is None


# ----------------------------------------------------------------- Test K: layout variants (official LVS rerun)
def _move_marker(src, dst):
    def edit(ly, top):
        top.shapes(L(ly, 9000 + dst)).clear()
        for s in top.shapes(L(ly, 9000 + src)).each():
            top.shapes(L(ly, 9000 + dst)).insert(s.polygon)
    return edit


def test_K_drain_marker_on_gate_pad(rt, tmp_path):
    klayout_or_skip()
    g = variant(tmp_path, 'd_on_gate', _move_marker(2, 0))
    assert run(tmp_path, g, rt)[1]['status'] == 'CONFLICTING_TERMINALS'


def test_K_drain_marker_on_body_pad(rt, tmp_path):
    klayout_or_skip()
    g = variant(tmp_path, 'd_on_body', _move_marker(3, 0))
    p = run(tmp_path, g, rt)[1]
    assert p['status'] == 'OPEN', p['diagnostics']


def test_K_disconnected_source_routing(rt, tmp_path):
    klayout_or_skip()
    def cut(ly, top):
        m2 = L(ly, 10)
        r = kdb.Region(top.shapes(m2)) - kdb.Region(kdb.DBox(-6.0, -0.5, -5.0, 2.6).to_itype(ly.dbu))
        top.shapes(m2).clear(); top.shapes(m2).insert(r)
    g = variant(tmp_path, 's_cut', cut)
    p = run(tmp_path, g, rt)[1]
    assert p['status'] == 'OPEN' and 'Source' in p['diagnostics'][0]


def test_K_unconnected_finger_terminal(rt, tmp_path):
    klayout_or_skip()
    def drop(ly, top):
        v1 = L(ly, 19)
        vias = [s for s in top.shapes(v1).each() if s.bbox().center().y * ly.dbu > 2.6]
        x0 = min(s.bbox().center().x for s in vias)
        for s in [s for s in vias if s.bbox().center().x == x0]:
            top.shapes(v1).erase(s)
    g = variant(tmp_path, 'no_via', drop)
    x, p = run(tmp_path / 'a', g, rt)
    assert p['status'] == 'FINGER_UNCONNECTED' and len(p['diagnostic_details']['unconnected']) == 2
    x, p = run(tmp_path / 'b', g, rt, bundle=x.lvs_dir, allow_unconnected_fingers=True)
    assert p['status'] == 'PREPARED' and len(p['fingers']) == 8 and p['warnings']
    assert x.solve(0.05, 1.0)['status'] == 'OK'


def test_K_unsupported_semiconductor_present(rt, tmp_path):
    klayout_or_skip()
    gds = EX / 'NMOS_NG10_PLUS_PMOS.gds'
    p = run(tmp_path, gds, rt)[1]
    assert p['status'] == 'UNSUPPORTED_DEVICE_TYPE' and 'sg13_lv_pmos' in p['diagnostics'][0]


def test_K_translated_layout_terminal_rounding(rt, bundle, tmp_path):
    """Coordinates far from the origin (binary round-off in the 1e-5 um Boolean grid):
    the on-resistance must not change."""
    klayout_or_skip()
    def move(ly, top):
        top.transform(kdb.DTrans(1234.567, -765.433))
    g = variant(tmp_path, 'moved', move)
    x1, _ = run(tmp_path / 'a', NG10, rt, bundle)
    x2, p2 = run(tmp_path / 'b', g, rt)
    assert p2['status'] == 'PREPARED'
    r1, r2 = x1.solve(0.05, 1.0)['R_DS_on_ohm'], x2.solve(0.05, 1.0)['R_DS_on_ohm']
    assert abs(r2 - r1) / r1 < 1e-6
