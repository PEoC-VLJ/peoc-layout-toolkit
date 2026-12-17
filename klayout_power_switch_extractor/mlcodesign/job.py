"""Multilayer & Via co-design worker jobs (separate KLayout batch process; same lifecycle, limits, cancellation and
process-tree stop as the Resistance Explorer and Device + Metal3 co-design workers).

Every request is checked at the backend boundary (mlcodesign.scope) before anything is generated or evaluated.

Kinds:
  prepare   frozen configuration (reference identity, fixed devices, contract, budgets, envelope, profile), deterministic
            candidates of the requested audited recipes (fixed-resource Contract A and expanded-resource Contract B kept
            apart), construction / representability / budget / DRC-LVS statuses, resource deltas, frozen-current predictions,
            geometry snapshots. Geometry only; no solve.
  evaluate  matched-current nonlinear FEM-PSP evaluation (production Evaluator._solve, official PSP103) of selected evaluable
            candidates at the requested currents and mesh. Accounting: 'operational' (default; an independent job record,
            never a campaign ledger, never dependent on historical allocations) or 'scientific_verification' (refused: the
            SA-013 pilot ledger is closed and holds no allocation for interactive evaluations). Resource preflight before
            every candidate; cooperative cancellation between operating points; fields kept for the field viewer.
            evaluator='stub' (only with PEOC_CODESIGN_ALLOW_STUB=1) runs the lifecycle without a solve (STUB_OK, no resistance,
            never ranked)."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from ..codesign.job import _append, _cancelled, _stub_point

PILOT_LEDGER = 'docs/SA-013/pilot/ledger.json'


def config_digest(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()


def make_config(job):
    """Frozen input configuration (decision s.6 A). Everything a candidate or a result depends on, with its digest."""
    from . import references as REF
    from .scope import canonical_profile
    org, c = job['organisation'], job['contract']
    budgets = REF.zero_budget() if c == 'A' else {n: {k: float(v) if k.startswith('Metal') else int(v) for k, v in d.items()}
                                                      for n, d in job['budgets'].items()}
    cfg = dict(schema='peoc.sa013.mlcodesign_config/1', organisation=org, reference=REF.identity(org), contract=c,
               contract_rule=('A: every per-net per-layer area (DBU^2) and per-net per-type cut count equal to the reference' if c == 'A'
                              else 'B: per-net increments within the configured budgets (<= frozen SA-013 Contract B limit); '
                                   'no cross-net transfer, no new layer, feed, pad, device change or envelope increase'),
               budgets=budgets, budget_units=dict(Metal1='um2', Metal2='um2', Metal3='um2', Via1='cuts', Via2='cuts'),
               contract_b_limit=REF.contract_b_limit(org), frozen_manifest=dict(path=REF.FROZEN_MANIFEST[0], sha256=REF.FROZEN_MANIFEST[1]),
               recipes=list(job['recipes']), profile=canonical_profile(),
               operating_point=dict(vgs_v=1.2, vbs_v=0.0, corner='mos_tt', temperature_c=27.0, model='official PSP103'))
    cfg['digest'] = config_digest(cfg)
    return cfg


def ledger_state():
    """Read-only state of the closed SA-013 pilot ledger (never written here)."""
    from ..codesign.family import ROOT
    try:
        d = json.loads((ROOT / PILOT_LEDGER).read_text(encoding='utf8'))
        used = sum(v for k, v in d['totals'].items() if k != 'drc_lvs_bundles')
        return dict(path=PILOT_LEDGER, used=used, cap=d['caps']['operating_points_total'], interactive_allocation=0)
    except Exception as exc:
        return dict(path=PILOT_LEDGER, error=f'{type(exc).__name__}: {exc}')


def accounting_refusal(mode, n_points):
    if mode == 'operational':
        return None
    if mode == 'scientific_verification':
        s = ledger_state()
        return (f"Scientific-verification accounting refused: the SA-013 pilot ledger ({s.get('used', '?')}/{s.get('cap', '?')} "
                'operating points) is closed and holds no allocation for interactive evaluations; nothing was started. '
                'Use normal operation (independent job record).')
    return f'accounting mode {mode!r} unknown'


def prepare(job, status):
    from .recipes import make_candidate, reference_candidate
    from .verification import registry
    status('frozen configuration (reference identity, budgets)')
    cfg = make_config(job)
    wd = Path(job['workdir'])
    reg = registry()
    out = dict(kind='prepare', config=cfg, candidates={})
    status('reference (pinned bytes)')
    r = reference_candidate(cfg, wd, reg)
    out['candidates'][r['name']] = r
    for rc in job['recipes']:
        if _cancelled(job):
            out['cancelled'] = True; return out
        status(f'generating {rc} (deterministic, construction rules, representability, budget)')
        d = make_candidate(cfg, rc, wd, reg)
        out['candidates'][d['name']] = d
    return out


def _fresh(rec):
    """Reasons the prepared candidate file no longer matches its record (empty = fresh)."""
    from ..codesign.job import candidate_snapshot
    from ..multilayer.resources import sha256
    p = Path(rec.get('gds') or '')
    if not p.is_file():
        return ['the candidate GDS is missing']
    if sha256(p) != rec.get('gds_sha256'):
        return ['the candidate GDS bytes differ from the prepared record']
    snap = (rec.get('snapshot') or {}).get('snapshot')
    if snap and candidate_snapshot(p).get('snapshot') != snap:
        return ['the candidate geometry differs from the prepared snapshot']
    return []


def evaluate(job, status):
    from ..codesign.operations import preflight
    from ..resistance import em_screening
    from . import references as REF
    from .scope import canonical_profile
    from .verification import registry, status_of
    stub = job.get('evaluator') == 'stub'
    prof = canonical_profile()
    cfg = job['config']
    org = cfg['organisation']
    out = dict(kind='evaluate', results={}, cancelled=False, accounting=job.get('accounting', 'operational'),
               evaluator='stub' if stub else 'fem_psp', profile=prof, config_digest=cfg.get('digest'))
    g = accounting_refusal(out['accounting'], len(job['names']) * len(job['currents_a']))
    if g:
        return dict(out, refused=True, reasons=[g])
    reg = registry()
    ev = ref_cand = refck = None
    if not stub:
        from ..optimisation.evaluate import Evaluator, EvalSettings
        try:
            struct, ref_cand, refck = REF.evaluation_objects(org, Path(job['workdir']))
        except Exception as exc:
            return dict(out, refused=True, reasons=[f'reference unavailable: {type(exc).__name__}: {exc}'])
        st = EvalSettings(currents_a=tuple(job['currents_a']), h_um=job['h_um'], timeout_s=job.get('timeout_s', 1800.0))
        ev = Evaluator(struct, st, Path(job['workdir']) / 'eval', keep=True)
        out['fingerprints'] = ev.fp
    for name in job['names']:
        rec = job['candidates'][name]
        if _cancelled(job):
            out['cancelled'] = True
            out['results'][name] = dict(status='CANCELLED', note='not attempted (cancelled before this candidate)'); continue
        why = _fresh(rec)
        if why:
            out['results'][name] = dict(status='STALE_REFUSED', reason='; '.join(why)); continue
        if not rec.get('evaluable'):
            out['results'][name] = dict(status='REFUSED_NOT_EVALUABLE', reason=rec.get('status')); continue
        ver = status_of(rec['gds_sha256'], reg)
        res = dict(status=None, points=[], verification=ver, gds_sha256=rec['gds_sha256'], organisation=org, recipe=rec['recipe'],
                   contract=rec['contract'], resource_class=rec['resource_class'], h_um=job['h_um'], reference_check=refck)
        why, meas = preflight(job['workdir'])
        if why:                                         # resource safeguard: nothing is run for this candidate (fail closed)
            res.update(status='REFUSED_RESOURCES', error='; '.join(why), resources=meas)
            out['results'][name] = res; continue
        t0 = time.time()
        if stub:
            pts = []
            for i in job['currents_a']:
                if _cancelled(job):
                    out['cancelled'] = True; pts.append(dict(I_target_a=i, status='CANCELLED', eval_status='CANCELLED')); continue
                status(f'{name}: STUB point at {i * 1e3:.4g} mA (no solve)')
                p = _stub_point(job, name, i)['points'][0]
                pts.append(dict(p, I_target_a=i, eval_status=p.get('status')))
            r = dict(status='STUB_OK' if all(p.get('eval_status') == 'STUB_OK' for p in pts) else 'CANCELLED', points=pts,
                     fingerprints=dict(code='STUB', evaluator='stub'))
        else:
            status(f"{name}: official LVS, mesh h = {job['h_um']} um, matched-current FEM-PSP at "
                   f"{', '.join(f'{i * 1e3:g}' for i in job['currents_a'])} mA")
            try:
                r = ev._solve(Path(rec['gds']), f"{name.replace(':', '_')}_{job['h_um']}", ev.settings, cand=ref_cand,
                              cancel=lambda: _cancelled(job))
            except Exception as exc:
                r = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}', points=[])
            r.pop('_extraction', None)
            r['fingerprints'] = ev.fp
        wall = time.time() - t0
        for k, p in enumerate(r.get('points') or []):
            fs = p.pop('_field', None)
            pt = {q: v for q, v in p.items() if not q.startswith('_')}
            i = pt.get('I_target_a', job['currents_a'][min(k, len(job['currents_a']) - 1)])
            pt.update(I_target_a=i, mesh_h_um=job['h_um'], gds_sha256=rec['gds_sha256'],
                      eval_status=pt.get('eval_status') or ('OK' if pt.get('status') == 'OK' else pt.get('status')),
                      provenance=dict(fingerprints=r.get('fingerprints'), profile=prof, evaluator=out['evaluator'],
                                      accounting=out['accounting'], config_digest=cfg.get('digest')))
            if fs is not None:
                pt['_field'] = fs
                if not stub:
                    try:
                        pt['_em_screen'] = em_screening.screen(fs)
                    except Exception as exc:
                        pt['_em_screen'] = None; pt['em_screen_error'] = f'{type(exc).__name__}: {exc}'
            res['points'].append(pt)
            _append(job.get('records'), dict(name=name, I_target_a=i, status=pt.get('eval_status'), R_ohm=pt.get('R_DS_on_ohm')))
        res.update(status=r.get('status'), error=r.get('error') or r.get('diagnostics'), failure_stage=r.get('failure_stage'),
                   prepare_status=r.get('prepare_status'), mesh=r.get('mesh'), prepare_s=r.get('prepare_s'), wall_s=wall)
        if r.get('status') == 'CANCELLED':
            out['cancelled'] = True
        out['results'][name] = res
    if ev is not None:
        import shutil
        shutil.rmtree(ev.workdir / 'runs', ignore_errors=True)
    return out


def compute(job, status=None):
    from .scope import check
    status = status or (lambda text: None)
    why = check(job, allow_stub=os.environ.get('PEOC_CODESIGN_ALLOW_STUB') == '1')
    if why:                                             # backend boundary: nothing is generated or evaluated
        return dict(kind=job.get('kind'), refused=True, reasons=why, results={}, candidates={})
    if job['kind'] == 'prepare':
        return prepare(job, status)
    return evaluate(job, status)


def worker_main(job_path):
    import traceback
    from ..ui.explorer_job import _status, _write
    job = json.loads(Path(job_path).read_text(encoding='utf8'))
    try:
        from ..explorer.service import rss_bytes
        Path(job['rss0']).write_text(str(rss_bytes()), encoding='utf8')
    except Exception:
        pass
    t0 = time.time()
    try:
        payload = compute(job, status=lambda text: _status(job, text))
        payload['wall_s'] = time.time() - t0
        _status(job, 'writing the result')
        _write(payload, job['result'])
    except BaseException:
        Path(job['error']).write_text(traceback.format_exc(), encoding='utf8')
        _status(job, 'FAILED')
        return
    _status(job, 'DONE')
