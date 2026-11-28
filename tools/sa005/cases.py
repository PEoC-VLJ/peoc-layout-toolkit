"""SA-005 evidence cases other than the profiling run (imported by worker.py)."""
from __future__ import annotations
import math
import time
from dataclasses import replace

import numpy as np

from common import (extraction, counts, point_summary, em_summary, ideal_reference, generation, FINGERS, I_PER_FINGER_A, DOMAIN,
                    load_canonical)

# ---------------------------------------------------------------- fixed physical cuts and windows (PS_NG50 / PS_NG200 geometry)
# Metal3 comb: stripe k at x = k * 3.14 .. + 2.74 (k even S, odd D); gap 15.30..15.70 between stripes 4 and 5.
def probes(name):
    rows = dict(PS_NG50=1, PS_NG200=4, PS_NG50_TAPER=1, PS_NG200_TAPER=4).get(name, 1)
    ydh = (rows - 1) * 8.0 + 8.0
    sec = {
        'M3_drain_header_x15.5': ('30/0', (15.5, ydh - 0.1), (15.5, ydh + 9.95)),
        'M3_source_header_x15.5': ('30/0', (15.5, -3.0 + 0.1), (15.5, -3.0 - 9.95)),
        'M3_drain_stripe5_above_last_row': ('30/0', (15.6, ydh - 2.0), (18.54, ydh - 2.0)),
        'M2_drain_bus_row0_x6.2': ('10/0', (6.2, 2.55), (6.2, 5.1)),
        'M2_source_bus_row0_x6.2': ('10/0', (6.2, -0.1), (6.2, 2.45)),
    }
    reg = {
        'M3_drain_header_x14-17_mid': ('30/0', (14.0, ydh + 1.0, 17.0, ydh + 3.0)),
        'M3_source_stripe4_below_array': ('30/0', (12.8, -2.5, 15.0, -0.5)),
        'M2_drain_bus_row0_gap_x6.0-6.4': ('10/0', (6.0, 2.75, 6.4, 4.9)),
        'M1_drain_stripe_unit2_y2.76-2.94': ('8/0', (15.375, 2.76, 15.625, 2.94)),
    }
    return sec, reg


def field_metrics(fs, name, point):
    sec, reg = probes(name)
    out = dict(sections={}, regions={})
    for n, (lay, a, b) in sec.items():
        try:
            cs = fs.cross_section(lay, a, b)
            out['sections'][n] = dict(I_consistent_mA=cs['I_consistent_a'] * 1e3, I_line_mA=cs['I_line_a'] * 1e3,
                                      width_um=cs['conductor_width_um'], flags=cs['flags'], unresolved=cs['unresolved'])
        except ValueError as exc:
            out['sections'][n] = dict(error=str(exc))
    for n, (lay, bx) in reg.items():
        ra = fs.region_average(lay, [(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])])
        out['regions'][n] = dict(mean_K_mA_per_um=(ra.get('mean_of_magnitude_K_a_per_um') or 0) * 1e3, metal_area_um2=ra['metal_area_um2'],
                                 flagged_area_um2=ra['flagged_area_um2'])
    vias = fs.vias()
    vi = np.array([abs(v['current_a']) for v in vias])
    by = {}
    for v in vias:
        by.setdefault(v['cut_layer'], []).append(abs(v['current_a']))
    out['vias'] = dict(max_abs_mA=float(vi.max() * 1e3), by_cut_layer={k: dict(n=len(x), max_mA=max(x) * 1e3, power_w=None) for k, x in by.items()})
    pw = point['power']
    out['power_uW'] = dict(metals={k: v * 1e6 for k, v in pw['P_metal_by_layer_w'].items()}, vias=pw['P_vias_w'] * 1e6,
                           devices=pw['P_devices_w'] * 1e6, external=pw['P_external_w'] * 1e6)
    out['raw_max_K_mA_per_um'] = {k: dict(value=v['K_a_per_um'] * 1e3, flags=v['flags']) for k, v in fs.raw_maxima().items()}
    out['R_DS_on_ohm'] = point['R_DS_on_ohm']
    out['finger_ids_A'] = [f['id_a'] for f in point.get('finger_totals', point.get('fingers', []))]
    return out


def rel(a, b, floor=0.0):
    return abs(a - b) / max(abs(b), floor) if max(abs(b), floor) > 0 else 0.0


# ---------------------------------------------------------------- Test I: mesh refinement on a larger benchmark
def mesh_study(name, hs, stage, local_points=None):
    from klayout_power_switch_extractor.geometry.conforming import MeshBudget
    kw = dict(mesh_budget=MeshBudget(max_local_points=local_points)) if local_points else {}
    rows = []
    for h in hs:
        stage(f'mesh_h{h}')
        x = extraction(name, h=h, backend='partitioned', tag=f'mesh_{name}_h{h}', **kw)
        prep = x.prepare()
        if prep['status'] != 'PREPARED':
            rows.append(dict(h=h, status=prep['status'], diagnostics=prep['diagnostics'])); continue
        t0 = time.perf_counter()
        p = x.solve(0.1, 1.2, keep_fields=True)
        m = field_metrics(p['_field'], name, p) if p['status'] == 'OK' else {}
        rows.append(dict(h=h, status=p['status'], counts=counts(x, prep), solve_s=time.perf_counter() - t0, prepare_s=prep['timings_s'],
                         kcl=p.get('kcl', {}).get('max_relative'), power_balance=p.get('power', {}).get('balance_relative'), **m))
    return dict(case='mesh', benchmark=name, mesh_budget_max_local_points=local_points or 'default (200000)', segmentation='contacts (reference semiconductor representation)', bias=dict(VDS=0.1, VGS=1.2),
                rows=rows)


# ---------------------------------------------------------------- Test C / G: backends and bias control
BIAS_POINTS = [(0.1, 1.2), (0.05, 1.0), (0.3, 0.9), (0.02, 1.2)]


def backend_compare(name, ref_backend, stage, h=0.15):
    stage('prepare_reference')
    xr = extraction(name, h=h, backend=ref_backend, tag=f'cmp_{name}_{ref_backend}')
    pr = xr.prepare()
    stage('prepare_partitioned')
    xp = extraction(name, h=h, backend='partitioned', tag=f'cmp_{name}_partitioned', lvs_bundle=xr.lvs_dir)
    pp = xp.prepare()
    rows = []
    for vds, vgs in BIAS_POINTS:
        stage(f'bias_{vds}_{vgs}')
        a = xr.solve(vds, vgs, keep_fields=True, timeout_s=3600); b = xp.solve(vds, vgs, keep_fields=True)
        row = dict(VDS=vds, VGS=vgs, reference=point_summary(a), partitioned=point_summary(b))
        if a['status'] == 'OK' and b['status'] == 'OK':
            ma, mb = field_metrics(a['_field'], name, a), field_metrics(b['_field'], name, b)
            ia, ib = np.array(ma['finger_ids_A']), np.array(mb['finger_ids_A'])
            la, lb = ma['power_uW']['metals'], mb['power_uW']['metals']
            row['errors'] = dict(R_relative=rel(b['R_DS_on_ohm'], a['R_DS_on_ohm']),
                                 I_D_relative=rel(b['external']['currents_into_network_a']['D'], a['external']['currents_into_network_a']['D']),
                                 finger_current_max_relative=float(np.max(np.abs(ib - ia) / np.maximum(np.abs(ia), 1e-9))),
                                 layer_power_max_relative={k: rel(lb[k], la[k], 1.0) for k in la},    # floor 1 uW
                                 via_power_relative=rel(mb['power_uW']['vias'], ma['power_uW']['vias'], 1.0),
                                 region_mean_K_max_relative={k: rel(mb['regions'][k]['mean_K_mA_per_um'], ma['regions'][k]['mean_K_mA_per_um'], 0.01)
                                                             for k in ma['regions']} if name in ('PS_NG50', 'PS_NG200') else None,
                                 floors=dict(power_uW=1.0, current_A=1e-9, K_mA_per_um=0.01))
        rows.append(row)
    # fixed-current points on both backends (Test G)
    fixed = []
    for vds, vgs in BIAS_POINTS[:3]:
        stage(f'fixed_current_{vds}_{vgs}')
        a = xr.solve(vds, vgs, timeout_s=3600)
        if a['status'] != 'OK':
            continue
        i = a['external']['currents_into_network_a']['D']
        for lab, x in (('reference', xr), ('partitioned', xp)):
            c = x.solve_fixed_current(i, vgs, timeout_s=3600)
            fixed.append(dict(backend=lab, VGS=vgs, matched_from_VDS=vds, target_A=i, status=c['status'],
                              VDS_solved=c['bias'].get('VDS_v'), VDS_error_V=(c['bias'].get('VDS_v') or float('nan')) - vds,
                              setpoint_relative_error=(c.get('current_setpoint') or {}).get('relative_error'),
                              R_fixed_current=c.get('R_DS_on_ohm'), R_fixed_voltage=a['R_DS_on_ohm'],
                              R_relative=rel(c['R_DS_on_ohm'], a['R_DS_on_ohm']) if c.get('R_DS_on_ohm') else None,
                              kcl=c.get('kcl', {}).get('max_relative'), reachability=c.get('reachability')))
    stage('unreachable_and_invalid')
    edge = xp.__dict__.get('_imax', {}).get((1.2, 0.0)) or xp.solve(DOMAIN['vds_v'][1], 1.2)
    i_edge = edge['external']['currents_into_network_a']['D']
    diag = []
    for lab, tgt in (('1.5 x I(VDS=1.2 V)', 1.5 * i_edge), ('zero', 0.0), ('negative', -1e-3), ('nan', float('nan'))):
        c = xp.solve_fixed_current(tgt, 1.2)
        diag.append(dict(target=lab, value_A=tgt, status=c['status'], diagnostics=c.get('diagnostics')))
    return dict(case='backends', benchmark=name, reference_backend=ref_backend, mesh_size_um=h,
                reference_counts=counts(xr, pr), partitioned_counts=counts(xp, pp), bias_points=rows, fixed_current=fixed,
                target_diagnostics=diag, i_edge_A=i_edge)


# ---------------------------------------------------------------- WP6: physical scaling
def scaling(name, stage, h=0.15, backend='partitioned'):
    stage('prepare')
    x = extraction(name, h=h, backend=backend, tag=f'scaling_{name}_{backend}')
    prep = x.prepare()
    if prep['status'] != 'PREPARED':
        return dict(case='scaling', benchmark=name, status=prep['status'], diagnostics=prep['diagnostics'])
    gen = generation(name)
    n_f = FINGERS[name]
    out = dict(case='scaling', benchmark=name, fingers=n_f, counts=counts(x, prep), mesh_size_um=h, backend=backend)
    stage('fixed_voltage')
    p = x.solve(0.1, 1.2, keep_fields=True)
    out['fixed_voltage'] = point_summary(p)
    if p['status'] == 'OK':
        from klayout_power_switch_extractor.resistance import em_screening as em
        stage('em_screening')
        rep = em.screen(p['_field'], pitch_um=0.1 if n_f <= 200 else 0.25)
        out['em_fixed_voltage'] = em_summary(rep)
    if p['status'] == 'OK' and n_f in (50, 200):
        stage('repeated_cells')
        out['repeated_cells'] = repeated_cells(x, prep, p)
    stage('ideal_fixed_voltage')
    ideal = ideal_reference(x, 0.1, 1.2)
    out['ideal_fixed_voltage'] = ideal
    if p['status'] == 'OK' and ideal['R_ideal_ohm']:
        r = p['R_DS_on_ohm']; eq = p['energy_equivalent_resistance_ohm']
        out['decomposition_fixed_voltage'] = dict(
            R_distributed_ohm=r, R_ideal_ohm=ideal['R_ideal_ohm'], R_excess_ohm=r - ideal['R_ideal_ohm'],
            R_eq_metals_ohm=eq['components']['metals'], R_eq_vias_ohm=eq['components']['vias'], R_eq_devices_ohm=eq['components']['devices'],
            R_eq_by_layer_ohm={k: v for k, v in eq['components'].items() if k.startswith('metal_')},
            gate_body_term_ohm=eq['gate_body_term_ohm'], identity_residual_ohm=eq['identity_residual_ohm'],
            R_eq_BEOL_ohm=eq['components']['metals'] + eq['components']['vias'],
            device_operating_point_shift_ohm=eq['components']['devices'] - ideal['R_ideal_ohm'],
            relation='R_excess = R_eq,BEOL + (R_eq,devices - R_ideal) - gate/body term; R_excess is NOT the BEOL resistance')
    # matched current (conduction loss, EM)
    i_t = I_PER_FINGER_A * n_f
    stage('fixed_current')
    c = x.solve_fixed_current(i_t, 1.2, keep_fields=True)
    out['fixed_current'] = point_summary(c)
    out['fixed_current_target_A'] = i_t
    if c['status'] == 'OK':
        from klayout_power_switch_extractor.resistance import em_screening as em
        stage('em_fixed_current')
        rep = em.screen(c['_field'], pitch_um=0.1 if n_f <= 200 else 0.25)
        out['em_fixed_current'] = em_summary(rep)
        ideal_i = ideal_reference(x, None, 1.2, id_target_a=i_t)
        pw = c['power']
        out['conduction_loss_fixed_current'] = dict(
            I_D_A=c['external']['currents_into_network_a']['D'], VDS_V=c['bias']['VDS_v'], P_total_W=pw['P_external_w'],
            P_devices_W=pw['P_devices_w'], P_metals_W=pw['P_metals_w'], P_vias_W=pw['P_vias_w'], P_by_layer_W=pw['P_metal_by_layer_w'],
            ideal=ideal_i, P_ideal_W=(ideal_i.get('VDS_v') or 0) * i_t, BEOL_fraction=(pw['P_metals_w'] + pw['P_vias_w']) / pw['P_external_w'])
    # area metrics
    bb = [float(v) for v in gen['bbox'].strip('()').replace(';', ',').split(',')]
    foot = (bb[2] - bb[0]) * (bb[3] - bb[1])
    arr = gen['array_w_um'] * ((dict(PS_NG10=1, PS_NG50=1, PS_NG200=4, PS_NG1000=10).get(name, 1) - 1) * 8.0 + 5.0)
    out['areas_um2'] = dict(active_device=gen['nmos_active_area_um2'], cell_footprint_bbox_incl_pads=foot,
                            device_array_footprint=arr, metal_by_layer=gen['metal_area_um2'],
                            metal_sum_all_layers=sum(gen['metal_area_um2'].values()),
                            definitions=dict(active_device='sum of the NMOS Activ area of the official PCells (no tap)',
                                             cell_footprint_bbox_incl_pads='bounding box of the test cell, including the four 10 um pads',
                                             device_array_footprint='array width x (rows - 1) x 8 um + 5 um: the active rows only',
                                             metal_sum_all_layers='sum of the merged drawn areas of Metal1 + Metal2 + Metal3'))
    if p['status'] == 'OK':
        r = p['R_DS_on_ohm']
        out['figures_of_merit_ohm_um2'] = dict(R_x_active=r * gen['nmos_active_area_um2'], R_x_cell_footprint=r * foot,
                                               R_x_array_footprint=r * arr, R_ideal_x_active=(ideal['R_ideal_ohm'] or 0) * gen['nmos_active_area_um2'])
    return out


# ---------------------------------------------------------------- Test D: repeated identical unit cells in the MOS benchmark
def repeated_cells(x, prep, p):
    """Identical NG10 unit PCells, assembled explicitly (no matrix reuse): per-unit currents and local
    voltages must differ under the asymmetric global routing; one lumped resistor per drawn cut;
    KCL across the unit-cell interfaces of the row-0 Metal2 drain bus."""
    from common import generation
    fs = p['_field']
    pos = {f['device_id']: f['position_um'] for f in prep['fingers']}
    units = {}
    for f in p.get('finger_totals', []):
        px, py = pos[f['device_id']]
        units.setdefault((int(px // 6.4), int(py // 8.0)), []).append(f['id_a'])
    tot = {k: sum(v) for k, v in units.items()}
    vals = np.array(list(tot.values()))
    seg = {}
    for f in p['fingers']:
        px, py = f['position_um']
        dp = f['drain_side_pin']
        seg.setdefault((int(px // 6.4), int(py // 8.0)), []).append(f['vds_v'])
    vds_unit = {k: (min(v), max(v)) for k, v in seg.items()}
    gen = generation(x.layout_path.stem)
    drawn = gen['via1_S'] + gen['via1_D'] + gen['via2_S'] + gen['via2_D']
    # interface KCL on the row-0 drain bus (Metal2), cuts in the gaps between unit cells
    cols = max(k[0] for k in tot) + 1
    xs = [c * 6.4 - 0.5 for c in range(1, cols)]
    cuts = [fs.cross_section('10/0', (xg, 2.55), (xg, 5.1)) for xg in xs]
    vias = fs.vias()
    kcl = []
    for a, b, xa, xb in zip(cuts, cuts[1:], xs, xs[1:]):
        inj = 0.0
        for v in vias:
            cx, cy = v['center_um']
            if xa < cx < xb and 2.65 <= cy <= 5.0:
                if v['cut_layer'] == '19/0':
                    inj += v['current_a']          # Metal1 -> Metal2 (lower -> upper)
                elif v['cut_layer'] == '29/0':
                    inj -= v['current_a']          # Metal2 -> Metal3 leaves the bus
        kcl.append(dict(x_um=[xa, xb], I_left_A=a['I_consistent_a'], I_right_A=b['I_consistent_a'], via_injection_A=inj,
                        residual_relative=abs((b['I_consistent_a'] - a['I_consistent_a']) - inj) / max(abs(a['I_consistent_a']), 1e-12)))
    return dict(units=len(tot), unit_current_A=dict(min=float(vals.min()), max=float(vals.max()), mean=float(vals.mean()),
                                                   spread_relative=float((vals.max() - vals.min()) / vals.mean())),
                identical_currents=bool(np.allclose(vals, vals[0], rtol=1e-9, atol=0)),
                unit_segment_vds_range_V={f'{k[0]},{k[1]}': v for k, v in sorted(vds_unit.items())},
                unit_current_by_cell_A={f'{k[0]},{k[1]}': v for k, v in sorted(tot.items())},
                lumped_vias=len(fs.system.lumped), drawn_inter_metal_cuts=drawn, duplicated_conductances=len(fs.system.lumped) != drawn,
                interface_kcl=kcl, interface_kcl_max_relative=max((k['residual_relative'] for k in kcl), default=None),
                method='explicit assembly of every unit cell (no hierarchical matrix reuse); cuts in the Metal2 bus between unit cells')


# ---------------------------------------------------------------- WP7: matched optimisation baselines
def baselines(pair, stage, h=0.15):
    out = dict(case='baselines', pair=pair, variants={})
    lvs = None
    for name in pair:
        stage(f'{name}')
        x = extraction(name, h=h, backend='partitioned', tag=f'base_{name}')
        prep = x.prepare()
        n_f = FINGERS[name]
        p = x.solve(0.1, 1.2, keep_fields=True)
        c = x.solve_fixed_current(I_PER_FINGER_A * n_f, 1.2, keep_fields=True)
        from klayout_power_switch_extractor.resistance import em_screening as em
        rec = dict(counts=counts(x, prep), fixed_voltage=point_summary(p), fixed_current=point_summary(c),
                   generation={k: generation(name)[k] for k in ('profile', 'header_um', 'hmin_um', 'metal_area_um2', 'header_D_um2',
                                                                 'header_S_um2', 'via1_S', 'via1_D', 'via2_S', 'via2_D', 'm3_stripe_w_um')})
        if c['status'] == 'OK':
            rec['em_fixed_current'] = em_summary(em.screen(c['_field'], pitch_um=0.1))
            rec['field_fixed_current'] = field_metrics(c['_field'], name, c)
        out['variants'][name] = rec
    a, b = (out['variants'][n] for n in pair)
    try:
        out['comparison'] = dict(
            R_fixed_voltage_relative_change=rel(b['fixed_voltage']['R_DS_on_ohm'], a['fixed_voltage']['R_DS_on_ohm']),
            R_fixed_voltage_ohm=[a['fixed_voltage']['R_DS_on_ohm'], b['fixed_voltage']['R_DS_on_ohm']],
            P_total_fixed_current_W=[a['fixed_current']['power']['P_external_w'], b['fixed_current']['power']['P_external_w']],
            P_Metal3_fixed_current_W=[a['fixed_current']['power']['P_metal_by_layer_w'].get('30/0'),
                                      b['fixed_current']['power']['P_metal_by_layer_w'].get('30/0')],
            max_resolved_EM_utilisation=[(a.get('em_fixed_current') or {}).get('max_resolved_utilisation'),
                                         (b.get('em_fixed_current') or {}).get('max_resolved_utilisation')])
    except (KeyError, TypeError) as exc:
        out['comparison'] = dict(error=str(exc))
    return out


# ---------------------------------------------------------------- WP8: sensitivity (one at a time + process corners)
def _stack_with(stack, *, layer=None, rs=None, cut=None, r_cut=None):
    conds = dict(stack.conductors); cuts = dict(stack.cuts)
    if layer:
        conds[layer] = replace(conds[layer], sheet_resistance_ohm_sq=rs)
    if cut:
        cuts[cut] = replace(cuts[cut], resistance_ohm=r_cut)
    return replace(stack, conductors=conds, cuts=cuts, value_set=f'{stack.value_set}+perturbed')


def sensitivity(name, stage, h=0.15):
    import json
    from klayout_power_switch_extractor.profiles.canonical import SG13G2_PROFILE
    prof = json.loads(open(SG13G2_PROFILE).read())
    base = load_canonical()
    cases = [('baseline', dict())]
    for lay in ('Metal1', 'Metal2', 'Metal3'):
        sr = prof['conductors'][lay]['sheet_resistance']
        for b_ in ('min', 'max'):
            cases.append((f'{lay}_Rs_{b_}', dict(stack=_stack_with(base, layer=lay, rs=float(sr[b_])), note=f"{sr['spec_name']} {b_} = {sr[b_]}")))
    for cut in ('Via1', 'Via2'):
        rc = prof['cuts'][cut]['resistance_per_cut']
        for b_ in ('min', 'max'):
            if rc.get(b_) is not None:
                cases.append((f'{cut}_R_{b_}', dict(stack=_stack_with(base, cut=cut, r_cut=float(rc[b_])), note=f"{rc['spec_name']} {b_} = {rc[b_]}")))
    for corner in ('mos_ss', 'mos_ff', 'mos_sf', 'mos_fs'):
        cases.append((f'corner_{corner}', dict(corner=corner)))
    for t in (-40.0, 125.0):
        cases.append((f'T{t:g}C_BEOL_reference', dict(temperature_c=t)))
        cases.append((f'T{t:g}C_BEOL_tc1', dict(temperature_c=t, beol_temperature_model='tc1')))
    cases.append(('T27C_BEOL_tc1', dict(beol_temperature_model='tc1')))
    rows = []
    lvs = None
    n_f = FINGERS[name]
    for lab, kw in cases:
        stage(lab)
        note = kw.pop('note', None)
        x = extraction(name, h=h, backend='partitioned', tag=f'sens_{name}_{lab}', lvs_bundle=lvs, **kw)
        prep = x.prepare()
        lvs = lvs or x.lvs_dir
        if prep['status'] != 'PREPARED':
            rows.append(dict(case=lab, status=prep['status'], diagnostics=prep['diagnostics'])); continue
        p = x.solve(0.1, 1.2)
        c = x.solve_fixed_current(I_PER_FINGER_A * n_f, 1.2)
        ideal = ideal_reference(x, 0.1, 1.2)
        rows.append(dict(case=lab, note=note, corner=x.setup.corner, temperature_c=x.setup.temperature_c,
                         beol_model=x.setup.beol_temperature_model, status=p['status'], R_ohm=p.get('R_DS_on_ohm'),
                         R_ideal_ohm=ideal.get('R_ideal_ohm'),
                         R_eq=p.get('energy_equivalent_resistance_ohm', {}).get('components'),
                         fixed_current=dict(status=c['status'], VDS=c['bias'].get('VDS_v'), P_W=(c.get('power') or {}).get('P_external_w'),
                                            P_BEOL_W=((c.get('power') or {}).get('P_metals_w') or 0) + ((c.get('power') or {}).get('P_vias_w') or 0))))
    b = rows[0]
    for r in rows[1:]:
        if r.get('R_ohm') and b.get('R_ohm'):
            r['R_relative_to_baseline'] = r['R_ohm'] / b['R_ohm'] - 1
    return dict(case='sensitivity', benchmark=name, mesh_size_um=h, rows=rows,
                notes=['Specification min/max are bounds of the process specification, applied one at a time; they are NOT independent '
                       'random variables and NOT confidence intervals.',
                       'PSP corners are the PDK\'s correlated process corners (cornerMOSlv.lib), not one-at-a-time perturbations.',
                       'Temperature: BEOL either at the published 27 C values ("reference") or with the published TC1 (vias unchanged: '
                       'no via TC published); PSP evaluated at the simulation temperature.',
                       'The contact/diffusion reference plane between the Metal1 landing and the PSP terminals remains unresolved '
                       '(no contact resistance added, none fitted).'])


# ---------------------------------------------------------------- interim directive s.1/s.5: backend verification details
def verification(name, stage, h=0.15):
    from klayout_power_switch_extractor.resistance.partitioned_newton import solve_partitioned, EVAL_OPTIONS
    from klayout_power_switch_extractor.resistance.mos_coupled import SPICE_OPTIONS
    stage('prepare')
    xr = extraction(name, h=h, backend='dense', tag=f'ver_{name}_dense'); xr.prepare()
    xp = extraction(name, h=h, backend='partitioned', tag=f'ver_{name}_part', lvs_bundle=xr.lvs_dir); xp.prepare()
    out = dict(case='verification', benchmark=name, mesh_size_um=h,
               tolerances=dict(coupled_reference=dict(SPICE_OPTIONS), partitioned_device_evaluation=dict(EVAL_OPTIONS),
                               partitioned_newton=dict(tol_residual_relative=1e-8, tol_step_v=1e-7, step_limit_v=0.2)))
    stage('coupled_reference')
    a = xr.solve(0.1, 1.2)
    seg_a = {f['device_id']: f for f in a['fingers']}

    def local(p):
        segs = {f['device_id']: f for f in p['fingers']}
        dv = max(abs(segs[k]['pin_voltages_v'][t] - seg_a[k]['pin_voltages_v'][t]) for k in seg_a for t in ('D', 'S'))
        di = max(abs(segs[k]['id_a'] - seg_a[k]['id_a']) / abs(seg_a[k]['id_a']) for k in seg_a)
        vds = max(abs(segs[k]['vds_v'] - seg_a[k]['vds_v']) for k in seg_a)
        return dict(max_terminal_voltage_error_v=dv, max_local_vds_error_v=vds, max_segment_current_relative=di,
                    R_relative=p['R_DS_on_ohm'] / a['R_DS_on_ohm'] - 1)
    stage('fd_sweep')
    sweep = []
    for dlt in (1e-4, 1e-5, 1e-6, 1e-7):
        p = solve_partitioned(xp.problem, xp.problem.reduction, {'D': 0.1, 'S': 0.0, 'G': 1.2, 'B': 0.0}, xp.runtime or xr.runtime,
                              xp.workdir / f'fd_{dlt:g}', corner=xp.setup.corner, temperature_c=xp.setup.temperature_c, delta_v=dlt)
        row = dict(delta_v=dlt, status=p['status'])
        if p['status'] == 'OK':
            row.update(iterations=p['simulator']['iterations'], history=p['simulator']['history'], R_ohm=p['R_DS_on_ohm'],
                       kcl=p['kcl'], power_balance_relative=p['power']['balance_relative'], **local(p))
        sweep.append(row)
    out['fd_jacobian_sweep'] = sweep
    out['reference'] = dict(R_ohm=a['R_DS_on_ohm'], kcl=a['kcl'], power_balance_relative=a['power']['balance_relative'])
    out['residual_definition'] = ('final residual = node KCL at every port/external node and K v at every interior node of the '
                                  'ORIGINAL FEM operator, with the PSP terminal currents of a fresh isolated evaluation AT the converged '
                                  'voltages (no linearised currents); kcl.node_kcl_max_abs_a / recovered_interior_kcl_max_abs_a')
    stage('fixed_current_independent_residual')
    i_t = I_PER_FINGER_A * FINGERS[name]
    fc = []
    for lab, x in (('coupled', xr), ('partitioned', xp)):
        c = x.solve_fixed_current(i_t, 1.2)
        row = dict(backend=lab, status=c['status'], target_A=i_t, reachability=c.get('reachability'))
        if c['status'] == 'OK':
            segs = c['fingers']
            i_dev = sum(f['id_a'] for f in segs)          # drain-side pin currents of all segments
            i_g = sum(f.get('ig_a', 0.0) for f in segs); i_b = sum(f.get('ib_a', 0.0) for f in segs)
            row.update(VDS_V=c['bias']['VDS_v'], reported_setpoint_error=c['current_setpoint']['relative_error'],
                       independent_sum_of_segment_drain_currents_A=i_dev,
                       independent_setpoint_residual_relative=abs(i_dev - i_t) / i_t,
                       gate_plus_body_current_A=i_g + i_b,
                       local_vds_range_V=[min(f['vds_v'] for f in segs), max(f['vds_v'] for f in segs)],
                       local_vgs_range_V=[min(f['vgs_v'] for f in segs), max(f['vgs_v'] for f in segs)],
                       local_vbs_range_V=[min(f['vbs_v'] for f in segs), max(f['vbs_v'] for f in segs)],
                       R_ohm=c['R_DS_on_ohm'], kcl=c['kcl']['max_relative'])
        fc.append(row)
    out['fixed_current'] = fc
    out['bias_domain'] = dict(DOMAIN, upper_vds_endpoint='1.2 V = nominal thin-oxide supply (SG13G2 spec Rev 1.2 s.1, A.b1); used as the '
                              'reachability edge; local segment biases always lie inside [0, external] for VDS and below VGS,ext for VGS')
    return out
