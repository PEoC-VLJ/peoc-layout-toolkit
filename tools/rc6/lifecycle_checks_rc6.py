"""rc6 targeted lifecycle checks (docs/directives/rc6_GUI_implementation_assessment.md, section 2). SCRIPTED, not manual
acceptance; no solve, no optimisation. Started by tools/rc6/run_lifecycle_checks_rc6.py with a disposable KLAYOUT_HOME and
PEOC_LC_PHASE:
  g6         deferred comparison freshness: a comparison completes while the window is closed (stub worker, controlled data =
             the cached field of the authorised S1 solve, validation/rc6/gui_session/s1_payload.pkl), then the geometry, the
             source identity, the comparison inputs, the technology profile or the optimised layout change; reuse, draw and
             export must be refused (and the valid control must pass)
  g12_coop   KLayout exits while a controlled optimisation stub (tools/rc6/stubs/opt_cancel_stub.py, the workflow's
             cancellation protocol) is between short solves: cooperative cancellation
  g12_long   KLayout exits while the stub is inside a long solve with a child process; an unrelated process runs alongside
  g12_check  a new process checks pids, files and the bound
Output: docs/rc6_hardening/lifecycle_checks/<phase>.json"""
import faulthandler
import hashlib
import json
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ['PEOC_REPO'])
sys.path.insert(0, str(ROOT))
PHASE = os.environ['PEOC_LC_PHASE']
OUT = ROOT / 'docs/rc6_hardening/lifecycle_checks'; OUT.mkdir(parents=True, exist_ok=True)
BASE = ROOT / 'validation/rc6/lifecycle_checks'
WORK = BASE / PHASE
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
SRC = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
S1_CACHE = ROOT / 'validation/rc6/gui_session/s1_payload.pkl'
STUB = ROOT / 'tools/rc6/stubs/opt_cancel_stub.py'
PYTHON = os.environ.get('PEOC_STUB_PYTHON', r'C:\Python313\python.exe')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = sha(SRC)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.rc6_lifecycle_checks/1', phase=PHASE, mouse_driven=False, manual_gui_acceptance=False, solve=False,
           klayout=app.version(), steps=[], errors=[])
S = {}
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
CLEAN_ENV = {k: v for k, v in os.environ.items() if k not in ('PYTHONHOME', 'PYTHONPATH', 'PYTHONSTARTUP')}   # as OptimiserPanel.start


def save():
    (OUT / f'{PHASE}.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def pump(s=0.4):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def gate(**checks):
    return dict(checks, gate='PASS' if all(v is True for v in checks.values()) else 'FAIL')


def step(name, fn):
    t = time.time()
    try:
        res = fn()
        ok = not (isinstance(res, dict) and res.get('gate') == 'FAIL')
        log['steps'].append(dict(name=name, ok=ok, result=res))
        if not ok:
            log['errors'].append(f'{name}: gate FAIL')
    except Exception:
        log['steps'].append(dict(name=name, ok=False, error=traceback.format_exc())); log['errors'].append(name)
    log['steps'][-1]['wall_s'] = round(time.time() - t, 2)
    save()


def pid_alive(pid):
    out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, timeout=20,
                         creationflags=FLAGS).stdout
    return str(pid) in out


def modal_watchdog():
    w = pya.QApplication.activeModalWidget()
    if w is not None:
        log.setdefault('modal_closed', []).append(f'{type(w).__name__}|{w.windowTitle}')
        w.close()


_wd = pya.QTimer(); _wd.setInterval(700); _wd.timeout = modal_watchdog; _wd.start()


def views():
    return [mw.view(i) for i in range(mw.views())]


def select(view):
    mw.select_view([i for i, v in enumerate(views()) if v is view][0]); pump(0.3)


# ================================================================== G6
def g6():
    from klayout_power_switch_extractor.ui import probe_tool, extraction_job
    from klayout_power_switch_extractor.profiles import canonical
    base = WORK / 'baseline.gds'; shutil.copyfile(SRC, base)
    final = WORK / 'optimised_stub.gds'; shutil.copyfile(SRC, final)
    mw.load_layout(str(base), 1); pump(1.0)
    view = pya.LayoutView.current(); view.max_hier(); view.zoom_fit()
    d = probe_tool.show_dialog(); pump(0.8)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=10.0)
    o = d.optimiser
    wd = WORK / 'opt'; wd.mkdir()
    o.cfg = dict(gds=str(base), workdir=str(wd), currents_a=[0.01, 0.005], h_um=0.15, progress=str(wd / 'progress.json'),
                 cancel_file=str(wd / 'CANCEL'))
    o.result = dict(final=dict(gds=str(final)))
    payload_s1 = pickle.loads(S1_CACHE.read_bytes())
    created = []

    def entries():
        """Controlled comparison data: the field of the authorised S1 solve, labelled baseline / optimised (no solve)."""
        out = []
        for label, gds in (('baseline', base), ('optimised', final)):
            fs = pickle.loads(pickle.dumps(payload_s1['extraction']['_field']))
            out.append(dict(label=label, gds=str(gds), fs=fs, em=None,
                            scoped=dict(status='CONTROLLED_STUB_DATA', max_utilisation=0.0, max_utilisation_by_layer={}),
                            point=dict(R_DS_on_ohm=0.0, bias=dict(ID_target_a=0.01), power=dict(P_metal_by_layer_w={}))))
        return out

    class StubJob(extraction_job.BackgroundExtraction):
        def __init__(self, job):
            self.dir = Path(tempfile.mkdtemp(prefix='peoc_lc_')); self.t0 = time.time()
            self.job = dict(job, result=str(self.dir / 'result.pkl'), error=str(self.dir / 'error.txt'), status=str(self.dir / 'status.txt'))
            self.proc = subprocess.Popen(['ping', '-n', '900', '127.0.0.1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         creationflags=FLAGS)

            created.append(self.proc.pid)

        def complete(self, data):
            tmp = Path(self.job['result']).with_suffix('.tmp'); tmp.write_bytes(pickle.dumps(dict(compare_data=data))); tmp.replace(self.job['result'])

    def hidden_compare(change=None, during=False):
        """start_compare_job (unchanged code; the worker class is the stub for the WHOLE phase), close the window, complete."""
        d.show(); pump(0.2); select(view); d.watch_layout(); pump(0.3)
        if getattr(o, "cmp_job", None) is not None:     # a stub job started by an earlier Compare on discarded data
            o.cmp_job.cancel(); o.cmp_job = None
        o.compare_data = []; o._cmp_shown = None
        o.start_compare_job(point=0)
        j = o.cmp_job
        assert isinstance(j, StubJob), 'not a stub worker'
        d.close(); pump(0.3)
        if during and change:
            change[0]()
        j.complete(entries()); pump(1.5)
        S['completion_status'] = str(o.status.text)[:220]
        log.setdefault('completions', []).append(S['completion_status'])
        try:
            j.proc.kill()
        except Exception:
            pass
        return j

    def try_all(tag, n_views):
        """Reopen, then try to reuse (Compare), draw and export: returns what happened."""
        probe_tool.show_dialog(); pump(0.5)
        r = dict(retained_before_reuse=bool(o.compare_data), completion_status=S.get('completion_status'),
                 status_after_reopen=str(o.status.text)[:220])
        o.compare(); pump(0.6)
        r.update(compare_status=str(o.status.text)[:220], markers_after_compare=len(d.fields.markers),
                 data_after_compare=bool(o.compare_data), views_after_compare=mw.views(), compare_owned=getattr(d.fields, 'compare_owned', False))
        return r

    def shown_then(change, undo, tag):
        """Valid comparison shown first; then the change; then export and draw must be refused."""
        hidden_compare()
        probe_tool.show_dialog(); pump(0.5)
        o.compare(); pump(0.8)
        shown = len(d.fields.markers)
        change(); pump(0.3)
        out = WORK / f'export_{tag}.json'
        g = d.fields.export_raw(str(out)); pump(0.2)
        r = dict(shown_markers=shown, export_result=str(g)[:220], export_written=out.is_file(), markers_after_export=len(d.fields.markers),
                 data_after_export=bool(o.compare_data))
        d.fields.compare_owned = True if d.fields.fs is not None else d.fields.compare_owned
        rd = d.fields.draw(); pump(0.2)
        r.update(draw_returned=rd is not None, markers_after_draw=len(d.fields.markers), legend=str(d.fields.legend.text)[:200])
        undo(); pump(0.3)
        for v in views()[1:]:                    # close the optimised views opened by Compare (not the source view)
            if v is not view:
                select(v); mw.close_current_view(); pump(0.3)
        select(view); d.watch_layout(); pump(0.3)
        return r

    # ---------------- valid control
    def valid():
        hidden_compare()
        nv = mw.views()
        r = try_all('valid', nv)
        exp = WORK / 'export_valid.json'
        g = d.fields.export_raw(str(exp))
        r.update(export_valid=str(g)[:160], export_written=exp.is_file())
        res = gate(retained_after_hidden_completion=r['retained_before_reuse'], drawn=r['markers_after_compare'] > 0,
                   compare_field_owned=r['compare_owned'] is True, exported=r['export_written']) | r
        for v in views():
            if v is not view:
                select(v); mw.close_current_view(); pump(0.3)
        select(view); d.watch_layout(); pump(0.3)
        return res
    # No real worker may start in this phase (2026-12-06 first attempt: a Compare on discarded data started the real worker,
    # which ended at layout recognition, before any solve): the worker class stays the stub for the whole phase.
    extraction_job.BackgroundExtraction = StubJob
    log['worker_class_during_phase'] = 'StubJob (no real worker can start)'
    step('G6_00_valid_control', valid)

    # ---------------- changes (do, undo)
    shapes = {}

    def geom_do():
        ly = view.active_cellview().layout(); cell = view.active_cellview().cell
        li = ly.layer(8, 0); shapes['s'] = (cell, li, cell.shapes(li).insert(pya.Box(0, 0, 100, 100)))

    def geom_undo():
        cell, li, s = shapes.pop('s'); cell.shapes(li).erase(s)

    good = base.read_bytes(); good_f = final.read_bytes()
    real_load = canonical.load_canonical

    def prof_do():
        def fake(*a, **k):
            import copy
            st = copy.copy(real_load(*a, **k))       # another profile identity, same layers (geometry check unaffected)
            object.__setattr__(st, 'provenance', dict(st.provenance, profile_digest='0' * 64))
            return st
        canonical.load_canonical = fake

    def prof_undo():
        canonical.load_canonical = real_load

    CHANGES = dict(
        geometry=(geom_do, geom_undo),
        source_file=(lambda: base.write_bytes(good + b'\0' * 2048), lambda: base.write_bytes(good)),
        inputs=(lambda: o.cfg.__setitem__('h_um', 0.2), lambda: o.cfg.__setitem__('h_um', 0.15)),
        profile=(prof_do, prof_undo),
        optimised_layout=(lambda: final.write_bytes(good_f + b'\0' * 2048), lambda: final.write_bytes(good_f)),
    )
    for name, (do, undo) in CHANGES.items():
        def retained(do=do, undo=undo, name=name):
            nv0 = None
            hidden_compare()
            do(); pump(0.3)                                 # the change happens while the window is closed
            nv0 = mw.views()
            r = try_all(name, nv0)
            undo(); pump(0.3); select(view); d.watch_layout(); pump(0.3)
            return gate(retained_until_reuse=r['retained_before_reuse'], reuse_refused='refused' in r['compare_status'],
                        nothing_drawn=r['markers_after_compare'] == 0, data_discarded=not r['data_after_compare'],
                        no_view_opened=r['views_after_compare'] == nv0) | r
        step(f'G6_{name}_retained_then_reused', retained)

        def shown(do=do, undo=undo, name=name):
            r = shown_then(do, undo, name)
            return gate(was_shown=r['shown_markers'] > 0, export_refused='refused' in r['export_result'] and not r['export_written'],
                        overlay_removed=r['markers_after_export'] == 0, data_discarded=not r['data_after_export'],
                        draw_refused=not r['draw_returned'] and r['markers_after_draw'] == 0) | r
        step(f'G6_{name}_shown_then_export_and_draw', shown)

    def during():
        """The inputs change while the comparison is computed: discarded at completion, nothing shown."""
        hidden_compare(change=(lambda: o.cfg.__setitem__('h_um', 0.3),), during=True)
        r = dict(status=str(o.status.text)[:220], data=bool(o.compare_data))
        o.cfg['h_um'] = 0.15
        probe_tool.show_dialog(); pump(0.4)
        return gate(discarded_at_completion=not r['data'] and 'refused' in r['status']) | r
    step('G6_inputs_changed_during_computation', during)

    def source_view_closed():
        hidden_compare()
        select(view); mw.close_current_view(); pump(0.6)
        nv0 = mw.views()
        r = try_all('closed', nv0)
        return gate(reuse_refused='refused' in r['compare_status'] or not r['retained_before_reuse'], nothing_drawn=r['markers_after_compare'] == 0,
                    no_view_opened=r['views_after_compare'] == nv0) | r
    step('G6_source_view_closed', source_view_closed)
    log['stub_jobs_created'] = len(created)
    for pid in created:
        try:
            subprocess.run(['taskkill', '/PID', str(pid), '/F'], capture_output=True, timeout=20)   # our own stub processes only
        except Exception:
            pass
    log['source_gds_unchanged'] = sha(SRC) == H0
    save()
    app.exit(0)


# ================================================================== G12 at exit
def g12(long_solve):
    from klayout_power_switch_extractor.ui import probe_tool
    copy = WORK / 'layout.gds'; shutil.copyfile(SRC, copy)
    mw.load_layout(str(copy), 1); pump(1.0)
    d = probe_tool.show_dialog(); pump(0.6)
    o = d.optimiser
    wd = WORK / 'opt'; wd.mkdir()
    cfg = dict(gds=str(copy), workdir=str(wd), progress=str(wd / 'progress.json'), cancel_file=str(wd / 'CANCEL'),
               stub_solve_s=600 if long_solve else 0.3, stub_child=long_solve)
    (wd / 'config.json').write_text(json.dumps(cfg), encoding='utf8')
    # what OptimiserPanel.start does after its checks, with the stub instead of the workflow module (no optimisation)
    o.cfg = cfg; o.source_sha = sha(copy); o.log = open(wd / 'workflow.log', 'w', encoding='utf8')
    o.proc = subprocess.Popen([PYTHON, str(STUB), str(wd / 'config.json')], cwd=str(ROOT), stdout=o.log, stderr=subprocess.STDOUT,
                              env=CLEAN_ENV)
    o.t0 = time.time(); o.result = None; o.timer.start()
    unrelated = None
    if long_solve:
        unrelated = subprocess.Popen(['ping', '-n', '300', '127.0.0.1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=FLAGS)
    end = time.time() + 20
    while time.time() < end and not ((wd / 'stub_pid.txt').is_file() and (not long_solve or (wd / 'stub_child_pid.txt').is_file())):
        pump(0.1)
    pids = dict(run=o.proc.pid, child=int((wd / 'stub_child_pid.txt').read_text()) if long_solve else None,
                unrelated=unrelated.pid if unrelated else None, workdir=str(wd))
    pump(1.0)
    log['before_exit'] = dict(pids=pids, alive={k: pid_alive(v) for k, v in pids.items() if isinstance(v, int)})
    (OUT / f'{PHASE}_pids.json').write_text(json.dumps(pids), encoding='utf8')
    save()

    def at_quit(*_):
        log['at_quit'] = dict(t_quit_request=S['t_close'], t_after_shutdown=time.time(),
                              shutdown_s=round(time.time() - S['t_close'], 2), stop=getattr(d, 'optimisation_stop', None),
                              lifecycle=list(d.lifecycle_log[-2:]), opt_timer_active=o.timer.isActive())
        save()
    probe_tool._hook_quit()
    app.aboutToQuit += at_quit
    S['t_close'] = time.time()
    mw.close()


def g12_check():
    out = {}
    for ph, long_solve in (('g12_coop', False), ('g12_long', True)):
        pids = json.loads((OUT / f'{ph}_pids.json').read_text(encoding='utf8'))
        rec = json.loads((OUT / f'{ph}.json').read_text(encoding='utf8'))
        wd = Path(pids['workdir'])
        r = dict(alive={k: pid_alive(v) for k, v in pids.items() if isinstance(v, int)}, at_quit=rec.get('at_quit'),
                 result=json.loads((wd / 'result.json').read_text(encoding='utf8')) if (wd / 'result.json').is_file() else None,
                 note=(wd / 'KLAYOUT_EXIT_NOTE.txt').read_text(encoding='utf8')[:300] if (wd / 'KLAYOUT_EXIT_NOTE.txt').is_file() else None,
                 cancel_file=(wd / 'CANCEL').is_file(), log_closed=True)
        try:                                                 # the run's log file must be closed (Windows: renamable)
            (wd / 'workflow.log').rename(wd / 'workflow_closed.log')
        except OSError:
            r['log_closed'] = False
        stop = (r['at_quit'] or {}).get('stop') or {}
        if long_solve:
            r['gate'] = gate(cancel_requested=r['cancel_file'], terminated_after_grace=stop.get('state') == 'terminated_after_grace',
                             bounded=(stop.get('waited_s') or 99) < 15, run_ended=not r['alive']['run'], child_ended=not r['alive']['child'],
                             unrelated_untouched=r['alive']['unrelated'] is True, note_written=bool(r['note']), log_closed=r['log_closed'])
            try:
                subprocess.run(['taskkill', '/PID', str(pids['unrelated']), '/F'], capture_output=True, timeout=20)   # our own test process
            except Exception:
                pass
        else:
            r['gate'] = gate(cooperative=stop.get('state') == 'cancelled_cooperatively', bounded=(stop.get('waited_s') or 99) < 5,
                             run_ended=not r['alive']['run'], result_cancelled=(r['result'] or {}).get('termination') == 'CANCELLED',
                             no_note=r['note'] is None, log_closed=r['log_closed'])
        out[ph] = r
        log['steps'].append(dict(name=f'G12_{ph}', ok=r['gate']['gate'] == 'PASS', result=r))
        if r['gate']['gate'] != 'PASS':
            log['errors'].append(ph)
    save()
    app.exit(0)


def main():
    try:
        dict(g6=g6, g12_coop=lambda: g12(False), g12_long=lambda: g12(True), g12_check=g12_check)[PHASE]()
    except Exception:
        log['errors'].append(traceback.format_exc()); save(); app.exit(1)


_t = pya.QTimer(); _t.setSingleShot(True); _t.timeout = main; _t.start(3000)
