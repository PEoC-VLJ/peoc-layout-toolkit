"""SA-012 corrective campaign: exact per-net Metal3 matched comparison (docs/directives/SA-012_pilot_assessment.md s.3-7).

    python tools/sa012/corrective.py PHASE[,PHASE...]
    phases: contract | bundles | psp | coarse | fine | low | seg

Corrected designs (no search): O25 and O25V2CAP, each with uniform and legal analytical taper collectors, independent
S/D header profiles, per-net Metal3 = the O50 anchor per-net area exactly (DBU^2). A and B stay the exact historical
geometries; their pilot records are reused only where the full identity (geometry hash, GDS hash, settings, operating
point, stack/runtime/code fingerprints) matches.

Ledger: docs/SA-012/corrective/ledger.json (CorrectiveLedger; original pilot ledger closed, untouched).
Work (git-ignored): validation/sa012/corrective/. Evidence: docs/SA-012/corrective/."""
import hashlib
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'tools/sa012'))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402
from klayout_power_switch_extractor.optimisation import exact_area as X  # noqa: E402
from ledger import CorrectiveLedger, BudgetExceeded  # noqa: E402

I_REF, I_LOW = 0.030, 0.00375
H_COARSE, H_FINE = 0.15, 0.075
TIMEOUT_S = 1800.0
EVID = ROOT / 'docs/SA-012/corrective'
WORK = ROOT / 'validation/sa012/corrective'
ANCHOR = ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'
ORGS = dict(O25=('Examples/sa012/SA12_NG50_O25x10.gds', 'Examples/sa012/SA12_NG50_O25x10.cdl'),
            O25V2CAP=('Examples/sa012/SA12_NG50_O25x10_V2CAP.gds', 'Examples/sa012/SA12_NG50_O25x10_V2CAP.cdl'))
DESIGNS = [('CM_O25_uniform', 'O25', 'uniform'), ('CM_O25_taper', 'O25', 'taper'),
           ('CM_O25V2CAP_uniform', 'O25V2CAP', 'uniform'), ('CM_O25V2CAP_taper', 'O25V2CAP', 'taper')]
MIN_MEM, MIN_DISK = 2e9 + 1e9, 3e9 + 1e9      # reserves (2 GB / 3 GB) + 1 GB preflight headroom (peak RSS ~0.4 GB measured)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / f'{name}.json').write_text(json.dumps(obj, indent=1, default=str) + '\n', encoding='utf8', newline='\n')


def load(name, base=EVID):
    p = base / f'{name}.json'
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def resources_ok(tag):
    import psutil
    mem, disk = psutil.virtual_memory().available, shutil.disk_usage(ROOT).free
    if mem < MIN_MEM or disk < MIN_DISK:
        raise RuntimeError(f'{tag}: preflight refused (available memory {mem / 1e9:.2f} GB < {MIN_MEM / 1e9:g} or free disk '
                           f'{disk / 1e9:.2f} GB < {MIN_DISK / 1e9:g})')
    return dict(available_memory_bytes=mem, free_disk_bytes=disk)


def designs():
    """-> {name: (org, kind, matched_struct, candidate, floors)} built deterministically from the sources."""
    anchor = G.recognise(ANCHOR)
    T = X.exact_targets(anchor)
    out = {}
    for name, org, kind in DESIGNS:
        s = G.recognise(ROOT / ORGS[org][0])
        fl = X.via_landing_floor(s)
        h = X.uniform_heights(s, T) if kind == 'uniform' else X.taper_heights(s, T, fl['floor_um'])[0]
        cand = X.build(s, T, h, floors=fl['floor_um'], label=name)
        out[name] = dict(org=org, kind=kind, struct=s, matched=X.matched_struct(s, T), cand=cand, floors=fl, targets=T, heights=h)
    return out


# ----------------------------------------------------------------------------- contract (geometry only, no solve)
def phase_contract():
    anchor = G.recognise(ANCHOR)
    T = X.exact_targets(anchor)
    hsrc = {k: sha(ROOT / v[0]) for k, v in ORGS.items()}
    hsrc['O50'] = sha(ANCHOR)
    out = dict(schema='peoc.sa012.corrective_contract/1', decision='docs/directives/SA-012_pilot_assessment.md s.3',
               written_before='any corrective electrical evaluation',
               targets=dict(per_net_metal3_dbu2=T, per_net_metal3_um2={k: v * 1e-6 for k, v in T.items()}, dbu_um=G.DBU, grid_um=G.GRID_UM,
                            source='union of the anchor PS_NG50.gds Metal3 polygons connected to each pad (integer DBU^2), not a report value'),
               construction=dict(module='klayout_power_switch_extractor/optimisation/exact_area.py', family='20 equal pad-relative stations per net, '
                                 'independent S/D profiles, stage 1 (header heights only), H in [max(1.0, Via2 floor), 9.0] um',
                                 exact_repair='one repair station split into two grid-width sub-steps differing by 5 nm; residual 0 DBU^2',
                                 uniform='h = header target / WA per net (single 5 nm jog for exactness)',
                                 taper='KKT optimum of sum Q_i/h_i for a uniformly loaded one-ended collector, per net, with the Via2 floors '
                                       '(analytic.station_optimum), error-diffusion snapping'),
               invariants=['non-Metal3 layers and texts XOR-empty vs the organisation source (frozen lower-layer resources)',
                           'pads, stripes, Via2 count unchanged', 'Via2 enclosure Vn.c and end-cap Vn.c1', 'inside routing envelope',
                           '5 nm grid, Manhattan', 'two nets, no floating metal, no short', 'Metal3 width/space/notch/area prefilter',
                           'per-net Metal3 area == target exactly (DBU^2)'],
               reuse_rule='A and B pilot records are reused only if geometry hash, candidate GDS sha256, evaluation settings, operating '
                          'point and stack/runtime/code fingerprints match the corrective evaluator',
               attempt_plan=dict(coarse_primary=[d[0] for d in DESIGNS], fine_primary=[d[0] for d in DESIGNS], fine_low=[d[0] for d in DESIGNS],
                                 segmentation='best corrected design (fine 30 mA) at 1.0 and 2.5 um per segment, h 0.15, paired with the '
                                              'pilot B records at the same settings',
                                 psp_reference=['O50 per-finger equipotential', 'O25 per-finger equipotential', 'O50 aggregate w=250u ng=50',
                                                'O25 aggregate w=250u ng=25'],
                                 drc_lvs_bundles=[d[0] for d in DESIGNS], gui_electrical='<= 2 (WP5 native verification)'),
               caps=CorrectiveLedger.CAPS, sources_sha256=hsrc, designs={})
    WORK.mkdir(parents=True, exist_ok=True)
    lay = EVID / 'layouts'; lay.mkdir(parents=True, exist_ok=True)
    for name, d in designs().items():
        c = d['cand']
        row = dict(organisation=d['org'], kind=d['kind'], status=c.status, reasons=c.reasons, geometry_hash=c.geometry_hash,
                   requested_heights_um=d['heights'], drawn_heights_um=c.design.h, repair_jog=c.snapping.get('repair_jog'),
                   header_steps=c.header_steps, header_targets_dbu2=X.header_targets_dbu2(d['struct'], d['targets']),
                   via2_landing_floor_um=d['floors']['floor_um'], via2_cuts_in_header_band=d['floors']['cuts_in_band'],
                   area_by_net_um2=c.area_by_net, area_error_by_net_dbu2={k: round(v * 1e6) for k, v in c.area_error_by_net.items()})
        if c.status == 'GENERATED':
            gds = lay / f'{name}.gds'
            G.write_gds(d['matched'], c, gds, provenance=dict(label=name, contract='SA-012 corrective per-net matched'))
            inv = G.check_invariants(d['matched'], gds, family=X.FAMILY_EXACT)
            ly = __import__('klayout.db', fromlist=['db']).Layout(); ly.read(str(gds))
            reg = __import__('klayout.db', fromlist=['db']).Region(ly.top_cell().begin_shapes_rec(ly.layer(*G.M3))).merged()
            gds_area = X.net_area_dbu2(reg, d['struct'])
            row.update(gds=str(gds.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(gds), invariants=inv['checks'], invariants_ok=inv['ok'],
                       per_net_area_from_gds_dbu2=gds_area, exact_match_from_gds={k: gds_area[k] == T[k] for k in T},
                       bbox_um=str(ly.top_cell().dbbox()), cell=ly.top_cell().name)
        out['designs'][name] = row
        print(name, c.status, c.reasons, row.get('invariants_ok'), row.get('exact_match_from_gds'), c.geometry_hash[:12], flush=True)
    out['representable'] = all(r['status'] == 'GENERATED' and r.get('invariants_ok') and all(r['exact_match_from_gds'].values())
                               for r in out['designs'].values())
    out['sources_unchanged'] = {k: sha(ROOT / v[0]) == hsrc[k] for k, v in ORGS.items()} | {'O50': sha(ANCHOR) == hsrc['O50']}
    dump('contract', out)
    print('representable', out['representable'], out['sources_unchanged'])


# ----------------------------------------------------------------------------- DRC/LVS on the corrected geometries
def phase_bundles():
    import verify_bundles as vb
    con = load('contract')
    out = load('bundles') or dict(rows={})
    for name, org, _ in DESIGNS:
        if name in out['rows']:
            continue
        r = con['designs'][name]
        L = CorrectiveLedger.open()
        idx = L.charge('drc_lvs_bundles', 1, name, gds_sha256=r['gds_sha256'])
        t = time.time()
        rec = vb.bundle(name, ROOT / r['gds'], ROOT / ORGS[org][1], kind='corrective', cell=r['cell'], charge=False)
        CorrectiveLedger.open().complete(idx, status='DONE', wall_s=time.time() - t, drc_clean=rec['drc']['clean_device_and_routing'],
                                         lvs_match=rec['lvs']['match'])
        out['rows'][name] = dict(drc_clean=rec['drc']['clean_device_and_routing'], lvs_match=rec['lvs']['match'], devices=rec['extracted_devices'],
                                 gds_sha256=rec['gds_sha256'], evidence=f'docs/SA-012/corrective/drc_lvs_{name}.json')
        dump('bundles', out)
    out['all_verified'] = all(v['drc_clean'] and v['lvs_match'] for v in out['rows'].values())
    dump('bundles', out)
    print('bundles', {k: (v['drc_clean'], v['lvs_match']) for k, v in out['rows'].items()})


# ----------------------------------------------------------------------------- FEM-PSP (matched current)
class Runner:
    def __init__(self, struct, settings, workdir, cat):
        from klayout_power_switch_extractor.optimisation.evaluate import Evaluator, Cache
        self.ev = Evaluator(struct, settings, workdir, cache=Cache(Path(workdir) / 'cache'))
        self.settings, self.cat = settings, cat

    def __call__(self, cand, label):
        import psutil
        L = CorrectiveLedger.open()
        key, fields = self.ev.key(cand.geometry_hash, self.settings)
        if self.ev.cache.get(key, fields) is not None:
            L.hit(label, geometry_hash=cand.geometry_hash)
            return self.ev.evaluate(cand, settings=self.settings, family=X.FAMILY_EXACT, label=label)
        pre = resources_ok(label)
        idx = L.charge(self.cat, 1, label, geometry_hash=cand.geometry_hash, preflight=pre)
        t0 = time.time()
        mem_min = [psutil.virtual_memory().available]
        import threading
        stop = threading.Event()

        def watch():                                     # monitor during execution (sampled every 2 s)
            while not stop.wait(2.0):
                mem_min[0] = min(mem_min[0], psutil.virtual_memory().available)
        th = threading.Thread(target=watch, daemon=True); th.start()
        try:
            rec = self.ev.evaluate(cand, settings=self.settings, family=X.FAMILY_EXACT, label=label)
        except Exception as exc:
            rec = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc(),
                       geometry_hash=cand.geometry_hash, label=label)
        finally:
            stop.set(); th.join()
        wall = time.time() - t0
        p0 = (rec.get('points') or [{}])[0]
        CorrectiveLedger.open().complete(idx, status=rec.get('status'), wall_s=wall, peak_rss_bytes=rec.get('peak_rss_bytes'),
                                         min_available_memory_bytes=mem_min[0], free_disk_after_bytes=shutil.disk_usage(ROOT).free,
                                         R_ohm=p0.get('R_DS_on_ohm'), error=rec.get('error'),
                                         iterations='NOT_RECORDED (not exposed by the accepted evaluator interface)')
        d = self.ev.workdir / 'runs' / cand.geometry_hash[:16]
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
        return rec


def brief(rec):
    sys.path.append(str(ROOT / 'tools/sa012'))
    from pilot import brief as b
    return b(rec)


def _settings(currents, h, segments='contacts'):
    from klayout_power_switch_extractor.optimisation.evaluate import EvalSettings
    return EvalSettings(currents_a=currents, h_um=h, timeout_s=TIMEOUT_S, segments=segments)


def _run_phase(phase, currents, h, cat, names=None):
    out = load(phase) or dict(phase=phase, settings=_settings(currents, h).to_json(), rows={})
    D = designs()
    for name, org, _ in DESIGNS:
        if (names and name not in names) or name in out['rows']:
            continue
        d = D[name]
        run = Runner(d['matched'], _settings(currents, h), WORK / phase / org, cat)
        try:
            rec = run(d['cand'], f'{phase}:{name}')
        except BudgetExceeded as exc:
            out['stopped'] = str(exc); break
        out['rows'][name] = dict(organisation=org, geometry_hash=d['cand'].geometry_hash, record=brief(rec))
        print(phase, name, rec.get('status'), (rec.get('points') or [{}])[0].get('R_DS_on_ohm'), round(rec.get('wall_s') or 0, 1), flush=True)
        dump(phase, out)
        if rec.get('status') != 'OK':
            out['stopped'] = f'{name}: {rec.get("status")} {rec.get("error")}'; dump(phase, out); break
    dump(phase, out)


def phase_coarse():
    _run_phase('coarse', (I_REF,), H_COARSE, 'coarse_primary')


def phase_fine():
    _run_phase('fine', (I_REF,), H_FINE, 'fine_primary')


def phase_low():
    _run_phase('low', (I_LOW,), H_FINE, 'fine_low')


def phase_seg():
    fine = load('fine')
    ok = {k: v['record']['R_ohm'][0] for k, v in fine['rows'].items() if v['record']['R_ohm'] and v['record']['R_ohm'][0]}
    best = min(ok, key=ok.get)
    D = designs()[best]
    out = load('seg') or dict(phase='seg', design=best, rows={})
    wf = 10.0
    for seg_um in (1.0, 2.5):
        tag = f'{best}@{seg_um:g}um'
        if tag in out['rows']:
            continue
        k = int(round(wf / seg_um))
        st = _settings((I_REF,), H_COARSE, segments=str(k))
        run = Runner(D['matched'], st, WORK / 'seg' / f'{D["org"]}_{k}', 'segmentation')
        try:
            rec = run(D['cand'], f'seg:{tag}')
        except BudgetExceeded as exc:
            out['stopped'] = str(exc); break
        out['rows'][tag] = dict(segment_length_um=seg_um, width_segments=k, geometry_hash=D['cand'].geometry_hash, record=brief(rec))
        print('seg', tag, rec.get('status'), (rec.get('points') or [{}])[0].get('R_DS_on_ohm'), flush=True)
        dump('seg', out)
    dump('seg', out)


if __name__ == '__main__':
    phases = dict(contract=phase_contract, bundles=phase_bundles, coarse=phase_coarse, fine=phase_fine, low=phase_low, seg=phase_seg,
                  psp=lambda: __import__('psp_audit').main())       # tools/sa012/psp_audit.py
    for ph in sys.argv[1].split(','):
        phases[ph]()
