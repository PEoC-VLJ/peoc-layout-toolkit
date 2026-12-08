"""Resistance Explorer jobs in a separate KLayout batch process (SA-011 Checkpoint 3, WP4).

Same architecture as the manual extraction worker (extraction_job.py): `klayout_app -b -r explorer_worker.py` with the
GUI's own Python, numpy, scipy and package; the job is plain JSON, the result is a pickle written atomically. In addition:
  * streaming: every evaluated pair is appended to records.jsonl at once (the GUI shows partial results while it runs);
  * cooperative cancellation: the GUI creates the file 'cancel'; the worker checks it between pairs and expensive steps;
    pairs that were not attempted are recorded as CANCELLED (never OPEN);
  * bounded stop: if the worker does not end within a grace period after the request (one sparse factorisation can take a
    while), its own process tree is ended (process_stop.stop_process; nothing else is touched);
  * hard limits: the GUI also checks the worker's additional working set and run time on every poll and stops it when a
    limit is exceeded (the worker checks them itself between steps).
Kinds: discover (candidates and validity, no mesh), evaluate (common mesh + M pair solves), pair (selected-pair field
reconstruction and production manual verification on a derived copy). The source is a frozen copy of the layout in the
view written by the GUI (unsaved edits included); the source file on disk is never written.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _status(job, text):
    try:
        Path(job['status']).write_text(f'{time.time():.3f} {text}', encoding='utf8')
    except Exception:
        pass


def _write(obj, path):
    tmp = Path(str(path) + '.part')
    with open(tmp, 'wb') as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)


def _ledger(job):
    p = job.get('ledger') or os.environ.get('PEOC_EXPLORER_LEDGER')
    if not p:
        return None
    from ..explorer.ledger import CP3_COUNTERS, Ledger, cp3_ledger
    try:                                    # an existing ledger keeps its own caps (e.g. the SA-011 closeout ledger)
        import json
        d = json.loads(Path(p).read_text(encoding='utf8'))
        if d.get('schema') != 'peoc.sa011.cp3_ledger/1' and isinstance(d.get('caps'), dict):
            return Ledger(p, caps=d['caps'], schema=d['schema'], counters=CP3_COUNTERS)
    except (OSError, ValueError):
        pass
    return cp3_ledger(p)


def compute(job, status=None):
    """Run one Explorer job (plain JSON data) and return the payload. Raises on errors (the caller reports them)."""
    from ..explorer import service as sv
    from ..explorer.assembly import LayoutScope
    from ..profiles.registry import make_stack
    status = status or (lambda text: None)
    stack = make_stack(job['profile'])                       # frozen profile bytes; digest verified
    scope = LayoutScope(job['gds'], stack, job['cell'])
    cfg = job['config']
    if job['kind'] == 'discover':
        status('discovering candidates (no mesh, no solve)')
        d = sv.discover(scope, cfg)
        cands = d.pop('_cands')
        d['candidate_transport'] = [sv.cand_to_dict(c) for c in cands]
        return dict(kind='discover', discovery=d)
    cands = [sv.cand_from_dict(x) for x in job['candidates']]
    if job['kind'] == 'preflight':
        status('preflight: workload and resource estimate (no mesh, no solve)')
        ev = cfg['evaluation']
        pairs = sv.requested_pairs({c.stable_id: c for c in cands}, ev['mode'], reference=ev.get('reference'), subset=ev.get('subset'))
        return dict(kind='preflight', preflight=sv.preflight(scope, cands, cfg, pairs))
    ledger = _ledger(job)
    fixture = job.get('fixture') or 'gui'
    run = ledger.start(fixture) if ledger is not None else None
    try:
        if job['kind'] == 'evaluate':
            prev = {}
            for r in job.get('previous') or []:
                prev[(r['a'], r['b'])] = r
            if ledger is not None and cfg['evaluation']['mode'] == 'map':
                n_new = sum(1 for p in sv.requested_pairs({c.stable_id: c for c in cands}, 'map', reference=cfg['evaluation']['reference'],
                                                          subset=cfg['evaluation'].get('subset')) if p not in prev)
                ledger.charge('map_queries', n_new, fixture=fixture)
            res = sv.evaluate(scope, cfg, cands, cache_dir=job['cache_dir'], records_path=job['records'], cancel_path=job['cancel'],
                              status=status, ledger=ledger, fixture=fixture, previous=prev)
            out = dict(kind='evaluate', result=res)
        elif job['kind'] == 'pair':
            rec, fs, pfs = sv.selected_pair(scope, cfg, cands, job['a'], job['b'], cache_dir=job['cache_dir'], workdir=job['workdir'],
                                            production=job.get('production', True), ledger=ledger, fixture=fixture, status=status,
                                            cancel_path=job['cancel'])
            out = dict(kind='pair', record=rec, field=fs, production_field=pfs)
        else:
            raise ValueError(f"unknown Explorer job kind {job['kind']!r}")
    except BaseException:
        if ledger is not None:
            ledger.finish(run, status='FAILED')
        raise
    if ledger is not None:
        ledger.finish(run, status='OK', kind=job['kind'])
    return out


def worker_main(job_path):
    job = json.loads(Path(job_path).read_text(encoding='utf8'))
    from ..explorer.service import rss_bytes
    try:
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


class BackgroundExplorer:
    """One running Explorer worker. The GUI polls `poll()` from a QTimer and reads streamed records with `records()`."""

    GRACE_S = 5.0
    WORKER = 'explorer_worker.py'          # entry script (the co-design worker reuses this class with its own script)
    PREFIX = 'peoc_explorer_job_'

    def __init__(self, job, exe=None, limits=None, argv=None):
        import subprocess
        from .extraction_job import klayout_executable
        self.dir = Path(tempfile.mkdtemp(prefix=self.PREFIX))
        job = dict(job, result=str(self.dir / 'result.pkl'), error=str(self.dir / 'error.txt'), status=str(self.dir / 'status.txt'),
                   cancel=str(self.dir / 'cancel'), records=str(self.dir / 'records.jsonl'), rss0=str(self.dir / 'rss0.txt'),
                   workdir=job.get('workdir') or str(self.dir))
        self.job = job
        self.limits = limits or {}
        self.limit_stop = None; self.stop_report = None
        self.peak_additional_rss = 0
        (self.dir / 'job.json').write_text(json.dumps(job, indent=1), encoding='utf8')
        env = dict(os.environ, PEOC_JOB=str(self.dir / 'job.json'), PEOC_REPO_ROOT=str(ROOT), PEOC_PARENT_PID=str(os.getpid()))
        for k in ('PYTHONHOME', 'PYTHONPATH'):            # PITFALLS: never leak an interpreter setting into the worker
            if argv is not None:
                env.pop(k, None)
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        self.t0 = time.time()
        cmd = argv or [exe or klayout_executable(), '-b', '-r', str(Path(__file__).with_name(self.WORKER))]
        self.proc = subprocess.Popen(cmd, env=env, cwd=str(self.dir), stdout=open(self.dir / 'worker.log', 'w'),
                                     stderr=subprocess.STDOUT, creationflags=flags)

    # ---------------------------------------------------------------------------------------------- state
    def stage(self):
        try:
            return Path(self.job['status']).read_text(encoding='utf8').split(' ', 1)[1]
        except Exception:
            return 'starting the worker (KLayout batch process)'

    def elapsed(self):
        return time.time() - self.t0

    def records(self):
        from ..explorer.service import read_records
        return read_records(self.job['records'])

    def request_cancel(self):
        try:
            Path(self.job['cancel']).write_text('cancel', encoding='utf8')
        except Exception:
            pass

    def _additional_rss(self):
        from ..explorer.service import rss_bytes
        try:
            base = int(Path(self.job['rss0']).read_text(encoding='utf8'))
        except Exception:
            base = 0
        cur = rss_bytes(self.proc.pid)
        add = max(0, cur - base) if cur else 0
        self.peak_additional_rss = max(self.peak_additional_rss, add)
        return add

    def _limit(self):
        lim_rss = self.limits.get('worker_rss_bytes'); lim_t = self.limits.get('run_seconds')
        if lim_rss and self._additional_rss() > lim_rss:
            return f'additional worker memory > {lim_rss / 2 ** 30:.0f} GiB'
        if lim_t and self.elapsed() > lim_t + self.GRACE_S:
            return f'run time > {lim_t} s'
        return None

    def poll(self):
        """None while running; else ('done', payload) or ('failed', text). A limit violation stops the worker tree."""
        res, err = Path(self.job['result']), Path(self.job['error'])
        if res.is_file():
            with open(res, 'rb') as f:
                payload = pickle.load(f)
            return 'done', payload
        if self.proc.poll() is None:
            why = self._limit()
            if why is None:
                return None
            self.limit_stop = why
            self.stop(grace_s=self.GRACE_S)
            return 'failed', f'LIMIT: {why}; the worker was stopped (its own process tree only). Streamed records are kept.'
        text = err.read_text(encoding='utf8') if err.is_file() else ''
        if not text:
            try:
                text = (self.dir / 'worker.log').read_text(encoding='utf8', errors='replace')[-3000:]
            except Exception:
                text = ''
            text = f'worker ended with exit code {self.proc.returncode} without a result.\n{text}'
        return 'failed', text

    def stop(self, grace_s=None):
        """Cooperative cancel first, then (after the grace period) the worker's own process tree is ended."""
        from .process_stop import stop_process
        try:
            self.stop_report = stop_process(self.proc, request_cancel=self.request_cancel,
                                            grace_s=self.GRACE_S if grace_s is None else grace_s)
        except Exception as exc:
            self.stop_report = dict(state=f'stop failed: {type(exc).__name__}: {exc}')
        return self.stop_report

    def cancel(self):
        """Compatibility with the manual worker interface (shutdown path): stop and remove the job folder."""
        self.stop(grace_s=1.0)
        self.cleanup()

    def cleanup(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)
