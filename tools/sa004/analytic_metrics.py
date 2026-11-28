"""Achieved errors of the SA-004 analytical benchmarks (Tests B, D, E, F, G, I) for the report.

    python tools/sa004/analytic_metrics.py  -> docs/SA-004/evidence/analytic_metrics.json
"""
import json, math, sys, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from sa004_fixtures import rectangle, solve, canonical, via_strip, ladder_reference, l_shape, write_polys, M1, PA, PB  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec  # noqa: E402
from klayout_power_switch_extractor.resistance.field_analysis import IDEAL, FLOATING  # noqa: E402
from klayout_power_switch_extractor.resistance import em_screening as em  # noqa: E402
import test_sa004_fields as T  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix='sa004_an_')); st = canonical(); out = {}
rs = st.conductors['Metal1'].sheet_resistance_ohm_sq; t = st.conductors['Metal1'].thickness_um
rows = []
for L, W, exc in [(10.0, 1.0, {'current_a': 1e-3}), (20.0, 0.5, {'current_a': 5e-3}), (5.0, 2.0, {'voltage_v': 0.1})]:
    r, fs = solve(rectangle(tmp, L, W, name=f'b{L}'), st, h=0.25, excitation=exc)
    R = rs * (L - 1) / W; I = exc.get('current_a') or exc['voltage_v'] / R
    ok = [(e['flags'] & (IDEAL | FLOATING)) == 0 for e in fs.elements()]
    K = np.concatenate([e['Kmag'][o] for e, o in zip(fs.elements(), ok)])
    rows.append(dict(L_um=L, W_um=W, excitation=exc, R_rel=abs(r['resistance']['R_eff_ohm'] / R - 1), K_rel=float(np.max(np.abs(K / (I / W) - 1))),
                     J_rel=float(np.max(np.abs(K / t / (I / (W * t)) - 1))), q_rel=float(np.max(np.abs(rs * K ** 2 / (rs * (I / W) ** 2) - 1))),
                     P_rel=abs(fs.energy_check()['P_field_integrated_w'] / (I * I * R) - 1)))
out['B_uniform_sheet'] = rows
gds, gaps, cuts = via_strip(tmp, n=6, gap=4.0)
_, i_via, i_seg = ladder_reference(gaps, 0.19, rs, st.cuts['Via1'].resistance_ohm, 1.0)
va = 0.5e-3 / i_via.max()
r, fs = solve(gds, st, h=0.095, excitation={'voltage_v': va}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
rep = em.screen(fs, gap_um=5.0)
cur = np.array(sorted([abs(v['current_a']) for v in rep['vias']], reverse=True))
a = rep['arrays'][0]
out['D_asymmetric_array'] = dict(via_current_rel_max=float(np.max(np.abs(cur / np.sort(i_via * va)[::-1] - 1))),
                                 utilisations=[v['utilisation'] for v in sorted(rep['vias'], key=lambda v: v['center_um'][0])],
                                 mean_abs_utilisation=a['average_based_utilisation'], max_utilisation=a['max_utilisation'],
                                 n_exceeding=a['n_exceeding'], status=a['status'])
trap = [(0, 0), (10, -1), (10, 2), (0, 1)]
g = write_polys(tmp / 'trap.gds', {M1: [trap], PA: [(9.5, -2, 11, 3)], PB: [(-1, -1, 0.5, 2)]})
erows = []
for h in (0.4, 0.2, 0.1, 0.05):
    r, fs = solve(g, st, h=h, excitation={'current_a': 1e-3})
    for x in (2.0, 5.0, 8.0):
        cs = fs.cross_section(M1, (x, -x / 10 - 0.05), (x, 1 + x / 10 + 0.05))
        erows.append(dict(h_um=h, x_um=x, line_err=abs(abs(cs['I_line_a']) / 1e-3 - 1), consistent_err=abs(abs(cs['I_consistent_a']) / 1e-3 - 1),
                          kcl_free_node_a=fs.energy_check()['free_node_kcl_max_abs_a']))
out['E_tapered'] = erows
frows = []
for h in (0.2, 0.1, 0.05, 0.025):
    r, fs = solve(l_shape(tmp, name=f'l{h}'), st, h=h, excitation={'current_a': 1e-3})
    far = fs.region_average(M1, [(2.0, 0.0), (3.0, 0.0), (3.0, 1.0), (2.0, 1.0)])
    near = fs.region_average(M1, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)])
    mx = fs.raw_maxima()[M1]; pc = fs.percentiles(M1)
    frows.append(dict(h_um=h, triangles=sum(len(e['area']) for e in fs.elements()), R_ohm=r['resistance']['R_eff_ohm'],
                      P_w=fs.energy_check()['P_field_integrated_w'], raw_max_K_mA_per_um=mx['K_a_per_um'] * 1e3, raw_max_at=mx['centroid_um'],
                      raw_max_flags=mx['flags'], p99_mA_per_um=pc['p99'] * 1e3, p99_9_mA_per_um=pc['p99.9'] * 1e3,
                      far_region_mean_K_mA_per_um=far['mean_of_magnitude_K_a_per_um'] * 1e3,
                      corner_region_mean_K_mA_per_um=near['mean_of_magnitude_K_a_per_um'] * 1e3))
rf = []
for h in (0.1, 0.05, 0.025):
    r, fs = solve(l_shape(tmp, fillet=0.25, name=f'f{h}'), st, h=h, excitation={'current_a': 1e-3})
    rf.append(dict(h_um=h, R_ohm=r['resistance']['R_eff_ohm'], raw_max_K_mA_per_um=fs.raw_maxima()[M1]['K_a_per_um'] * 1e3))
out['F_sharp_corner'] = dict(sharp=frows, rounded_r0p25=rf, note='rounded corner = separate geometric sensitivity case; radius not from technology data')
save = ROOT / 'docs/SA-004/evidence/analytic_metrics.json'; save.parent.mkdir(parents=True, exist_ok=True)
save.write_text(json.dumps(out, indent=1, default=str)); print(json.dumps(out, indent=1, default=str)[:4000])
