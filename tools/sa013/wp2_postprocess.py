"""SA-013 WP2.3: post-processing of the archived SA-012 operating-point records of the two references (no new solve).

Every quantity is labelled:
  EXACT_FROM_RECORD   value stored in the accepted record (energy-equivalent split, EM checks, statistics)
  EXACT_BOUND         a mathematical bound that holds for any current distribution consistent with the record
  FROZEN_CURRENT      a passive-network sensitivity evaluated with the nonlinear operating-point currents held fixed:
                      a screening indicator, NOT a derivative of the nonlinear R_DS(on) (WP4)
  UNAVAILABLE         not derivable from the archived data (element fields and per-cut currents were not archived)

Writes docs/SA-013/checkpoint1/wp2/postprocess.json and maps_<ref>.png.
Usage: python tools/sa013/wp2_postprocess.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402

OUT = ROOT / 'docs' / 'SA-013' / 'checkpoint1' / 'wp2'
VS = ROOT / 'validation' / 'sa012'
REFS = {
    'O50_B': dict(gds='docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds', committed=('docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'),
                  fine=VS / 'pilot/fine/O50/cache/7691430f1c448edc1a4293759d3ae1020382e5e7c81cc01af64fb091c1a0e133.json',
                  low=VS / 'pilot/emfine/O50/cache/d0142986300ecd625b4dc8b1acfd5b19144cb1ea915eeb2134' ,
                  coarse=VS / 'pilot/init/O50/run1/cache/ee91e7821b2da2f4da27b92b4397e76377222bc603aae3f',
                  cuts=dict(Via1=dict(S=150, D=125), Via2=dict(S=150, D=150))),
    'O25_taper': dict(gds='docs/SA-012/corrective/layouts/CM_O25_taper.gds', committed=('docs/SA-012/corrective/fine.json', 'CM_O25_taper'),
                      fine=VS / 'corrective/fine/O25/cache/ff4512e49dabba0c16f398414d70d8ed6fe40ef5cfe168f',
                      low=VS / 'corrective/low/O25/cache/f64ac54e9182809537e4053f624ef0b1b4ff9535cc975901',
                      coarse=VS / 'corrective/coarse/O25/cache/7fc8e0f993426495d794330297f41ff4cca84b0e97284',
                      cuts=dict(Via1=dict(S=180, D=180), Via2=dict(S=300, D=300))),
}
R_CUT = 9.0           # RVIA1 = RVIA2 target, ohm per cut (canonical profile)
I_CUT_MAX = 0.4e-3    # JMAXVIA1/2, A per cut
RS = {'8/0': 0.11, '10/0': 0.088, '30/0': 0.088}
LAYER = {'8/0': 'Metal1', '10/0': 'Metal2', '30/0': 'Metal3'}


def load(prefix):
    p = Path(str(prefix))
    if not p.suffix:
        p = next(p.parent.glob(p.name + '*.json'))
    return json.loads(p.read_text()), p


def layer_table(pt):
    I = pt['I_D_a']; I2 = I * I
    Req = pt['R_equivalent_ohm']
    rows = dict(devices=dict(P_w=pt['P_devices_w'], R_eq_ohm=Req['devices'], label='EXACT_FROM_RECORD',
                             note='includes R_ideal (equipotential device reference) and the device part of the distributed excess'))
    for ld, P in pt['P_metal_by_layer_w'].items():
        rows[LAYER[ld]] = dict(P_w=P, R_eq_ohm=P / I2, label='EXACT_FROM_RECORD',
                               dR_dln_Rs_frozen_ohm=P / I2, dR_dln_Rs_label='FROZEN_CURRENT',
                               per_1pct_Rs_ohm=0.01 * P / I2)
    rows['Via1+Via2'] = dict(P_w=pt['P_vias_w'], R_eq_ohm=pt['P_vias_w'] / I2, label='EXACT_FROM_RECORD',
                             dR_dln_Rcut_frozen_ohm=pt['P_vias_w'] / I2, dR_dln_Rcut_label='FROZEN_CURRENT',
                             split_by_via_layer='UNAVAILABLE (records store P_vias only)')
    access = sum(r['R_eq_ohm'] for k, r in rows.items() if k != 'devices')
    return dict(rows=rows, R_DS_on_ohm=pt['R_DS_on_ohm'], R_ideal_ohm=pt['R_ideal_ohm'], R_excess_ohm=pt['R_excess_ohm'],
                access_R_eq_ohm=access, device_distributed_excess_ohm=Req['devices'] - pt['R_ideal_ohm'],
                identity_check=dict(sum_parts_minus_R=Req['devices'] + access - pt['R_DS_on_ohm'],
                                    note='energy-equivalent parts sum to P_all_terminals/I^2; difference to R_DS(on) = gate/body terminal power'))


def via_bound(pt, cuts):
    """Each net's full current crosses its Via1 plane and its Via2 plane exactly once (the only S-D path is the device).
    For N equal cuts carrying currents i_k with sum i_k = I: sum R i_k^2 >= R I^2 / N (Cauchy-Schwarz), equality iff i_k = I/N."""
    I = pt['I_D_a']; I2 = I * I
    planes = {f'{v}_{n}': R_CUT * I2 / cuts[v][n] for v in cuts for n in cuts[v]}
    p_min = sum(planes.values())
    eq_util = {f'{v}_{n}': (I / cuts[v][n]) / I_CUT_MAX for v in cuts for n in cuts[v]}
    worst = pt['em'].get('worst_vias', [])
    return dict(label='EXACT_BOUND', assumption='all cuts at the profile target R_cut = 9 ohm (reference BEOL temperature), one crossing per plane',
                P_min_w=p_min, R_min_ohm=p_min / I2, R_vias_ohm=pt['P_vias_w'] / I2,
                nonuniformity_excess_ohm=pt['P_vias_w'] / I2 - p_min / I2,
                nonuniformity_excess_relative=(pt['P_vias_w'] - p_min) / p_min,
                planes_R_min_ohm={k: v / I2 for k, v in planes.items()},
                interpretation='upper bound of the via-loss reduction any redistribution of the SAME cut counts can achieve (ignores the metal losses the move would change)',
                equal_share_em_utilisation=eq_util,
                worst_recorded_cuts=[dict(c, I_mA=abs(c['I_a']) * 1e3) for c in worst],
                max_via_utilisation_recorded=pt['em'].get('max_via_utilisation'),
                per_cut_currents='UNAVAILABLE beyond the worst recorded cuts (not archived)')


def metal3_sections(pt, pt_low):
    secs = pt['em']['metal3_sections']
    low = {s['id']: s for s in pt_low['em']['metal3_sections']} if pt_low else {}
    I = pt['I_D_a']
    rows = []
    for s in secs:
        if s.get('unresolved') or not s.get('width_um'):
            continue
        J = abs(s['I_a']) / s['width_um']                     # A/um, cross-section averaged
        rows.append(dict(id=s['id'], net=s['net'], part=s['part'], kind=s['kind'], p0=s['p0'], p1=s['p1'], width_um=s['width_um'],
                         I_mA=abs(s['I_a']) * 1e3, J_mA_per_um=J * 1e3,
                         dP_dA_frozen_w_per_um2=-RS['30/0'] * J * J, dR_dA_frozen_ohm_per_um2=-RS['30/0'] * J * J / (I * I),
                         flags=s.get('flags', []), em_status_30mA=s.get('status'), util_30mA=s.get('utilisation'),
                         em_status_3p75mA=low.get(s['id'], {}).get('status'), util_3p75mA=low.get(s['id'], {}).get('utilisation')))
    J = np.array([r['J_mA_per_um'] for r in rows])
    w = np.array([r['width_um'] for r in rows])
    jbar = float(np.sqrt(np.average(J ** 2, weights=w)))          # width-weighted RMS current density
    for r in rows:
        x = r['J_mA_per_um'] / jbar
        r['J_over_rms'] = x
        r['class'] = 'REINFORCE' if x >= 1.2 else ('REMOVAL_CANDIDATE' if x <= 0.8 else 'NEUTRAL')
    return dict(label='FROZEN_CURRENT', model='local 1-D strip: P = Rs int I^2/w dx, dP/dA = -Rs J^2; KKT at fixed area: equal |J| (w proportional to |I|)',
                J_rms_mA_per_um=jbar, n=len(rows), counts={c: sum(r['class'] == c for r in rows) for c in ('REINFORCE', 'NEUTRAL', 'REMOVAL_CANDIDATE')},
                singular_flagged=sum(bool(r['flags']) for r in rows), sections=rows,
                limits='70 (O25) / 66 (O50) archived cross-section cuts only; junction and singular regions excluded from ranking; '
                       'full 2-D element maps UNAVAILABLE (element fields not archived)')


def em_summary(pt):
    e = pt['em']
    return dict(status=e['status'], max_utilisation=e['max_utilisation'], by_layer=e.get('max_utilisation_by_layer'),
                counts=e['counts'], coverage=e['coverage'],
                worst_other=[dict(layer=w['layer_name'], width_um=w['width_um'], I_mA=abs(w['I_a']) * 1e3, util=w['utilisation'],
                                  status=w['status']) for w in e.get('worst_other', [])])


def plot(ref, gds, sec, vb, path):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    import klayout.db as db
    ly = db.Layout(); ly.read(str(ROOT / gds)); top = ly.top_cell()
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw=dict(width_ratios=[2.2, 1]))
    for ld, col in (((10, 0), '#c6dbef'), ((30, 0), '#d9d9d9')):
        reg = db.Region(top.begin_shapes_rec(ly.layer(*ld))).merged()
        polys = [[(p.x * ly.dbu, p.y * ly.dbu) for p in poly.each_point_hull()] for poly in reg.each()]
        ax.add_collection(PolyCollection(polys, facecolor=col, edgecolor='#888888', linewidth=0.3, alpha=0.6))
    segs = [[s['p0'], s['p1']] for s in sec['sections']]
    vals = np.array([s['J_over_rms'] for s in sec['sections']])
    lc = LineCollection(segs, cmap='RdBu_r', norm=matplotlib.colors.TwoSlopeNorm(vmin=0.0, vcenter=1.0, vmax=max(2.0, vals.max())), linewidths=3)
    lc.set_array(vals); ax.add_collection(lc)
    for s in sec['sections']:
        if s['flags']:
            ax.plot(*np.mean([s['p0'], s['p1']], axis=0), marker='x', color='k', ms=4)
    ax.autoscale(); ax.set_aspect('equal'); ax.set_xlabel('x (um)'); ax.set_ylabel('y (um)')
    cb = fig.colorbar(lc, ax=ax, shrink=0.8); cb.set_label('|J| / J_rms at Metal3 cross-sections (frozen-current indicator)')
    ax.set_title(f'{ref}: Metal3 section current density, 30 mA fine (x = singularity-flagged)\n'
                 'red: reinforcement candidates (|J| >= 1.2 J_rms), blue: removal candidates (<= 0.8)', fontsize=9)
    names = list(vb['planes_R_min_ohm'])
    ax2.bar(names, [vb['planes_R_min_ohm'][n] for n in names], color='#6baed6')
    ax2.axhline(vb['R_vias_ohm'] / len(names), color='k', ls=':', lw=0.8)
    ax2.set_ylabel('equal-sharing lower bound R_cut/N per plane (ohm)')
    ax2.set_title(f"via planes: R_vias {vb['R_vias_ohm']:.4f} ohm vs bound {vb['R_min_ohm']:.4f} ohm\n"
                  f"non-uniformity excess {vb['nonuniformity_excess_ohm']:.4f} ohm ({100 * vb['nonuniformity_excess_relative']:.1f} %)", fontsize=9)
    ax2.tick_params(axis='x', rotation=30)
    fig.tight_layout(); fig.savefig(path, dpi=130); plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    for ref, c in REFS.items():
        fine, fp = load(c['fine']); low, lp = load(c['low']); coarse, cp = load(c['coarse'])
        committed = json.loads((ROOT / c['committed'][0]).read_text())['rows'][c['committed'][1]]['record']
        pt, pl = fine['points'][0], low['points'][0]
        pc = [p for p in coarse['points'] if abs(p['I_D_a'] - 0.03) < 1e-9][0]
        prov = dict(fine_record=str(fp.relative_to(ROOT)), low_record=str(lp.relative_to(ROOT)), coarse_record=str(cp.relative_to(ROOT)),
                    geometry_hash=fine['geometry_hash'], code_fingerprint=fine['fingerprints']['code'],
                    matches_committed=dict(geometry_hash=fine['geometry_hash'] == committed['geometry_hash'],
                                           R_DS_on=pt['R_DS_on_ohm'] == committed['points'][0]['R_DS_on_ohm']),
                    low_geometry_hash_equal=low['geometry_hash'] == fine['geometry_hash'])
        lt, lt_low, lt_coarse = layer_table(pt), layer_table(pl), layer_table(pc)
        mesh = {k: lt['rows'][k]['R_eq_ohm'] - lt_coarse['rows'][k]['R_eq_ohm'] for k in lt['rows']}
        vb, vb_low = via_bound(pt, c['cuts']), via_bound(pl, c['cuts'])
        sec = metal3_sections(pt, pl)
        out[ref] = dict(provenance=prov, layers_30mA=lt, layers_3p75mA=lt_low, layer_R_eq_fine_minus_coarse_ohm=mesh,
                        via_bound_30mA=vb, via_bound_3p75mA=vb_low, metal3_sections=sec,
                        em_30mA=em_summary(pt), em_3p75mA=em_summary(pl),
                        device=dict(finger_current_statistics=pt['finger_current_statistics'], segments=pt['segments'],
                                    label='EXACT_FROM_RECORD'),
                        unavailable=['element-level current density and loss maps (fields not archived; a new solve is needed)',
                                     'per-cut via currents other than the recorded worst cuts', 'P split between Via1 and Via2',
                                     'exact derivatives of the nonlinear R_DS(on) (see WP4)'])
        plot(ref, c['gds'], sec, vb, OUT / f'maps_{ref}.png')
    (OUT / 'postprocess.json').write_text(json.dumps(out, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    for ref, o in out.items():
        lt = o['layers_30mA']
        print(ref, o['provenance']['matches_committed'], {k: round(v['R_eq_ohm'], 4) for k, v in lt['rows'].items()},
              'Rvias', round(o['via_bound_30mA']['R_vias_ohm'], 4), 'Rmin', round(o['via_bound_30mA']['R_min_ohm'], 4),
              'sec', o['metal3_sections']['counts'])


if __name__ == '__main__':
    main()
