"""SA-012 corrective analysis (post-processing only; no solve).

    python tools/sa012/corrective_analysis.py  -> docs/SA-012/corrective/analysis.json (+ printed tables)

Primary family per_net_matched: A and B (exact historical incumbents; pilot records reused under the preregistered
reuse rule, verified here from the evaluator cache identities) and the four corrected designs CM_* (per-net Metal3 equal
to the O50 anchor in exact DBU^2). The original total-area study is reported separately (pilot analysis.json), never mixed.

Paired rule (preregistered, unchanged): X improves on Y only if dF = R_fine(X) - R_fine(Y) < 0 and |dF| > s with
s = |(R_fine - R_coarse)(X) - (R_fine - R_coarse)(Y)| (paired mesh indicator; NOT a certified error bound).
Decomposition: dR_DS(on) = dR_ideal + dR_excess, R_ideal = equipotential-terminal compact-model resistance of the
organisation, R_excess = R_DS(on) - R_ideal (NOT purely metal/via: it also contains the device-current redistribution
caused by the non-equipotential distribution)."""
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/sa012'))
from analyse import point_metrics  # noqa: E402

PILOT, CORR = ROOT / 'docs/SA-012/pilot', ROOT / 'docs/SA-012/corrective'
I_REF, I_LOW = 0.030, 0.00375
BASE = ('A_O50_uniform', 'B_O50_hist_methodC_best')
CM = ('CM_O25_uniform', 'CM_O25_taper', 'CM_O25V2CAP_uniform', 'CM_O25V2CAP_taper')


def load(p):
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else {}


def pt(row, k=0):
    try:
        p = row['record']['points'][k]
        return p if p.get('status') == 'OK' else None
    except (KeyError, IndexError, TypeError):
        return None


def cache_entries(pattern):
    out = []
    for f in glob.glob(str(ROOT / pattern), recursive=True):
        try:
            d = json.loads(Path(f).read_text(encoding='utf8'))
        except (OSError, ValueError):
            continue
        out.append(dict(file=str(Path(f).relative_to(ROOT)).replace('\\', '/'), label=d.get('label'), geometry_hash=d.get('geometry_hash'),
                        gds_sha256=d.get('gds_sha256'), settings=d.get('settings'), fingerprints=d.get('fingerprints'),
                        source_sha256=(d.get('cache_fields') or {}).get('source_sha256'), status=d.get('status')))
    return out


def reuse_check():
    """Preregistered reuse rule for the pilot A/B records: identical stack/runtime/code fingerprints, identical evaluation
    settings except the list of currents (each operating point is an independent fixed-current solve), same source."""
    pil = [e for e in cache_entries('validation/sa012/pilot/**/cache/*.json') if any(b in (e['label'] or '') for b in BASE)
           and 'repeat' not in e['file'] and 'seg' not in (e['label'] or '').split(':')[0]]
    cor = cache_entries('validation/sa012/corrective/**/cache/*.json')
    ref = cor[0]['fingerprints'] if cor else None
    strip = lambda s: {k: v for k, v in (s or {}).items() if k not in ('currents_a',)}
    rows = []
    for e in pil:
        same_fp = e['fingerprints'] == ref
        twin = [c for c in cor if c['settings'] and abs(c['settings']['h_um'] - e['settings']['h_um']) < 1e-12
                and c['settings'].get('segments') == e['settings'].get('segments')]          # seg runs are paired separately
        same_set = bool(twin) and all(strip(c['settings']) == strip(e['settings']) for c in twin)
        rows.append(dict(file=e['file'], label=e['label'], h_um=e['settings']['h_um'], currents_a=e['settings']['currents_a'],
                         fingerprints_equal=same_fp, settings_equal_except_currents=same_set, source_sha256=e['source_sha256']))
    cfp = {json.dumps(c['fingerprints'], sort_keys=True) for c in cor}
    return dict(corrective_fingerprints=ref, corrective_fingerprints_unique=len(cfp) == 1, corrective_entries=len(cor),
                pilot_entries=rows, reusable=bool(rows) and all(r['fingerprints_equal'] and r['settings_equal_except_currents'] for r in rows)
                and len(cfp) == 1)


def paired(a, b):
    if not (a and b and a.get('fine_30') and b.get('fine_30') and a.get('coarse_30') and b.get('coarse_30')):
        return dict(verdict='NOT_AVAILABLE')
    fa, fb, ca, cb = a['fine_30'], b['fine_30'], a['coarse_30'], b['coarse_30']
    dF = fa['R_DS_on_ohm'] - fb['R_DS_on_ohm']
    s = abs((fa['R_DS_on_ohm'] - ca['R_DS_on_ohm']) - (fb['R_DS_on_ohm'] - cb['R_DS_on_ohm']))
    v = 'IMPROVES' if dF < 0 and abs(dF) > s else 'WORSE' if dF > 0 and abs(dF) > s else 'NOT_RESOLVED'
    dI = fa['R_ideal_ohm'] - fb['R_ideal_ohm']; dX = fa['R_excess_ohm'] - fb['R_excess_ohm']
    eq = {k: fa['R_equivalent_ohm'][k] - fb['R_equivalent_ohm'][k] for k in ('devices', 'metals', 'vias')}
    lay = {k: fa['R_equivalent_ohm']['by_layer'].get(k, 0) - fb['R_equivalent_ohm']['by_layer'].get(k, 0)
           for k in set(fa['R_equivalent_ohm']['by_layer']) | set(fb['R_equivalent_ohm']['by_layer'])}
    return dict(d_fine_ohm=dF, d_fine_rel=dF / fb['R_DS_on_ohm'], d_coarse_ohm=ca['R_DS_on_ohm'] - cb['R_DS_on_ohm'],
                sensitivity_indicator_ohm=s, verdict=v, d_R_ideal_ohm=dI, d_R_excess_ohm=dX,
                share_from_R_ideal=dI / dF if dF else None, share_from_R_excess=dX / dF if dF else None,
                d_energy_equivalent_ohm=eq, d_energy_by_layer_ohm=lay)


def main():
    init, fine, emf, pseg = load(PILOT / 'init.json'), load(PILOT / 'fine.json'), load(PILOT / 'emfine.json'), load(PILOT / 'seg.json')
    cc, cf, cl, cs = load(CORR / 'coarse.json'), load(CORR / 'fine.json'), load(CORR / 'low.json'), load(CORR / 'seg.json')
    rows = {}
    for lab in BASE:
        r = init['rows'][lab]
        rows[lab] = dict(source='pilot records (reused under the preregistered rule)', organisation='O50', geometry_hash=r['geometry_hash'],
                         coarse_30=point_metrics(pt(r, 0), I_REF), coarse_low=point_metrics(pt(r, 1), I_LOW),
                         fine_30=point_metrics(pt(fine['rows'][lab]), I_REF), fine_low=point_metrics(pt(emf['rows'][lab]), I_LOW))
    for lab in CM:
        g = lambda ph: (ph.get('rows') or {}).get(lab)
        rows[lab] = dict(source='corrective campaign', organisation='O25V2CAP' if 'V2CAP' in lab else 'O25',
                         geometry_hash=(g(cf) or g(cc) or {}).get('geometry_hash'),
                         coarse_30=point_metrics(pt(g(cc)), I_REF) if g(cc) else None, coarse_low=None,
                         fine_30=point_metrics(pt(g(cf)), I_REF) if g(cf) else None,
                         fine_low=point_metrics(pt(g(cl)), I_LOW) if g(cl) else None,
                         status=dict(coarse=(g(cc) or {}).get('record', {}).get('status'), fine=(g(cf) or {}).get('record', {}).get('status'),
                                     low=(g(cl) or {}).get('record', {}).get('status')))
    for r in rows.values():
        c, f = r.get('coarse_30'), r.get('fine_30')
        r['mesh_delta_ohm'] = f['R_DS_on_ohm'] - c['R_DS_on_ohm'] if (c and f) else None
        r['mesh_delta_rel'] = r['mesh_delta_ohm'] / c['R_DS_on_ohm'] if r['mesh_delta_ohm'] is not None else None
    pairs = [(x, y) for x in CM for y in BASE] + [('CM_O25_taper', 'CM_O25_uniform'), ('CM_O25V2CAP_taper', 'CM_O25V2CAP_uniform'),
                                                  ('CM_O25V2CAP_uniform', 'CM_O25_uniform'), ('CM_O25V2CAP_taper', 'CM_O25_taper'),
                                                  ('B_O50_hist_methodC_best', 'A_O50_uniform')]
    pr = {f'{x} vs {y}': paired(rows[x], rows[y]) for x, y in pairs}
    fines = {k: v['fine_30']['R_DS_on_ohm'] for k, v in rows.items() if v.get('fine_30')}
    coarse = {k: v['coarse_30']['R_DS_on_ohm'] for k, v in rows.items() if v.get('coarse_30')}
    em = {}
    for k, v in rows.items():
        low = v.get('fine_low')
        em[k] = (dict(basis='fine 3.75 mA', status=low['em']['status'], max_utilisation=low['em']['max_utilisation'],
                      by_layer=low['em']['by_layer']) if low else dict(basis=None, status='NOT_RUN'))
        em[k]['status_30mA'] = ((v.get('fine_30') or v.get('coarse_30') or {}).get('em') or {}).get('status')
    numer = {k: dict(fine=(v.get('fine_30') or {}).get('conservation'), low=(v.get('fine_low') or {}).get('conservation'),
                     coarse=(v.get('coarse_30') or {}).get('conservation')) for k, v in rows.items()}
    worst = max((abs(x) for d in numer.values() for c in d.values() if c for x in c.values() if x is not None), default=None)
    seg = {}
    for src, ph in (('pilot', pseg), ('corrective', cs)):
        for tag, r in (ph.get('rows') or {}).items():
            lab = tag.split('@')[0]
            if src == 'pilot' and lab != 'B_O50_hist_methodC_best':
                continue
            p = pt(r)
            base = (rows.get(lab) or {}).get('coarse_30')
            seg[tag] = dict(source=src, R_ohm=p and p['R_DS_on_ohm'], k=r['width_segments'], segment_length_um=r.get('segment_length_um'),
                            R_contacts_ohm=base and base['R_DS_on_ohm'],
                            rel_vs_contacts=(p['R_DS_on_ohm'] / base['R_DS_on_ohm'] - 1) if (p and base) else None)
    best = cs.get('design')
    seg_pairs = {}
    for sl in ('1um', '2.5um'):
        a, b = seg.get(f'{best}@{sl}'), seg.get(f'B_O50_hist_methodC_best@{sl}')
        if a and b and a['R_ohm'] and b['R_ohm']:
            seg_pairs[sl] = dict(d_ohm=a['R_ohm'] - b['R_ohm'], d_rel=a['R_ohm'] / b['R_ohm'] - 1)
    if best in coarse:
        seg_pairs['contacts'] = dict(d_ohm=coarse[best] - coarse['B_O50_hist_methodC_best'],
                                     d_rel=coarse[best] / coarse['B_O50_hist_methodC_best'] - 1)
    led = load(CORR / 'ledger.json')
    out = dict(schema='peoc.sa012.corrective_analysis/1', rule=__doc__, reuse=reuse_check(), designs=rows, paired=pr,
               resistance_ranking_fine_30mA=sorted(fines.items(), key=lambda kv: kv[1]),
               resistance_ranking_coarse_30mA=sorted(coarse.items(), key=lambda kv: kv[1]),
               em_screen_low_current=em, numerics=dict(per_design=numer, worst_abs=worst),
               segmentation=dict(best_corrected_design=best, rows=seg, paired_best_minus_B=seg_pairs,
                                 note='bracket only: contact-row segmentation gives the highest R but is NOT a demonstrated conservative bound'),
               R_ideal_ohm=dict(O50=rows['A_O50_uniform']['fine_30']['R_ideal_ohm'],
                                O25=(rows['CM_O25_uniform'].get('fine_30') or rows['CM_O25_uniform'].get('coarse_30') or {}).get('R_ideal_ohm')),
               total_area_original_study='docs/SA-012/pilot/analysis.json (separate family; not re-ranked here)',
               ledger=dict(totals=led.get('totals'), caps=led.get('caps'), campaign_wall_s=led.get('campaign_wall_s'),
                           operating_points_total=led.get('operating_points_total'), events=len(led.get('events') or [])))
    (CORR / 'analysis.json').write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    fmt = lambda v: 'NA' if v is None else f'{v:.6f}'
    print('reuse', out['reuse']['reusable'], 'entries', len(out['reuse']['pilot_entries']))
    for k, v in rows.items():
        print(f"{k:26s} c30 {fmt((v.get('coarse_30') or {}).get('R_DS_on_ohm'))} f30 {fmt((v.get('fine_30') or {}).get('R_DS_on_ohm'))} "
              f"dmesh {fmt(v.get('mesh_delta_ohm'))} ideal {fmt((v.get('fine_30') or {}).get('R_ideal_ohm'))} EMlow {em[k]['status']} "
              f"{fmt(em[k].get('max_utilisation'))}")
    for k, v in pr.items():
        if v['verdict'] == 'NOT_AVAILABLE':
            print(k, 'NOT_AVAILABLE'); continue
        print(f"{k:48s} dF {v['d_fine_ohm'] * 1e3:+8.2f} mOhm ({100 * v['d_fine_rel']:+6.2f} %) s {v['sensitivity_indicator_ohm'] * 1e3:6.2f} "
              f"{v['verdict']:13s} ideal-share {fmt(v['share_from_R_ideal'])}")
    print('seg', json.dumps(seg_pairs)); print('numerics worst', worst); print('ledger', out['ledger'])


if __name__ == '__main__':
    sys.exit(main())
