"""SA-012 bounded NG50 pilot (decision docs/directives/SA-012_plan_acceptance.md; preregistration
docs/SA-012/checkpoint1/preregistration.json).

    python tools/sa012/pilot.py PHASE[,PHASE...]
    phases: smoke | capacity | init | search | fine | emfine | seg

Work (git-ignored): validation/sa012/pilot/. Evidence: docs/SA-012/pilot/<phase>.json. Every operating-point attempt is
charged to docs/SA-012/ledger.json BEFORE it runs (failed attempts count); a cache hit charges nothing and is logged.
One Evaluator call at two currents = one primary attempt + one low-current (EM) attempt. Every solve's scratch is
deleted afterwards (the cache record, candidate GDS and archive are kept). Source layouts: hash before/after."""
import hashlib
import json
import shutil
import sys
import time
import traceback
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'tools/sa012'))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402
from klayout_power_switch_extractor.optimisation import sa010_methods as M  # noqa: E402
from klayout_power_switch_extractor.optimisation import capacity_proof  # noqa: E402
from klayout_power_switch_extractor.optimisation.evaluate import Evaluator, EvalSettings, Cache  # noqa: E402
from klayout_power_switch_extractor.optimisation.search import PatternSearch, Problem  # noqa: E402
from klayout_power_switch_extractor.optimisation.workflow import taper_start, uniform_start  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from ledger import Ledger, BudgetExceeded  # noqa: E402

I_REF, I_LOW = 0.030, 0.00375
H_COARSE, H_FINE = 0.15, 0.075
TIMEOUT_S = 1800.0
SEARCH_BUDGET = 20                       # = the SA-010 per-method budget that produced the historical NG50 incumbents
DRIFT_TOL = 1e-5
WORK = ROOT / 'validation/sa012/pilot'
EVID = ROOT / 'docs/SA-012/pilot'
SOURCES = dict(O50=ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds', O25=ROOT / 'Examples/sa012/SA12_NG50_O25x10.gds',
               O25V2CAP=ROOT / 'Examples/sa012/SA12_NG50_O25x10_V2CAP.gds')
SA010 = ROOT / 'docs/SA-010/pilot/PS_NG50/pilot_PS_NG50.json'
MIN_FREE_SOLVE = 3e9
MIN_AVAIL_MEM = 2e9                      # peak RSS per attempt about 0.3 GB (smoke/init)
SETTINGS = EvalSettings(currents_a=(I_REF, I_LOW), h_um=H_COARSE, timeout_s=TIMEOUT_S)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / f'{name}.json').write_text(json.dumps(obj, indent=1, default=str) + '\n', encoding='utf8', newline='\n')


def load(name):
    p = EVID / f'{name}.json'
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def dir_bytes(p):
    return sum(f.stat().st_size for f in Path(p).rglob('*') if f.is_file()) if Path(p).exists() else 0


def r_of(rec, k=0):
    try:
        return float(rec['points'][k]['R_DS_on_ohm'])
    except Exception:
        return None


def brief(rec):
    """Compact record for evidence (raw records stay in the cache folders)."""
    pts = []
    for p in rec.get('points') or []:
        q = {k: v for k, v in p.items() if k != 'em'}
        em = p.get('em') or {}
        q['em'] = dict(status=em.get('status'), max_utilisation=em.get('max_utilisation'), max_violation=em.get('max_violation'),
                       by_layer=em.get('max_utilisation_by_layer'), coverage=em.get('coverage'))
        pts.append(q)
    return dict(label=rec.get('label'), status=rec.get('status'), cache=rec.get('cache'), geometry_hash=rec.get('geometry_hash'),
                wall_s=rec.get('wall_s'), peak_rss_bytes=rec.get('peak_rss_bytes'), invariants=rec.get('invariants'),
                area_error_by_net_um2=(rec.get('candidate') or {}).get('area_error_by_net_um2'), mesh=rec.get('mesh'),
                R_ohm=[r_of(rec, k) for k in range(len(rec.get('points') or []))], points=pts, diagnostics=rec.get('diagnostics'),
                reasons=rec.get('reasons'), error=rec.get('error'))


class Runner:
    """Evaluator + ledger: charge before a non-cached solve, complete afterwards, delete the solve scratch."""

    def __init__(self, struct, settings, workdir, cats, cache_dir=None):
        self.ev = Evaluator(struct, settings, workdir, cache=Cache(cache_dir or (Path(workdir) / 'cache')))
        self.cats = cats                                         # e.g. ('init_AD', 'em_low') for (I_ref, I_low)
        self.settings = settings

    def __call__(self, cand, label, family=M.FAMILY20, settings=None):
        settings = settings or self.settings
        L = Ledger.open()
        if cand.status == 'GENERATED':
            key, fields = self.ev.key(cand.geometry_hash, settings)
            if self.ev.cache.get(key, fields) is not None:
                L.hit(label, geometry_hash=cand.geometry_hash)
                return self.ev.evaluate(cand, settings=settings, family=family, label=label)
        else:
            return self.ev.evaluate(cand, settings=settings, family=family, label=label)
        if shutil.disk_usage(self.ev.workdir).free < MIN_FREE_SOLVE:
            raise RuntimeError('less than 3 GB free before a solve: stopped')
        import psutil
        if psutil.virtual_memory().available < MIN_AVAIL_MEM:       # actual available memory, not the nominal 24 GB ceiling
            raise RuntimeError(f'less than {MIN_AVAIL_MEM / 1e9:g} GB available memory before a solve: stopped')
        idx = [L.charge(c, 1, label, geometry_hash=cand.geometry_hash, shared_by=len(self.cats)) for c in self.cats]
        t0 = time.time()
        try:
            rec = self.ev.evaluate(cand, settings=settings, family=family, label=label)
        except Exception as exc:
            rec = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc(),
                       geometry_hash=cand.geometry_hash, label=label)
        wall = time.time() - t0
        L = Ledger.open()
        for k, i in enumerate(idx):
            L.complete(i, status=rec.get('status'), wall_s=wall, peak_rss_bytes=rec.get('peak_rss_bytes'),
                       R_ohm=r_of(rec, k), newton=((rec.get('points') or [{}])[k] if k < len(rec.get('points') or []) else {}).get('newton'))
        d = self.ev.workdir / 'runs' / cand.geometry_hash[:16]
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
        return rec


def struct_of(key):
    return G.recognise(SOURCES[key])


def sa010():
    return json.loads(SA010.read_text(encoding='utf8'))


def historical_candidates(sp):
    """Exact historical NG50 geometries from the SA-010 pilot (vectors materialised on the identical source)."""
    d = sa010()
    out = {}
    for name, vec, h in (('O50_hist_methodC_best', d['search']['C']['best_new']['vec'], d['search']['C']['best_new']['geometry_hash']),
                         ('O50_hist_methodB_best', d['search']['B']['best_new']['vec'], d['search']['B']['best_new']['geometry_hash']),
                         ('O50_analytic_taper', d['start']['vec'], None)):
        cand = sp.materialise(vec, label=name)
        out[name] = dict(cand=cand, vec=vec, archived_hash=h, exact=(h is None or cand.geometry_hash == h))
    return out


# ----------------------------------------------------------------------------- phases
def phase_smoke():
    """NG10-size pipeline and preflight: historical PS_NG10 and the 5 x 10 um debug cell, uniform Metal3, 6 mA (30 mA x 50/250),
    h 0.15 um, I_ref-equivalent only (one attempt each, decision cap 3)."""
    import psutil
    out = dict(phase='smoke', current_a=0.006, h_um=H_COARSE, rows=[], memory=dict(total_bytes=psutil.virtual_memory().total,
               available_bytes_at_start=psutil.virtual_memory().available), disk_free_bytes=shutil.disk_usage(ROOT).free)
    st = EvalSettings(currents_a=(0.006,), h_um=H_COARSE, timeout_s=TIMEOUT_S)
    fam = G.Family(stations=4, groups=())
    for name, path in (('PS_NG10', ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds'), ('SA12_NG10_O5x10', ROOT / 'Examples/sa012/SA12_NG10_O5x10.gds')):
        h0 = sha(path)
        struct = G.recognise(path)
        cand = G.generate(struct, fam, G.uniform_design(struct, fam))
        run = Runner(struct, st, WORK / 'smoke' / name, ('smoke_ng10',))
        rec = run(cand, f'smoke:{name}', family=fam)
        out['rows'].append(dict(name=name, source_sha256=h0, source_unchanged=sha(path) == h0, struct=dict(wa=struct.wa, stripes=len(struct.stripes)),
                                record=brief(rec)))
        print('smoke', name, rec.get('status'), r_of(rec), round(rec.get('wall_s') or 0, 1), rec.get('peak_rss_bytes'), flush=True)
    dump('smoke', out)


def phase_capacity():
    """Geometry-only revalidation of the drain cut-set capacity bound for every admitted topology (no solve)."""
    stack = load_canonical()
    out = dict(phase='capacity', proofs={})
    for key in ('O50', 'O25', 'O25V2CAP'):
        struct = struct_of(key)
        U = capacity_proof.maximal_union(struct, M.FAMILY20)
        out['proofs'][key] = dict(maximal_union_hash=G.region_hash(U), source=str(SOURCES[key].relative_to(ROOT)),
                                  bounds={f'{i * 1e3:g}mA': {k: v for k, v in capacity_proof.drain_capacity_proof(struct, M.FAMILY20, i, stack=stack).items()
                                                             if k in ('status', 'capacity_a', 'ratio', 'explanation', 'reason', 'preconditions', 'scope')}
                                          for i in (I_REF, I_LOW)})
        print('capacity', key, {k: v['status'] for k, v in out['proofs'][key]['bounds'].items()}, flush=True)
    dump('capacity', out)


def phase_init():
    hashes = {k: sha(p) for k, p in SOURCES.items()}
    out = dict(phase='init', settings=SETTINGS.to_json(), sources_sha256=hashes, rows={})
    s50 = struct_of('O50'); sp50 = M.CommonSpace(s50)
    s25 = struct_of('O25'); sp25 = M.CommonSpace(s25)
    s25c = struct_of('O25V2CAP'); sp25c = M.CommonSpace(s25c)
    hist = historical_candidates(sp50)
    out['historical_exact'] = {k: dict(exact=v['exact'], geometry_hash=v['cand'].geometry_hash, archived=v['archived_hash']) for k, v in hist.items()}
    plan = [('A_O50_uniform', 'O50', s50, sp50.materialise(uniform_start(s50, M.FAMILY20), 'A_O50_uniform'), 'run1'),
            ('A_O50_uniform_repeat', 'O50', s50, sp50.materialise(uniform_start(s50, M.FAMILY20), 'A_O50_uniform_repeat'), 'repeat'),
            ('B_O50_hist_methodC_best', 'O50', s50, hist['O50_hist_methodC_best']['cand'], 'run1'),
            ('B_O50_hist_methodB_best', 'O50', s50, hist['O50_hist_methodB_best']['cand'], 'run1'),
            ('O50_analytic_taper', 'O50', s50, hist['O50_analytic_taper']['cand'], 'run1'),
            ('C_O25_uniform', 'O25', s25, sp25.materialise(uniform_start(s25, M.FAMILY20), 'C_O25_uniform'), 'run1'),
            ('D_O25_analytic_taper', 'O25', s25, sp25.materialise(taper_start(s25, M.FAMILY20), 'D_O25_analytic_taper'), 'run1'),
            ('C_O25V2CAP_uniform', 'O25V2CAP', s25c, sp25c.materialise(uniform_start(s25c, M.FAMILY20), 'C_O25V2CAP_uniform'), 'run1')]
    for label, key, struct, cand, run_id in plan:
        if not (cand.status == 'GENERATED'):
            out['rows'][label] = dict(status='REJECTED_GEOMETRY', reasons=cand.reasons); continue
        hk = {'B_O50_hist_methodC_best': 'O50_hist_methodC_best', 'B_O50_hist_methodB_best': 'O50_hist_methodB_best',
              'O50_analytic_taper': 'O50_analytic_taper'}.get(label)
        if hk and not hist[hk]['exact']:
            out['rows'][label] = dict(status='HISTORICAL_NOT_REPRODUCED', geometry_hash=cand.geometry_hash, archived=hist[hk]['archived_hash'])
            continue
        wd =WORK / 'init' / key / run_id                   # the repeat has its own workdir and cache: never a cache hit
        run = Runner(struct, SETTINGS, wd, ('init_AD', 'em_low'))
        rec = run(cand, label)
        out['rows'][label] = dict(organisation=key, run=run_id, geometry_hash=cand.geometry_hash, record=brief(rec))
        print('init', label, rec.get('status'), [r_of(rec, 0), r_of(rec, 1)], round(rec.get('wall_s') or 0, 1), flush=True)
        dump('init', out)
    # repeatability (independent execution) and drift against the SA-010 archive (same geometry, same settings except timeout)
    a, b = out['rows'].get('A_O50_uniform'), out['rows'].get('A_O50_uniform_repeat')
    if a and b and a['record']['R_ohm'][0] and b['record']['R_ohm'][0]:
        out['repeatability'] = dict(rel_diff=[abs(x - y) / x for x, y in zip(a['record']['R_ohm'], b['record']['R_ohm'])], tol=DRIFT_TOL)
        out['repeatability']['pass'] = all(v <= DRIFT_TOL for v in out['repeatability']['rel_diff'])
    arch = {v['record']['geometry_hash']: v['record']['R_ohm'] for v in sa010()['init'].values()}
    for v in sa010()['search'].values():
        arch.setdefault(v['best_new']['geometry_hash'], [v['best_new']['R_ohm'], None])
    out['drift_vs_sa010_archive'] = {}
    for label, row in out['rows'].items():
        h = row.get('geometry_hash')
        if h in arch and row['record']['R_ohm'] and row['record']['R_ohm'][0]:
            out['drift_vs_sa010_archive'][label] = [abs(x - y) / y if (x is not None and y) else None for x, y in zip(row['record']['R_ohm'], arch[h])]
    out['sources_unchanged'] = {k: sha(p) == hashes[k] for k, p in SOURCES.items()}
    dump('init', out)


def phase_search():
    init = load('init')
    s25 = struct_of('O25'); sp25 = M.CommonSpace(s25)
    seeds = [('C_O25_uniform', uniform_start(s25, M.FAMILY20)), ('D_O25_analytic_taper', taper_start(s25, M.FAMILY20))]
    rs = {lab: init['rows'][lab]['record']['R_ohm'][0] for lab, _ in seeds}
    start_name = min(rs, key=lambda k: rs[k] if rs[k] is not None else 1e9)
    start = dict(seeds)[start_name]
    md = WORK / 'search' / 'O25_methodB'
    if md.exists():
        raise SystemExit(f'{md} exists: a search run is never resumed (budget accounting)')
    cdir = md / 'cache'; cdir.mkdir(parents=True)
    for f in (WORK / 'init' / 'O25' / 'run1' / 'cache').glob('*.json'):      # seeded with the O25 initialisation records only
        shutil.copyfile(f, cdir / f.name)
    run = Runner(s25, SETTINGS, md, ('search', 'em_low'), cache_dir=cdir)
    evaluate = lambda cand, origin: run(cand, f'search:{origin}')
    led = PatternSearch(sp25, evaluate, Problem('R'), budget=SEARCH_BUDGET, archive_path=md / 'archive.json', name='B', max_proposals=600)
    weights = lambda rec: M.station_weights(rec, s25, M.FAMILY20)
    scale = lambda rec: 0.088 / I_REF ** 2
    t = time.time()
    try:
        r, rn = M.run_b(led, sp25, start, weights, scale)
        err, diag = None, dict(proposals=rn.diag)
    except BudgetExceeded as exc:
        r, err, diag = dict(termination='LEDGER_CAP'), str(exc), None
    except Exception:
        r, err, diag = dict(termination='EXCEPTION'), traceback.format_exc(), None
    ent = led.archive
    el = [e for e in ent if e.get('electrical')]
    new = [e for e in el if e.get('cache') != 'HIT']
    curve, best = [], rs[start_name]
    for e in new:
        rr = (e.get('summary') or {}).get('points', [{}])[0].get('R_DS_on_ohm') if e.get('status') == 'OK' else None
        if rr is not None:
            best = min(best, rr)
        curve.append(dict(n=e.get('distinct_index'), R_ohm=rr, best_so_far_ohm=best, origin=e['origin'], status=e['status'], geometry_hash=e['geometry_hash'],
                          wall_s=(e.get('summary') or {}).get('wall_s')))
    okn = [(c['R_ohm'], c['n']) for c in curve if c['R_ohm'] is not None]
    bn = min(okn) if okn else None
    bn_e = next((e for e in new if e.get('distinct_index') == bn[1]), None) if bn else None
    out = dict(phase='search', method='SA-010 Method B (deterministic physics-guided), unchanged', organisation='O25', start=dict(name=start_name, R_ohm=rs[start_name]),
               seeds_R_ohm=rs, budget=SEARCH_BUDGET, termination=r.get('termination'), error=err, wall_s=time.time() - t,
               accounting=dict(proposals=len(ent), solver_calls=len(new), failed_calls=sum(1 for e in new if e['status'] != 'OK'),
                               cache_hits=sum(1 for e in el if e.get('cache') == 'HIT'),
                               duplicate_geometry=sum(1 for e in ent if e['status'] == 'DUPLICATE_GEOMETRY'),
                               rejected_geometry=sum(1 for e in ent if e['status'] == 'REJECTED_GEOMETRY'),
                               unique_geometries=len({e['geometry_hash'] for e in el})),
               curve=curve, diagnostics=diag,
               best_new=dict(R_ohm=bn[0], geometry_hash=bn_e['geometry_hash'], vec=bn_e['requested'], origin=bn_e['origin'],
                             improves_start=bn[0] < rs[start_name] * (1 - 1e-6)) if bn else None)
    if bn_e:
        rec = Cache(cdir).get(*run.ev.key(bn_e['geometry_hash']))
        out['best_new']['record'] = brief(rec) if rec else None
    dump('search', out)
    print('search', out['termination'], out['accounting'], out['best_new'] and out['best_new']['R_ohm'], flush=True)


def _fine_list():
    """Distinct finalists in priority order (decision s.8: A, B and promising alternatives)."""
    init, search = load('init'), load('search')
    s50 = struct_of('O50'); sp50 = M.CommonSpace(s50)
    s25 = struct_of('O25'); sp25 = M.CommonSpace(s25)
    s25c = struct_of('O25V2CAP'); sp25c = M.CommonSpace(s25c)
    hist = historical_candidates(sp50)
    rows = [('A_O50_uniform', 'O50', s50, sp50.materialise(uniform_start(s50, M.FAMILY20), 'A_O50_uniform')),
            ('B_O50_hist_methodC_best', 'O50', s50, hist['O50_hist_methodC_best']['cand'])]
    if search and search.get('best_new'):
        rows.append(('E_O25_methodB_best', 'O25', s25, sp25.materialise(search['best_new']['vec'], 'E_O25_methodB_best')))
    rows += [('C_O25_uniform', 'O25', s25, sp25.materialise(uniform_start(s25, M.FAMILY20), 'C_O25_uniform')),
             ('D_O25_analytic_taper', 'O25', s25, sp25.materialise(taper_start(s25, M.FAMILY20), 'D_O25_analytic_taper')),
             ('O50_analytic_taper', 'O50', s50, hist['O50_analytic_taper']['cand']),
             ('C_O25V2CAP_uniform', 'O25V2CAP', s25c, sp25c.materialise(uniform_start(s25c, M.FAMILY20), 'C_O25V2CAP_uniform')),
             ('B_O50_hist_methodB_best', 'O50', s50, hist['O50_hist_methodB_best']['cand'])]
    return rows


def phase_fine():
    st = EvalSettings(currents_a=(I_REF,), h_um=H_FINE, timeout_s=TIMEOUT_S)
    out = load('fine') or dict(phase='fine', settings=st.to_json(), rows={})
    seen = set()
    for label, key, struct, cand in _fine_list():
        if (key, cand.geometry_hash) in seen or label in out['rows']:     # geometry_hash covers the generated Metal3 only:
            continue                                                       # O25 and O25V2CAP share it, so dedup per organisation
        seen.add((key, cand.geometry_hash))
        run = Runner(struct, st, WORK / 'fine' / key, ('fine_primary',))
        try:
            rec = run(cand, f'fine:{label}')
        except BudgetExceeded as exc:
            out['stopped'] = str(exc); break
        out['rows'][label] = dict(organisation=key, geometry_hash=cand.geometry_hash, record=brief(rec))
        print('fine', label, rec.get('status'), r_of(rec), round(rec.get('wall_s') or 0, 1), flush=True)
        dump('fine', out)
    dump('fine', out)


def phase_emfine():
    """Low-current fine checks for the EM finalists and incumbents (A, B, E best, C uniform)."""
    st = EvalSettings(currents_a=(I_LOW,), h_um=H_FINE, timeout_s=TIMEOUT_S)
    out = load('emfine') or dict(phase='emfine', settings=st.to_json(), rows={})
    want = ('A_O50_uniform', 'B_O50_hist_methodC_best', 'E_O25_methodB_best', 'C_O25_uniform')
    for label, key, struct, cand in _fine_list():
        if label not in want or label in out['rows']:
            continue
        run = Runner(struct, st, WORK / 'emfine' / key, ('em_low',))
        try:
            rec = run(cand, f'emfine:{label}')
        except BudgetExceeded as exc:
            out['stopped'] = str(exc); break
        out['rows'][label] = dict(organisation=key, geometry_hash=cand.geometry_hash, record=brief(rec))
        print('emfine', label, rec.get('status'), r_of(rec), round(rec.get('wall_s') or 0, 1), flush=True)
        dump('emfine', out)
    dump('emfine', out)


def phase_seg():
    """Finger-segmentation sensitivity at physically comparable segment lengths (1.0 and 2.5 um per segment, i.e. k = W_f / 1.0
    and W_f / 2.5): B (O50) and the best O25 design, h 0.15 um, I_ref."""
    out = load('seg') or dict(phase='seg', rows={})
    fl = {lab: (key, struct, cand) for lab, key, struct, cand in _fine_list()}
    o25 = 'E_O25_methodB_best' if 'E_O25_methodB_best' in fl else 'C_O25_uniform'
    wf = dict(O50=5.0, O25=10.0)
    for seg_um in (1.0, 2.5):
        for label in ('B_O50_hist_methodC_best', o25):
            key, struct, cand = fl[label]
            k = int(round(wf[key] / seg_um))
            tag = f'{label}@{seg_um:g}um'
            if tag in out['rows']:
                continue
            st = EvalSettings(currents_a=(I_REF,), h_um=H_COARSE, timeout_s=TIMEOUT_S, segments=str(k))
            run = Runner(struct, st, WORK / 'seg' / f'{key}_{k}', ('segmentation',))
            try:
                rec = run(cand, f'seg:{tag}')
            except BudgetExceeded as exc:
                out['stopped'] = str(exc); break
            out['rows'][tag] = dict(organisation=key, segment_length_um=seg_um, width_segments=k, geometry_hash=cand.geometry_hash, record=brief(rec))
            print('seg', tag, rec.get('status'), r_of(rec), round(rec.get('wall_s') or 0, 1), flush=True)
            dump('seg', out)
    dump('seg', out)


if __name__ == '__main__':
    for ph in sys.argv[1].split(','):
        dict(smoke=phase_smoke, capacity=phase_capacity, init=phase_init, search=phase_search, fine=phase_fine, emfine=phase_emfine,
             seg=phase_seg)[ph]()
