"""SA-013 pilot s.8: pinned DRC/LVS bundles on the exact evaluated GDS (tools/sa003/drc_lvs.py, unchanged decks).

    python tools/sa013/pilot_verify.py ORG:TAG[,ORG:TAG...]

One bundle = main DRC + density + antenna + LVS (same function and record schema as tools/sa012/verify_bundles.bundle),
charged to docs/SA-013/pilot/ledger.json (drc_lvs_bundles, cap 6) BEFORE it runs. Output docs/SA-013/pilot/drc_lvs/<org>_<tag>.json.
A DRC/LVS failure excludes the candidate from the verified ranking; the record is kept. References: the SA-012 bundles on
the byte-identical GDS are reused (not re-run, not charged) - see REFERENCE_BUNDLES.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/sa003'))
sys.path.append(str(ROOT / 'tools/sa012'))
sys.path.append(str(Path(__file__).parent))
from drc_lvs import run_drc, run_lvs  # noqa: E402
from verify_bundles import devices  # noqa: E402
import pilot_run as PR  # noqa: E402

OUT = PR.EVID / 'drc_lvs'
WORK = PR.WORK / 'drc_lvs'
CDL = dict(O50_B=('Examples/sa005_benchmarks/PS_NG50.cdl', 'PS_NG50'), O25_taper=('Examples/sa012/SA12_NG50_O25x10.cdl', 'SA12_NG50_O25x10'))
REFERENCE_BUNDLES = dict(O50_B='docs/SA-012/checkpoint3/drc_lvs_B_O50_hist_methodC_best.json', O25_taper='docs/SA-012/corrective/drc_lvs_CM_O25_taper.json')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def bundle(org, tag):
    c = PR.cands()[org]['candidates'][tag]
    gds = ROOT / c['gds']
    assert sha(gds) == c['gds_sha256']
    cdl, cell = CDL[org]
    name = f'{org}_{tag}'
    L = PR.PilotLedger.open()
    idx = L.charge('drc_lvs_bundles', 1, f'drc_lvs:{name}', gds_sha256=c['gds_sha256'])
    t0 = time.time(); d = run_drc(gds, cell, WORK / name / 'drc', timeout=3600); t_drc = time.time() - t0
    t0 = time.time(); lv = run_lvs(gds, ROOT / cdl, cell, WORK / name / 'lvs', timeout=3600); t_lvs = time.time() - t0
    ext = lv.get('extracted_netlist')
    txt = ext if ext and '\n' in ext else (Path(ext).read_text(errors='replace') if ext and Path(ext).is_file() else '')
    devs = devices(txt)
    verified = bool(d['clean_device_and_routing'] and lv['match'])
    rec = dict(schema='peoc.sa013.pilot_drc_lvs/1', bundle=name, organisation=org, candidate=tag, contract=c.get('contract'), cell=cell,
               cdl=cdl, gds=c['gds'], gds_sha256=c['gds_sha256'],
               drc={k: v for k, v in d.items() if k not in ('main', 'density', 'antenna')},
               drc_decks={k: {kk: vv for kk, vv in d[k].items() if kk != 'report'} for k in ('main', 'density', 'antenna')},
               lvs={k: v for k, v in lv.items() if k != 'report'}, wall_s=dict(drc=t_drc, lvs=t_lvs),
               extracted_devices=dict(count=len(devs), parameter_sets=sorted({json.dumps({k: v for k, v in p.items() if k in ('w', 'l', 'ng', 'm', 'nf', 'as', 'ad', 'ps', 'pd')}, sort_keys=True) for p in devs})),
               verified=verified, ranking=('eligible for verified ranking' if verified else 'EXCLUDED from verified ranking (record kept)'),
               classification=('isolated device test cell: device/routing DRC clean' if d['clean_device_and_routing'] else
                               'device/routing DRC violations present') + '; chip-level density/fill excluded (not a fabrication-ready chip)')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{name}.json').write_text(json.dumps(rec, indent=1, default=str) + '\n', encoding='utf-8', newline='\n')
    PR.PilotLedger.open().complete(idx, status='OK' if verified else 'NOT_VERIFIED', wall_s=t_drc + t_lvs)
    print(name, 'DRC clean' if d['clean_device_and_routing'] else d.get('device_and_routing_violations'), 'LVS', lv['match'], len(devs),
          round(t_drc), round(t_lvs), flush=True)
    return rec


def summary():
    rows = {}
    for org, f in REFERENCE_BUNDLES.items():
        r = json.loads((ROOT / f).read_text())
        rows[f'{org}_REF'] = dict(organisation=org, candidate='REF', gds_sha256=r['gds_sha256'], drc_clean=r['drc']['clean_device_and_routing'],
                                  lvs_match=r['lvs']['match'], verified=bool(r['drc']['clean_device_and_routing'] and r['lvs']['match']),
                                  source=f, reused='SA-012 bundle on the byte-identical GDS (not re-run, not charged)',
                                  sha_matches_pilot_reference=r['gds_sha256'] == PR.cands()[org]['reference']['gds_sha256'])
    for p in sorted(OUT.glob('*.json')) if OUT.is_dir() else []:
        r = json.loads(p.read_text())
        rows[r['bundle']] = dict(organisation=r['organisation'], candidate=r['candidate'], contract=r['contract'], gds_sha256=r['gds_sha256'],
                                 drc_clean=r['drc']['clean_device_and_routing'], lvs_match=r['lvs']['match'], verified=r['verified'],
                                 devices=r['extracted_devices']['count'], source=str(p.relative_to(ROOT)).replace('\\', '/'))
    (PR.EVID / 'drc_lvs.json').write_text(json.dumps(dict(schema='peoc.sa013.pilot_drc_lvs_summary/1', bundles=rows,
                                                           note='construction-level LEGAL is screening only; verified = pinned DRC device/routing clean AND LVS match'),
                                                      indent=1) + '\n', encoding='utf-8', newline='\n')
    for k, v in rows.items():
        print(k, v['drc_clean'], v['lvs_match'], v['verified'])


if __name__ == '__main__':
    if sys.argv[1] != 'summary':
        for item in sys.argv[1].split(','):
            bundle(*item.split(':'))
    summary()
