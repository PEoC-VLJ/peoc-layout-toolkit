"""Fill the evidence tables of docs/SA-005/REPORT.md from docs/SA-005/evidence (idempotent on placeholders)."""
import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / 'docs/SA-005/evidence'
sys.path.insert(0, str(Path(__file__).resolve().parent))
import summarise  # noqa: E402

J = lambda n: json.loads((EVID / n).read_text(encoding='utf8'))
g = lambda x, n=3: '-' if x is None else (f'{x:.{n}g}' if isinstance(x, float) else str(x))


def profile_table():
    buf = io.StringIO()
    with redirect_stdout(buf):
        summarise.profile()
    lines = buf.getvalue().strip().splitlines()
    head = [l for l in lines[:2]]
    rows = []
    for name, be, wall in [('PS_NG10', 'dense', 1200), ('PS_NG10', 'sparse', 1200), ('PS_NG10', 'partitioned', 1200), ('PS_NG50', 'dense', 1800),
                           ('PS_NG50', 'sparse', 1800), ('PS_NG50', 'partitioned', 1800), ('PS_NG200', 'dense', 2400), ('PS_NG200', 'dense_forced', 3600),
                           ('PS_NG200', 'sparse', 3600), ('PS_NG200', 'partitioned', 3600), ('PS_NG1000', 'sparse', 3600), ('PS_NG1000', 'partitioned', 14400)]:
        for l in lines[2:]:
            c = [x.strip() for x in l.strip('|').split('|')]
            if c[0] == name and c[1] == be:
                c[1] = f'{be} (budget {wall} s, 24 GB)'
                rows.append('| ' + ' | '.join(c) + ' |')
    return '\n'.join(head + rows)


def testc_table():
    out = ['| benchmark | VDS/VGS | R_ref [Ω] | R err | I_D err | max finger-current err | max layer-power err | via-power err | max region ⟨\\|K\\|⟩ err |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for n in ('PS_NG10', 'PS_NG50', 'PS_NG200'):
        r = J(f'test_c_g_backends_{n}.json')['result']
        for b in r['bias_points']:
            e = b['errors']
            reg = e.get('region_mean_K_max_relative')
            out.append(f"| {n} | {b['VDS']}/{b['VGS']} | {b['reference']['R_DS_on_ohm']:.6f} | {g(e['R_relative'], 2)} | {g(e['I_D_relative'], 2)} | "
                       f"{g(e['finger_current_max_relative'], 2)} | {g(max(e['layer_power_max_relative'].values()), 2)} | {g(e['via_power_relative'], 2)} | "
                       f"{g(max(reg.values()), 2) if reg else 'n/a (NG10: no fixed windows)'} |")
    return '\n'.join(out) + '\n\nTargets: R, I_D < 0.5 %; finger currents < 1 %; layer power < 2 %; region fields < 5 %. Reference backend: dense (NG10, NG50), sparse coupled (NG200).'


def testg_table():
    out = ['| benchmark | backend | VGS | matched VDS [V] | status | VDS error [V] | setpoint error | R(fixed I)/R(fixed V) − 1 |', '|---|---|---|---|---|---:|---:|---:|']
    for n in ('PS_NG10', 'PS_NG50', 'PS_NG200'):
        r = J(f'test_c_g_backends_{n}.json')['result']
        for f in r['fixed_current']:
            out.append(f"| {n} | {f['backend']} | {f['VGS']} | {f['matched_from_VDS']} | {f['status']} | {g(f['VDS_error_V'], 2)} | {g(f['setpoint_relative_error'], 2)} | {g(f['R_relative'], 2)} |")
    return '\n'.join(out)


def scaling_table():
    rows = {}
    for n in ('PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG1000'):
        rows[n] = J(f'wp6_scaling_{n}.json')['result']
    W = dict(PS_NG10=0.05, PS_NG50=0.25, PS_NG200=1.0, PS_NG1000=5.0)
    out = ['| quantity | ' + ' | '.join(rows) + ' |', '|---|' + '---:|' * len(rows)]

    def line(lab, f):
        vals = []
        for n, r in rows.items():
            try:
                vals.append(f(n, r))
            except Exception:
                vals.append('-')
        out.append(f'| {lab} | ' + ' | '.join(vals) + ' |')
    d = lambda r: r['decomposition_fixed_voltage']
    line('R_dist [Ω] (0.1 V / 1.2 V)', lambda n, r: f"{d(r)['R_distributed_ohm']:.5f}")
    line('R_ideal equipotential PSP [Ω]', lambda n, r: f"{d(r)['R_ideal_ohm']:.5f}")
    line('R_excess = R_dist − R_ideal [Ω]', lambda n, r: f"{d(r)['R_excess_ohm']:.5f}")
    line('R_eq,BEOL = R_eq,metals + R_eq,vias [Ω]', lambda n, r: f"{d(r)['R_eq_BEOL_ohm']:.5f}")
    line('  of which Metal1 / Metal2 / Metal3 / vias [Ω]', lambda n, r: ' / '.join(f"{d(r)['R_eq_by_layer_ohm'][k]:.4f}" for k in ('metal_8/0', 'metal_10/0', 'metal_30/0')) + f" / {d(r)['R_eq_vias_ohm']:.4f}")
    line('device operating-point shift R_eq,dev − R_ideal [Ω]', lambda n, r: f"{d(r)['device_operating_point_shift_ohm']:+.4f}")
    line('width-normalised R_dist × W [Ω·mm]', lambda n, r: f"{d(r)['R_distributed_ohm'] * W[n]:.4f}")
    line('R_ideal × W [Ω·mm]', lambda n, r: f"{d(r)['R_ideal_ohm'] * W[n]:.4f}")
    line('R_dist × Activ [Ω·µm²]', lambda n, r: f"{r['figures_of_merit_ohm_um2']['R_x_active']:.1f}")
    line('R_dist × array footprint [Ω·µm²]', lambda n, r: f"{r['figures_of_merit_ohm_um2']['R_x_array_footprint']:.1f}")
    line('R_dist × cell footprint incl. pads [Ω·µm²]', lambda n, r: f"{r['figures_of_merit_ohm_um2']['R_x_cell_footprint']:.0f}")
    s = lambda r: r['fixed_voltage']['segments']
    line('segment VDS min / mean / max [mV]', lambda n, r: '/'.join(f"{s(r)['segment_vds_v'][k] * 1e3:.1f}" for k in ('min', 'mean', 'max')))
    line('segment VGS min / max [V]', lambda n, r: f"{s(r)['segment_vgs_v']['min']:.4f}/{s(r)['segment_vgs_v']['max']:.4f}")
    line('max drain-side drop / source-side rise [mV]', lambda n, r: f"{s(r)['drain_side_drop_v']['max'] * 1e3:.1f}/{s(r)['source_side_rise_v']['max'] * 1e3:.1f}")
    line('finger current spread (max−min)/mean, cv', lambda n, r: f"{s(r)['finger_current_statistics']['spread_relative'] * 100:.1f} %, {s(r)['finger_current_statistics']['cv'] * 100:.2f} %")
    line('max resolved EM utilisation @0.1 V (layer)', lambda n, r: max(((v, k) for k, v in r['em_fixed_voltage']['max_resolved_utilisation_by_layer'].items()), default=(None, ''))[1] + f" {max(r['em_fixed_voltage']['max_resolved_utilisation_by_layer'].values()):.2f}")
    line('EM items FAIL / PASS / UNRESOLVED @0.1 V', lambda n, r: '/'.join(str(r['em_fixed_voltage']['counts'].get(k, 0)) for k in ('FAIL', 'PASS', 'UNRESOLVED')))
    c = lambda r: r['conduction_loss_fixed_current']
    line('matched current I_D = 0.6 mA × fingers [A]', lambda n, r: f"{c(r)['I_D_A']:.4f}")
    line('external VDS at matched current [V]', lambda n, r: f"{c(r)['VDS_V']:.4f}")
    line('P_total / P_ideal at matched current [mW]', lambda n, r: f"{c(r)['P_total_W'] * 1e3:.3f}/{c(r)['P_ideal_W'] * 1e3:.3f}")
    line('BEOL fraction of the loss at matched current', lambda n, r: f"{c(r)['BEOL_fraction'] * 100:.1f} %")
    line('max resolved EM utilisation @ matched current (layer)', lambda n, r: max(((v, k) for k, v in r['em_fixed_current']['max_resolved_utilisation_by_layer'].items()))[1] + f" {max(r['em_fixed_current']['max_resolved_utilisation_by_layer'].values()):.2f}")
    line('identity residual [Ω]', lambda n, r: f"{d(r)['identity_residual_ohm']:.1e}")
    return '\n'.join(out) + ('\n\nAreas: Activ = NMOS Activ of the PCells (no tap); array footprint = active rows only; cell footprint = '
                             'bounding box including the four 10 µm pads; metal per layer in §1. W = total channel width.')


def baselines():
    out = []
    for pair in ('PS_NG50_TAPER', 'PS_NG200_TAPER'):
        r = J(f'wp7_baselines_{pair}.json')['result']
        a, b = r['pair']
        cons = next(p for p in J('test_j_benchmark_constraints.json')['pairs'] if p['pair'] == [a, b])
        out.append(f'### {a} (uniform) vs {b} (taper)\n')
        out.append('| | uniform | taper |\n|---|---:|---:|')
        va, vb = r['variants'][a], r['variants'][b]
        ga, gb = va['generation'], vb['generation']
        rowz = [('Metal3 area (modified layer) [µm²]', cons['metal3_area_um2'][0], cons['metal3_area_um2'][1]),
                ('Metal1 / Metal2 area [µm²]', f"{ga['metal_area_um2']['Metal1']:.1f} / {ga['metal_area_um2']['Metal2']:.1f}", f"{gb['metal_area_um2']['Metal1']:.1f} / {gb['metal_area_um2']['Metal2']:.1f}"),
                ('drain / source header area [µm²]', f"{ga['header_D_um2']:.2f} / {ga['header_S_um2']:.2f}", f"{gb['header_D_um2']:.2f} / {gb['header_S_um2']:.2f}"),
                ('Via1 / Via2 cuts', f"{ga['via1_S'] + ga['via1_D']} / {ga['via2_S'] + ga['via2_D']}", f"{gb['via1_S'] + gb['via1_D']} / {gb['via2_S'] + gb['via2_D']}"),
                ('R_DS(on) @0.1/1.2 V [Ω]', va['fixed_voltage']['R_DS_on_ohm'], vb['fixed_voltage']['R_DS_on_ohm'])]
        eqa, eqb = (v['fixed_voltage']['energy_equivalent_resistance_ohm']['components'] for v in (va, vb))
        rowz += [('R_eq Metal3 / Metal2 / Metal1 [Ω]', ' / '.join(f"{eqa[k]:.4f}" for k in ('metal_30/0', 'metal_10/0', 'metal_8/0')), ' / '.join(f"{eqb[k]:.4f}" for k in ('metal_30/0', 'metal_10/0', 'metal_8/0'))),
                 ('R_eq vias [Ω]', eqa['vias'], eqb['vias'])]
        fa, fb = va['fixed_current'], vb['fixed_current']
        rowz += [('matched current [A]', fa['external']['currents_into_network_a']['D'], fb['external']['currents_into_network_a']['D']),
                 ('VDS at matched current [V]', fa['bias']['VDS_v'], fb['bias']['VDS_v']),
                 ('P_total at matched current [mW]', fa['power']['P_external_w'] * 1e3, fb['power']['P_external_w'] * 1e3),
                 ('P_Metal3 at matched current [mW]', fa['power']['P_metal_by_layer_w']['30/0'] * 1e3, fb['power']['P_metal_by_layer_w']['30/0'] * 1e3)]
        ea, eb = va['em_fixed_current'], vb['em_fixed_current']
        fmt = lambda e: ', '.join(f"{k} {v:.2f}" for k, v in e['max_resolved_utilisation_by_layer'].items())
        rowz += [('max resolved EM utilisation by layer @ matched current', fmt(ea), fmt(eb)),
                 ('EM items FAIL / PASS / UNRESOLVED', '/'.join(str(ea['counts'].get(k, 0)) for k in ('FAIL', 'PASS', 'UNRESOLVED')),
                  '/'.join(str(eb['counts'].get(k, 0)) for k in ('FAIL', 'PASS', 'UNRESOLVED')))]
        for lab, x, y in rowz:
            out.append(f'| {lab} | {g(x, 6) if isinstance(x, float) else x} | {g(y, 6) if isinstance(y, float) else y} |')
        out.append(f"\nConstraints: non-Metal3 layers identical (flat XOR empty): {cons['all_other_layers_identical']}; labels/pads/markers identical: "
                   f"{cons['labels_identical']}; via arrays identical: {cons['via_arrays_identical']}; Metal3 area difference "
                   f"{cons['metal3_area_difference_um2']} µm² (tolerance {cons['metal3_area_tolerance_um2']:.4f} µm², 5 nm grid); Activ "
                   f"{va['counts']['physical_fingers']} identical fingers, same placement; DRC device/routing clean and LVS match (`drc_lvs_{a}.json`, `drc_lvs_{b}.json`).\n")
    return '\n'.join(out)


def sens_table():
    r = J('wp8_sensitivity_PS_NG50.json')['result']
    out = []
    for row in r['rows']:
        fc = row['fixed_current']
        out.append(f"| {row['case']}{' (' + row['note'] + ')' if row.get('note') else ''} | {row['R_ohm']:.5f} | "
                   f"{(row.get('R_relative_to_baseline') or 0) * 100:+.2f} % | {row['R_ideal_ohm']:.5f} | {fc['VDS']:.5f} | {fc['P_BEOL_W'] * 1e3:.4f} |")
    return '\n'.join(out)


def commits():
    log = subprocess.run(['git', 'log', '--oneline', '54afc65..HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return 'Commits since `54afc65` (newest first; the tag commit follows this report):\n\n```\n' + log + '\n```'


if __name__ == '__main__':
    p = ROOT / 'docs/SA-005/REPORT.md'
    s = p.read_text(encoding='utf8')
    d = J('profile_PS_NG200_h0.15_dense_forced.json')
    rr = d['result']
    forced = (f"A separate dense run with the limit raised to 4000 ports (`profile_PS_NG200_h0.15_dense_forced.json`, budget 3600 s / 24 GB, "
              f"raw/analysis export skipped) COMPLETED: {d['run']['wall_s']:.0f} s, peak {d['run']['peak_tree_rss_bytes'] / 2 ** 30:.1f} GB, dense "
              f"Schur {rr['timings_s']['prepare']['reduction_s']:.0f} s, ngspice {rr['point']['simulator']['wall_s']:.0f} s, measured recovery "
              f"matrix {rr['counts']['reduced_operator']['recovery_matrix_bytes'] / 2 ** 30:.2f} GiB, R_DS(on) {rr['point']['R_DS_on_ohm']:.10f} Ω "
              f"(sparse coupled 1.1369253804 Ω).")
    for k, v in (('__PROFILE_TABLE__', profile_table), ('__TESTC_TABLE__', testc_table), ('__TESTG_TABLE__', testg_table),
                 ('__SCALING_TABLE__', scaling_table), ('__BASELINES__', baselines), ('__SENS_TABLE__', sens_table)) + ((('__COMMITS__', commits),) if '--commits' in sys.argv else ()):
        if k in s:
            s = s.replace(k, v())
    s = s.replace('__DENSE_FORCED__', forced)
    p.write_text(s, encoding='utf8')
    print('remaining placeholders:', [t for t in ('__A__', '__C__', '__L__') if t in s])
