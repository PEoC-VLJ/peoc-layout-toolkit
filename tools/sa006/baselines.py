"""SA-006 s.2: frozen baselines reproduced against the exact SA-005 evidence values.

    python tools/sa006/baselines.py   (after verify.py <bench> mesh has produced the h = 0.15 um runs)

SA-005 source: docs/SA-005/evidence/wp7_baselines_<bench>_TAPER.json (fixed current
0.6 mA/finger, VGS 1.2 V, VBS 0, 27 C, mos_tt, contacts segmentation, h 0.15 um, partitioned).
SA-006: independent re-solve of the same unmodified files (verify_mesh_<bench>.json, h 0.15)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, BENCH, SA5, save, load, sha256, currents  # noqa: E402
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402

out = dict(case='baseline freeze and reproduction', benchmarks={})
for bench in ('PS_NG50', 'PS_NG200'):
    sa5 = load(f'wp7_baselines_{bench}_TAPER.json', SA5)['result']['variants']
    m = load(f'verify_mesh_{bench}.json')
    rows = {}
    for tag, name in (('uniform', bench), ('taper_SA005', f'{bench}_TAPER')):
        a = sa5[name]; fc = a['fixed_current']
        run = (m or {}).get('results', {}).get(f'{tag}@0.15') or {}
        p = (run.get('points') or [{}])[0]
        s = G.recognise(BENCH / f'{name}.gds')
        rec = dict(gds=f'Examples/sa005_benchmarks/{name}.gds', gds_sha256=sha256(BENCH / f'{name}.gds'),
                   sa005=dict(bias=fc['bias'], R_DS_on_ohm=fc['R_DS_on_ohm'], power=fc['power'], current_setpoint=fc['current_setpoint'],
                              em_max_by_layer=a['em_fixed_current']['max_resolved_utilisation_by_layer'], em_status=a['em_fixed_current']['status'],
                              em_identified_sections=a['em_fixed_current']['identified_sections'], generation=a['generation']),
                   frozen=dict(I_ref_a=currents(bench)[0], I_low_a=currents(bench)[1], metal3_area_by_net_um2=s.metal3_area_by_net,
                               header_area_by_net_um2=s.header_area_by_net, header_steps=s.headers, via2=s.n_via2))
        if p.get('R_DS_on_ohm'):
            pw = fc['power']
            rec['sa006'] = dict(R_DS_on_ohm=p['R_DS_on_ohm'], V_DS_v=p['V_DS_v'], P_all_w=p['P_all_terminals_w'], P_metal_by_layer_w=p['P_metal_by_layer_w'],
                                P_vias_w=p['P_vias_w'], P_devices_w=p['P_devices_w'], em_status=p['em']['status'],
                                em_max_by_layer=p['em']['max_utilisation_by_layer'], em_coverage=p['em']['coverage'])
            rec['reproduction'] = dict(
                R_relative=abs(p['R_DS_on_ohm'] / fc['R_DS_on_ohm'] - 1),
                P_all_relative=abs(p['P_all_terminals_w'] / pw['P_external_w'] - 1),
                layer_power_relative={k: abs(p['P_metal_by_layer_w'][k] / v - 1) for k, v in pw['P_metal_by_layer_w'].items()},
                vias_relative=abs(p['P_vias_w'] / pw['P_vias_w'] - 1), devices_relative=abs(p['P_devices_w'] / pw['P_devices_w'] - 1),
                em_metal3_sa005_vs_sa006=[a['em_fixed_current']['max_resolved_utilisation_by_layer'].get('Metal3'),
                                          p['em']['max_utilisation_by_layer'].get('Metal3')],
                note='EM: SA-005 = generic straight-piece screening; SA-006 = topology-aware Metal3 scope (same Metal1/Metal2/via checks)')
        rows[tag] = rec
    out['benchmarks'][bench] = rows
out['sa005_test_c_region_archive'] = [f'docs/SA-005/evidence/test_c_g_backends_{n}.json' for n in ('PS_NG10', 'PS_NG50', 'PS_NG200')]
print(save('baselines_frozen.json', out))
for b, rows in out['benchmarks'].items():
    for t, r in rows.items():
        print(b, t, r.get('reproduction', {}).get('R_relative'), r.get('reproduction', {}).get('em_metal3_sa005_vs_sa006'))
