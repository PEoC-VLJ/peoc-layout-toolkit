"""SA-006 end-to-end optimisation run (CLI and KLayout dialog back end).

    python -m klayout_power_switch_extractor.optimisation.workflow <config.json>

config keys: gds, workdir, stage (1|2), problem ('R'|'E'), currents_a [I_ref, I_low] (all points
are evaluated for every candidate; 'point' selects the one optimised), point, budget, h_um,
cache_dir, progress, cancel_file, output_gds (explicit user choice; omitted = no export),
extra_starts [[label, vec]], stations, symmetric.
The progress file is rewritten after every evaluation; creating cancel_file stops the run
after the current evaluation (controlled cancellation); the best verified incumbent and the
complete archive are kept."""
from __future__ import annotations
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

import numpy as np

from . import geometry as G
from . import analytic
from . import em_scope
from .evaluate import Evaluator, EvalSettings, Cache
from .search import MetalSpace, PatternSearch, Problem, write_progress

GROUPS = ('near', 'mid', 'far')


def taper_start(struct, family, hmin=G.H_MIN_UM, hmax=G.H_MAX_UM):
    """Station midpoints of the SA-005 linear taper law (tall at the pad), extensions zero."""
    edges = G.station_edges(struct, family)
    h = [hmax - (hmax - hmin) * 0.5 * (a + b) / struct.wa for a, b in zip(edges, edges[1:])]
    mean_h = struct.header_area_by_net['S'] / struct.wa
    h = [v * mean_h / 5.0 for v in h] if abs(mean_h - 5.0) > 1e-9 else h
    return h + [0.0] * len(family.groups)


def uniform_start(struct, family):
    return G.vector_from_design(family, G.uniform_design(struct, family))


def current_weighted_start(struct, family, rec, point=0):
    """Physics-informed initial guess: header current profile I(s) of an evaluated (uniform)
    solution at the column-centre cuts -> station optimum w_i = clip(c sqrt(Q_i / L_i)) with the
    header area (analytic.station_optimum). Mean of the two nets (symmetric family). Optional
    initial guess only (not a certified optimum; s.4)."""
    secs = rec['points'][point]['em']['metal3_sections']
    edges = G.station_edges(struct, family)
    qs = []
    for net in ('S', 'D'):
        cuts = [(s['position_um'], abs(s['I_a'])) for s in secs
                if s['part'] == 'header' and s['kind'] == 'column_centre' and s['net'] == net and s.get('I_a') is not None]
        pad_rel = sorted(((x if net == 'S' else struct.wa - x), i) for x, i in cuts)
        xs = np.array([p for p, _ in pad_rel]); cur = np.array([i for _, i in pad_rel])
        fn = lambda s: np.interp(s, xs, cur)
        qs.append(analytic.station_q(edges, fn, n_sub=401))
    q = 0.5 * (qs[0] + qs[1])
    a_hdr = struct.header_area_by_net['S']
    w, info = analytic.station_optimum(edges, q, a_hdr, G.H_MIN_UM, G.H_MAX_UM)
    return [float(v) for v in w] + [0.0] * len(family.groups), dict(q=q.tolist(), info=info)


def classify(result, problem, bound=None, archive=None):
    if problem.kind == 'R':
        return 'OPTIMISED_LOCAL' if result.get('incumbent') and result['incumbent']['score']['valid'] else 'NO_VALID_CANDIDATE'
    if result.get('best_feasible'):
        return 'FEASIBLE_IN_DECLARED_SCOPE'
    if bound and bound['status'] == 'INFEASIBLE_PROVEN':
        return 'INFEASIBLE_PROVEN'
    valid = [e for e in (archive or []) if e.get('electrical') and e['score']['valid']]
    if valid and all(e['score']['violation_infinite'] for e in valid):
        return 'EM_UNKNOWN'
    if not valid:
        st = {e.get('status') for e in (archive or [])}
        if 'TARGET_UNREACHABLE' in st:
            return 'TARGET_UNREACHABLE'
        if 'RESOURCE_LIMIT' in st:
            return 'RESOURCE_LIMIT'
        return 'EVALUATION_FAILED'
    return 'NO_FEASIBLE_CANDIDATE_FOUND'


def run(cfg):
    cfg = dict(cfg)
    wd = Path(cfg['workdir']); wd.mkdir(parents=True, exist_ok=True)
    progress = Path(cfg.get('progress') or wd / 'progress.json')
    cancel_file = Path(cfg.get('cancel_file') or wd / 'CANCEL')
    if cancel_file.exists():
        cancel_file.unlink()
    cancel = lambda: cancel_file.exists()
    t0 = time.time()

    def state(**kw):
        rec = dict(dict(state='starting', config=cfg, wall_s=time.time() - t0), **kw)
        write_progress(progress, rec)

    try:
        struct = G.recognise(cfg['gds'])
    except G.UnsupportedLayout as exc:
        state(state='finished', termination='UNSUPPORTED_LAYOUT', reason=str(exc))
        return dict(status='UNSUPPORTED_LAYOUT', reason=str(exc))
    family = G.Family(stations=int(cfg.get('stations', 4)), groups=GROUPS if int(cfg.get('stage', 1)) == 2 else (),
                      symmetric=bool(cfg.get('symmetric', True)))
    settings = EvalSettings(currents_a=tuple(cfg['currents_a']), h_um=float(cfg.get('h_um', 0.15)),
                            vgs_v=float(cfg.get('vgs_v', 1.2)), vbs_v=float(cfg.get('vbs_v', 0.0)))
    problem = Problem(cfg.get('problem', 'R'), point=int(cfg.get('point', 0)), label=cfg.get('label', ''))
    cache = Cache(cfg.get('cache_dir') or wd / 'cache')
    ev = Evaluator(struct, settings, wd, cache=cache)
    space = MetalSpace(struct, family, h_steps=tuple(cfg.get('h_steps', (1.0, 0.5, 0.25, 0.125))),
                       e_steps=tuple(cfg.get('e_steps', (0.4, 0.2, 0.1, 0.05))))
    evaluate = lambda cand, origin: ev.evaluate(cand, family=family, label=origin, cancel=cancel)
    search = PatternSearch(space, evaluate, problem, budget=int(cfg.get('budget', 30)), archive_path=wd / 'archive.json',
                           progress_path=progress, cancel=cancel, name=cfg.get('label', 'search'))
    # SA-008 WP3: drain-side capacity proof (geometry only) for every prescribed current, before the search
    from . import capacity_proof
    from ..profiles.canonical import load_canonical
    proofs = {f'point{k}': capacity_proof.drain_capacity_proof(struct, family, i, stack=load_canonical())
              for k, i in enumerate(settings.currents_a)}
    state(state='running', structure=dict(name=struct.name, wa=struct.wa, stripes=len(struct.stripes), rows=struct.rows),
          capacity_proof={k: {x: v.get(x) for x in ('status', 'capacity_a', 'ratio', 'explanation', 'reason')} for k, v in proofs.items()})
    starts = [('uniform', uniform_start(struct, family)), ('taper4', taper_start(struct, family))]
    # current-weighted start needs the uniform solution (cached: costs at most one evaluation)
    sc, e, rec = search.try_point(starts[0][1], origin='start:uniform', level=0)
    cw_info = None
    if rec and rec.get('status') == 'OK':
        try:
            v, cw_info = current_weighted_start(struct, family, rec, point=problem.point)
            starts.append(('current_weighted', v))
        except Exception as exc:
            cw_info = dict(error=str(exc))
    for lab, v in cfg.get('extra_starts', []):
        starts.append((lab, list(v)))
    result = search.run(starts)
    bound = proofs[f'point{problem.point}'] if problem.kind == 'E' else None
    result.update(classification=classify(result, problem, bound, search.archive), capacity_proof=proofs, current_weighted=cw_info,
                  family=dict(stations=family.stations, groups=family.groups, symmetric=family.symmetric),
                  settings=settings.to_json(), problem=dict(kind=problem.kind, point=problem.point),
                  cache=dict(hits=cache.hits, misses=cache.misses, refused=cache.refused), structure=struct.name,
                  source_sha256_before=struct.gds_sha256, source_sha256_after=G.sha256(struct.gds))
    pick = result['best_feasible'] if problem.kind == 'E' and result.get('best_feasible') else result.get('incumbent')
    if pick:
        cand = space.materialise(pick['vec'], label='final')
        gds = wd / 'candidates' / f'{cand.geometry_hash[:16]}.gds'
        result['final'] = dict(vec=pick['vec'], geometry_hash=cand.geometry_hash, gds=str(gds), design=cand.design.to_json())
        if cfg.get('output_gds'):
            out = Path(cfg['output_gds'])
            if out.resolve() == Path(struct.gds).resolve():
                raise ValueError('output must not be the source layout')
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(gds, out)
            prov = json.loads(gds.with_suffix('.json').read_text(encoding='utf8'))
            prov.update(search=dict(name=result['name'], termination=result['termination'], classification=result['classification']))
            out.with_suffix('.json').write_text(json.dumps(prov, indent=1, default=str), encoding='utf8')
            result['final']['exported_gds'] = str(out)
    (wd / 'result.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf8')
    state(state='finished', termination=result['termination'], classification=result['classification'], result=str(wd / 'result.json'),
          distinct_evaluations=result['distinct_evaluations'], budget=result['budget'],
          incumbent=result.get('incumbent'), best_feasible=result.get('best_feasible'),
          problem=problem.kind,
          history=[dict(seq=e['seq'], score=e.get('score'), accepted=e.get('accepted'), status=e.get('status'), cache=e.get('cache'),
                        origin=e.get('origin')) for e in search.archive])
    return result


def main(argv=None):
    argv = argv or sys.argv[1:]
    cfg = json.loads(Path(argv[0]).read_text(encoding='utf8'))
    try:
        r = run(cfg)
        print(json.dumps(dict(termination=r.get('termination'), classification=r.get('classification'), final=r.get('final')), default=str))
    except Exception:
        tb = traceback.format_exc()
        Path(cfg.get('progress') or Path(cfg['workdir']) / 'progress.json').write_text(
            json.dumps(dict(state='finished', termination='EVALUATION_FAILED', error=tb), indent=1), encoding='utf8')
        print(tb, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
