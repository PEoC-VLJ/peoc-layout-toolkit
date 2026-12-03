"""SA-009 checkpoint 1: small analytical reference on a SYNTHETIC passive stack (technology independence).

Original fixtures (created by this script, project licence): Examples/sa009/checkpoint/*.gds
Evidence: docs/SA-009/evidence/checkpoint1_reference.json

Cases (the numerical engine is used unchanged; the stack is built in code, not from a file):
  1. strip: one metal strip W x L with full-width terminal footprints at both ends; exact P1-FEM reference
     R = R_s * (distance between the inner footprint edges) / W, at three mesh levels.
  2. remap: identical geometry and parameters on two different GDS layer numbers (synthetic 201/0 and the
     SG13G2 Metal1 number 8/0): R, terminal currents and every element's sheet current must be identical.
  3. scaling: all resistances x3 at a fixed current: V_AB, R and dissipated power x3, sheet current unchanged.
  4. series: two strips of different width on the same layer joined end to end (a 2-D current-spreading
     junction): the result must lie between the two 1-D bounds and converge with the mesh (no exact value).
The synthetic parameters are arbitrary positive test values, NOT a technology.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import TechnologyStack, ConductorLayer  # noqa: E402

FIX = ROOT / 'Examples/sa009/checkpoint'; FIX.mkdir(parents=True, exist_ok=True)
OUT = ROOT / 'docs/SA-009/evidence'; OUT.mkdir(parents=True, exist_ok=True)
I_A = 1e-3


def stack(gds, rs, pid='synthetic_checkpoint'):
    return TechnologyStack(pid, 'SYNTHETIC', 'target', {'MA': ConductorLayer('MA', gds, rs, None, 'synthetic test value')}, {}, {}, {},
                           dict(note='synthetic test stack (arbitrary positive values, not a technology)'))


def layout(path, layer, boxes, a, b):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    L = ly.layer(*layer)
    for bx in boxes:
        top.shapes(L).insert(db.DBox(*bx))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(*a)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(*b))
    if not Path(path).is_file():         # SA-009-C1: never rewrite an existing original fixture
        ly.write(str(path))
    return path


def run(path, st, h):
    r = extract_probe_resistance(str(path), st, ProbeSpec('9000/0', 'MA'), ProbeSpec('9001/0', 'MA'), cell_name='TOP',
                                 mesh_size_um=h, excitation={'current_a': I_A}, keep_fields=True)
    assert r['status'] == 'OK', (r['status'], r['diagnostics'])
    fs = r['_field']
    K = np.concatenate([e['Kmag'] for e in fs.elements()])
    c = r['conservation']
    return dict(R=r['resistance']['R_eff_ohm'], V_AB=fs.excitation['V_AB_v'], P_w=c['p_metal_w'] * fs.excitation['scale_from_1V'] ** 2,
                triangles=r['numerics']['triangles'], kcl=c['kcl_free_node_normalised'], terminal_imbalance=c['terminal_imbalance_relative'],
                power_balance=c['power_balance_relative'], residual=r['numerics']['relative_residual'], K=K, Kmax=float(K.max()))


def main():
    out = dict(schema='peoc.sa009.checkpoint1/1', units=dict(R='ohm', V='V', P='W', K='A/um', lengths='um'), excitation_current_a=I_A,
               note='synthetic stack: numerical verification of the unchanged engine on arbitrary layer numbers, not a technology',
               cases={})
    # 1. strip, exact reference
    W, L, foot = 1.0, 20.0, 1.0
    p = layout(FIX / 'strip_201.gds', (201, 0), [(0, 0, L, W)], (0, 0, foot, W), (L - foot, 0, L, W))
    rs = 0.1; exact = rs * (L - 2 * foot) / W
    rows = []
    for h in (0.5, 0.25, 0.1):
        x = run(p, stack('201/0', rs), h)
        rows.append(dict(h_um=h, R_ohm=x['R'], rel_error=(x['R'] - exact) / exact, triangles=x['triangles'], kcl=x['kcl'],
                         power_balance=x['power_balance'], residual=x['residual']))
    out['cases']['1_strip'] = dict(geometry=dict(W=W, L=L, footprint=foot, layer='201/0'), R_sheet_ohm_sq=rs, expected_R_ohm=exact,
                                   expected_basis='R_s * (L - 2 * footprint) / W (uniform field; the P1 FEM reproduces linear potentials exactly)',
                                   levels=rows, max_abs_rel_error=max(abs(r['rel_error']) for r in rows))
    # 2. remap: same geometry and parameter on 201/0 and 8/0
    p8 = layout(FIX / 'strip_8.gds', (8, 0), [(0, 0, L, W)], (0, 0, foot, W), (L - foot, 0, L, W))
    a = run(p, stack('201/0', 0.11), 0.25); b = run(p8, stack('8/0', 0.11), 0.25)
    out['cases']['2_remap'] = dict(layers=['201/0', '8/0'], R_ohm=[a['R'], b['R']], identical_R=a['R'] == b['R'],
                                   identical_element_K=bool(a['K'].shape == b['K'].shape and np.array_equal(a['K'], b['K'])),
                                   max_abs_K_difference=float(np.max(np.abs(a['K'] - b['K']))) if a['K'].shape == b['K'].shape else None)
    # 3. scaling x3 at fixed current
    s1 = run(p, stack('201/0', 0.1), 0.25); s3 = run(p, stack('201/0', 0.3), 0.25)
    out['cases']['3_scaling'] = dict(factor=3.0, R_ratio=s3['R'] / s1['R'], V_ratio=s3['V_AB'] / s1['V_AB'], P_ratio=s3['P_w'] / s1['P_w'],
                                     max_rel_K_change=float(np.max(np.abs(s3['K'] - s1['K'])) / s1['Kmax']), expected='3, 3, 3 and 0')
    # 4. series junction of two widths (2-D spreading; bounds + convergence only)
    W1, W2, L1, L2 = 2.0, 0.5, 8.0, 8.0
    p4 = layout(FIX / 'junction_201.gds', (201, 0), [(0, 0, L1, W1), (L1, (W1 - W2) / 2, L1 + L2, (W1 + W2) / 2)],
                (0, 0, foot, W1), (L1 + L2 - foot, (W1 - W2) / 2, L1 + L2, (W1 + W2) / 2))
    one_d = rs * ((L1 - foot) / W1 + (L2 - foot) / W2)
    lv = [dict(h_um=h, R_ohm=run(p4, stack('201/0', rs), h)['R']) for h in (0.25, 0.125, 0.0625)]
    out['cases']['4_junction'] = dict(geometry=dict(W1=W1, W2=W2, L1=L1, L2=L2, footprint=foot), one_d_sum_ohm=one_d,
                                      note='1-D sum ignores the spreading resistance of the step; the 2-D value must exceed it slightly',
                                      levels=lv, change_last_two=(lv[-1]['R_ohm'] - lv[-2]['R_ohm']) / lv[-1]['R_ohm'],
                                      above_1d_sum=all(r['R_ohm'] > one_d for r in lv))
    for k, v in out['cases'].items():
        print(k, json.dumps({x: y for x, y in v.items() if x not in ('levels',)}, default=float)[:400])
    (OUT / 'checkpoint1_reference.json').write_text(json.dumps(out, indent=1, default=float), encoding='utf8')


if __name__ == '__main__':
    main()
