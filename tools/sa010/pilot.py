"""SA-010 bounded electrical pilot (one seed; Checkpoint 1 decision, docs/directives/SA-010_checkpoint1_decision.md).

Usage: python tools/sa010/pilot.py PS_NG50|PS_NG200 [--phase init,search,fine]
Work: validation/sa010/pilot/<case>/ (git-ignored). Evidence: docs/SA-010/pilot/<case>/*.json.
Phases (preregistered in docs/SA-010/pilot/preregistration_amended.json):
  init    capacity-proof revalidation (geometry only), common initialisation: uniform, manual SA-005 (exact), analytic taper
          (projected), SA-006 R1/R2/Elow2 (exact) in the common family, plus Eref2 external in its exact original geometry;
          archive drift check (|R_new - R_archive| / R_archive per operating point, tolerance 1e-5). The common start is the
          best valid common-space seed at I_ref. Costs reported separately (not search budget).
  search  A, B, C from the same start; each with its own cache seeded with the initialisation records only; budget 20
          solver calls (cache misses, failures included) per method.
  fine    h = 0.075 um, I_ref only, distinct finalists (<= 8): start, best of A/B/C, Eref2 external, manual if distinct.
Source layouts are never modified (hash before/after)."""
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402
from klayout_power_switch_extractor.optimisation import sa010_methods as M  # noqa: E402
from klayout_power_switch_extractor.optimisation import capacity_proof  # noqa: E402
from klayout_power_switch_extractor.optimisation.evaluate import Evaluator, EvalSettings, Cache  # noqa: E402
from klayout_power_switch_extractor.optimisation.search import PatternSearch, Problem  # noqa: E402
from klayout_power_switch_extractor.optimisation.workflow import taper_start, uniform_start  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402

CURRENTS = dict(PS_NG50=(0.030, 0.00375), PS_NG200=(0.120, 0.015))
GP_MODE = dict(PS_NG50='residual', PS_NG200='direct')       # offline selection (offline_gp_validation.json), frozen before the pilot
BUDGET, SEED, DRIFT_TOL, H_FINE, MAX_FINE = 20, 20261203, 1e-5, 0.075, 8
MANUAL = [8.6, 7.8, 7.0, 6.2, 5.4, 4.6, 3.8, 3.0, 2.2, 1.4]


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(obj, indent=1, default=str).encode('utf8'))


def r_of(rec, k=0):
    try:
        return float(rec['points'][k]['R_DS_on_ohm'])
    except Exception:
        return None


def em_of(rec, k):
    try:
        em = rec['points'][k].get('em') or {}
        return dict(status=em.get('status'), max_utilisation=em.get('max_utilisation'), max_violation=em.get('max_violation'),
                    by_layer=em.get('max_utilisation_by_layer'), coverage=em.get('coverage'))
    except Exception:
        return None


def brief(rec):
    return dict(status=rec.get('status'), cache=rec.get('cache'), geometry_hash=rec.get('geometry_hash'), wall_s=rec.get('wall_s'),
                peak_rss_bytes=rec.get('peak_rss_bytes'), invariants=rec.get('invariants'),
                area_error_by_net_um2=(rec.get('candidate') or {}).get('area_error_by_net_um2'), mesh=rec.get('mesh'),
                R_ohm=[r_of(rec, k) for k in range(len(rec.get('points') or []))],
                setpoint_relative_error=[p.get('setpoint_relative_error') for p in rec.get('points') or []],
                kcl_max_relative=[p.get('kcl_max_relative') for p in rec.get('points') or []],
                em=[em_of(rec, k) for k in range(len(rec.get('points') or []))], diagnostics=rec.get('diagnostics'))


SCRATCH = dict(deleted_bytes=0, runs=0)
MIN_FREE_BYTES = 4e9      # at start. SA-006 verify.py uses 10 GB without per-solve cleanup; here every solve's scratch is deleted
MIN_FREE_SOLVE = 3e9      # right after it (peak need < 1 GB), and every solve is refused below 3 GB free (clean stop, nothing cached)


class DiskLow(RuntimeError):
    pass


def evaluate_clean(ev, cand, **kw):
    """Evaluator.evaluate, then delete this candidate's solver scratch (runs/<hash16>) after a solve; the cache record,
    candidate GDS and archive are kept (SA-006 scratch policy). Deleted bytes are counted."""
    if shutil.disk_usage(ev.workdir).free < MIN_FREE_SOLVE:
        raise DiskLow(f'less than {MIN_FREE_SOLVE / 1e9:.0f} GB free before a solve: stopped')
    rec = ev.evaluate(cand, **kw)
    if rec.get('cache') == 'MISS':
        d = ev.workdir / 'runs' / cand.geometry_hash[:16]
        if d.is_dir():
            SCRATCH['deleted_bytes'] += dir_bytes(d); SCRATCH['runs'] += 1
            shutil.rmtree(d, ignore_errors=True)
    return rec


def dir_bytes(p):
    return sum(f.stat().st_size for f in Path(p).rglob('*') if f.is_file()) if Path(p).exists() else 0


def archive_by_hash(case):
    out = {}
    for f in (ROOT / f'validation/sa006/{case}/cache').glob('*.json'):
        r = json.loads(f.read_text(encoding='utf8'))
        out.setdefault(r.get('geometry_hash'), r)
    return out


def setup(case):
    src = ROOT / f'Examples/sa005_benchmarks/{case}.gds'
    struct = G.recognise(src)
    sp = M.CommonSpace(struct)
    I = CURRENTS[case]
    settings = EvalSettings(currents_a=I, h_um=0.15)
    return src, struct, sp, I, settings


def seeds(case, struct):
    out = [('uniform', uniform_start(struct, M.FAMILY20), 'exact; SA-006 4-station representable'),
           ('manual_SA005', [v for v in MANUAL for _ in range(2)] + [0.0, 0.0, 0.0], 'exact (all-layer XOR 0); not 4-station representable'),
           ('analytic_taper_projected', taper_start(struct, M.FAMILY20), 'projected SA-005 linear law at 20 station midpoints (labelled)')]
    for fin in ('R1', 'R2', 'Elow2'):
        d = json.loads((ROOT / f'Examples/sa006_results/{case}_{fin}.json').read_text(encoding='utf8'))['candidate']['design']
        out.append((f'SA006_{fin}', [v for v in d['h']['S'] for _ in range(5)] + [float(d['e'].get('S', {}).get(g, 0.0)) for g in M.FAMILY20.groups],
                    'exact; SA-006 4-station representable'))
    return out


FAMILY4 = G.Family(stations=4, groups=M.FAMILY20.groups)


def eref2_candidate(case, struct):
    """Eref2 in its EXACT original geometry: regenerated with the SA-006 family it came from (4 stations, stage 2, repair on
    the 7.75 um station) from the same source; accepted only if the Metal3 geometry hash equals the archived one. (The SA-006
    output GDS carries no pad labels, so it cannot be re-recognised as a source layout.)"""
    side = json.loads((ROOT / f'Examples/sa006_results/{case}_Eref2.json').read_text(encoding='utf8'))
    d = side['candidate']['design']
    cand = G.generate(struct, FAMILY4, G.Design({k: tuple(v) for k, v in d['h'].items()}, d['e'], 'Eref2_external'))
    if cand.status != 'GENERATED' or cand.geometry_hash != side['geometry_hash']:
        raise RuntimeError(f'Eref2 not reproduced exactly: {cand.status} {cand.geometry_hash} != {side["geometry_hash"]}')
    return cand, side


def four_station_representable(vec):
    return all(len({round(v, 6) for v in vec[5 * b:5 * b + 5]}) == 1 for b in range(4))


# ----------------------------------------------------------------------------- phases
def phase_init(case, wd, out):
    src, struct, sp, I, settings = setup(case)
    stack = load_canonical()
    t = time.time()
    cp = {}
    for nm, fam in (('sa006_4station_stage2', G.Family(stations=4, groups=M.FAMILY20.groups)), ('sa010_common20', M.FAMILY20)):
        U = capacity_proof.maximal_union(struct, fam)
        cp[nm] = dict(maximal_union_hash=G.region_hash(U),
                      proofs={f'{i * 1e3:g}mA': {k: v for k, v in capacity_proof.drain_capacity_proof(struct, fam, i, stack=stack).items()
                                                 if k in ('status', 'capacity_a', 'ratio', 'explanation', 'reason', 'preconditions', 'scope')}
                              for i in I})
    cp['same_maximal_union'] = cp['sa006_4station_stage2']['maximal_union_hash'] == cp['sa010_common20']['maximal_union_hash']
    cp['same_status'] = all(cp['sa006_4station_stage2']['proofs'][k]['status'] == cp['sa010_common20']['proofs'][k]['status'] for k in cp['sa010_common20']['proofs'])
    cp['argument'] = ('The proof depends on the family only through its maximal union U (pads, stripes, both header bands at H_MAX over '
                      '[0, WA], every extension box at e_max) and the bounds H in [H_MIN, H_MAX], e in [0, e_max]. The 20-station family has '
                      'the same bounds and envelope, so every design d of it satisfies F <= M3(d) <= U with the same U; the proof applies '
                      'unchanged if and only if U is identical (checked by region hash).')
    cp['wall_s'] = time.time() - t
    out['capacity_proof_revalidation'] = cp
    ev = Evaluator(struct, settings, wd / 'init', cache=Cache(wd / 'cache_init'))
    arch = archive_by_hash(case)
    init = {}
    t0 = time.time()
    for name, vec, note in seeds(case, struct):
        cand = sp.materialise(vec, label=name)
        rec = evaluate_clean(ev, cand, family=M.FAMILY20, label=f'init:{name}')
        a = arch.get(cand.geometry_hash)
        drift = None
        if a is not None and rec.get('status') == 'OK':
            drift = [dict(I_a=I[k], R_new=r_of(rec, k), R_archive=r_of(a, k), rel=abs(r_of(rec, k) - r_of(a, k)) / r_of(a, k)) for k in range(len(I))]
        init[name] = dict(vec=list(cand.design.h['S']) + [cand.design.e.get('S', {}).get(g, 0.0) for g in M.FAMILY20.groups] if cand.design else vec,
                          requested=vec, note=note, candidate_status=cand.status, reasons=cand.reasons, four_station_representable=four_station_representable(vec),
                          record=brief(rec), archive_record=a is not None, drift=drift)
        print(case, 'init', name, cand.status, rec.get('status'), r_of(rec), rec.get('cache'), round(rec.get('wall_s') or 0, 1), flush=True)
    eref = ROOT / f'Examples/sa006_results/{case}_Eref2.gds'
    sha0 = G.sha256(eref)
    cand, side = eref2_candidate(case, struct)
    rec = evaluate_clean(ev, cand, family=FAMILY4, label='init:Eref2_external')
    a = arch.get(side['geometry_hash'])
    init['Eref2_external'] = dict(note='exact original SA-006 geometry (regenerated in its own 4-station stage-2 family, geometry hash equal to the '
                                       'archived one), identical settings; NOT representable in the common family (0.0155 um^2 Metal3 XOR: SA-006 '
                                       'repair quantum on a 7.75 um station); not a search start',
                                  geometry_hash_equals_archived=cand.geometry_hash == side['geometry_hash'],
                                  record=brief(rec), archive_record=a is not None, gds=eref.relative_to(ROOT).as_posix(), gds_unchanged=G.sha256(eref) == sha0,
                                  drift=[dict(I_a=I[k], R_new=r_of(rec, k), R_archive=r_of(a, k), rel=abs(r_of(rec, k) - r_of(a, k)) / r_of(a, k))
                                         for k in range(len(I))] if a is not None and rec.get('status') == 'OK' else None)
    print(case, 'init Eref2_external', rec.get('status'), r_of(rec), flush=True)
    out['init'] = init
    uniq = {v['record']['geometry_hash']: v['record'] for v in init.values()}
    out['init_aliases'] = {h: [k for k, v in init.items() if v['record']['geometry_hash'] == h] for h in uniq}
    out['init_cost'] = dict(wall_s_this_run=time.time() - t0, solver_calls=len(uniq), wall_s_of_solves=sum(float(r.get('wall_s') or 0) for r in uniq.values()),
                            note='one solve per distinct geometry (aliases share it); the init phase was restarted once after the Eref2 '
                                 'loading fix, already solved seeds were cache hits of the first run (first-run log validation/sa010/pilot/PS_NG50_run1_eref2_failure.log; NG200 had no restart unless stated)',
                            storage_bytes=dir_bytes(wd / 'init') + dir_bytes(wd / 'cache_init'))
    rels = [d['rel'] for v in init.values() for d in (v.get('drift') or [])]
    out['drift'] = dict(tolerance=DRIFT_TOL, metric='|R_new - R_archive| / R_archive per operating point, same geometry hash, same settings (h 0.15)',
                        n=len(rels), max_rel=max(rels) if rels else None, within=all(r <= DRIFT_TOL for r in rels) if rels else None)
    valid = [(v['record']['R_ohm'][0], k) for k, v in init.items() if k != 'Eref2_external' and v['record']['status'] == 'OK']
    r0, k0 = min(valid)
    out['start'] = dict(name=k0, R_ohm=r0, vec=init[k0]['vec'])
    best4 = min((v['record']['R_ohm'][0], k) for k, v in init.items() if v.get('four_station_representable') and v['record']['status'] == 'OK')
    out['parameterisation_effect'] = dict(best_4station_representable_seed=dict(name=best4[1], R_ohm=best4[0]), best_common_seed=dict(name=k0, R_ohm=r0),
                                          dR_ohm=r0 - best4[0],
                                          definition='gain from the expanded design space without any search: best common seed minus best seed '
                                                     'representable in the SA-006 4-station family (both solved now, h 0.15, I_ref)')


def phase_search(case, wd, out):
    src, struct, sp, I, settings = setup(case)
    start = out['start']['vec']
    weights = lambda rec: M.station_weights(rec, struct, M.FAMILY20)
    scale = lambda rec: 0.088 / I[0] ** 2
    res = {}
    for m in ('A', 'B', 'C'):
        md = wd / f'method_{m}'
        if md.exists():
            raise SystemExit(f'{md} exists: a method run is never resumed (budget accounting)')
        cdir = md / 'cache'; cdir.mkdir(parents=True)
        for f in (wd / 'cache_init').glob('*.json'):
            shutil.copyfile(f, cdir / f.name)
        ev = Evaluator(struct, settings, md, cache=Cache(cdir))
        evaluate = lambda cand, origin, ev=ev: evaluate_clean(ev, cand, family=M.FAMILY20, label=origin)
        led = PatternSearch(sp, evaluate, Problem('R'), budget=BUDGET, archive_path=md / 'archive.json', name=m, max_proposals=600)
        t = time.time()
        diag = None
        try:
            if m == 'A':
                r = led.run([('common', start)])
            elif m == 'B':
                r, run = M.run_b(led, sp, start, weights, scale)
                diag = dict(proposals=run.diag)
            else:
                r, run = M.run_c(led, sp, start, weights, scale, M.gp_subprocess, mode=GP_MODE[case], seed=SEED)
                diag = dict(proposals=run.diag, gp=run.gp_log, mode=GP_MODE[case])
            err = None
        except Exception:
            r, err = dict(termination='EXCEPTION'), traceback.format_exc()
        wall = time.time() - t
        ent = led.archive
        el = [e for e in ent if e.get('electrical')]
        new = [e for e in el if e.get('cache') != 'HIT']
        curve, best = [], out['start']['R_ohm']
        for e in new:
            rr = (e.get('summary') or {}).get('points', [{}])[0].get('R_DS_on_ohm') if e.get('status') == 'OK' else None
            if rr is not None:
                best = min(best, rr)
            sw = float((e.get('summary') or {}).get('wall_s') or 0.0)
            curve.append(dict(n=e.get('distinct_index'), time_s=e['time_s'], solve_wall_s=sw, end_time_s=e['time_s'] + sw, R_ohm=rr, best_so_far_ohm=best, origin=e['origin'], status=e['status']))
        okn = [(c['R_ohm'], c['n']) for c in curve if c['R_ohm'] is not None]
        best_new = min(okn) if okn else None
        bn_entry = next((e for e in new if e.get('distinct_index') == best_new[1]), None) if best_new else None
        hit_cost = 0.0
        for e in el:
            if e.get('cache') == 'HIT':
                hit_cost += float((e.get('summary') or {}).get('wall_s') or 0.0)
        res[m] = dict(termination=r.get('termination'), error=err, wall_s=wall,
                      accounting=dict(budget=BUDGET, proposals=len(ent), solver_calls=len(new), failed_calls=sum(1 for e in new if e['status'] != 'OK'),
                                      cache_hits=sum(1 for e in el if e.get('cache') == 'HIT'),
                                      duplicate_geometry=sum(1 for e in ent if e['status'] == 'DUPLICATE_GEOMETRY'),
                                      rejected_geometry=sum(1 for e in ent if e['status'] == 'REJECTED_GEOMETRY'),
                                      unique_geometries=len({e['geometry_hash'] for e in el}),
                                      equivalent_uncached_wall_s=sum(float((e.get('summary') or {}).get('wall_s') or 0.0) for e in el),
                                      cache_hit_saved_wall_s=hit_cost),
                      start=dict(name=out['start']['name'], R_ohm=out['start']['R_ohm']),
                      best_new=dict(R_ohm=best_new[0], n=best_new[1], origin=bn_entry['origin'], geometry_hash=bn_entry['geometry_hash'],
                                    vec=bn_entry['requested'], drawn=bn_entry.get('drawn'), four_station_representable=four_station_representable(bn_entry['requested']),
                                    improves_start=best_new[0] < out['start']['R_ohm'] * (1 - 1e-6)) if best_new else None,
                      best_verified=dict(R_ohm=min(out['start']['R_ohm'], best_new[0] if best_new else 1e9)),
                      curve=curve, diagnostics=diag, storage_bytes=dir_bytes(md),
                      peak_rss_bytes_max=max([float((e.get('summary') or {}).get('peak_rss') or 0) for e in el] + [0.0]))
        if bn_entry:
            rec = Cache(cdir).get(*ev.key(bn_entry['geometry_hash']))
            res[m]['best_new']['record'] = brief(rec) if rec else None
        res[m]['peak_rss_bytes_max'] = max([b.get('peak_rss_bytes') or 0 for b in [json.loads(f.read_text(encoding='utf8')) for f in cdir.glob('*.json')]] + [0])
        print(case, m, r.get('termination'), res[m]['accounting'], 'best new', best_new, flush=True)
        out.setdefault('search', {})[m] = res[m]
        dump(ROOT / f'docs/SA-010/pilot/{case}/pilot_{case}.json', out)


def phase_fine(case, wd, out):
    src, struct, sp, I, settings = setup(case)
    fine = EvalSettings(currents_a=(I[0],), h_um=H_FINE)
    ev = Evaluator(struct, fine, wd / 'fine', cache=Cache(wd / 'cache_fine'))
    fin = [('start:' + out['start']['name'], out['start']['vec'])]
    for m in ('A', 'B', 'C'):
        b = (out.get('search', {}).get(m) or {}).get('best_new')
        if b:
            fin.append((f'best_new_{m}', b['vec']))
    fin.append(('manual_SA005', out['init']['manual_SA005']['requested']))
    rows, seen = [], {}
    for name, vec in fin:
        cand = sp.materialise(vec, label=name)
        if cand.geometry_hash in seen:
            seen[cand.geometry_hash].append(name); continue
        seen[cand.geometry_hash] = [name]
        if len(rows) >= MAX_FINE - 1:
            break
        coarse = next((m_['best_new']['record'] for m_ in out.get('search', {}).values() if m_.get('best_new') and m_['best_new']['geometry_hash'] == cand.geometry_hash
                       and m_['best_new'].get('record')), None)
        rec = evaluate_clean(ev, cand, family=M.FAMILY20, label=f'fine:{name}')
        rows.append(dict(names=seen[cand.geometry_hash], geometry_hash=cand.geometry_hash, record=brief(rec), R_fine_ohm=r_of(rec)))
        print(case, 'fine', name, rec.get('status'), r_of(rec), round(rec.get('wall_s') or 0, 1), flush=True)
    cand, side = eref2_candidate(case, struct)
    rec = evaluate_clean(ev, cand, family=FAMILY4, label='fine:Eref2_external')
    rows.append(dict(names=['Eref2_external'], geometry_hash=cand.geometry_hash, record=brief(rec), R_fine_ohm=r_of(rec)))
    coarse = {}
    for k, v in out['init'].items():
        coarse[v['record']['geometry_hash']] = v['record']['R_ohm'][0]
    for m_ in out.get('search', {}).values():
        if m_.get('best_new'):
            coarse[m_['best_new']['geometry_hash']] = m_['best_new']['R_ohm']
    ref = rows[0]
    for r in rows:
        r['R_coarse_ohm'] = coarse.get(r['geometry_hash'])
        if r is ref or r['R_fine_ohm'] is None or ref['R_fine_ohm'] is None or r['R_coarse_ohm'] is None:
            continue
        dfin, dco = r['R_fine_ohm'] - ref['R_fine_ohm'], r['R_coarse_ohm'] - ref['R_coarse_ohm']
        u = abs(dfin - dco)
        r['paired_vs_start'] = dict(dR_fine_ohm=dfin, dR_coarse_ohm=dco, paired_mesh_uncertainty_ohm=u,
                                    verdict='IMPROVED' if dfin < 0 and abs(dfin) > u else ('WORSE' if dfin > 0 and abs(dfin) > u else 'INDISTINGUISHABLE'))
    out['fine'] = dict(h_um=H_FINE, I_a=I[0], rows=rows, storage_bytes=dir_bytes(wd / 'fine') + dir_bytes(wd / 'cache_fine'),
                       solver_calls=sum(1 for r in rows if r['record']['cache'] == 'MISS'),
                       wall_s=sum(float(r['record']['wall_s'] or 0) for r in rows if r['record']['cache'] == 'MISS'))


def main():
    case = sys.argv[1]
    phases = (sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'init,search,fine').split(',')
    # work directory: PEOC_SA010_WORK (outside the OneDrive-synchronised project: the sync of solver scratch slowed NG200 ~6x),
    # else validation/sa010/pilot. Location only; numerics and cache keys do not depend on it.
    import os
    wd = Path(os.environ.get('PEOC_SA010_WORK') or ROOT / 'validation/sa010/pilot') / case; wd.mkdir(parents=True, exist_ok=True)
    out_wd = str(wd)
    ev_path = ROOT / f'docs/SA-010/pilot/{case}/pilot_{case}.json'
    out = json.loads(ev_path.read_text(encoding='utf8')) if ev_path.is_file() else dict(schema='peoc.sa010.pilot/1', case=case, seed=SEED,
                                                                                         budget_per_method=BUDGET, gp_mode=GP_MODE[case])
    src = ROOT / f'Examples/sa005_benchmarks/{case}.gds'
    sha0 = G.sha256(src)
    out['work_dir'] = out_wd
    free = shutil.disk_usage(wd).free
    if free < MIN_FREE_BYTES:
        raise SystemExit(f'only {free / 1e9:.1f} GB free on the work disk: refused (needs {MIN_FREE_BYTES / 1e9:.0f} GB)')
    for ph in phases:
        t = time.time()
        {'init': phase_init, 'search': phase_search, 'fine': phase_fine}[ph](case, wd, out)
        out.setdefault('phase_wall_s', {})[ph] = time.time() - t
        out.setdefault('scratch_deleted', {})[ph] = dict(SCRATCH); SCRATCH.update(deleted_bytes=0, runs=0)
        out['source_unchanged'] = G.sha256(src) == sha0
        dump(ev_path, out)
        print(case, 'phase', ph, 'done', round(time.time() - t), 's', flush=True)


if __name__ == '__main__':
    main()
