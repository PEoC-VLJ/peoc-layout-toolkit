"""SA-013 pilot: final candidate set, frozen Contract A / Contract B manifests (geometry only, no electrical solve).

Per organisation (O50_B, O25_taper):
  REF       exact archived reference GDS (copied byte-identical)
  A0        regenerated reference (generator reconstruction; resource-identical)
  A6        analytic S/D split with site capacity (audited WP3 proposal, byte-identical copy)
  A2        heuristic interlock (WP3; only where LEGAL)
  CTRL      matched non-sensitivity-guided control: seeded random per-plateau split, same generator, capacity bounds,
            area restoration and count trimming as A6 (first LEGAL seed; rejected seeds recorded)
  B_M1      Metal1 straps at 0.30 um (audited WP3 B3, byte-identical)
  B_M2V2    Metal2 bus +1 um per net with the Via2 sites it creates (audited WP3 B2, byte-identical)
  B_COMB    B_M1 + B_M2V2 (generated; resource delta must equal the sum of the two frozen increments exactly)
Writes docs/SA-013/pilot/candidates.json and docs/SA-013/pilot/layouts/.
Usage: python tools/sa013/pilot_candidates.py
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import klayout.db as db
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.multilayer import proposals as P, resources as R  # noqa: E402

OUT = ROOT / 'docs/SA-013/pilot'
WP3 = ROOT / 'docs/SA-013/checkpoint1/wp3'
REFS = {'O50_B': ('docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds', 'docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'),
        'O25_taper': ('docs/SA-012/corrective/layouts/CM_O25_taper.gds', 'docs/SA-012/corrective/fine.json', 'CM_O25_taper')}
AUDITED = dict(A0='A0_reconstruction', A6='A6_split_allocation_site_capacity', A2='A2_interlock_row_trimmed',
               B_M1='B3_metal1_max_width', B_M2V2='B2_bus_extension_1um')
ALL = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0))
TEXTS = [(8, 25), (10, 25), (30, 25)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def external_preservation(ref, gds):
    """Metal3 (pads, headers, stripes), labels, and all G/B-net routing identical; device layers identical."""
    def load(g):
        ly = db.Layout(); ly.read(str(g)); t = ly.top_cell()
        reg = {k: db.Region(t.begin_shapes_rec(ly.layer(*v))).merged() for k, v in ALL.items()}
        tx = sorted((f'{a}/{b}', s.shape().text.string, s.shape().text.x, s.shape().text.y) for a, b in TEXTS
                    for s in t.begin_shapes_rec(ly.layer(a, b)) if s.shape().is_text())
        return reg, tx
    (ra, ta), (rb, tb) = load(ref), load(gds)
    rr, rc = R.resource_table(ref), R.resource_table(gds)
    gb = {n: {k: rr['nets'][n][k] == rc['nets'][n][k] for k in rr['nets'][n]} for n in ('G', 'B')}
    out = dict(metal3_xor_dbu2=int((ra['Metal3'] ^ rb['Metal3']).area()),
               device_layers_xor_dbu2={k: int((ra[k] ^ rb[k]).area()) for k in ('Activ', 'GatPoly', 'Cont')},
               labels_equal=ta == tb, gate_body_nets_identical=all(all(v.values()) for v in gb.values()),
               frozen_device_identity_equal=rr['frozen_device_identity'] == rc['frozen_device_identity'])
    out['ok'] = (out['metal3_xor_dbu2'] == 0 and not any(out['device_layers_xor_dbu2'].values()) and out['labels_equal']
                 and out['gate_body_nets_identical'] and out['frozen_device_identity_equal'])
    return out


def random_split(fam, rng, hmin):
    """Random per-plateau S heights within the site-capacity bounds, shifted so the S area equals the reference."""
    iv = P.stripe_plateaus(fam)
    cuts = [fam.bus_x[0]] + [0.5 * (iv[k][1] + iv[k + 1][0]) for k in range(len(iv) - 1)] + [fam.bus_x[1]]
    Ls = np.diff(cuts)
    ys0, ys1 = fam.bus_y['S']; yd1 = fam.bus_y['D'][1]
    lo = hmin['S']; hi = (yd1 - ys0 - P.GAP2) - hmin['D']
    h = rng.uniform(lo, hi)
    target = float(np.sum(Ls)) * (ys1 - ys0)
    a, b = -10.0, 10.0
    for _ in range(200):
        m = 0.5 * (a + b)
        (a, b) = (m, b) if np.sum(Ls * np.clip(h + m, lo, hi)) < target else (a, m)
    hs = np.clip(h + 0.5 * (a + b), lo, hi)
    return P.split_spec(fam, [ys0 + x for x in hs]), hs


def main():
    (OUT / 'layouts').mkdir(parents=True, exist_ok=True)
    out = dict(schema='peoc.sa013.pilot_candidates/1', decision='docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md s.5-8',
               rule_check='construction-level (proposals.check_rules); NOT the pinned DRC/LVS deck', orgs={})
    for org, (gds, recf, key) in REFS.items():
        ref = ROOT / gds
        rec = json.loads((ROOT / recf).read_text())['rows'][key]['record']['points'][0]
        wp3 = json.loads((WP3 / f'proposals_{org}.json').read_text())['proposals']
        fam = P.recognise(ref)
        res_ref = R.resource_table(ref)
        counts = {n: {k: res_ref['nets'][n][k]['cuts'] for k in ('Via1', 'Via2')} for n in ('S', 'D')}
        rows = {}
        dst = OUT / 'layouts' / f'{org}_REF.gds'; shutil.copyfile(ref, dst)
        rows['REF'] = dict(contract='reference', gds=str(dst.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(dst), source=gds,
                           byte_identical_to_source=sha(dst) == sha(ref), status='LEGAL')
        for tag, name in AUDITED.items():
            w = wp3[name]
            if w['status'] != 'LEGAL':
                rows[tag] = dict(status=w['status'], reasons=w['reasons'], audited=name); continue
            src = ROOT / w['gds']; dst = OUT / 'layouts' / f'{org}_{tag}.gds'; shutil.copyfile(src, dst)
            rows[tag] = dict(contract=w['contract'], audited=name, gds=str(dst.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(dst),
                             byte_identical_to_audited=sha(dst) == w['gds_sha256'] == sha(src), status='LEGAL', rules=w['rules'],
                             delta_vs_reference=w['resources']['delta_vs_reference'], prediction_dR_ohm=w['prediction']['dR_predicted_ohm'],
                             spec=w['spec'])
        # combined Contract B expansion
        spec = {'extend': {'S': 1.0, 'D': 1.0}, 'metal1_width': {'S': 0.30, 'D': 0.30}}
        dst = OUT / 'layouts' / f'{org}_B_COMB.gds'
        r = P.evaluate(ref, spec, dst, rec, contract='B')
        dm1, dm2 = rows['B_M1']['delta_vs_reference'], rows['B_M2V2']['delta_vs_reference']
        dc = r['resources']['delta_vs_reference']
        add = {n: {k: dm1[n][k] + dm2[n][k] for k in dm1[n]} for n in dm1}
        within = {n: {k: (dc[n][k] == add[n][k]) for k in dc[n]} for n in dc}
        rows['B_COMB'] = dict(contract='B', gds=str(dst.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(dst), status=r['status'],
                              reasons=r['reasons'], rules=r['rules'], delta_vs_reference=dc, prediction_dR_ohm=r['prediction']['dR_predicted_ohm'],
                              spec=spec, equals_sum_of_frozen_increments=all(all(v.values()) for v in within.values()))
        # matched non-sensitivity-guided control (Contract A)
        hmin = P.capacity_h_min(fam)
        tried = []
        for seed in range(6):
            split, hs = random_split(fam, np.random.default_rng(1000 + seed), hmin)
            spec = {'split': split, 'counts': counts, 'restore_area': True}
            dst = OUT / 'layouts' / f'{org}_CTRL.gds'
            r = P.evaluate(ref, spec, dst, rec, contract='A')
            tried.append(dict(seed=1000 + seed, status=r['status'], reasons=r['reasons'], heights_S_um=hs.tolist()))
            if r['status'] == 'LEGAL':
                rows['CTRL'] = dict(contract='A', gds=str(dst.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(dst), status='LEGAL',
                                    seed=1000 + seed, rules=r['rules'], delta_vs_reference=r['resources']['delta_vs_reference'],
                                    prediction_dR_ohm=r['prediction']['dR_predicted_ohm'], spec=P._jsonable(spec),
                                    construction='seeded uniform random S height per plateau within the Via1/Via2 site-capacity bounds, '
                                                 'shifted to the reference S area; same generator, trimming and area restoration as A6')
                break
        else:
            rows['CTRL'] = dict(status='NOT_GENERATED', reasons=['no LEGAL seed in 6'])
        rows['CTRL_attempts'] = tried
        # reference-lattice Via1 variants (identical split, counts and area restoration; Via1 cuts only on the reference column
        # lattice). Introduced after the O25 A6/CTRL coarse attempts failed the production mesher's terminal-footprint
        # conformity check (centred columns shifted the Via1/Cont overlap pattern); see docs/SA-013/pilot/diagnosis.json.
        for tag, base in (('A0L', None), ('A6L', 'A6'), ('CTRLL', 'CTRL')):
            if base and rows.get(base, {}).get('status') != 'LEGAL':
                continue
            spec = dict(rows[base]['spec']) if base else {}
            spec['via1_lattice'] = True
            if 'split' in spec:
                spec['split'] = [tuple(x) for x in spec['split']]
            dst = OUT / 'layouts' / f'{org}_{tag}.gds'
            r = P.evaluate(ref, spec, dst, rec, contract='A')
            rows[tag] = dict(contract='A', gds=str(dst.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(dst), status=r['status'], reasons=r['reasons'],
                             rules=r['rules'], delta_vs_reference=r['resources']['delta_vs_reference'],
                             prediction_dR_ohm=r['prediction']['dR_predicted_ohm'], spec=P._jsonable(spec), variant_of=base or 'REF',
                             via1_placement='reference column lattice')
        for tag, row in rows.items():
            if isinstance(row, dict) and row.get('status') == 'LEGAL' and tag != 'REF':
                row['external_preservation'] = external_preservation(ref, ROOT / row['gds'])
                if not row['external_preservation']['ok']:
                    row['status'] = 'REJECTED'; row.setdefault('reasons', []).append('external contact / G-B / device preservation failed')
        # manifests
        contract_b = {n: {k: max(dm1[n][k], 0) + max(dm2[n][k], 0) for k in dm1[n]} for n in ('S', 'D')}
        out['orgs'][org] = dict(
            reference=dict(gds=gds, gds_sha256=sha(ref), R_fine_30mA=rec['R_DS_on_ohm']),
            contract_A=dict(per_net_dbu2_and_cuts={n: {k: (v.get('area_dbu2', v.get('cuts'))) for k, v in d.items()} for n, d in res_ref['nets'].items()},
                            frozen_device_identity=res_ref['frozen_device_identity'], envelope_um=res_ref['bbox_um'],
                            rule='every per-net per-layer area (DBU^2) and per-net per-type cut count equal to the reference'),
            contract_B=dict(increments=dict(B_M1=dm1, B_M2V2=dm2), combined_limit=contract_b,
                            rule='B_M1 and B_M2V2 exactly as audited; combined <= sum per net and layer; no cross-net transfer; '
                                 'no new layer, feed, pad, device change or envelope increase'),
            candidates=rows)
        print(org, {k: (v.get('status'), v.get('gds_sha256', '')[:8], v.get('prediction_dR_ohm')) for k, v in rows.items() if isinstance(v, dict)})
        print('  comb==sum', rows['B_COMB'].get('equals_sum_of_frozen_increments'), 'ctrl tried', [t['status'] for t in tried])
    (OUT / 'candidates.json').write_text(json.dumps(P._jsonable(out), indent=1, default=float) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
