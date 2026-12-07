"""Co-design worker jobs (separate KLayout batch process, same architecture as the Resistance Explorer worker).

Every request is first checked at the backend boundary (codesign.scope): outside the verified family (W_tot, L,
organisation, profile, value set, current, mesh, time limit, design identity) it is refused with its reasons before any
generation or evaluation; the verified family is never substituted for a different requested configuration.

Kinds:
  prepare   legality table, budgets, resource tables, uniform/taper designs of the requested verified organisations written
            into the job work directory, geometry snapshot of every candidate, DRC/LVS verification status (a design is
            VERIFIED only if generation and invariants succeeded AND a pinned bundle exists on exactly its bytes); no solve
  evaluate  matched-current FEM-PSP evaluation (official PSP, Evaluator) of selected VERIFIED designs at the requested currents.
            Accounting (codesign.operations): 'operational' (default; independent job record, never a campaign ledger) or
            'scientific_verification' (each point is charged to the closed SA-012 corrective ledger BEFORE it runs; refused
            when no budget is left). Resource preflight (memory / disk reserves) before every point; cooperative cancellation
            between operating points; records streamed to records.jsonl; fields kept for the field viewer.
            evaluator='stub' (only with PEOC_CODESIGN_ALLOW_STUB=1) runs the full lifecycle without any solve: its points are
            labelled STUB_OK, carry no resistance and are never ranked.
Payloads are plain data plus FieldSolution objects (pickled by the worker framework)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .family import FAMILY, ROOT, enumerate_organisations, verify_sources

CAMPAIGN_CODE_FINGERPRINT = '73756e23'      # evaluator code identity of every SA-012 scientific record (prefix, see ERRATA E9)


def _append(path, rec):
    if path:
        with open(path, 'a', encoding='utf8') as f:
            f.write(json.dumps(rec, default=str) + '\n')


def _cancelled(job):
    return bool(job.get('cancel') and Path(job['cancel']).is_file())


def candidate_snapshot(gds):
    """Geometry snapshot (ui.geometry_snapshot) of a candidate GDS read from disk; the GUI compares the view's in-memory
    layout against it before drawing or exporting."""
    import klayout.db as db
    from ..ui.geometry_snapshot import snapshot
    from .presentation import SNAPSHOT_LAYERS
    ly = db.Layout(); ly.read(str(gds))
    top = ly.top_cell()
    return dict(cell=top.name, dbu=ly.dbu, snapshot=snapshot(ly, top, SNAPSHOT_LAYERS))


def prepare(job, status):
    from . import contract, designs
    from .scope import canonical_profile
    from .verification import registry, status_of
    status('legality, budgets and resources (geometry only)')
    wd = Path(job['workdir']) / 'designs'
    wd.mkdir(parents=True, exist_ok=True)
    reg = registry()
    out = dict(kind='prepare', family=FAMILY, organisations=enumerate_organisations(), profile=canonical_profile(),
               sources=verify_sources(), budgets=contract.budgets(), resources=contract.organisation_resources(), designs={})
    for org in job['organisations']:
        for kind in designs.KINDS:
            if _cancelled(job):
                out['cancelled'] = True; return out
            status(f'generating {org} {kind} (exact per-net Metal3)')
            d = designs.make(org, kind, wd)
            pub = designs.public(d)
            ok = pub.get('status') == 'GENERATED' and pub.get('invariants_ok') is True and bool(pub.get('gds_sha256'))
            if ok:
                pub['verification'] = status_of(pub['gds_sha256'], reg)
                pub['snapshot'] = candidate_snapshot(pub['gds'])
            else:
                pub['verification'] = dict(status='NOT_VERIFIED', reason=f"generation/invariants not successful ({pub.get('status')}; "
                                                                         f"{'; '.join(pub.get('reasons') or []) or 'no GDS'})")
            out['designs'][pub['name']] = pub
    return out


def _stub_point(job, name, i):
    """Lifecycle stand-in for one operating point: no mesh, no solve, no resistance. Optional delay (cancellation tests) and
    an optional controlled test field read from an accepted payload file (never this candidate's solution)."""
    t_end = time.time() + float(job.get('stub_seconds', 0.0))
    while time.time() < t_end:
        if _cancelled(job):
            return dict(status='CANCELLED', points=[dict(status='CANCELLED', note='stub cancelled during the point')])
        time.sleep(0.05)
    pt = dict(status='STUB_OK', note='STUB evaluator: no solve, no resistance (lifecycle test only)', R_DS_on_ohm=None)
    src = job.get('stub_field_payload')
    if src:
        import pickle
        with open(src, 'rb') as f:
            ex = pickle.load(f)['extraction']
        pt['_field'] = ex.get('_field')
        pt['field_label'] = f'CONTROLLED TEST FIELD from {Path(src).name} (accepted rc6 payload; NOT a solution of {name})'
    return dict(status='STUB_OK', points=[pt], fingerprints=dict(code='STUB', evaluator='stub'))


def evaluate(job, status):
    """job: designs (public records from prepare), names, currents_a, h_um, timeout_s, accounting, cancel, records,
    evaluator ('fem_psp' | 'stub')."""
    from ..optimisation import exact_area as X
    from ..resistance import em_screening
    from . import designs as D
    from .operations import preflight
    from .scope import canonical_profile
    from .verification import registry, status_of
    reg = registry()
    stub = job.get('evaluator') == 'stub'
    prof = canonical_profile()
    out = dict(kind='evaluate', results={}, cancelled=False, accounting=job.get('accounting', 'operational'),
               evaluator='stub' if stub else 'fem_psp', profile=prof)
    led = None
    if out['accounting'] == 'scientific_verification':
        import sys
        sys.path.append(str(ROOT / 'tools/sa012'))
        from ledger import CorrectiveLedger
        led = CorrectiveLedger
    if not stub:
        from ..optimisation.evaluate import Evaluator, EvalSettings, code_fingerprint
        out['code_fingerprint'] = code_fingerprint()
    for name in job['names']:
        rec = job['designs'][name]
        if _cancelled(job):
            out['cancelled'] = True
            out['results'][name] = dict(status='CANCELLED', note='not attempted (cancelled before this design)')
            continue
        d = D.make(rec['organisation'], rec['kind'], Path(job['workdir']) / 'designs')     # regenerate and compare identity
        if d.get('gds_sha256') != rec.get('gds_sha256') or d['geometry_hash'] != rec.get('geometry_hash'):
            out['results'][name] = dict(status='STALE_REFUSED', reason='regenerated design differs from the prepared record'); continue
        if d.get('status') != 'GENERATED' or d.get('invariants_ok') is not True:
            out['results'][name] = dict(status='REFUSED_NOT_VERIFIED', verification=dict(status='NOT_VERIFIED',
                                                                                          reason='generation/invariants failed')); continue
        ver = status_of(d['gds_sha256'], reg)
        if ver['status'] != 'VERIFIED':
            out['results'][name] = dict(status='REFUSED_NOT_VERIFIED', verification=ver); continue
        res = dict(status=None, points=[], verification=ver, identity=d['identity'])
        for i in job['currents_a']:
            if _cancelled(job):
                out['cancelled'] = True; res['points'].append(dict(I_target_a=i, status='CANCELLED', mesh_h_um=job['h_um'])); continue
            why, meas = preflight(job['workdir'])
            if why:                                     # resource safeguard: the point is NOT run (fail closed)
                res['points'].append(dict(I_target_a=i, mesh_h_um=job['h_um'], status='REFUSED_RESOURCES', eval_status='REFUSED_RESOURCES',
                                          error='; '.join(why), resources=meas))
                continue
            idx = None
            if led is not None:
                try:
                    idx = led.open().charge(job.get('ledger_category', 'gui_electrical'), 1, f'gui:{name}@{i * 1e3:g}mA',
                                            geometry_hash=d['geometry_hash'])
                except Exception as exc:                # cap reached or ledger closed: the point is NOT run (fail closed)
                    res['points'].append(dict(I_target_a=i, mesh_h_um=job['h_um'], status='LEDGER_REFUSED', eval_status='LEDGER_REFUSED',
                                              error=f'{type(exc).__name__}: {exc}'))
                    continue
            t0 = time.time()
            if stub:
                status(f'{name}: STUB point at {i * 1e3:.4g} mA (no solve)')
                r = _stub_point(job, name, i)
            else:
                status(f'{name}: official LVS, mesh h = {job["h_um"]} um and matched-current FEM-PSP solve at {i * 1e3:.4g} mA')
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
                      mesh_h_um=job['h_um'], gds_sha256=d['gds_sha256'], resources_before=meas,
                      provenance=dict(fingerprints=r.get('fingerprints'), profile=prof, evaluator=out['evaluator'],
                                      accounting=out['accounting']))
            if fs is not None:
                pt['_field'] = fs
                if not stub:
                    try:
                        pt['_em_screen'] = em_screening.screen(fs)
                    except Exception as exc:
                        pt['_em_screen'] = None; pt['em_screen_error'] = f'{type(exc).__name__}: {exc}'
            if idx is not None:
                led.open().complete(idx, status=r.get('status'), wall_s=wall, peak_rss_bytes=r.get('peak_rss_bytes'),
                                    R_ohm=pt.get('R_DS_on_ohm'), iterations='NOT_RECORDED')
            res['points'].append(pt)
            _append(job.get('records'), dict(name=name, I_target_a=i, status=r.get('status'), R_ohm=pt.get('R_DS_on_ohm'), wall_s=wall))
            if r.get('status') == 'CANCELLED':
                out['cancelled'] = True
        st = [q.get('eval_status') or q.get('status') for q in res['points']]
        ok = ('OK', 'STUB_OK')
        res['status'] = st[0] if st and all(s == st[0] and s in ok for s in st) else \
            ('CANCELLED' if 'CANCELLED' in st else next((s for s in st if s not in ok), None))
        res['gds_sha256'] = d['gds_sha256']; res['geometry_hash'] = d['geometry_hash']
        out['results'][name] = res
    return out


def compute(job, status=None):
    from .scope import check
    status = status or (lambda text: None)
    why = check(job, allow_stub=os.environ.get('PEOC_CODESIGN_ALLOW_STUB') == '1')
    if why:                                             # backend boundary: nothing is generated or evaluated
        return dict(kind=job.get('kind'), refused=True, reasons=why, results={}, designs={})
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
