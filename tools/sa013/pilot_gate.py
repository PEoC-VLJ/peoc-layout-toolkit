"""SA-013 pilot: mandatory reference consistency gate (decision docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md s.2).

Geometry only, no electrical solve. Writes docs/SA-013/pilot/gate.json.
Usage: python tools/sa013/pilot_gate.py
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import geometry as G, exact_area as X  # noqa: E402
from klayout_power_switch_extractor.multilayer import resources as R  # noqa: E402

OUT = ROOT / 'docs/SA-013/pilot'
ANCHOR = ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'
REFS = {
    'O50_B': dict(gds='docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds', source='Examples/sa005_benchmarks/PS_NG50.gds',
                  record=('docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'), R_directive=3.272754368517457, size='50 x 5 um',
                  caches=dict(fine='validation/sa012/pilot/fine/O50/cache', low='validation/sa012/pilot/emfine/O50/cache',
                              coarse='validation/sa012/pilot/init/O50/run1/cache')),
    'O25_taper': dict(gds='docs/SA-012/corrective/layouts/CM_O25_taper.gds', source='Examples/sa012/SA12_NG50_O25x10.gds',
                      record=('docs/SA-012/corrective/fine.json', 'CM_O25_taper'), R_directive=3.018977535330422, size='25 x 10 um',
                      caches=dict(fine='validation/sa012/corrective/fine/O25/cache', low='validation/sa012/corrective/low/O25/cache',
                                  coarse='validation/sa012/corrective/coarse/O25/cache')),
}
LAYERS = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0),
              pSD=(14, 0), nSD=(7, 0), ThickGateOx=(44, 0))
TEXT_LAYERS = [(8, 25), (10, 25), (30, 25)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def layer_regions(gds):
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell()
    regs = {k: db.Region(top.begin_shapes_rec(ly.layer(*v))).merged() for k, v in LAYERS.items()}
    texts = sorted((f'{t[0]}/{t[1]}', s.text.string, s.text.x, s.text.y) for t in TEXT_LAYERS
                   for s in top.begin_shapes_rec(ly.layer(*t)) if s.shape().is_text() for s in [s.shape()])
    return regs, texts, ly.dbu, top.dbbox()


def xor_area(a, b):
    return int((a ^ b).area())


def cache_identity(cache_dir, geometry_hash, r_expected):
    d = ROOT / cache_dir
    hits = []
    for p in sorted(d.glob('*.json*')) if d.is_dir() else []:
        try:
            txt = gzip.open(p, 'rt').read() if p.suffix == '.gz' else p.read_text()
            rec = json.loads(txt)
        except Exception:
            continue
        if rec.get('geometry_hash') == geometry_hash:
            pts = rec.get('points') or [{}]
            hits.append(dict(file=p.name, R_DS_on_ohm=pts[0].get('R_DS_on_ohm'), I_target_a=pts[0].get('I_target_a'),
                             h_um=(rec.get('settings') or {}).get('h_um'), gds_sha256=rec.get('gds_sha256'),
                             fingerprints=rec.get('fingerprints')))
    return dict(dir=cache_dir, available=d.is_dir(), records_for_geometry=hits)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    anchor = G.recognise(ANCHOR)
    T = X.exact_targets(anchor)
    out = dict(schema='peoc.sa013.pilot_gate/1', decision='docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md s.2',
               anchor=dict(gds=str(ANCHOR.relative_to(ROOT)).replace('\\', '/'), sha256=sha(ANCHOR), per_net_metal3_dbu2=T), refs={})
    wp1 = json.loads((ROOT / 'docs/SA-013/checkpoint1/wp1/references.json').read_text())['references']
    ok_all = True
    for name, c in REFS.items():
        gds, src = ROOT / c['gds'], ROOT / c['source']
        rec = json.loads((ROOT / c['record'][0]).read_text())['rows'][c['record'][1]]['record']
        ss = G.recognise(src)                 # candidates merge pad and header: pads/topology come from the organisation source
        st = ss
        ly_ = db.Layout(); ly_.read(str(gds))
        m3 = db.Region(ly_.top_cell().begin_shapes_rec(ly_.layer(*G.M3))).merged(); m3s = X.source_metal3_region(ss)
        area_pad = X.net_area_dbu2(m3, st); area_pad_src = X.net_area_dbu2(m3s, ss)
        res, res_src = R.resource_table(gds), R.resource_table(src)
        area_l2n = {n: res['nets'][n]['Metal3']['area_dbu2'] for n in ('S', 'D')}
        area_l2n_src = {n: res_src['nets'][n]['Metal3']['area_dbu2'] for n in ('S', 'D')}
        rg, tx, dbu, bb = layer_regions(gds); rs, txs, _, bbs = layer_regions(src)
        lower = {k: xor_area(rg[k], rs[k]) for k in LAYERS if k != 'Metal3'}
        pads_equal = {n: xor_area(m3 & db.Region(G._box(*ss.pads[n])), m3s & db.Region(G._box(*ss.pads[n]))) == 0 for n in ('S', 'D')}
        pad_m3_unchanged = {n: xor_area(m3 & db.Region(G._box(*st.pads[n])), db.Region(G._box(*st.pads[n]))) == 0 for n in ('S', 'D')}
        caches = {k: cache_identity(v, rec['geometry_hash'], None) for k, v in c['caches'].items()}
        row = dict(
            label=wp1[name]['label'], size=c['size'], gds=c['gds'], gds_sha256=sha(gds), gds_sha256_wp1=wp1[name]['gds_sha256'],
            gds_sha256_equal_wp1=sha(gds) == wp1[name]['gds_sha256'], geometry_hash_record=rec['geometry_hash'],
            R_DS_on_fine_30mA_record=rec['points'][0]['R_DS_on_ohm'], R_directive=c['R_directive'],
            R_relative_difference=abs(rec['points'][0]['R_DS_on_ohm'] - c['R_directive']) / c['R_directive'],
            metal3_per_net_dbu2=dict(pad_connected_union=area_pad, netlist_extraction=area_l2n, anchor_target=T,
                                     equal_to_anchor={n: area_pad[n] == T[n] == area_l2n[n] for n in ('S', 'D')}),
            organisation_source=dict(gds=c['source'], sha256=sha(src), metal3_per_net_dbu2=dict(pad_connected_union=area_pad_src,
                                     netlist_extraction=area_l2n_src),
                                     reference_minus_source_dbu2={n: area_pad[n] - area_pad_src[n] for n in ('S', 'D')}),
            frozen_device_identity=res['frozen_device_identity'], frozen_device_identity_equal_source=res['frozen_device_identity'] == res_src['frozen_device_identity'],
            lower_layer_xor_vs_source_dbu2=lower, lower_layers_unchanged=all(v == 0 for v in lower.values()),
            lower_layer_resources={n: {k: (v.get('area_dbu2', v.get('cuts'))) for k, v in d.items() if k != 'Metal3'} for n, d in res['nets'].items()},
            pads=st.pads, pads_equal_source=pads_equal, pad_metal3_fully_present=pad_m3_unchanged,
            texts_equal_source=tx == txs, texts=tx, envelope_um=[bb.left, bb.bottom, bb.right, bb.top],
            envelope_equal_source=(bb.left, bb.bottom, bb.right, bb.top) == (bbs.left, bbs.bottom, bbs.right, bbs.top),
            caches=caches)
        cache_R = [h['R_DS_on_ohm'] for v in caches.values() for h in v['records_for_geometry'] if h.get('h_um') == 0.075 and h.get('I_target_a') == 0.03]
        row['cache_fine_30mA_R_equal_record'] = bool(cache_R) and all(abs(r - row['R_DS_on_fine_30mA_record']) == 0 for r in cache_R)
        row['gate_pass'] = (row['gds_sha256_equal_wp1'] and row['R_relative_difference'] < 1e-12 and all(row['metal3_per_net_dbu2']['equal_to_anchor'].values())
                            and row['frozen_device_identity_equal_source'] and row['lower_layers_unchanged'] and all(pads_equal.values())
                            and all(pad_m3_unchanged.values()) and row['texts_equal_source'] and row['envelope_equal_source']
                            and row['cache_fine_30mA_R_equal_record'])
        ok_all &= row['gate_pass']
        out['refs'][name] = row
        print(name, 'PASS' if row['gate_pass'] else 'FAIL', area_pad, area_l2n, row['organisation_source']['reference_minus_source_dbu2'],
              lower, pads_equal, row['texts_equal_source'], row['cache_fine_30mA_R_equal_record'])
    out['reporting_error'] = dict(
        statement_in_checkpoint1_progress_record='CM_O25_taper retains a +/-34.25 um2 per-net Metal3 area shift',
        finding='misattribution: the +/-34,250,000 DBU2 entry in checkpoint1/wp1/references.json '
                '(O25_taper.delta_vs_organisation_source) is the difference between the corrected CM_O25_taper and its ORGANISATION '
                'SOURCE Examples/sa012/SA12_NG50_O25x10.gds (whose header Metal3 is not per-net matched); CM_O25_taper itself has '
                '328,295,000 DBU2 per net, equal to the O50 anchor (this gate, two independent area methods)',
        affected_records='none of the audit/proposal geometry: WP1 resources, Contract A targets and WP3 proposals used the corrected '
                         'CM_O25_taper GDS (sha256 above); only the summary wording was wrong',
        correction='docs/SA-013/CHECKPOINT1.md s.7.1')
    out['gate_pass'] = ok_all
    (OUT / 'gate.json').write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf-8', newline='\n')
    print('GATE', 'PASS' if ok_all else 'FAIL')


if __name__ == '__main__':
    main()
