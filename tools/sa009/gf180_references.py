"""SA-009 WP2 / test C: numerical verification of passive extraction with the GF180MCU 1P6M/TM9K profile.

Original fixtures (project licence): Examples/sa009/gf180/*.gds, written here from the same rectangle lists that the
independent finite-volume reference (tools/sa009/fvm_reference.py) solves. Coordinates are multiples of 0.13 um so that
every grid level resolves the 0.26 um via cut exactly. Profile values: nominal (TYP) of the verified profile; nothing is
tuned. Evidence: docs/SA-009/evidence/gf180_references.json.

Cases: 1 strip (Metal1, MetalTop; exact), 2 Metal1-Via1-Metal2 series, 3 parallel cuts (1, 2, 4), 4 overlapping metals
without a via (must be OPEN), 5 asymmetric L-shaped MetalTop path, 6 (SA-009-C1) asymmetric three-cut via array with
unequal per-cut currents.

SA-009-C1 labels: FVM cut currents are solved at the 1 V normalisation ('cut_currents_at_1V_a') and normalised to the
physical excitation ('cut_currents_at_I_a' = value * I_A / I_A(1 V)) before any comparison with the FEM currents (which
are at I_A). The current-direction metric is the area integral of K_x over the terminal-A conductor (A*um) and its mean
(integral / area, A/um). Output: argv[1] (default docs/SA-009/evidence/gf180_references.json; the C1 run writes
docs/SA-009/corrections_c1/gf180_references_c1.json, the original evidence stays unchanged).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402
from klayout_power_switch_extractor.profiles.technology import load_profile  # noqa: E402
import fvm_reference as fvm  # noqa: E402

PROFILE = ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json'
FIX = ROOT / 'Examples/sa009/gf180'; FIX.mkdir(parents=True, exist_ok=True)
OUT = ROOT / 'docs/SA-009/evidence'; OUT.mkdir(parents=True, exist_ok=True)
H_FEM = (0.104, 0.052, 0.026)
D_FVM = (0.065, 0.0325, 0.01625, 0.008125)
I_A = 1e-3
ST = load_profile(PROFILE, 'nominal', builtin=True)


def gds_of(name):
    return tuple(int(x) for x in (ST.conductors.get(name) or ST.cuts[name]).gds.split('/'))


def write(name, metals, cuts, a, b):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    for layer, rects in metals.items():
        for r in rects:
            top.shapes(ly.layer(*gds_of(layer))).insert(db.DBox(*r))
    for lo, up, rect, cut in cuts:
        top.shapes(ly.layer(*gds_of(cut))).insert(db.DBox(*rect))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(*a[1])); top.shapes(ly.layer(9001, 0)).insert(db.DBox(*b[1]))
    p = FIX / f'{name}.gds'
    if not p.is_file():                  # SA-009-C1: never rewrite an existing original fixture (GDS headers carry a timestamp)
        ly.write(str(p))
    return p


def fem(path, a, b, h):
    t = time.time()
    r = extract_probe_resistance(str(path), ST, ProbeSpec('9000/0', a[0]), ProbeSpec('9001/0', b[0]), cell_name='TOP',
                                 mesh_size_um=h, excitation={'current_a': I_A}, keep_fields=True)
    out = dict(h_um=h, status=r['status'], wall_s=round(time.time() - t, 2))
    if r['status'] != 'OK':
        out['diagnostics'] = [str(x)[:200] for x in r['diagnostics']]
        return out
    fs = r['_field']; c = r['conservation']; s = fs.excitation['scale_from_1V']
    vias = fs.vias()
    out.update(R_ohm=r['resistance']['R_eff_ohm'], triangles=r['numerics']['triangles'], kcl=c['kcl_free_node_normalised'],
               terminal_imbalance=c['terminal_imbalance_relative'], power_balance=c['power_balance_relative'],
               residual=r['numerics']['relative_residual'],
               P_field_w=fs.energy_check()['P_field_integrated_w'], I2R_w=I_A ** 2 * r['resistance']['R_eff_ohm'],
               cut_currents_a=sorted(v['current_a'] for v in vias))
    out['sum_cut_currents_a'] = float(sum(out['cut_currents_a'])) if vias else None
    out['cut_records'] = [dict(center_um=[round(c, 6) for c in v['center_um']], current_a=v['current_a']) for v in vias]
    # current direction: area integral of K_x over the terminal-A conductor (current flows from A towards B), and its mean
    la = ST.conductors[a[0]].gds
    els = [e for e in fs.elements() if e['layer'] == la]
    integral = float(sum((e['K'][:, 0] * e['area']).sum() for e in els)); area = float(sum(e['area'].sum() for e in els))
    out['integral_Kx_dA_on_A_layer_a_um'] = integral
    out['mean_Kx_on_A_layer_a_per_um'] = integral / area
    return out


def case(name, metals, cuts, a, b, exact=None, note=''):
    path = write(name, metals, cuts, a, b)
    layers = {m: (ST.conductors[m].sheet_resistance_ohm_sq, rects) for m, rects in metals.items()}
    fv = [fvm.solve(layers, [(lo, up, rect, ST.cuts[cut].resistance_ohm) for lo, up, rect, cut in cuts], a, b, d) for d in D_FVM]
    fe = [fem(path, a, b, h) for h in H_FEM]
    rec = dict(fixture=str(path.relative_to(ROOT)).replace('\\', '/'), note=note, terminals=dict(A=a, B=b),
               fvm_levels=[dict(d_um=x['d'], R_ohm=x['R'], unknowns=x['n_unknowns'], I_A_at_1V_a=x['I_A'],
                                cut_currents_at_1V_a=x['cut_currents'],
                                cut_currents_at_I_a=[c * I_A / x['I_A'] for c in x['cut_currents']]) for x in fv],
               fem_levels=fe)
    if cuts and fe[-1]['status'] == 'OK':
        # per cut, matched by position: FEM (physical, at I_A) vs FVM finest level normalised to I_A
        fvm_i = rec['fvm_levels'][-1]['cut_currents_at_I_a']
        per = []
        for (lo, up, r, cut), i_fvm in zip(cuts, fvm_i):
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            m = min(fe[-1]['cut_records'], key=lambda v: (v['center_um'][0] - cx) ** 2 + (v['center_um'][1] - cy) ** 2)
            per.append(dict(cut_center_um=[cx, cy], fem_current_a=m['current_a'], fvm_current_a=i_fvm,
                            diff_rel_to_I=(m['current_a'] - i_fvm) / I_A, same_sign=(m['current_a'] > 0) == (i_fvm > 0)))
        rec['per_cut'] = per
        rec['per_cut_max_abs_diff_rel_to_I'] = max(abs(x['diff_rel_to_I']) for x in per)
        rec['per_cut_signs_agree'] = all(x['same_sign'] for x in per)
    rf, pf = fvm.richardson([(x['d'], x['R']) for x in fv])
    rec['fvm_richardson_R_ohm'] = rf; rec['fvm_observed_order'] = pf
    if all(x['status'] == 'OK' for x in fe):
        re_, pe = fvm.richardson([(x['h_um'], x['R_ohm']) for x in fe])
        rec['fem_richardson_R_ohm'] = re_; rec['fem_observed_order'] = pe
        ref = exact if exact is not None else rf
        rec['reference'] = 'exact analytical value' if exact is not None else 'independent FVM, Richardson-extrapolated'
        rec['reference_R_ohm'] = ref
        rec['fem_finest_rel_error'] = (fe[-1]['R_ohm'] - ref) / ref
        rec['fem_richardson_rel_error'] = (re_ - ref) / ref
        rec['fvm_vs_fem_finest_rel_diff'] = (fe[-1]['R_ohm'] - fv[-1]['R']) / fv[-1]['R']
        if exact is not None:
            rec['fvm_finest_rel_error_vs_exact'] = (fv[-1]['R'] - exact) / exact
        rec['max_kcl'] = max(x['kcl'] for x in fe); rec['max_power_balance'] = max(x['power_balance'] for x in fe)
        rec['field_power_vs_I2R_rel'] = max(abs(x['P_field_w'] / x['I2R_w'] - 1) for x in fe)
        if cuts:
            rec['cut_sum_vs_I_rel'] = max(abs(x['sum_cut_currents_a'] / I_A - 1) for x in fe)
        rec['current_direction_ok'] = all(x['integral_Kx_dA_on_A_layer_a_um'] > 0 for x in fe)
    print(name, {k: v for k, v in rec.items() if k.endswith(('rel_error', 'R_ohm', 'order', 'rel_diff', 'status'))})
    return rec


def main():
    W = 0.78
    out = dict(schema='peoc.sa009.gf180_references/1', profile=ST.profile_id, profile_digest=ST.provenance['profile_digest'],
               value_set=ST.value_set, excitation_current_a=I_A, fem_h_um=H_FEM, fvm_d_um=D_FVM,
               model=('thin-sheet conductors, ideal equipotential terminal and via-landing footprints, lumped cut resistance; '
                      'no semiconductor current'), cases={})
    C = out['cases']
    C['1a_strip_Metal1'] = case('strip_metal1', {'Metal1': [(0, 0, 5.2, W)]}, [], ('Metal1', (0, 0, 0.52, W)), ('Metal1', (4.68, 0, 5.2, W)),
                                exact=ST.conductors['Metal1'].sheet_resistance_ohm_sq * (5.2 - 1.04) / W, note='R = R_s (L - 2 l_t) / W')
    C['1b_strip_MetalTop'] = case('strip_metaltop', {'MetalTop': [(0, 0, 5.2, W)]}, [], ('MetalTop', (0, 0, 0.52, W)), ('MetalTop', (4.68, 0, 5.2, W)),
                                  exact=ST.conductors['MetalTop'].sheet_resistance_ohm_sq * (5.2 - 1.04) / W, note='R = R_s (L - 2 l_t) / W')
    C['2_series_M1_V1_M2'] = case('series_m1_v1_m2', {'Metal1': [(0, 0, 3.9, W)], 'Metal2': [(3.12, 0, 7.02, W)]},
                                  [('Metal1', 'Metal2', (3.38, 0.26, 3.64, 0.52), 'Via1')], ('Metal1', (0, 0, 0.52, W)), ('Metal2', (6.5, 0, 7.02, W)),
                                  note='one 0.26 um Via1 cut in the 0.78 um overlap; 2-D spreading at both landings')
    W4 = 1.04
    pos = dict(one=[(3.25, 0.39, 3.51, 0.65)], two=[(2.99, 0.39, 3.25, 0.65), (3.51, 0.39, 3.77, 0.65)],
               four=[(2.99, 0.13, 3.25, 0.39), (3.51, 0.13, 3.77, 0.39), (2.99, 0.65, 3.25, 0.91), (3.51, 0.65, 3.77, 0.91)])
    for k, rects in pos.items():
        C[f'3_parallel_cuts_{k}'] = case(f'parallel_cuts_{k}', {'Metal1': [(0, 0, 3.9, W4)], 'Metal2': [(2.86, 0, 6.76, W4)]},
                                         [('Metal1', 'Metal2', r, 'Via1') for r in rects], ('Metal1', (0, 0, 0.52, W4)), ('Metal2', (6.24, 0, 6.76, W4)),
                                         note=f'{len(rects)} Via1 cut(s) in parallel')
    # 4. overlapping Metal1 / Metal2 without a cut: no electrical connection (must be OPEN, never a resistance)
    p4 = write('overlap_no_via', {'Metal1': [(0, 0, 3.9, W)], 'Metal2': [(3.12, 0, 7.02, W)]}, [], ('Metal1', (0, 0, 0.52, W)), ('Metal2', (6.5, 0, 7.02, W)))
    r4 = extract_probe_resistance(str(p4), ST, ProbeSpec('9000/0', 'Metal1'), ProbeSpec('9001/0', 'Metal2'), cell_name='TOP', mesh_size_um=0.104)
    C['4_overlap_without_via'] = dict(fixture=str(p4.relative_to(ROOT)).replace('\\', '/'), status=r4['status'], has_resistance='resistance' in r4,
                                      diagnostics=[str(x)[:200] for x in r4['diagnostics']], expected='OPEN, no resistance')
    print('4_overlap_without_via', r4['status'])
    C['6_asymmetric_three_cuts'] = case('asymmetric_three_cuts', {'Metal5': [(0, 0, 11.7, 0.52)], 'MetalTop': [(0.78, 0, 12.48, 0.52)]},
                                        [('Metal5', 'MetalTop', (1.04, 0.13, 1.30, 0.39), 'Via5'), ('Metal5', 'MetalTop', (5.2, 0.13, 5.46, 0.39), 'Via5'),
                                         ('Metal5', 'MetalTop', (11.18, 0.13, 11.44, 0.39), 'Via5')],
                                        ('Metal5', (0, 0, 0.52, 0.52)), ('MetalTop', (11.96, 0, 12.48, 0.52)),
                                        note=('SA-009-C1: Metal5 (90 mohm/sq) to MetalTop (40 mohm/sq) through three Via5 cuts spread over a 10.9 um '
                                              'overlap of 0.52 um wide lines; metal resistance between cuts comparable to the 4.5 ohm cut: '
                                              'clearly unequal per-cut currents'))
    C['5_L_path_MetalTop'] = case('l_path_metaltop', {'MetalTop': [(0, 0, 5.2, W), (4.16, 0, 5.2, 5.2)]}, [],
                                  ('MetalTop', (0, 0, 0.52, W)), ('MetalTop', (4.16, 4.68, 5.2, 5.2)),
                                  note='asymmetric L: 0.78 um arm into a 1.04 um arm, terminal B across the wide arm (re-entrant corner)')
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / 'gf180_references.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, default=float), encoding='utf8')


if __name__ == '__main__':
    main()
