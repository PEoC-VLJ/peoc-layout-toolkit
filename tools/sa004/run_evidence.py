"""SA-004 scripted evidence -> docs/SA-004/evidence/*.json

    python tools/sa004/run_evidence.py h        # Test H: width segmentation and mesh convergence (NG10)
    python tools/sa004/run_evidence.py report   # EM screening + bottlenecks + raw fields at the selected default
    python tools/sa004/run_evidence.py analytic # Tests B-G numbers (achieved errors) for the report
Raw run folders go to validation/sa004/ (untracked).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding, contact_groups  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime  # noqa: E402
from klayout_power_switch_extractor.resistance.field_analysis import _clean, EQUIPOTENTIAL  # noqa: E402
from klayout_power_switch_extractor.resistance import em_screening as em  # noqa: E402
from klayout_power_switch_extractor.resistance.bottlenecks import bottleneck_report  # noqa: E402

EVID = ROOT / 'docs/SA-004/evidence'; RAW = ROOT / 'validation/sa004'
NG10 = ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds'
GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')
BIAS = (0.1, 1.2, 0.0)
SECTIONS = {   # name: (layer, p0, p1) - fixed physical cuts (both ends outside the metal)
    'M1_drain_stripe_x2.70_y2.85': ('8/0', (2.84, 2.85), (2.56, 2.85)),
    'M1_drain_stripe_x2.70_y1.41': ('8/0', (2.84, 1.41), (2.56, 1.41)),
    'M1_source_stripe_x2.19_y2.49': ('8/0', (2.33, 2.49), (2.05, 2.49)),
    'M2_drain_bus_x6.0': ('10/0', (6.0, 2.5), (6.0, 5.1)),
    'M2_drain_comb_x2.95': ('10/0', (2.95, 2.55), (2.95, 5.1)),
    'M2_source_bus_x-3.0': ('10/0', (-3.0, -0.1), (-3.0, 2.45)),
}
REGIONS = {    # name: (layer, box) - fixed physical averaging windows
    'M1_drain_stripe_between_rows_y2.76-2.94': ('8/0', (2.575, 2.76, 2.825, 2.94)),
    'M1_drain_stripe_between_rows_y1.32-1.50': ('8/0', (2.575, 1.32, 2.825, 1.50)),
    'M1_source_stripe_y2.40-2.58': ('8/0', (2.065, 2.40, 2.315, 2.58)),
    'M2_drain_bus_x6-8': ('10/0', (6.0, 2.65, 8.0, 5.0)),
    'M2_drain_comb_x2.85-3.05': ('10/0', (2.85, 2.70, 3.05, 4.95)),
}


def save(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / name).write_text(json.dumps(_clean(obj), indent=1, default=str), encoding='utf8')


_LVS = {}


def extraction(tag, **kw):
    setup = MosSetup(**{**dict(gate=GATE, body=BODY, mesh_size_um=0.15, width_segments='contacts'), **kw})
    x = MosOnResistanceExtraction(NG10, load_canonical(), setup, workdir=RAW / tag, runtime=RT, lvs_bundle=_LVS.get('dir'))
    p = x.prepare()
    assert p['status'] == 'PREPARED', p['diagnostics']
    _LVS.setdefault('dir', x.lvs_dir)
    return x, p


def metrics(x, p, r):
    fs = r['_field']
    sec = {}
    for n, (lay, a, b) in SECTIONS.items():
        cs = fs.cross_section(lay, a, b)
        sec[n] = dict(I_consistent_mA=cs['I_consistent_a'] * 1e3, I_line_mA=cs['I_line_a'] * 1e3, width_um=cs['conductor_width_um'],
                      line_vs_consistent=cs['line_vs_consistent_relative'], flags=cs['flags'], unresolved=cs['unresolved'])
    reg = {}
    for n, (lay, bx) in REGIONS.items():
        ra = fs.region_average(lay, [(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])])
        reg[n] = dict(mean_K_mA_per_um=ra.get('mean_of_magnitude_K_a_per_um', 0) * 1e3,
                      mag_mean_K_mA_per_um=ra.get('magnitude_of_mean_K_a_per_um', 0) * 1e3,
                      raw_max_K_mA_per_um=ra.get('raw_max_K_in_region_a_per_um', 0) * 1e3,
                      metal_area_um2=ra['metal_area_um2'], flagged_area_um2=ra['flagged_area_um2'])
    vias = fs.vias()
    vi = np.array([abs(v['current_a']) for v in vias]) * 1e3
    ls = fs.layer_summary()
    pw = r['power']
    eq_area = sum(float(e['area'][(e['flags'] & EQUIPOTENTIAL) != 0].sum()) for e in fs.elements() if e['layer'] == '8/0')
    seg = [dict(id=f['device_id'], id_mA=f['id_a'] * 1e3, vds_mV=f['vds_v'] * 1e3) for f in r['fingers']]
    fin = r.get('finger_totals') or r['fingers']
    return dict(status=r['status'], R_DS_on_ohm=r['R_DS_on_ohm'], I_D_mA=r['external']['currents_into_network_a']['D'] * 1e3,
                finger_id_mA=[f['id_a'] * 1e3 for f in fin], segment_currents=seg,
                P_metal_by_layer_uW={k: v * 1e6 for k, v in pw['P_metal_by_layer_w'].items()}, P_vias_uW=pw['P_vias_w'] * 1e6,
                P_devices_uW=pw['P_devices_w'] * 1e6, sections=sec, regions=reg,
                vias=dict(n=len(vias), max_mA=float(vi.max()), min_mA=float(vi.min()), mean_mA=float(vi.mean()),
                          sorted_mA=sorted(vi.tolist(), reverse=True)),
                raw_max_K_mA_per_um={ls['layers'][k]['layer_name']: ls['layers'][k]['raw_max']['K_a_per_um'] * 1e3 for k in ls['layers']},
                raw_max_flags={ls['layers'][k]['layer_name']: ls['layers'][k]['raw_max']['flags'] for k in ls['layers']},
                percentiles_K_mA_per_um={ls['layers'][k]['layer_name']: {q: v * 1e3 for q, v in ls['layers'][k]['percentiles_K_a_per_um'].items()
                                                                         if q != 'area_um2'} for k in ls['layers']},
                equipotential_constrained_M1_area_um2=eq_area,
                numerics=dict(triangles=p['numerics']['triangles'], ports=p['numerics']['reduction']['retained_ports'],
                              unreduced_current=p['numerics']['reduction']['unreduced_verification']['max_port_current_relative'],
                              unreduced_energy=p['numerics']['reduction']['unreduced_verification']['max_energy_relative'],
                              diag_corr_vs_cancellation=p['numerics']['reduction']['diagonal_correction_vs_cancellation_scale_max'],
                              recovery=r['field_recovery']['independent_recovery_max_abs_v'],
                              energy_field_vs_matrix=r['field_recovery']['energy']['field_vs_quadratic_relative'],
                              kcl=r['kcl']['max_relative'], power_balance=r['power']['balance_relative']),
                timings_s=dict(prepare=p['timings_s']['prepare_total_s'], solve=r['timings_s']['total']))


def rel(a, b, floor=0.0):
    return abs(a - b) / max(abs(b), floor) if max(abs(b), floor) else 0.0


def compare(fine, coarse, floors):
    """Relative change between two levels with absolute floors (mA, uW)."""
    out = dict(R=rel(fine['R_DS_on_ohm'], coarse['R_DS_on_ohm']))
    out['finger_id_max'] = max(rel(a, b) for a, b in zip(fine['finger_id_mA'], coarse['finger_id_mA']))
    out['power'] = {k: rel(fine['P_metal_by_layer_uW'][k], coarse['P_metal_by_layer_uW'][k], floors['power_uW']) for k in fine['P_metal_by_layer_uW']}
    out['power']['vias'] = rel(fine['P_vias_uW'], coarse['P_vias_uW'], floors['power_uW'])
    out['sections'] = {k: rel(fine['sections'][k]['I_consistent_mA'], coarse['sections'][k]['I_consistent_mA'], floors['current_mA'])
                       for k in fine['sections']}
    out['regions'] = {k: rel(fine['regions'][k]['mean_K_mA_per_um'], coarse['regions'][k]['mean_K_mA_per_um'], floors['K_mA_per_um'])
                      for k in fine['regions']}
    out['via_max'] = rel(fine['vias']['max_mA'], coarse['vias']['max_mA'], floors['current_mA'])
    out['raw_max_K'] = {k: rel(fine['raw_max_K_mA_per_um'][k], coarse['raw_max_K_mA_per_um'][k]) for k in fine['raw_max_K_mA_per_um']}
    return out


FLOORS = dict(power_uW=1.0, current_mA=0.01, K_mA_per_um=0.01,
              note='absolute floors: 1 uW (~0.2 % of the interconnect loss at this point), 10 uA, 0.01 mA/um')
TARGETS = dict(R=5e-3, power=2e-2, sections=5e-2, regions=5e-2, note='SA-004 s.10 Test H proposed engineering targets')


def test_h():
    out = dict(bias=dict(VDS_v=BIAS[0], VGS_v=BIAS[1], VBS_v=BIAS[2]), floors=FLOORS, targets=TARGETS, sections=SECTIONS, regions=REGIONS)
    seg = {}
    for k in (1, 2, 4, 7, 14):
        x, p = extraction(f'h_seg_k{k}', width_segments=k)
        r = x.solve(*BIAS, keep_fields=True)
        seg[k] = metrics(x, p, r); print('k', k, seg[k]['R_DS_on_ohm'], seg[k]['timings_s'], flush=True)
    out['segmentation'] = dict(h_um=0.15, levels=seg,
                               change_vs_k14={k: compare(seg[k], seg[14], FLOORS) for k in seg if k != 14},
                               successive={f'{a}->{b}': compare(seg[b], seg[a], FLOORS) for a, b in ((1, 2), (2, 4), (4, 7), (7, 14))})
    mesh = {}
    for h in (0.3, 0.15, 0.075):
        x, p = extraction(f'h_mesh_{h}', mesh_size_um=h)
        r = x.solve(*BIAS, keep_fields=True)
        mesh[h] = metrics(x, p, r); print('h', h, mesh[h]['R_DS_on_ohm'], mesh[h]['timings_s'], flush=True)
    out['mesh'] = dict(width_segments='contacts (14)', levels=mesh,
                       successive={'0.3->0.15': compare(mesh[0.15], mesh[0.3], FLOORS), '0.15->0.075': compare(mesh[0.075], mesh[0.15], FLOORS)})
    save('test_h_convergence.json', out)


def test_h_fine():
    """Extra mesh level h = 0.05 um (k = contacts), merged into test_h_convergence.json."""
    path = EVID / 'test_h_convergence.json'
    out = json.loads(path.read_text())
    x, p = extraction('h_mesh_0.05', mesh_size_um=0.05)
    r = x.solve(*BIAS, keep_fields=True)
    m = metrics(x, p, r); print('h 0.05', m['R_DS_on_ohm'], m['timings_s'], flush=True)
    out['mesh']['levels']['0.05'] = m
    out['mesh']['successive']['0.075->0.05'] = compare(m, out['mesh']['levels']['0.075'], FLOORS)
    save('test_h_convergence.json', out)


def report():
    out = {}
    for tag, bias in (('vds100m_vgs1p2', (0.1, 1.2, 0.0)), ('vds50m_vgs1p0', (0.05, 1.0, 0.0))):
        x, p = extraction(f'report_{tag}', mesh_size_um=0.15)
        r = x.solve(*bias, keep_fields=True)
        fs = r['_field']
        rep = em.screen(fs, contact_groups=contact_groups(x, r))
        bn = bottleneck_report(fs, rep, reference_current_a=r['external']['currents_into_network_a']['D'])
        save(f'em_screening_{tag}.json', rep); save(f'bottlenecks_{tag}.json', bn)
        fs.export_raw(EVID / f'fields_raw_{tag}.json')
        out[tag] = dict(R_DS_on_ohm=r['R_DS_on_ohm'], I_D_mA=r['external']['currents_into_network_a']['D'] * 1e3, em_status=rep['status'],
                        em_counts=rep['counts'], layers=fs.layer_summary(), field_recovery=r['field_recovery'],
                        reduction=p['numerics']['reduction'], beol_temperature=p.get('beol_temperature'))
        print(tag, r['R_DS_on_ohm'], rep['status'], rep['counts'], flush=True)
    save('report_points_summary.json', out)


if __name__ == '__main__':
    RT = PspRuntime()
    for arg in sys.argv[1:]:
        t0 = time.time()
        {'h': test_h, 'h2': test_h_fine, 'report': report}[arg]()
        print(arg, 'done', time.time() - t0, flush=True)
