"""SA-008 Test E: electrical non-regression.

    python tools/sa008/nonregression.py --code new  -> docs/SA-008/evidence/test_e_nonregression_new.json
    python tools/sa008/nonregression.py --code old  -> ..._old.json   (pre-SA-008 code from a detached worktree at b42bd2e)

Cases (same geometry, bias and mesh as the frozen records):
  passive  Examples/sa002_demo/drain_bus_probes.gds (A 9000/0 Metal2, B 9001/0 Metal1, h 0.1) and the Metal2 +0.1 um copy;
           reference SA-007 docs/SA-007/evidence/test_h_quickstart.json
  mosfet   NMOS_NG1_W5_L013 at VDS 0.1 V, VGS 1.2 V, h 0.15, mos_tt, 27 C, contact-row segmentation; reference same file
  ng10_em  PS_NG10 uniform stage-1 candidate, fixed current 6 / 0.75 mA, h 0.15, partitioned; reference the SA-006 cache
           record validation/sa006/cache_ng10 (label start:uniform); Metal3 section rows compared one by one
Copies and scratch: validation/sa008/nonreg_<code>."""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = ROOT / 'validation/sa008/worktree_b42bd2e'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run_cases(code_root, work):
    sys.path.insert(0, str(code_root))
    import klayout.db as db
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
    from klayout_power_switch_extractor.resistance.mos_extraction import MosSetup, NetBinding, MosOnResistanceExtraction
    from klayout_power_switch_extractor.optimisation import geometry as G, evaluate as E
    import klayout_power_switch_extractor as pkg
    work.mkdir(parents=True, exist_ok=True)
    out = dict(code_root=str(code_root), package_file=pkg.__file__, version=getattr(pkg, '__version__', None))
    # passive
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'; h0 = sha(src)
    a, b = ProbeSpec('9000/0', 'Metal2'), ProbeSpec('9001/0', 'Metal1')
    t = time.perf_counter()
    r1 = extract_probe_resistance(str(src), load_canonical(), a, b, mesh_size_um=0.1)
    ly = db.Layout(); ly.read(str(src)); top = ly.top_cell(); li = ly.layer(10, 0)
    m2 = db.Region(top.begin_shapes_rec(li)).sized(100)
    for c in ly.each_cell():
        c.shapes(li).clear()
    top.shapes(li).insert(m2)
    mod = work / 'drain_bus_probes_M2_plus_0p1.gds'; ly.write(str(mod))
    r2 = extract_probe_resistance(str(mod), load_canonical(), a, b, mesh_size_um=0.1)
    out['passive'] = dict(status=r1['status'], R_ohm=r1['resistance']['R_eff_ohm'], modified_status=r2['status'],
                          R_modified_ohm=r2['resistance']['R_eff_ohm'],
                          kcl=r1['conservation']['kcl_free_node_normalised'], power_balance=r1['conservation']['power_balance_relative'],
                          triangles=r1['numerics']['triangles'], footprint=(r1.get('footprint_conformity') or {}).get('status'),
                          source_unchanged=sha(src) == h0, wall_s=time.perf_counter() - t)
    # mosfet
    g = ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds'; h0 = sha(g); t = time.perf_counter()
    st = MosSetup(gate=NetBinding('marker', '9002/0'), body=NetBinding('marker', '9003/0'), mesh_size_um=0.15)
    x = MosOnResistanceExtraction(g, load_canonical(), st, workdir=work / 'mos_ng1')
    p = x.prepare()
    r = x.solve(0.1, 1.2, 0.0)
    out['mosfet'] = dict(prepare_status=p['status'], status=r.get('status'), R_DS_on_ohm=r.get('R_DS_on_ohm'),
                         I_D_a=(r.get('external') or {}).get('currents_into_network_a', {}).get('D'),
                         kcl=(r.get('kcl') or {}).get('max_relative'), power_balance=(r.get('power') or {}).get('balance_relative'),
                         triangles=(p.get('numerics') or {}).get('triangles'), footprint=(p.get('footprint_conformity') or {}).get('status'),
                         source_unchanged=sha(g) == h0, wall_s=time.perf_counter() - t)
    # NG10 scoped EM (uniform stage-1 candidate)
    ref = next(json.loads(Path(f).read_text(encoding='utf8')) for f in sorted(glob.glob(str(ROOT / 'validation/sa006/cache_ng10/*.json')))
               if json.loads(Path(f).read_text(encoding='utf8'))['label'] == 'start:uniform')
    struct = G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds')
    fam = G.Family(stations=4)
    cand = G.generate(struct, fam, G.uniform_design(struct, fam, 'start:uniform'))
    sset = ref['settings']
    settings = E.EvalSettings(currents_a=tuple(sset['currents_a']), h_um=sset['h_um'])
    t = time.perf_counter()
    ev = E.Evaluator(struct, settings, work / 'ng10', cache=E.Cache(work / 'ng10_cache'))
    rec = ev.evaluate(cand, family=fam, label='start:uniform')
    pts = []
    for k, (pn, po) in enumerate(zip(rec['points'], ref['points'])):
        rows = {s['id']: s for s in pn['em']['metal3_sections']}
        cmp_rows = []
        for so in po['em']['metal3_sections']:
            sn = rows.get(so['id'])
            cmp_rows.append(dict(id=so['id'], status_old=so['status'], status_new=sn and sn['status'], I_old=so.get('I_a'), I_new=sn and sn.get('I_a'),
                                 rel=(abs(sn['I_a'] - so['I_a']) / max(abs(so['I_a']), 1e-12) if sn and sn.get('I_a') is not None and so.get('I_a') is not None else None)))
        pts.append(dict(point=k, I_target_a=pn.get('I_target_a'), R_new=pn['R_DS_on_ohm'], R_sa006=po['R_DS_on_ohm'],
                        R_rel=abs(pn['R_DS_on_ohm'] - po['R_DS_on_ohm']) / po['R_DS_on_ohm'],
                        em_status_new=pn['em']['status'], em_status_sa006=po['em']['status'],
                        max_util_new=pn['em']['max_utilisation'], max_util_sa006=po['em']['max_utilisation'],
                        kcl=pn.get('kcl_max_relative'), power_balance=pn.get('power_balance_relative'),
                        metal3_rows=len(cmp_rows), status_mismatches=[c for c in cmp_rows if c['status_old'] != c['status_new']],
                        max_I_rel_nonzero=max((c['rel'] for c in cmp_rows if c['rel'] is not None and abs(c['I_old']) > 1e-9), default=None)))
    out['ng10_em'] = dict(geometry_hash=cand.geometry_hash, geometry_hash_sa006=ref['geometry_hash'], status=rec['status'], points=pts,
                          wall_s=time.perf_counter() - t)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--code', choices=('new', 'old'), required=True); ap.add_argument('--child', action='store_true')
    a = ap.parse_args()
    if a.code == 'old' and not a.child:
        if not WT.exists():
            subprocess.run(['git', 'worktree', 'add', '--detach', str(WT), 'b42bd2e'], cwd=ROOT, check=True)
        env = dict(os.environ, PYTHONPATH=str(WT))
        subprocess.run([sys.executable, __file__, '--code', 'old', '--child'], cwd=str(WT), env=env, check=True)
        return
    code_root = WT if a.code == 'old' else ROOT
    t0 = time.perf_counter()
    out = dict(schema='peoc.sa008.test_e/1', code=a.code, code_revision=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=code_root,
                                                                                      capture_output=True, text=True).stdout.strip(),
               **run_cases(code_root, ROOT / f'validation/sa008/nonreg_{a.code}'))
    q = json.loads((ROOT / 'docs/SA-007/evidence/test_h_quickstart.json').read_text(encoding='utf8'))
    out['references'] = dict(passive_R_ohm=q['passive']['R_copy_ohm'], passive_modified_R_ohm=q['passive']['R_modified_ohm'],
                             mosfet_R_ohm=q['mosfet']['R_DS_on_ohm'])
    out['relative_to_sa007'] = dict(passive=abs(out['passive']['R_ohm'] / q['passive']['R_copy_ohm'] - 1),
                                    passive_modified=abs(out['passive']['R_modified_ohm'] / q['passive']['R_modified_ohm'] - 1),
                                    mosfet=abs(out['mosfet']['R_DS_on_ohm'] / q['mosfet']['R_DS_on_ohm'] - 1) if out['mosfet']['R_DS_on_ohm'] else None)
    out['wall_s'] = time.perf_counter() - t0
    p = ROOT / f'docs/SA-008/evidence/test_e_nonregression_{a.code}.json'
    p.write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    print(a.code, out['code_revision'][:7], 'rel', out['relative_to_sa007'], 'footprint', out['passive']['footprint'], out['mosfet']['footprint'])
    for pt in out['ng10_em']['points']:
        print('  NG10 point', pt['point'], 'R_rel', pt['R_rel'], pt['em_status_new'], pt['em_status_sa006'], 'mismatches', len(pt['status_mismatches']),
              'maxIrel', pt['max_I_rel_nonzero'])
    print('wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
