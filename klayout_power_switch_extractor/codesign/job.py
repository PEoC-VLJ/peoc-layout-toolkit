"""Co-design worker jobs (separate KLayout batch process, same architecture as the Resistance Explorer worker).

Kinds:
  prepare   legality table, budgets, resource tables, uniform/taper designs of the selected verified organisations written
            into the job work directory, DRC/LVS verification status of every design (geometry only, no solve)
  evaluate  matched-current FEM-PSP evaluation (official PSP, Evaluator) of selected VERIFIED designs at the requested
            currents; each operating point is charged to the ledger (if given) BEFORE it runs; cooperative cancellation
            between operating points; records streamed to records.jsonl; fields kept for the field viewer.
Payloads are plain data plus FieldSolution objects (pickled by the worker framework)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .family import FAMILY, ROOT, VERIFIED, enumerate_organisations, verify_sources


def _append(path, rec):
    if path:
        with open(path, 'a', encoding='utf8') as f:
            f.write(json.dumps(rec, default=str) + '\n')


def prepare(job, status):
    from . import contract, designs
    from .verification import registry, status_of
    status('legality, budgets and resources (geometry only)')
    wd = Path(job['workdir']) / 'designs'
    wd.mkdir(parents=True, exist_ok=True)
    reg = registry()
    out = dict(kind='prepare', family=FAMILY, organisations=enumerate_organisations(job.get('w_tot_um', FAMILY['w_tot_um']),
                                                                                    job.get('l_um', FAMILY['l_um'])),
               sources=verify_sources(), budgets=contract.budgets(), resources=contract.organisation_resources(), designs={})
    for org in job.get('organisations') or ('O25', 'O25V2CAP'):
        for kind in designs.KINDS:
            if job.get('cancel') and Path(job['cancel']).is_file():
                out['cancelled'] = True; return out
            status(f'generating {org} {kind} (exact per-net Metal3)')
            d = designs.make(org, kind, wd)
            pub = designs.public(d)
            pub['verification'] = status_of(pub.get('gds_sha256'), reg) if pub.get('gds_sha256') else dict(status='NOT_GENERATED')
            out['designs'][pub['name']] = pub
    return out


def evaluate(job, status):
    """job: designs (public records from prepare), names, currents_a, h_um, timeout_s, ledger (optional),
    ledger_category, cancel, records."""
    from ..optimisation import exact_area as X, geometry as G
    from ..optimisation.evaluate import Evaluator, EvalSettings
    from ..resistance import em_screening
    from . import designs as D
    from .verification import registry, status_of
    reg = registry()
    out = dict(kind='evaluate', results={}, cancelled=False)
    led = None
    if job.get('ledger'):
        import sys
        sys.path.append(str(ROOT / 'tools/sa012'))
        from ledger import CorrectiveLedger
        led = CorrectiveLedger
    for name in job['names']:
        rec = job['designs'][name]
        if job.get('cancel') and Path(job['cancel']).is_file():
            out['cancelled'] = True
            out['results'][name] = dict(status='CANCELLED', note='not attempted (cancelled before this design)')
            continue
        d = D.make(rec['organisation'], rec['kind'], Path(job['workdir']) / 'designs')     # regenerate and compare identity
        if d.get('gds_sha256') != rec.get('gds_sha256') or d['geometry_hash'] != rec.get('geometry_hash'):
            out['results'][name] = dict(status='STALE_REFUSED', reason='regenerated design differs from the prepared record'); continue
        ver = status_of(d['gds_sha256'], reg)
        if ver['status'] != 'VERIFIED':
            out['results'][name] = dict(status='REFUSED_NOT_VERIFIED', verification=ver); continue
        res = dict(status=None, points=[], verification=ver, identity=d['identity'])
        for i in job['currents_a']:
            if job.get('cancel') and Path(job['cancel']).is_file():
                out['cancelled'] = True; res['points'].append(dict(I_target_a=i, status='CANCELLED')); continue
            idx = None
            if led is not None:
                try:
                    idx = led.open().charge(job.get('ledger_category', 'gui_electrical'), 1, f'gui:{name}@{i * 1e3:g}mA',
                                            geometry_hash=d['geometry_hash'])
                except Exception as exc:                # cap reached or ledger closed: the point is NOT run (fail closed)
                    res['points'].append(dict(I_target_a=i, status='LEDGER_REFUSED', eval_status='LEDGER_REFUSED',
                                              error=f'{type(exc).__name__}: {exc}'))
                    continue
            status(f'{name}: official LVS, mesh h = {job["h_um"]} um and matched-current FEM-PSP solve at {i * 1e3:.4g} mA')
            t0 = time.time()
            ev = Evaluator(d['_matched'], EvalSettings(currents_a=(i,), h_um=job['h_um'], timeout_s=job.get('timeout_s', 1800.0)),
                           Path(job['workdir']) / 'eval' / name, keep=True)
            try:
                r = ev.evaluate(d['_cand'], family=X.FAMILY_EXACT, label=f'gui:{name}')
            except Exception as exc:
                r = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}')
            wall = time.time() - t0
            p = (r.get('points') or [{}])[0]
            fs = p.pop('_field', None)
            pt = {k: v for k, v in p.items() if not k.startswith('_')}
            pt.update(I_target_a=i, wall_s=wall, peak_rss_bytes=r.get('peak_rss_bytes'), eval_status=r.get('status'), error=r.get('error'),
                      mesh_h_um=job['h_um'], gds_sha256=r.get('gds_sha256'))
            if fs is not None:
                pt['_field'] = fs
                try:
                    pt['_em_screen'] = em_screening.screen(fs)
                except Exception as exc:
                    pt['_em_screen'] = None; pt['em_screen_error'] = f'{type(exc).__name__}: {exc}'
            if idx is not None:
                led.open().complete(idx, status=r.get('status'), wall_s=wall, peak_rss_bytes=r.get('peak_rss_bytes'),
                                    R_ohm=pt.get('R_DS_on_ohm'), iterations='NOT_RECORDED')
            res['points'].append(pt)
            _append(job.get('records'), dict(name=name, I_target_a=i, status=r.get('status'), R_ohm=pt.get('R_DS_on_ohm'), wall_s=wall))
        st = [q.get('eval_status') or q.get('status') for q in res['points']]
        res['status'] = 'OK' if st and all(s == 'OK' for s in st) else ('CANCELLED' if 'CANCELLED' in st else next((s for s in st if s != 'OK'), None))
        res['gds_sha256'] = d['gds_sha256']; res['geometry_hash'] = d['geometry_hash']
        out['results'][name] = res
    return out


def compute(job, status=None):
    status = status or (lambda text: None)
    if job['kind'] == 'prepare':
        return prepare(job, status)
    if job['kind'] == 'evaluate':
        return evaluate(job, status)
    raise ValueError(f"unknown co-design job kind {job['kind']!r}")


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
