"""Record the achieved error magnitudes of Tests B, C, D, E (the pytest suite only asserts limits).

    python tools/sa003/reference_metrics.py   -> docs/SA-003/evidence/reference_metrics.json
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402
import test_sa003_mos as T  # noqa: E402
from sa003_fixtures import HEADER, NG1, NG10, hand_ngspice, lvs_records  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_coupled import (PspRuntime, FingerDevice, CoupledProblem,  # noqa: E402
                                                                   solve_operating_point, reduce_passive)

EXT = T.EXT
tmp = Path(tempfile.mkdtemp(prefix='sa003_ref_'))
rt = PspRuntime()
out = {}

# ---- B
_, _, recs = lvs_records(NG1, tmp / 'l1'); r = recs[0]; geo = r['parameters']
rows = []
for vgs in (0.8, 1.0, 1.2):
    for vds in (0.01, 0.05, 0.1, 0.2):
        f = FingerDevice('M1', dict(EXT), w_um=r['width_um'], l_um=r['length_um'], geometry=geo)
        o = solve_operating_point(CoupledProblem(None, [f], dict(EXT)), {'D': vds, 'G': vgs, 'S': 0.0, 'B': 0.0}, rt, tmp / f'b{vgs}{vds}')
        ref = hand_ngspice(HEADER + f"VD d 0 {vds}\nVG g 0 {vgs}\nVS s 0 0\nVB b 0 0\nXM1 d g s b sg13_lv_nmos w={r['width_um']}u "
                           f"l={r['length_um']}u ng=1 m=1 as={geo['AS']}p ad={geo['AD']}p ps={geo['PS']}u pd={geo['PD']}u",
                           ['i(vd)'], tmp / f'br{vgs}{vds}')
        i_ref = -ref['i(vd)']; i = o['external']['currents_into_network_a']['D']
        rows.append(dict(vgs=vgs, vds=vds, id_ref_a=i_ref, id_a=i, rel_err=(i - i_ref) / i_ref, R_ohm=o['R_DS_on_ohm']))
out['B_single_finger'] = dict(device=dict(w_um=r['width_um'], l_um=r['length_um'], lvs_geometry=geo), rows=rows,
                              max_abs_rel_err=max(abs(x['rel_err']) for x in rows), target=1e-3)

# ---- C
crow = []
for n in (1, 2, 10):
    w = 5.0 * n; tot = T._wrapper_geometry(w, n); split = {k: v / n for k, v in tot.items()}
    for vgs in (0.8, 1.2):
        for vds in (0.01, 0.1, 1.0):
            b = {'D': vds, 'G': vgs, 'S': 0.0, 'B': 0.0}
            off = T._id(rt, [FingerDevice('off', dict(EXT), w_um=w, l_um=0.13, ng=n)], b, tmp / f'co{n}{vgs}{vds}')
            fin = T._id(rt, [FingerDevice(f'f{i}', dict(EXT), w_um=w / n, l_um=0.13, geometry=split) for i in range(n)], b, tmp / f'cf{n}{vgs}{vds}')
            dflt = T._id(rt, [FingerDevice(f'f{i}', dict(EXT), w_um=w / n, l_um=0.13) for i in range(n)], b, tmp / f'cd{n}{vgs}{vds}')
            crow.append(dict(n=n, vgs=vgs, vds=vds, id_official_a=off['D'], rel_split=(fin['D'] - off['D']) / off['D'],
                             rel_wrapper_default_per_finger=(dflt['D'] - off['D']) / off['D'],
                             ib_official_a=off['B'], ib_split_a=fin['B'], ib_wrapper_default_a=dflt['B']))
out['C_decomposition'] = dict(rows=crow, max_abs_rel_split=max(abs(x['rel_split']) for x in crow),
                              max_abs_rel_wrapper_default=max(abs(x['rel_wrapper_default_per_finger']) for x in crow), target=5e-3,
                              note='ng = N divides W in PSP (W_E = W/NF); per-finger AS/AD only change junction terms (body current).')

# ---- D and E2 (GDS ladder) and E1 (graph)
for case, cfg in T.LADDERS.items():
    d = tmp / f'd_{case}'; d.mkdir()
    red, system, analytic = T._ladder(d, cfg)
    fingers = [FingerDevice(f'F{i}', {'D': f'pd{i}', 'S': f'ps{i}'}, kind='conductance', conductance_s=g) for i, g in enumerate(cfg['g'])]
    o = solve_operating_point(CoupledProblem(red, fingers, {'D': 'pD', 'S': 'pS'}, system=system), {'D': 0.1, 'S': 0.0}, rt, d / 'x')
    v, i_d = T._analytic_ladder(analytic, cfg, 0.1)
    p_bus = sum((v[a] - v[b]) ** 2 / rr for (a, b), rr in analytic)
    out[f'D_{case}'] = dict(R_ohm=o['R_DS_on_ohm'], R_analytic_ohm=0.1 / i_d, rel_R=(o['R_DS_on_ohm'] - 0.1 / i_d) / (0.1 / i_d),
                            max_node_voltage_err_v=max(max(abs(f['pin_voltages_v']['D'] - v[f'd{k}']), abs(f['pin_voltages_v']['S'] - v[f's{k}']))
                                                       for k, f in enumerate(o['fingers'])),
                            max_branch_rel_err=max(abs(f['id_a'] / (cfg['g'][k] * (v[f'd{k}'] - v[f's{k}'])) - 1) for k, f in enumerate(o['fingers'])),
                            P_bus_w=o['power']['P_metals_w'], P_bus_analytic_w=p_bus, finger_currents_a=[f['id_a'] for f in o['fingers']],
                            analytic_segments_ohm=[[a, b, rr] for (a, b), rr in analytic])


def e_metrics(o, ref, n):
    i_ref = -ref['i(vdext)']
    return dict(id_rel=(o['external']['currents_into_network_a']['D'] - i_ref) / i_ref,
                max_finger_rel=max(abs(o['fingers'][k]['id_a'] / ref[f'i(vsd{k})'] - 1) for k in range(n)),
                max_local_v_err_v=max(max(abs(o['fingers'][k]['pin_voltages_v']['D'] - ref[f'v(d{k})']),
                                          abs(o['fingers'][k]['pin_voltages_v']['S'] - ref[f'v(s{k})'])) for k in range(n)),
                finger_currents_a=[f['id_a'] for f in o['fingers']], local_vgs_v=[f['vgs_v'] for f in o['fingers']],
                local_vds_v=[f['vds_v'] for f in o['fingers']])


src = [('S', 'a', 6.0), ('a', 's0', 3.0), ('s0', 's1', 4.5), ('s1', 'm', 2.0), ('m', 's2', 5.0), ('s2', 's3', 8.0)]
drn = [('D', 'd3', 7.0), ('d3', 'x', 2.5), ('x', 'd2', 3.5), ('d2', 'd1', 9.0), ('d1', 'd0', 4.0)]
names = ['D', 'S', 'a', 'm', 'x'] + [f'{p}{i}' for i in range(4) for p in 'sd']
k = T.laplacian({(u, v): 1 / r for u, v, r in src + drn}, names)
red = reduce_passive(sp.csr_matrix(k), {'D': 0, 'S': 1, **{f'{p}{i}': names.index(f'{p}{i}') for i in range(4) for p in 'sd'}})
fingers = [FingerDevice(f'M{i}', {'D': f'd{i}', 'S': f's{i}', 'G': 'ng', 'B': 'nb'}, w_um=5, l_um=0.13, geometry=T.GEO1) for i in range(4)]
e1 = []
for vgs, vds in ((1.0, 0.05), (1.2, 0.1), (0.8, 0.025)):
    o = solve_operating_point(CoupledProblem(red, fingers, {'D': 'D', 'S': 'S', 'G': 'ng', 'B': 'nb'}), {'D': vds, 'S': 0.0, 'G': vgs, 'B': 0.0}, rt, tmp / f'e1{vgs}')
    net = '\n'.join(f'R{u}_{v} {u} {v} {r}' for u, v, r in src + drn)
    dev = '\n'.join(f'VSD{i} d{i} fd{i} 0\nXM{i} fd{i} g s{i} b sg13_lv_nmos w=5u l=0.13u ng=1 m=1 as=0.95p ad=0.95p ps=5.38u pd=5.38u' for i in range(4))
    ref = hand_ngspice(HEADER + f'VDEXT D 0 {vds}\nVSEXT S 0 0\nVG g 0 {vgs}\nVB b 0 0\n{net}\n{dev}',
                       ['i(vdext)'] + [f'i(vsd{i})' for i in range(4)] + [f'v(d{i})' for i in range(4)] + [f'v(s{i})' for i in range(4)], tmp / f'e1r{vgs}')
    e1.append(dict(vgs=vgs, vds=vds, **e_metrics(o, ref, 4)))
out['E1_graph'] = dict(rows=e1, targets=dict(id_rel=1e-3, finger_rel=5e-3, local_v_v=1e-4))
cfg = T.LADDERS['asymmetric']; d = tmp / 'e2'; d.mkdir()
red, system, analytic = T._ladder(d, cfg)
fingers = [FingerDevice(f'M{i}', {'D': f'pd{i}', 'S': f'ps{i}', 'G': 'ng', 'B': 'nb'}, w_um=5, l_um=0.13, geometry=T.GEO1) for i in range(4)]
o = solve_operating_point(CoupledProblem(red, fingers, {'D': 'pD', 'S': 'pS', 'G': 'ng', 'B': 'nb'}, system=system), {'D': 0.05, 'S': 0.0, 'G': 1.0, 'B': 0.0}, rt, d / 'o')
net = '\n'.join(f'R{a}_{b} {a} {b} {r!r}' for (a, b), r in analytic)
dev = '\n'.join(f'VSD{i} d{i} fd{i} 0\nXM{i} fd{i} g s{i} b sg13_lv_nmos w=5u l=0.13u ng=1 m=1 as=0.95p ad=0.95p ps=5.38u pd=5.38u' for i in range(4))
ref = hand_ngspice(HEADER + f'VDEXT D 0 0.05\nVSEXT S 0 0\nVG g 0 1.0\nVB b 0 0\n{net}\n{dev}',
                   ['i(vdext)'] + [f'i(vsd{i})' for i in range(4)] + [f'v(d{i})' for i in range(4)] + [f'v(s{i})' for i in range(4)], d / 'r')
out['E2_gds_ladder'] = e_metrics(o, ref, 4)
(ROOT / 'docs/SA-003/evidence/reference_metrics.json').write_text(json.dumps(out, indent=2))
print(json.dumps({k: {kk: vv for kk, vv in v.items() if not isinstance(vv, list)} for k, v in out.items()}, indent=1))
