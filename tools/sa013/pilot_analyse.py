"""SA-013 pilot analysis (no solve): repeatability, paired candidate-baseline differences, predicted vs actual, interaction,
Contract B marginal gains, segmentation and mesh sensitivity, EM summaries and per-contract rankings, loss accounting.
Writes docs/SA-013/pilot/analysis.json. Usage: python tools/sa013/pilot_analyse.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-013/pilot'
ARCHIVED = {  # SA-012 records of the exact references (same settings)
    'O50_B': dict(coarse=('docs/SA-012/pilot/init.json', 'B_O50_hist_methodC_best', 0), fine=('docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best', 0),
                  low=('docs/SA-012/pilot/emfine.json', 'B_O50_hist_methodC_best', None)),
    'O25_taper': dict(coarse=('docs/SA-012/corrective/coarse.json', 'CM_O25_taper', 0), fine=('docs/SA-012/corrective/fine.json', 'CM_O25_taper', 0),
                      low=('docs/SA-012/corrective/low.json', 'CM_O25_taper', 0)),
}
ORGS = ('O50_B', 'O25_taper')


def load(phase, org, tag, seg=None):
    p = EV / 'records' / phase / (f'{org}_{tag}' + (f'_seg{seg}' if seg else '') + '.json')
    return json.loads(p.read_text()) if p.is_file() else None


def R(rec, k=0):
    if not rec or rec.get('status') != 'OK' or len(rec['points']) <= k:
        return None
    return rec['points'][k].get('R_DS_on_ohm')


def archived_R(org, which):
    f, key, k = ARCHIVED[org][which]
    rec = json.loads((ROOT / f).read_text())['rows'][key]['record']
    pts = rec['points']
    if k is None:          # pick the low-current point
        k = next(i for i, p in enumerate(pts) if abs((p.get('I_target_a') or p.get('I_D_a') or 0) - 0.00375) < 1e-9)
    return pts[k].get('R_DS_on_ohm')


def loss_split(p):
    I = p['I_D_a']
    return dict(devices=p['P_devices_w'] / I ** 2, metals=p['P_metals_w'] / I ** 2, vias=p['P_vias_w'] / I ** 2,
                Metal1=p['P_metal_by_layer_w'].get('8/0', 0) / I ** 2, Metal2=p['P_metal_by_layer_w'].get('10/0', 0) / I ** 2,
                Metal3=p['P_metal_by_layer_w'].get('30/0', 0) / I ** 2, R_ideal=p.get('R_ideal_ohm'), R_excess=p.get('R_excess_ohm'))


def em_summary(p):
    e = p.get('em') or {}
    return dict(status=e.get('status'), max_utilisation=e.get('max_utilisation'), max_violation=e.get('max_violation'),
                by_layer=e.get('max_utilisation_by_layer'), max_via_utilisation=e.get('max_via_utilisation'), coverage=e.get('coverage'),
                counts=e.get('counts'), metal3_failures=e.get('metal3_failures'), unknown=e.get('unknown'),
                bottlenecks=dict(other=(e.get('worst_other') or [])[:3], vias=(e.get('worst_vias') or [])[:3]),
                junctions_without_rule=sum(1 for j in (e.get('junctions') or []) if j.get('status') == 'JUNCTION_NO_APPLICABLE_RULE'),
                contacts=e.get('contacts'),
                note='EM_PASS only within the declared scope; other-layer UNRESOLVED checks are excluded, not passed; EM_UNKNOWN = a required check could not be evaluated')


def main():
    cand = json.loads((EV / 'candidates.json').read_text())['orgs']
    out = dict(schema='peoc.sa013.pilot_analysis/1', orgs={})
    for org in ORGS:
        C = cand[org]['candidates']
        o = dict()
        # 1. repeatability and regenerated-layout sensitivity
        rb, ra0 = load('baseline', org, 'REF'), load('baseline', org, 'A0')
        rep = dict(coarse=dict(archived=archived_R(org, 'coarse'), pilot=R(rb)))
        for ph, k, which in (('fine', 0, 'fine'), ('fine', 1, 'low')):
            rf = load('fine', org, 'REF')
            if rf:
                rep[which] = dict(archived=archived_R(org, which), pilot=R(rf, k))
        for v in rep.values():
            if v['pilot'] is not None and v['archived'] is not None:
                v['relative_difference'] = abs(v['pilot'] - v['archived']) / v['archived']
                v['within_1e-5'] = v['relative_difference'] <= 1e-5
        o['repeatability'] = dict(rep, kind='same configuration, independent solve (no cache), archived SA-012 record vs pilot')
        if R(ra0) is not None and R(rb) is not None:
            o['regenerated_layout'] = dict(R_REF=R(rb), R_A0=R(ra0), delta_ohm=R(ra0) - R(rb), relative=(R(ra0) - R(rb)) / R(rb),
                                           kind='resource-identical regenerated geometry (different polygon decomposition/mesh), coarse')
        # 2. candidates: coarse paired differences, predicted vs actual
        rows = {}
        Rc0 = R(rb)
        for tag, c in C.items():
            if not isinstance(c, dict) or tag in ('REF',) or c.get('status') != 'LEGAL':
                continue
            rc = load('coarse', org, tag) or (load('baseline', org, tag) if tag == 'A0' else None)
            rf = load('fine', org, tag)
            rfr = load('fine', org, 'REF')
            row = dict(contract=c.get('contract'), predicted_dR_ohm=c.get('prediction_dR_ohm'),
                       resource_delta=c.get('delta_vs_reference'), status_coarse=(rc or {}).get('status'))
            if R(rc) is not None and Rc0 is not None:
                row.update(R_coarse=R(rc), dR_coarse_ohm=R(rc) - Rc0, dR_coarse_relative=(R(rc) - Rc0) / Rc0)
                if row['predicted_dR_ohm'] is not None:
                    row['sign_agreement_coarse'] = (row['predicted_dR_ohm'] < 0) == (row['dR_coarse_ohm'] < 0)
            if rf and rfr and R(rf) is not None and R(rfr) is not None:
                row.update(R_fine=R(rf), dR_fine_ohm=R(rf) - R(rfr), R_low=R(rf, 1), dR_low_ohm=(R(rf, 1) - R(rfr, 1)) if R(rf, 1) and R(rfr, 1) else None)
                if 'dR_coarse_ohm' in row:
                    row['mesh_sensitivity_of_dR_ohm'] = row['dR_fine_ohm'] - row['dR_coarse_ohm']
            if rc and rc.get('status') == 'OK':
                p = rc['points'][0]; p0 = rb['points'][0]
                ls, l0 = loss_split(p), loss_split(p0)
                row['loss_split_coarse_delta_ohm'] = {k: (ls[k] - l0[k]) if ls[k] is not None and l0[k] is not None else None for k in ls}
            if row['contract'] == 'B' and 'dR_coarse_ohm' in row:
                d = c['delta_vs_reference']
                m_um2 = sum(d[n][k] for n in ('S', 'D') for k in ('Metal1', 'Metal2', 'Metal3')) * 1e-6
                cuts = sum(d[n][k] for n in ('S', 'D') for k in ('Via1', 'Via2'))
                row['marginal'] = dict(added_metal_um2=m_um2, added_cuts=cuts, ohm_per_um2=row['dR_coarse_ohm'] / m_um2 if m_um2 else None,
                                       ohm_per_cut=row['dR_coarse_ohm'] / cuts if cuts else None,
                                       note='coarse paired difference; resource expansion, not an equal-resource improvement')
            rows[tag] = row
        o['candidates'] = rows
        # 3. interaction (coarse; fine where all four exist)
        for ph in ('coarse', 'fine'):
            get = (lambda t: R(load('coarse', org, t)) if t != 'REF' else R(rb)) if ph == 'coarse' else (lambda t: R(load('fine', org, t)))
            vals = {t: get(t) for t in ('REF', 'B_M1', 'B_M2V2', 'B_COMB')}
            if all(v is not None for v in vals.values()):
                o.setdefault('interaction', {})[ph] = dict(values=vals, interaction_ohm=vals['B_COMB'] - vals['B_M1'] - vals['B_M2V2'] + vals['REF'],
                                                           dR_M1=vals['B_M1'] - vals['REF'], dR_M2V2=vals['B_M2V2'] - vals['REF'],
                                                           dR_COMB=vals['B_COMB'] - vals['REF'],
                                                           formula='R_combined - R_M1 - R_M2V2 + R_reference')
        # 4. segmentation sensitivity
        seg = {}
        for p in sorted((EV / 'records/seg').glob(f'{org}_*_seg*.json')) if (EV / 'records/seg').is_dir() else []:
            r = json.loads(p.read_text()); tag = r['candidate']
            base = R(rb) if tag == 'REF' else R(load('coarse', org, tag))
            seg[tag] = dict(segments=r['settings']['segments'], R_alt=R(r), R_contacts=base, delta_ohm=(R(r) - base) if R(r) and base else None)
        if 'REF' in seg:
            for t, v in seg.items():
                if t != 'REF' and v['R_alt'] and seg['REF']['R_alt']:
                    v['paired_dR_alt'] = v['R_alt'] - seg['REF']['R_alt']; v['paired_dR_contacts'] = v['R_contacts'] - seg['REF']['R_contacts']
        o['segmentation'] = seg
        # 5. EM (fine 30 mA and 3.75 mA) and rankings
        em = {}
        for p in sorted((EV / 'records/fine').glob(f'{org}_*.json')) if (EV / 'records/fine').is_dir() else []:
            r = json.loads(p.read_text())
            if r['status'] != 'OK':
                em[r['candidate']] = dict(status=r['status']); continue
            em[r['candidate']] = dict(contract=C[r['candidate']].get('contract'), R_fine_30mA=R(r), R_fine_3p75mA=R(r, 1),
                                      em_30mA=em_summary(r['points'][0]), em_3p75mA=em_summary(r['points'][1]),
                                      loss_split_30mA=loss_split(r['points'][0]))
        o['fine'] = em
        rank = {}
        for con in ('A', 'B'):
            pool = {t: v for t, v in em.items() if v.get('contract') in (con, 'reference')}
            rank[con] = dict(by_R_fine_30mA=sorted(((t, v['R_fine_30mA']) for t, v in pool.items() if v.get('R_fine_30mA')), key=lambda kv: kv[1]),
                             by_em_max_util_3p75mA=sorted(((t, v['em_3p75mA']['max_utilisation'], v['em_3p75mA']['status']) for t, v in pool.items()
                                                           if v.get('em_3p75mA')), key=lambda kv: kv[1]))
        o['rankings'] = dict(rank, note='separate per contract; reference included in both; DRC/LVS status in drc_lvs.json')
        out['orgs'][org] = o
    for f in ('adjoint.json', 'drc_lvs.json'):
        if (EV / f).is_file():
            out[f.split('.')[0]] = json.loads((EV / f).read_text())
    led = json.loads((EV / 'ledger.json').read_text())
    out['ledger'] = dict(totals=led['totals'], operating_points_total=led['operating_points_total'], campaign_wall_h=led['campaign_wall_s'] / 3600,
                         events=len(led['events']), not_ok=[dict(label=e['label'], category=e['category'], status=e.get('status')) for e in led['events'] if e.get('status') not in ('OK', 'CHARGED')],
                         still_open=[e['label'] for e in led['events'] if e.get('status') == 'CHARGED'])
    (EV / 'analysis.json').write_text(json.dumps(out, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    for org in ORGS:
        o = out['orgs'][org]
        print('==', org, {k: (v.get('pilot'), v.get('relative_difference')) for k, v in o['repeatability'].items() if isinstance(v, dict)})
        print('  regen', o.get('regenerated_layout', {}).get('delta_ohm'))
        for t, r in o['candidates'].items():
            print(f"  {t:7s} {r['contract']} pred {r['predicted_dR_ohm'] if r['predicted_dR_ohm'] is None else round(r['predicted_dR_ohm'], 6)}"
                  f" dRc {r.get('dR_coarse_ohm')} dRf {r.get('dR_fine_ohm')}")
        print('  interaction', {k: v['interaction_ohm'] for k, v in o.get('interaction', {}).items()})


if __name__ == '__main__':
    main()
