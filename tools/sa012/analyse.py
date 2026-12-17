"""SA-012 pilot analysis (post-processing of docs/SA-012/pilot/*.json; no solve).

    python tools/sa012/analyse.py  -> docs/SA-012/pilot/analysis.json (+ printed tables)

Paired-difference rule (preregistered): a design X improves on a reference Y only if
    dF = R_fine(X) - R_fine(Y) < 0   and   |dF| > s,   s = |(R_fine - R_coarse)(X) - (R_fine - R_coarse)(Y)|
(the paired mesh-sensitivity indicator). Rankings at 30 mA (resistance-only) and EM-aware ones are kept separate."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-012/pilot'
I_REF, I_LOW = 0.030, 0.00375
FOOTPRINT_UM2 = 54.0 * 31.0            # common envelope (anchor bbox), identical for every organisation
CHANNEL_UM2 = 250.0 * 0.13


def load(n):
    p = EV / f'{n}.json'
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else {}


def pt(row, k=0):
    try:
        p = row['record']['points'][k]
        return p if p.get('status') == 'OK' else None
    except (KeyError, IndexError, TypeError):
        return None


def point_metrics(p, i):
    if not p:
        return None
    pg = p['bias']['VGS_v'] * p['I_G_a']                    # signed gate power (source reference 0 V)
    pb = p['bias']['VBS_v'] * p['I_B_a']
    return dict(R_DS_on_ohm=p['R_DS_on_ohm'], R_ideal_ohm=p['R_ideal_ohm'], R_excess_ohm=p['R_excess_ohm'],
                R_energy_total_ohm=p['R_DS_on_ohm'] + (pg + pb) / i ** 2, P_G_w=pg, P_B_w=pb,
                R_equivalent_ohm={k: v for k, v in p['R_equivalent_ohm'].items() if k != 'definition'},
                conservation=dict(power_balance=p['power_balance_relative'], kcl=p['kcl_max_relative'], setpoint=p['setpoint_relative_error']),
                V_DS_v=p['V_DS_v'], I=dict(D=p['I_D_a'], G=p['I_G_a'], B=p['I_B_a'], S=p['I_S_a']),
                fingers={k: p['finger_current_statistics'][k] for k in ('n', 'min_a', 'max_a', 'spread_relative', 'cv')},
                segments=p['segments'].get('segments') if isinstance(p.get('segments'), dict) else None,
                min_vgt_v=(p.get('on_state_check') or {}).get('min_vgt_v'),
                em=dict(status=p['em']['status'], max_utilisation=p['em']['max_utilisation'], by_layer=p['em']['by_layer']),
                raw_peak_K_a_per_um=p.get('raw_max_K_a_per_um'))


def main():
    init, search, fine, emfine, seg = load('init'), load('search'), load('fine'), load('emfine'), load('seg')
    rows = {}
    for lab, r in (init.get('rows') or {}).items():
        rows[lab] = dict(organisation=r.get('organisation'), geometry_hash=r.get('geometry_hash'),
                         coarse_30=point_metrics(pt(r, 0), I_REF), coarse_low=point_metrics(pt(r, 1), I_LOW))
    if search.get('best_new'):
        b = search['best_new']
        rec = dict(record=b.get('record')) if b.get('record') else None
        rows['E_O25_methodB_best'] = dict(organisation='O25', geometry_hash=b['geometry_hash'],
                                          coarse_30=point_metrics(pt(rec, 0), I_REF) if rec else None,
                                          coarse_low=point_metrics(pt(rec, 1), I_LOW) if rec else None)
    for lab, r in (fine.get('rows') or {}).items():
        rows.setdefault(lab, dict(organisation=r['organisation'], geometry_hash=r['geometry_hash']))['fine_30'] = point_metrics(pt(r), I_REF)
    for lab, r in (emfine.get('rows') or {}).items():
        rows.setdefault(lab, dict(organisation=r['organisation'], geometry_hash=r['geometry_hash']))['fine_low'] = point_metrics(pt(r), I_LOW)
    for lab, r in rows.items():
        c, f = r.get('coarse_30'), r.get('fine_30')
        r['mesh_delta_ohm'] = f['R_DS_on_ohm'] - c['R_DS_on_ohm'] if (c and f) else None
        r['mesh_delta_rel'] = r['mesh_delta_ohm'] / c['R_DS_on_ohm'] if r['mesh_delta_ohm'] is not None else None
        best = f or c
        if best:
            r['R_on_x_footprint_ohm_mm2'] = best['R_DS_on_ohm'] * FOOTPRINT_UM2 * 1e-6
            r['R_on_x_channel_area_ohm_um2'] = best['R_DS_on_ohm'] * CHANNEL_UM2
            r['basis'] = 'fine' if f else 'coarse'

    def paired(x, y):
        a, b = rows.get(x), rows.get(y)
        if not (a and b and a.get('fine_30') and b.get('fine_30')):
            return dict(status='NOT_AVAILABLE', reason='fine result missing for one side')
        dF = a['fine_30']['R_DS_on_ohm'] - b['fine_30']['R_DS_on_ohm']
        dC = (a['coarse_30']['R_DS_on_ohm'] - b['coarse_30']['R_DS_on_ohm']) if (a.get('coarse_30') and b.get('coarse_30')) else None
        s = abs(a['mesh_delta_ohm'] - b['mesh_delta_ohm']) if (a.get('mesh_delta_ohm') is not None and b.get('mesh_delta_ohm') is not None) else None
        verdict = ('IMPROVES' if dF < 0 and s is not None and abs(dF) > s else
                   'WORSE' if dF > 0 and s is not None and abs(dF) > s else 'NOT_RESOLVED')
        return dict(x=x, y=y, d_fine_ohm=dF, d_fine_rel=dF / b['fine_30']['R_DS_on_ohm'], d_coarse_ohm=dC, sensitivity_indicator_ohm=s,
                    verdict=verdict)
    pairs = [(x, y) for x, y in (('B_O50_hist_methodC_best', 'A_O50_uniform'), ('B_O50_hist_methodB_best', 'A_O50_uniform'),
                                 ('C_O25_uniform', 'A_O50_uniform'), ('D_O25_analytic_taper', 'C_O25_uniform'),
                                 ('E_O25_methodB_best', 'C_O25_uniform'), ('E_O25_methodB_best', 'D_O25_analytic_taper'),
                                 ('E_O25_methodB_best', 'B_O50_hist_methodC_best'), ('C_O25_uniform', 'B_O50_hist_methodC_best'),
                                 ('C_O25V2CAP_uniform', 'C_O25_uniform'), ('C_O25V2CAP_uniform', 'A_O50_uniform'), ('C_O25V2CAP_uniform', 'B_O50_hist_methodC_best'), ('D_O25_analytic_taper', 'B_O50_hist_methodC_best'),
                                 ('O50_analytic_taper', 'A_O50_uniform'))]
    paired_out = {f'{x} vs {y}': paired(x, y) for x, y in pairs}
    fines = {k: v['fine_30']['R_DS_on_ohm'] for k, v in rows.items() if v.get('fine_30')}
    rank_r = sorted(fines, key=fines.get)
    em_rank = {}
    for k, v in rows.items():
        low = v.get('fine_low') or v.get('coarse_low')
        if low:
            em_rank[k] = dict(basis='fine' if v.get('fine_low') else 'coarse', status=low['em']['status'], max_utilisation=low['em']['max_utilisation'],
                              status_30mA=(v.get('fine_30') or v.get('coarse_30') or {}).get('em', {}).get('status'))
    seg_out = {}
    for tag, r in (seg.get('rows') or {}).items():
        lab = tag.split('@')[0]
        p = pt(r)
        base = (rows.get(lab) or {}).get('coarse_30')
        seg_out[tag] = dict(R_ohm=p and p['R_DS_on_ohm'], k=r['width_segments'], segments=p and (p.get('segments') or {}).get('segments'),
                            R_contacts_ohm=base and base['R_DS_on_ohm'],
                            rel_vs_contacts=(p['R_DS_on_ohm'] / base['R_DS_on_ohm'] - 1) if (p and base) else None)
    seg_pairs = {}
    for sl in ('1um', '2.5um'):
        ks = [k for k in seg_out if k.endswith(f'@{sl}')]
        if len(ks) == 2 and all(seg_out[k]['R_ohm'] for k in ks):
            o25 = next(k for k in ks if 'O25' in k); o50 = next(k for k in ks if 'O50' in k)
            seg_pairs[sl] = seg_out[o25]['R_ohm'] - seg_out[o50]['R_ohm']
    out = dict(schema='peoc.sa012.analysis/1', rule=__doc__, footprint_um2=FOOTPRINT_UM2, channel_area_um2=CHANNEL_UM2, designs=rows,
               paired=paired_out, resistance_ranking_fine_30mA=[(k, fines[k]) for k in rank_r], em_screen_low_current=em_rank,
               segmentation=dict(rows=seg_out, paired_O25_minus_O50_ohm=seg_pairs),
               repeatability=init.get('repeatability'), drift_vs_sa010=init.get('drift_vs_sa010_archive'),
               search=dict((k, search.get(k)) for k in ('start', 'seeds_R_ohm', 'termination', 'accounting', 'error')) if search else None)
    (EV / 'analysis.json').write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    fmt = lambda v: 'NA' if v is None else f'{v:.6f}'
    for k, v in rows.items():
        print(f"{k:28s} c30 {fmt((v.get('coarse_30') or {}).get('R_DS_on_ohm'))} f30 {fmt((v.get('fine_30') or {}).get('R_DS_on_ohm'))} "
              f"cLow {fmt((v.get('coarse_low') or {}).get('R_DS_on_ohm'))} dmesh {fmt(v.get('mesh_delta_ohm'))}")
    for k, v in paired_out.items():
        print(k, {a: b for a, b in v.items() if a not in ('x', 'y')})
    print('rank', rank_r); print('em', em_rank); print('seg', seg_out, seg_pairs)


if __name__ == '__main__':
    sys.exit(main())
