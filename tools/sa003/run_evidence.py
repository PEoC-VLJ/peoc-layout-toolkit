"""SA-003 scripted acceptance runs (Tests G, H, I, J) -> docs/SA-003/evidence/*.json

    python tools/sa003/run_evidence.py j      # realistic layout: DRC + LVS + extraction
    python tools/sa003/run_evidence.py g      # mesh / width-segment convergence
    python tools/sa003/run_evidence.py h      # bias matrix
    python tools/sa003/run_evidence.py i      # constructed 10-finger fixture vs SA-002
Raw run folders go to validation/sa003/ (untracked).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))

from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import to_json, ProbeSpec  # noqa: E402

EVID = ROOT / 'docs/SA-003/evidence'
RAW = ROOT / 'validation/sa003'
NG10 = ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds'
GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')


def save(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    to_json(obj, EVID / name)


def slim(r):
    """Point result without bulky per-node data."""
    keep = ('status', 'diagnostics', 'bias', 'R_DS_on_ohm', 'external', 'finger_current_statistics', 'kcl', 'power',
            'energy_equivalent_resistance_ohm', 'on_state_check', 'netlist', 'spice_options', 'timings_s', 'finger_totals')
    out = {k: r.get(k) for k in keep if k in r}
    out['fingers'] = [{k: f.get(k) for k in ('device_id', 'position_um', 'drain_side_pin', 'id_a', 'vds_v', 'vgs_v', 'vbs_v', 'ig_a', 'ib_a',
                                              'power_w', 'psp_opvars')} for f in r.get('fingers', [])]
    if 'fields' in r:
        out['fields'] = {k: v for k, v in r['fields'].items() if k != 'blocks'}
    return out


def extraction(gds, wd, **kw):
    setup = MosSetup(**{**dict(gate=GATE, body=BODY, mesh_size_um=0.3, width_segments=4), **kw})
    x = MosOnResistanceExtraction(gds, load_canonical(), setup, workdir=wd, runtime=RT)
    return x, x.prepare()


def test_j():
    from drc_lvs import run_drc, run_lvs
    out = {}
    for name in ('NMOS_NG10_W5_L013', 'NMOS_NG1_W5_L013'):
        gds = ROOT / f'Examples/sa003_nmos/{name}.gds'
        wd = RAW / f'test_j/{name}'
        drc = run_drc(gds, name, wd / 'drc'); lvs = run_lvs(gds, gds.with_suffix('.cdl'), name, wd / 'lvs')
        x, prep = extraction(gds, wd / 'extract')
        r = x.solve(0.05, 1.0, 0.0, keep_fields=False)
        out[name] = dict(drc={k: v for k, v in drc.items() if k not in ('main', 'density', 'antenna')},
                         drc_decks={k: {kk: vv for kk, vv in drc[k].items() if kk != 'report'} for k in ('main', 'density', 'antenna')},
                         lvs={k: v for k, v in lvs.items() if k != 'report'}, prepare=prep, point=slim(r))
        print(name, drc['clean_device_and_routing'], lvs['match'], r['status'], r['R_DS_on_ohm'], flush=True)
    gen = ROOT / 'Examples/sa003_nmos/generation.json'
    out['generation'] = json.loads(gen.read_text()) if gen.is_file() else None
    save('test_j_realistic_layout.json', out)


def test_g():
    rows = []
    for k in (1, 4):
        for h in (0.6, 0.3, 0.15, 0.075):
            x, prep = extraction(NG10, RAW / f"test_g/k{k}_h{h}", mesh_size_um=h, width_segments=k)
            assert prep["status"] == "PREPARED", prep["diagnostics"]
            t0 = time.perf_counter()
            r = x.solve(0.05, 1.0, 0.0)
            p = r['power']
            rows.append(dict(width_segments=k, h_um=h, status=r['status'], R_DS_on_ohm=r['R_DS_on_ohm'],
                             I_D_a=r['external']['currents_into_network_a']['D'],
                             finger_id_a=[f['id_a'] for f in (r.get('finger_totals') or r['fingers'])],
                             P_metal_by_layer_w=p['P_metal_by_layer_w'], P_vias_w=p['P_vias_w'], P_devices_w=p['P_devices_w'],
                             nodes=prep['numerics']['network_nodes'], triangles=prep['numerics']['triangles'],
                             prepare_s=prep['timings_s']['prepare_total_s'], solve_s=time.perf_counter() - t0,
                             kcl=r['kcl']['max_relative'], power_balance=r['power']['balance_relative']))
            print(k, h, r['status'], r['R_DS_on_ohm'], prep['numerics']['network_nodes'], flush=True)
    summary = {}
    for k in (1, 4):
        rr = [x for x in rows if x['width_segments'] == k]
        a, b = rr[-2], rr[-1]
        fing = max(abs(u - v) / abs(v) for u, v in zip(a['finger_id_a'], b['finger_id_a']))
        loss = {lay: abs(a['P_metal_by_layer_w'][lay] - b['P_metal_by_layer_w'][lay]) / b['P_metal_by_layer_w'][lay]
                for lay in b['P_metal_by_layer_w'] if b['P_metal_by_layer_w'][lay] > 1e-12}
        loss['vias'] = abs(a['P_vias_w'] - b['P_vias_w']) / b['P_vias_w']
        summary[f'k{k}'] = dict(final_two_R_relative_change=abs(a['R_DS_on_ohm'] - b['R_DS_on_ohm']) / b['R_DS_on_ohm'],
                                final_two_max_finger_current_change=fing, final_two_loss_relative_change=loss)
    seg = [x for x in rows if x['h_um'] == 0.075]
    summary['width_segmentation_k1_vs_k4_at_h0.075'] = abs(seg[0]['R_DS_on_ohm'] - seg[1]['R_DS_on_ohm']) / seg[1]['R_DS_on_ohm']
    save('test_g_mesh_convergence.json', dict(layout=str(NG10.relative_to(ROOT)), bias=dict(VDS=0.05, VGS=1.0, VBS=0.0), rows=rows, summary=summary))


def test_h():
    x, prep = extraction(NG10, RAW / 'test_h', mesh_size_um=0.15, width_segments=4)
    pts = []
    for vgs in (0.8, 1.0, 1.2):
        for vds in (0.010, 0.025, 0.050, 0.100):
            r = x.solve(vds, vgs, 0.0)
            pts.append(slim(r))
            print(vgs, vds, r['status'], r['R_DS_on_ohm'], r['on_state_check']['min_vgt_v'], flush=True)
    save('test_h_bias_sweep.json', dict(layout=str(NG10.relative_to(ROOT)), mesh_size_um=0.15, width_segments=4,
                                        reduction_reused=True, prepare=dict(numerics=prep['numerics'], timings_s=prep['timings_s']), points=pts))


def make_fixture_markers():
    """Constructed SA-001/002 10-finger fixture with probe markers on the archived S/D footprints."""
    import klayout.db as kdb
    src = ROOT / 'Examples/constructed_dev5/constructed_five_source_vias.gds'
    dst = ROOT / 'Examples/sa003_fixture/constructed_dev5_markers.gds'
    dst.parent.mkdir(parents=True, exist_ok=True)
    ly = kdb.Layout(); ly.read(str(src)); top = ly.cell('TOP')
    for (l, box) in ((9000, (-5.6, -0.8, -5.4, -0.6)), (9001, (-1.5, -0.8, -1.25, -0.6))):
        top.shapes(ly.layer(l, 0)).insert(kdb.DBox(*box))
    o = kdb.SaveLayoutOptions(); o.gds2_write_timestamps = False
    ly.write(str(dst), o)
    return dst


def test_i():
    gds = make_fixture_markers()
    rows = []
    for h in (0.2, 0.1):
        x, prep = extraction(gds, RAW / f'test_i/h{h}', mesh_size_um=h, width_segments=1, cell_name='TOP',
                             drain=ProbeSpec('9000/0', 'Metal2'), source=ProbeSpec('9001/0', 'Metal2'),
                             gate=NetBinding('all_recognised'), body=NetBinding('lvs_net', net='$1'))
        assert prep['status'] == 'PREPARED', prep['diagnostics']
        r = x.solve(0.05, 1.0, 0.0)
        p = r['power']
        ids = [f['id_a'] for f in r['fingers']]
        rows.append(dict(h_um=h, status=r['status'], R_DS_on_ohm=r['R_DS_on_ohm'], I_D_a=r['external']['currents_into_network_a']['D'],
                         P_metals_w=p['P_metals_w'], P_vias_w=p['P_vias_w'], P_metal_by_layer_w=p['P_metal_by_layer_w'],
                         finger_current_spread=r['finger_current_statistics']['spread_relative'],
                         vgs_range_v=[min(f['vgs_v'] for f in r['fingers']), max(f['vgs_v'] for f in r['fingers'])],
                         kcl=r['kcl']['max_relative'], power_balance=r['power']['balance_relative'],
                         nodes=prep['numerics']['network_nodes'], gate=prep['gate'], body=prep['body']))
        print(h, r['status'], r['R_DS_on_ohm'], flush=True)
    ref = json.loads((ROOT / 'docs/SA-002/evidence/test_j.json').read_text())
    sa002 = {r['mesh_um']: r for r in ref['rows'] if r['label'] == 'sg13g2_spec_target'}
    for row in rows:
        s = sa002[row['h_um']]
        row['sa002'] = dict(R_on_ohm=s['R_on_secant_ohm'], I_D_a=s['I_D_a'], metal_loss_w=s['metal_loss_w'], via_loss_w=s['via_loss_w'],
                            finger_current_spread=s['finger_current_spread'])
        row['relative_difference_R'] = (row['R_DS_on_ohm'] - s['R_on_secant_ohm']) / s['R_on_secant_ohm']
    save('test_i_fixture.json', dict(classification='Constructed fixture; NOT fabrication-ready (SA-001); numerical regression only.',
                                     layout=str(gds.relative_to(ROOT)), rows=rows))


if __name__ == '__main__':
    RT = PspRuntime()
    for c in sys.argv[1:]:
        dict(j=test_j, g=test_g, h=test_h, i=test_i)[c]()
