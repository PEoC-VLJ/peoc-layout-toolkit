"""rc6 GUI hardening: scripted KLayout session for gates G1-G12 (docs/directives/rc6_GUI_hardening_decision.md).
SCRIPTED, NOT MOUSE-DRIVEN: this is NOT the manual GUI acceptance. Started by tools/rc6/run_gui_sessions_rc6_gui.py with a
disposable KLAYOUT_HOME (never the user's KLayout configuration) and PEOC_GUI_PHASE = p1 | p2 | p3:
  p1  one real passive S1 extraction (drain_bus_probes.gds copy, IHP SG13G2 Rev 1.2, A 9000/0 Metal2, B 9001/0 Metal1,
      h 0.1 um, 10 mA; reference 8.171074335595675 ohm, rel 1e-5), its result reused for the overlay lifecycle G1-G9, G11,
      hidden completion with stub workers (no further solve), G12 compare stubs and shutdown with stub workers at KLayout exit
  p2  a NEW KLayout process: the geometry saved by p1 is restored; then maximised and exited
  p3  a NEW KLayout process: the maximised state is restored; unavailable monitor and malformed settings fall back
Title-bar actions use the Windows messages of the real buttons (WM_CLOSE, WM_SYSCOMMAND SC_MINIMIZE / SC_MAXIMIZE /
SC_RESTORE) where available. Output: docs/rc6_hardening/gui_session/session_<phase>.json (rewritten after every step)."""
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
PHASE = os.environ.get('PEOC_GUI_PHASE', 'p1')
OUT = ROOT / 'docs/rc6_hardening/gui_session'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/rc6/gui_session' / PHASE
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
PYTHON = os.environ.get('PEOC_STUB_PYTHON', r'C:\Python313\python.exe')
SRC = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
S1_CACHE = ROOT / 'validation/rc6/gui_session/s1_payload.pkl'   # the payload of the ONE authorised S1 solve (git-ignored)
USE_CACHE = os.environ.get('PEOC_S1_CACHE') == 'use'            # supplementary runs: reuse it, never solve again
R_REF, REL_TOL = 8.171074335595675, 1e-5
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = sha(SRC)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.rc6_gui_session/1', phase=PHASE, mouse_driven=False, manual_gui_acceptance=False,
           klayout=app.version(), klayout_home=os.environ.get('KLAYOUT_HOME'), steps=[], errors=[])
S = {}
WM_CLOSE, WM_SYSCOMMAND = 0x0010, 0x0112
SC_MINIMIZE, SC_MAXIMIZE, SC_RESTORE = 0xF020, 0xF030, 0xF120


def save():
    (OUT / f'session_{PHASE}.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def pump(s=0.4):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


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


def gate(**checks):
    """Every check must be True; the step records each value."""
    return dict(checks, gate='PASS' if all(v is True for v in checks.values()) else 'FAIL')


def as_int(f):
    for conv in (lambda x: x.to_i(), int):
        try:
            return conv(f)
        except Exception:
            pass
    return None


def rect(r):
    return [r.x, r.y, r.width, r.height]


def layers(view):
    """{node id: (source, visible, dither, width, transparent)} plus the ordered id list."""
    out, order = {}, []
    it = view.begin_layers()
    while not it.at_end():
        lp = it.current(); i = int(lp.id())
        out[i] = (str(lp.source), bool(lp.visible), lp.dither_pattern, lp.width, bool(lp.transparent)); order.append(i); it.next()
    return out, order


def views():
    return [mw.view(i) for i in range(mw.views())]


def cur_index():
    c = mw.current_view_index
    return c() if callable(c) else c


def fresh_ctx(d):
    """The job context exactly as start_job builds it, for the CURRENT state. Used to re-apply the S1 payload through a
    stub worker; allowed only while the layout copy is byte-identical to the solved source."""
    if sha(S['copy']) != H0:
        raise RuntimeError('the layout copy differs from the solved source: the S1 payload may not be re-applied')
    return dict(layout_key=d._current_layout_key(), geom=d._geometry_signature(), snap=d._geometry_snapshot(), inputs=d.inputs_key(),
                snapshot=d._snapshot_context(), spec=d._job_spec())


def ensure_cmp_timer(o):
    if getattr(o, '_cmp_timer', None) is None:
        o._cmp_timer = pya.QTimer(o)
    o._cmp_timer.setInterval(500); o._cmp_timer.timeout = lambda *_: o.poll_compare_job()
    return o._cmp_timer


def hwnd(w):
    try:
        return int(w.winId())
    except Exception:
        return None


def win_msg(w, msg, wparam=0):
    """Post the Windows message of a real title-bar button; returns False if not available (caller falls back to Qt)."""
    h = hwnd(w)
    if not h or os.name != 'nt':
        return False
    try:
        import ctypes
        ctypes.windll.user32.PostMessageW(h, msg, wparam, 0)
        pump(0.8)
        return True
    except Exception:
        return False


def esc(w):
    k = pya.Qt.Key_Escape; k = k.to_i() if hasattr(k, 'to_i') else int(k)
    nm = pya.Qt.NoModifier
    ev = pya.QKeyEvent(pya.QEvent.KeyPress, k, pya.Qt.KeyboardModifiers(nm) if hasattr(pya.Qt, 'KeyboardModifiers') else nm)
    pya.QCoreApplication.sendEvent(w, ev); pump(0.3)


def modal_watchdog():
    """A fresh KLayout home shows a modal 'Tip' box; scripted sessions close any modal box (never our non-modal windows)."""
    w = pya.QApplication.activeModalWidget()
    if w is not None:
        log.setdefault('modal_closed', []).append(f'{type(w).__name__}|{w.windowTitle}')
        w.close()


_wd = pya.QTimer(); _wd.setInterval(700); _wd.timeout = modal_watchdog; _wd.start()


def buttons(d):
    b = {}
    bl = d._results.layout.itemAt(0).layout()
    for i in range(bl.count()):
        w = bl.itemAt(i).widget(); b[str(w.text)] = w
    return b


def field_clear_button(d):
    """The Field analysis tab's 'Clear (restore layout)' button (walks the panel's grid; pya has no typed findChildren)."""
    g = d.fields.layout
    g = g() if callable(g) else g
    for i in range(g.count()):
        w = g.itemAt(i).widget()
        if w is not None and isinstance(w, pya.QPushButton) and str(w.text).startswith('Clear (restore'):
            return w
    return None


# ------------------------------------------------------------------ stub workers (no solve; the real cancel / poll protocol)
def stub_class():
    from klayout_power_switch_extractor.ui.extraction_job import BackgroundExtraction

    class StubJob(BackgroundExtraction):
        """BackgroundExtraction with a sleeping Python process instead of the KLayout worker. poll / cancel / cleanup are the
        real, unmodified methods: 'completion' = writing the captured payload to result.pkl."""
        def __init__(self, job):
            self.dir = Path(tempfile.mkdtemp(prefix='peoc_stub_'))
            self.job = dict(job, result=str(self.dir / 'result.pkl'), error=str(self.dir / 'error.txt'),
                            status=str(self.dir / 'status.txt'))
            self.t0 = time.time()
            # a long-lived stand-in process (run 2 used python, which exited at once in KLayout's environment)
            self.proc = subprocess.Popen(['ping', '-n', '900', '127.0.0.1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            time.sleep(0.3)
            if self.proc.poll() is not None:
                raise RuntimeError('stub worker process ended at once')

        def complete(self, payload_bytes):
            tmp = Path(self.job['result']).with_suffix('.tmp'); tmp.write_bytes(payload_bytes); tmp.replace(self.job['result'])
    return StubJob


def pid_alive(pid):
    try:
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, timeout=20).stdout
        return str(pid) in out
    except Exception:
        return None


# ================================================================== phase p1
def p1():
    from klayout_power_switch_extractor.ui import probe_tool
    log['package'] = probe_tool.__file__
    copy = WORK / SRC.name; shutil.copyfile(SRC, copy); S['copy'] = copy
    mw.load_layout(str(copy), 1); pump(1.5)
    view = pya.LayoutView.current(); view.max_hier(); view.zoom_fit(); pump(0.3)
    S['view'] = view
    base, base_order = layers(view); S['base'] = base
    d = probe_tool.show_dialog(); pump(1.0); S['d'] = d
    S['b'] = buttons(d)

    def window():
        f = as_int(d.windowFlags)
        return gate(context_help_bit_absent=(f & 0x10000) == 0, minimise_button=(f & 0x4000) != 0, maximise_button=(f & 0x8000) != 0,
                    close_button=(f & 0x08000000) != 0, non_modal=not d.isModal(), owned_by_main_window=d.parentWidget() == mw,
                    single_instance=probe_tool.show_dialog() is d) | dict(flags=hex(f), geometry=rect(d.geometry),
                                                                           geometry_restore=getattr(d, 'geometry_restore', None))
    step('00_window_flags_D3', window)

    def s1():
        d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1,
                     current_ma=10.0)
        pump(0.5)
        spec = d._tech_spec()
        if USE_CACHE:                                   # no solve: the cached S1 payload through a stub worker
            S['payload'] = S1_CACHE.read_bytes()
            snap = d._geometry_snapshot()
            jspec = d._job_spec()
            S['ctx'] = dict(layout_key=d._current_layout_key(), geom=d._geometry_signature(), snap=snap, inputs=d.inputs_key(),
                            snapshot=d._snapshot_context(), spec=jspec)
            job = stub_class()(dict(jspec)); d.job = job; d.job_context = dict(S['ctx']); d._job_timer.start()
            job.complete(S['payload']); pump(2.5)
            try:
                job.proc.kill()
            except Exception:
                pass
            S['source'] = 'cache of the authorised S1 solve (no new solve)'
        else:
            d.tabs.setCurrentIndex(0); d.extract_btn.click(); pump(0.3)
            job = d.job
            orig = job.poll

            def capture():
                r = orig()
                if r is not None and r[0] == 'done' and 'payload' not in S:
                    p = dict(r[1]); p.pop('bottlenecks_pending', None)
                    S['payload'] = pickle.dumps(p); S['ctx'] = dict(d.job_context)
                    S1_CACHE.parent.mkdir(parents=True, exist_ok=True); S1_CACHE.write_bytes(S['payload'])
                return r
            job.poll = capture
            d.wait_for_job(900)
            t = time.time()
            while getattr(d, 'bn_job', None) is not None and time.time() - t < 600:
                pump(0.3)
            S['source'] = 'real solve (background worker)'
        x = d.extraction or {}
        R = (x.get('resistance') or {}).get('R_eff_ohm')
        rel = abs(R - R_REF) / R_REF if R else None
        S['markers_after_s1'] = len(d.fields.markers)
        after, _ = layers(view)
        return gate(R_within_tolerance=rel is not None and rel <= REL_TOL, payload_captured='payload' in S,
                    overlay_drawn=len(d.fields.markers) > 0, layers_changed_by_analysis_view=after != base,
                    profile_is_ihp_rev12='sg13g2' in spec['key'].lower()) | dict(
            R_ohm=R, R_ref_ohm=R_REF, rel_err=rel, tolerance=REL_TOL, profile=spec['key'], profile_digest=spec['digest'],
            status=x.get('status'), mesh_um=0.1, current_mA=10.0, markers=len(d.fields.markers), source=S.get('source'),
            hidden_entries=sum(1 for v in after.values() if not v[1]), n_entries=len(after))
    step('01_S1_real_extraction', s1)

    def g1():
        out = {}
        S['b']['Clear overlay'].click(); pump(0.3)
        out['bottom_clear'] = dict(markers=len(d.fields.markers), layers_restored=layers(view)[0] == base,
                                   result_kept=d.extraction is not None, highlights=len(d._cand_markers))
        d.fields.draw_btn.click(); pump(0.5)
        out['redrawn_markers'] = len(d.fields.markers)
        fc = field_clear_button(d)
        if fc is not None:
            fc.click()
        else:
            d.fields.clear(restore=True)
        pump(0.3)
        out['field_tab_clear'] = dict(button_found=fc is not None, markers=len(d.fields.markers),
                                      layers_restored=layers(view)[0] == base, result_kept=d.extraction is not None)
        return gate(bottom_clear_restores=out['bottom_clear']['layers_restored'] and out['bottom_clear']['markers'] == 0,
                    field_clear_restores=out['field_tab_clear']['layers_restored'] and out['field_tab_clear']['markers'] == 0,
                    results_kept=out['bottom_clear']['result_kept'] and out['field_tab_clear']['result_kept'],
                    redraw_worked=out['redrawn_markers'] > 0) | out
    step('02_G1_both_clear_buttons', g1)

    def g3():
        d.fields.draw(); pump(0.2)
        errs = []
        for f in (lambda: S['b']['Clear overlay'].click(), lambda: S['b']['Clear overlay'].click(), d.fields.release,
                  d.fields.release, lambda: d.fields.clear(restore=True), d.clear_overlay):
            try:
                f(); pump(0.1)
            except Exception as exc:
                errs.append(f'{type(exc).__name__}: {exc}')
        return gate(no_errors=not errs, layers_restored=layers(view)[0] == base, no_markers=len(d.fields.markers) == 0,
                    no_pending_state=not d.fields._layer_states) | dict(errors=errs)
    step('03_G3_repeated_clear_and_release', g3)

    def g2_close_button():
        d.fields.draw(); pump(0.3)
        drawn = len(d.fields.markers)
        err = None
        try:
            S['b']['Close'].click(); pump(0.4)
        except Exception as exc:
            err = f'{type(exc).__name__}: {exc}'
        res = dict(drawn_before=drawn, exception=err, visible=d.isVisible(), markers=len(d.fields.markers),
                   layers_restored=layers(view)[0] == base, watch_active=d._watch.isActive(), vp_timer=d.fields._vp_timer.isActive(),
                   viewport_hooked=d.fields._vp_view is not None, result_kept=d.extraction is not None, destroyed=d._destroyed())
        d2 = probe_tool.show_dialog(); pump(0.6)
        res.update(reopen_same_object=d2 is d, visible_after_reopen=d.isVisible(), watch_after_reopen=d._watch.isActive(),
                   markers_after_reopen=len(d.fields.markers), layers_after_reopen_base=layers(view)[0] == base,
                   result_after_reopen=d.extraction is not None, log=list(d.lifecycle_log[-2:]))
        return gate(no_exception=err is None, hidden=not res['visible'], overlay_removed=res['markers'] == 0,
                    layers_restored=res['layers_restored'], monitoring_stopped=not res['watch_active'] and not res['vp_timer'],
                    result_kept=res['result_kept'], reopened=res['reopen_same_object'] and res['visible_after_reopen'],
                    no_auto_redraw=res['markers_after_reopen'] == 0, monitoring_resumed=res['watch_after_reopen'],
                    valid_result_reusable=res['result_after_reopen']) | res
    step('04_G2_close_button', g2_close_button)

    def g2_title_x():
        d.fields.draw(); pump(0.3)
        real = win_msg(d, WM_CLOSE)
        if not real:
            d.close(); pump(0.3)
        res = dict(real_wm_close=real, visible=d.isVisible(), markers=len(d.fields.markers), layers_restored=layers(view)[0] == base,
                   watch_active=d._watch.isActive(), result_kept=d.extraction is not None)
        probe_tool.show_dialog(); pump(0.5)
        res.update(markers_after_reopen=len(d.fields.markers), result_after_reopen=d.extraction is not None)
        return gate(hidden=not res['visible'], overlay_removed=res['markers'] == 0, layers_restored=res['layers_restored'],
                    monitoring_stopped=not res['watch_active'], result_kept=res['result_kept'],
                    no_auto_redraw=res['markers_after_reopen'] == 0) | res
    step('05_G2_title_bar_X', g2_title_x)

    def g4():
        d.fields.draw(); pump(0.3)
        m = len(d.fields.markers)
        esc(d)
        res = dict(visible=d.isVisible(), markers_kept=len(d.fields.markers) == m and m > 0, watch=d._watch.isActive(),
                   closed_flag=d._closed)
        return gate(window_stays_open=res['visible'] and not res['closed_flag'], overlay_untouched=res['markers_kept'],
                    monitoring_running=res['watch']) | res
    step('06_G4_escape_ignored', g4)

    def g8():
        before_modal = pya.QApplication.activeModalWidget()
        t0 = time.time()
        S['b']['Model scope / help'].click(); pump(0.4)
        dt = time.time() - t0
        h = d._help
        h_flags = as_int(h.windowFlags)
        modal_now = pya.QApplication.activeModalWidget()
        S['b']['Model scope / help'].click(); pump(0.3)
        same = d._help is h
        n_help = sum(1 for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
                     and str(w.windowTitle) == 'Model scope and limitations')
        text_ok = str(h._text.toPlainText()).startswith(str(probe_tool.pres.SCOPE_TEXT)[:200])
        extractor_usable = d.isEnabled() and d.extract_btn.isEnabled()
        d.mesh.setValue(0.1); pump(0.1)                  # interacting with the extractor while Help is open
        esc(h)
        help_hidden_by_esc = not h.isVisible()
        return gate(returns_immediately=dt < 3.0, non_modal=not h.isModal() and modal_now is None, single_instance=same and n_help == 1,
                    same_scientific_text=text_ok, extractor_usable=extractor_usable, help_esc_normal=help_hidden_by_esc,
                    no_context_help_bit=(h_flags & 0x10000) == 0, extractor_still_open=d.isVisible()) | dict(
            seconds=round(dt, 2), help_flags=hex(h_flags), modal_before=str(before_modal))
    step('07_G8_help_window', g8)

    def g9():
        d.fields.draw(); pump(0.3)
        st0 = (len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction))
        out = {}
        real_min = win_msg(d, WM_SYSCOMMAND, SC_MINIMIZE)
        if not real_min:
            d.showMinimized(); pump(0.5)
        out['minimised'] = dict(real=real_min, isMinimized=d.isMinimized(), may_draw=d.may_draw(),
                                same=(len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction)) == st0)
        d.watch_layout(); pump(0.9)                         # a watch tick while minimised: nothing drawn, nothing cleared
        out['minimised_tick_same'] = (len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction)) == st0
        real_rest = win_msg(d, WM_SYSCOMMAND, SC_RESTORE)
        if not real_rest:
            d.showNormal(); pump(0.5)
        out['restored'] = dict(real=real_rest, normal=not d.isMinimized() and not d.isMaximized(),
                               same=(len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction)) == st0)
        real_max = win_msg(d, WM_SYSCOMMAND, SC_MAXIMIZE)
        if not real_max:
            d.showMaximized(); pump(0.5)
        out['maximised'] = dict(real=real_max, isMaximized=d.isMaximized(),
                                same=(len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction)) == st0)
        win_msg(d, WM_SYSCOMMAND, SC_MINIMIZE) or (d.showMinimized(), pump(0.5))
        probe_tool.show_dialog(); pump(0.6)                # Tools entry while minimised (from maximised): back to maximised
        out['tools_entry_from_minimised'] = dict(maximised=d.isMaximized(), minimised=d.isMinimized(),
                                                  same=(len(d.fields.markers), layers(view)[0], d.inputs_key(), id(d.extraction)) == st0)
        d.showNormal(); pump(0.4)
        return gate(minimise_works=out['minimised']['isMinimized'], minimise_preserves=out['minimised']['same'] and out['minimised_tick_same'],
                    no_draw_while_minimised=not out['minimised']['may_draw'], restore_preserves=out['restored']['normal'] and out['restored']['same'],
                    maximise_works=out['maximised']['isMaximized'], maximise_preserves=out['maximised']['same'],
                    tools_entry_restores_maximised=out['tools_entry_from_minimised']['maximised'] and not out['tools_entry_from_minimised']['minimised']
                    and out['tools_entry_from_minimised']['same']) | out
    step('08_G9_minimise_maximise', g9)

    StubJob = stub_class()

    def hidden_completion(how):
        """Stub worker completes while the window is closed (how='closed') or minimised: result stored, no overlay, no layer
        hiding, no view activation, no reopening."""
        d.clear_overlay(); pump(0.2)
        nviews, cur = mw.views(), cur_index()
        ctx = fresh_ctx(d)
        job = StubJob(dict(ctx['spec'])); d.job = job; d.job_context = ctx
        d.extraction = None; d.fields.set_field(None)
        d.extract_btn.setEnabled(False); d.cancel_btn.setEnabled(True); d._job_timer.start()
        if how == 'closed':
            d.close(); pump(0.3)
        else:
            win_msg(d, WM_SYSCOMMAND, SC_MINIMIZE) or (d.showMinimized(), pump(0.5))
        pid = job.proc.pid
        job.complete(S['payload']); pump(2.0)
        res = dict(job_done=d.job is None, result_stored=d.extraction is not None, markers=len(d.fields.markers),
                   layers_base=layers(view)[0] == base, views_same=mw.views() == nviews, current_view_same=cur_index() == cur,
                   visible=d.isVisible(), minimised=d.isMinimized(), worker_alive_after=pid_alive(pid),
                   R=((d.extraction or {}).get('resistance') or {}).get('R_eff_ohm'))
        try:
            job.proc.kill()
        except Exception:
            pass
        probe_tool.show_dialog(); pump(0.6)
        res.update(after_reopen_result=d.extraction is not None, after_reopen_markers=len(d.fields.markers),
                   log=list(d.lifecycle_log[-2:]))
        return gate(result_stored=res['result_stored'] and res['R'] == S.get('R_s1', res['R']), no_overlay=res['markers'] == 0,
                    no_layer_hiding=res['layers_base'], no_view_change=res['views_same'] and res['current_view_same'],
                    not_reopened=(not res['visible']) if how == 'closed' else res['minimised'],
                    reopen_verifies_and_keeps_valid=res['after_reopen_result'], no_auto_redraw=res['after_reopen_markers'] == 0) | res
    S['R_s1'] = (d.extraction or {}).get('resistance', {}).get('R_eff_ohm')
    step('09_G5_completion_while_closed', lambda: hidden_completion('closed'))
    step('10_G5_completion_while_minimised', lambda: hidden_completion('minimised'))

    def reentrant():
        """apply_payload's process_events with the window closed by an event during it (large-field path) and a
        re-entrant poll_job: nothing drawn, applied once."""
        d.clear_overlay(); pump(0.2)
        ctx = fresh_ctx(d)
        job = StubJob(dict(ctx['spec'])); d.job = job; d.job_context = ctx
        d.extraction = None; d.fields.set_field(None); d._job_timer.start()
        calls = dict(apply=0, reentrant_poll=0)
        orig_apply = d.apply_payload
        orig_set = d.fields.set_field

        def set_field_spy(fs, *a, **k):
            r = orig_set(fs, *a, **k)
            if fs is not None:
                calls['reentrant_poll'] += 1; d.poll_job()          # a timer tick re-entering during the application
                n = fs.elements

                def padded():                                       # only apply_payload's triangle count sees 30001 more:
                    if sys._getframe(1).f_code.co_name == 'apply_payload':     # forces the large-field branch (process_events)
                        return n() + [dict(Kmag=[0.0] * 30001)]
                    return n()
                fs.elements = padded
                closer = pya.QTimer(); closer.setSingleShot(True); closer.timeout = lambda *_: d.close(); closer.start(0)
                S['closer'] = closer
            return r

        def apply_spy(p, c):
            calls['apply'] += 1
            return orig_apply(p, c)
        d.fields.set_field = set_field_spy; d.apply_payload = apply_spy
        try:
            job.complete(S['payload']); pump(2.5)
        finally:
            d.fields.set_field = orig_set; d.apply_payload = orig_apply
            try:
                job.proc.kill()
            except Exception:
                pass
        res = dict(calls=calls, visible=d.isVisible(), markers=len(d.fields.markers), layers_base=layers(view)[0] == base,
                   result_stored=d.extraction is not None, log=list(d.lifecycle_log[-3:]))
        try:
            del d.extraction['_field'].elements
        except Exception:
            pass
        probe_tool.show_dialog(); pump(0.5)
        return gate(applied_once=calls['apply'] == 1, closed_during_events=not res['visible'], nothing_drawn=res['markers'] == 0,
                    layers_base=res['layers_base'], result_stored=res['result_stored']) | res
    step('11_G5_reentrant_events_during_apply', reentrant)

    def g6():
        out = {}
        out['reuse_valid'] = d.verify_current('Reuse') is None
        p = WORK / 'export_after_reopen.json'
        out['export_after_reopen'] = d.export(str(p)) == str(p) and p.is_file()
        d.close(); pump(0.3)
        good = copy.read_bytes()
        with open(copy, 'ab') as f:                            # the file on disk changes while the window is closed
            f.write(b'\0' * 2048)
        probe_tool.show_dialog(); pump(0.6)
        out['stale_after_reopen'] = dict(result=d.extraction is not None, head=str(d.headline.text)[:200],
                                         markers=len(d.fields.markers), log=d.lifecycle_log[-1])
        copy.write_bytes(good); pump(0.3)
        return gate(valid_reusable=out['reuse_valid'] and out['export_after_reopen'],
                    stale_rejected=not out['stale_after_reopen']['result'] and out['stale_after_reopen']['markers'] == 0) | out
    step('12_G6_reuse_after_reopen_and_stale_rejection', g6)

    def reapply():
        """Restore the S1 result from the captured payload (stub worker; no solve) for the next steps."""
        ctx = fresh_ctx(d)
        job = StubJob(dict(ctx['spec'])); d.job = job; d.job_context = ctx; d._job_timer.start()
        job.complete(S['payload']); pump(2.0)
        try:
            job.proc.kill()
        except Exception:
            pass
        ok = d.extraction is not None and len(d.fields.markers) > 0
        S.setdefault('reapply', []).append(dict(ok=ok, head=str(d.headline.text)[:200], job_done=d.job is None))
        return ok

    def g7():
        out = {}
        out['reapplied'] = reapply()
        # (a) entries inserted / deleted / duplicated / modified by the user after the analysis view was applied
        d.fields.clear(restore=True); pump(0.2)
        it = view.begin_layers(); dup = pya.LayerPropertiesNode(); dup.source = str(it.current().source)
        view.insert_layer(view.begin_layers(), dup); pump(0.2)    # a duplicate source entry before the draw
        base2, order2 = layers(view)
        d.fields.draw(); pump(0.3)
        ins = pya.LayerPropertiesNode(); ins.source = '200/0'; ins.dither_pattern = 7
        view.insert_layer(view.begin_layers(), ins); pump(0.1)    # inserted after the draw (shifts every position)
        new_id = layers(view)[1][0]; ins_props = layers(view)[0][new_id]
        it = view.begin_layers(); it.next(); it.next(); deleted = int(it.current().id()); view.delete_layer(it)
        it = view.begin_layers()
        while not it.at_end() and int(it.current().id()) in (new_id,):
            it.next()
        it.next(); um = it.current(); user_id = int(um.id()); um.visible = True; um.dither_pattern = 5; view.set_layer_properties(it, um)
        note = d.fields.clear(restore=True); pump(0.2)
        now, _ = layers(view)
        rep = d.fields.last_restore[-1] if d.fields.last_restore else {}
        out['a'] = dict(new_entry_untouched=now.get(new_id) == ins_props,
                        restored_by_id=all(now[i] == base2[i] for i in now if i in base2 and i not in (deleted, user_id)),
                        deleted_reported=('id', deleted) in rep.get('unmatched', []),
                        user_modified_left=now[user_id][1:3] == (True, 5) and ('id', user_id) in rep.get('modified', []),
                        note=note, duplicate_source_entries=sum(1 for v in base2.values() if v[0] == dup.source))
        view.delete_layer(view.begin_layers())                     # remove the inserted test entries again
        it = view.begin_layers()
        while not it.at_end():
            if str(it.current().source) == dup.source and int(it.current().id()) not in base:
                view.delete_layer(it); break
            it.next()
        # (b) the source view changes (another layout selected): the ORIGINATING view is restored
        base_b = layers(view)[0]
        d.fields.draw(); pump(0.3)
        src_hidden = sum(1 for v in layers(view)[0].values() if not v[1])
        copy2 = WORK / 'second_copy.gds'; shutil.copyfile(SRC, copy2)
        mw.load_layout(str(copy2), 1); pump(0.5); v2 = pya.LayoutView.current(); v2_base = layers(v2)[0]
        d.watch_layout(); pump(0.9)
        out['b'] = dict(hidden_before=src_hidden, originating_view_restored=layers(view)[0] == base_b,
                        other_view_untouched=layers(v2)[0] == v2_base, result_cleared=d.extraction is None)
        # (c) analysis view (native 2.5D layout) current while closing: the source view is restored, the analysis view untouched
        mw.select_view([i for i, v in enumerate(views()) if v is view][0]); pump(0.5); d.watch_layout(); pump(0.4)
        out['c_reapplied'] = reapply()
        d.fields.draw(); pump(0.3)
        msg = d.fields.open_d25() if hasattr(d.fields, 'open_d25') else None; pump(1.5)
        av = next((v for v in views() if str(v.active_cellview().filename()).endswith('field_analysis.gds')), view)
        mw.select_view([i for i, v in enumerate(views()) if v is av][0]); pump(0.4)
        av_layers = layers(av)[0] if av is not view else None
        d.watch_layout(); pump(0.4)
        out['c'] = dict(open_d25=str(msg)[:160], analysis_view_current=av is not view and pya.LayoutView.current() is not view, result_kept_with_analysis_view=d.extraction is not None)
        d.fields.draw(); pump(0.4)
        out['c']['draw_switched_to_source'] = pya.LayoutView.current() is view
        mw.select_view([i for i, v in enumerate(views()) if v is av][0] if av is not view else 0); pump(0.3)
        d.close(); pump(0.4)
        out['c'].update(source_restored=layers(view)[0] == base_b,
                        analysis_view_untouched=av is view or layers(av)[0] == av_layers)
        probe_tool.show_dialog(); pump(0.5)
        out['c']['reopen_with_analysis_view_keeps_result'] = d.extraction is not None
        mw.select_view([i for i, v in enumerate(views()) if v is view][0]); pump(0.4); d.watch_layout(); pump(0.4)
        # (d) the originating view is destroyed while the analysis view is applied
        d.fields.draw(); pump(0.3)
        idx = [i for i, v in enumerate(views()) if v is view][0]
        mw.select_view(idx); pump(0.2)
        err = None
        try:
            mw.close_current_view(); pump(0.8)
            d.clear_overlay(); d.close(); pump(0.3); d.fields.release(); pump(0.1)
        except Exception as exc:
            err = f'{type(exc).__name__}: {exc}'
        out['d'] = dict(error=err, view_destroyed=view._destroyed(), pending=bool(d.fields._layer_states),
                        report=d.fields.last_restore[-1] if d.fields.last_restore else None, log=d.lifecycle_log[-1])
        probe_tool.show_dialog(); pump(0.6)
        out['d']['after_reopen_result_cleared'] = d.extraction is None
        a, b, c, dd = out['a'], out['b'], out['c'], out['d']
        return gate(inserted_entry_untouched=a['new_entry_untouched'], restored_by_node_id=a['restored_by_id'],
                    deletion_reported=a['deleted_reported'], user_change_kept_and_reported=a['user_modified_left'],
                    source_change_restores_origin=b['originating_view_restored'] and b['other_view_untouched'],
                    analysis_view_handled=c['analysis_view_current'] and c['source_restored'] and c['analysis_view_untouched']
                    and c['reopen_with_analysis_view_keeps_result'],
                    destroyed_view_safe=dd['error'] is None and dd['view_destroyed'] and not dd['pending']) | out
    step('13_G7_views_and_entries', g7)
    log['reapply'] = S.get('reapply')

    def g12_compare():
        o = d.optimiser
        if o is None:
            return dict(gate='FAIL', reason=f'no optimiser panel: {getattr(d, "_optimiser_error", None)}')
        out = {}
        for how in ('closed', 'minimised'):
            nviews = mw.views(); cur = cur_index()
            j = StubJob(dict(mode='compare')); o.cmp_job = j
            ensure_cmp_timer(o).start()
            called = []
            orig = o.compare; o.compare = lambda *a: called.append(1)
            if how == 'closed':
                d.close(); pump(0.3)
            else:
                win_msg(d, WM_SYSCOMMAND, SC_MINIMIZE) or (d.showMinimized(), pump(0.5))
            j.complete(pickle.dumps(dict(compare_data=['stub entry (never drawn)']))); pump(1.5)
            o.compare = orig
            out[how] = dict(compare_called=bool(called), data_stored=o.compare_data == ['stub entry (never drawn)'],
                            views_same=mw.views() == nviews, current_view_same=cur_index() == cur,
                            job_done=o.cmp_job is None, status=str(o.status.text)[:160], visible=d.isVisible())
            try:
                j.proc.kill()
            except Exception:
                pass
            o.compare_data = []
            probe_tool.show_dialog(); pump(0.4)
        return gate(**{f'{h}_no_compare_draw': not out[h]['compare_called'] and out[h]['data_stored'] and out[h]['views_same']
                       and out[h]['current_view_same'] and out[h]['job_done'] for h in out}) | out
    step('14_G12_hidden_compare_completion', g12_compare)

    def shutdown_prep():
        """Workers left running at KLayout exit: an extraction stub, a bottleneck stub and a compare stub (sleeping
        processes). p1 then exits KLayout through the main window; the next phase checks that every pid is gone."""
        pids = {}
        spec = dict(S['ctx']['spec'])
        job = StubJob(spec); d.job = job; d.job_context = dict(S['ctx']); d._job_timer.start(); pids['job'] = job.proc.pid
        bn = StubJob(spec); d.bn_job = bn; pids['bn_job'] = bn.proc.pid
        if d.optimiser is not None:
            c = StubJob(dict(mode='compare')); d.optimiser.cmp_job = c; pids['cmp_job'] = c.proc.pid
            ensure_cmp_timer(d.optimiser).start()
        (OUT / 'p1_worker_pids.json').write_text(json.dumps(pids), encoding='utf8')
        d.showNormal(); pump(1.0)
        # resize IN PLACE on the screen that holds the dialog (moving it to another monitor with another Windows scale factor
        # makes Windows/Qt rescale it: runs 3, 4 and 6 ended at 1332 x 782 instead of 760 x 600)
        g0 = d.normalGeometry; cx, cy = g0.x + g0.width // 2, g0.y + g0.height // 2
        scr = next((a for a in d._screens() if a[0] <= cx < a[0] + a[2] and a[1] <= cy < a[1] + a[3]), d._screens()[0])
        w, h = min(760, scr[2] - 40), min(600, scr[3] - 60)
        target = (scr[0] + 20, scr[1] + 40, w, h)
        d.setGeometry(*target); pump(0.6)
        (OUT / 'p1_geometry.json').write_text(json.dumps(dict(target=target, screen=scr)), encoding='utf8')
        return gate(geometry_accepted=rect(d.normalGeometry) == list(target), workers_alive=all(pid_alive(v) for v in pids.values())) | dict(
            target=target, screen=scr, before=rect(g0),pids=pids, alive={k: pid_alive(v) for k, v in pids.items()}, geometry=rect(d.geometry),
                    normal_geometry=rect(d.normalGeometry))
    def min_size():
        """Diagnostic: which widgets set the window's minimum size (largest minimumSizeHint widths)."""
        ms = d.minimumSizeHint(); mx = d.minimumSize
        rows = []
        for w in pya.QApplication.allWidgets():
            try:
                if w.window() != d or not w.isVisibleTo(d):
                    continue
                h = w.minimumSizeHint()
                txt = str(w.text) if hasattr(w, 'text') and not callable(getattr(w, 'text')) else ''
                rows.append((h.width, h.height, type(w).__name__, txt[:90]))
            except Exception:
                pass
        rows.sort(reverse=True)
        return dict(dialog_min_hint=[ms.width, ms.height], dialog_min_size=[mx.width, mx.height], source_label=str(d.source.text), widest=rows[:8])
    step('15a_diagnostic_minimum_size', min_size)
    step('15_G12_shutdown_preparation', shutdown_prep)


# ================================================================== phase p2 / p3 (new processes)
def p2():
    from klayout_power_switch_extractor.ui import probe_tool
    from klayout_power_switch_extractor.ui import window_state as W

    def workers_gone():
        pids = json.loads((OUT / 'p1_worker_pids.json').read_text(encoding='utf8'))
        alive = {k: pid_alive(v) for k, v in pids.items()}
        p1 = json.loads((OUT / 'session_p1.json').read_text(encoding='utf8'))
        q = p1.get('at_quit', {})
        return gate(no_orphan_workers=not any(alive.values()), shutdown_ran=bool(q.get('shutdown')),
                    timers_stopped=q.get('timers_active') == {k: False for k in q.get('timers_active', {})} and bool(q.get('timers_active'))) | dict(
            pids=pids, alive=alive, at_quit=q)
    step('20_G12_no_orphans_after_p1_exit', workers_gone)

    def restore():
        text = app.get_config(W.CONFIG_KEY)
        target = json.loads((OUT / 'p1_geometry.json').read_text(encoding='utf8'))['target']
        d = probe_tool.show_dialog(); pump(1.0); S['d'] = d
        ng = rect(d.normalGeometry)
        exp, _ = W.place(text, d._screens())
        return gate(stored=bool(text), stored_is_p1_geometry=bool(text) and [json.loads(text)[k] for k in ('x', 'y', 'width', 'height')] == list(target),
                    restored_exactly=exp is not None and ng == [exp['x'], exp['y'], exp['width'], exp['height']], not_maximised=not d.isMaximized(),
                    not_minimised=not d.isMinimized()) | dict(stored=text, normal_geometry=ng, geometry_restore=d.geometry_restore)
    step('21_G10_geometry_restored_in_new_process', restore)

    def maximise():
        d = S['d']
        win_msg(d, WM_SYSCOMMAND, SC_MAXIMIZE) or (d.showMaximized(), pump(0.5))
        return dict(maximised=d.isMaximized(), normal_geometry=rect(d.normalGeometry))
    step('22_maximise_before_exit', maximise)


def p3():
    from klayout_power_switch_extractor.ui import probe_tool
    from klayout_power_switch_extractor.ui import window_state as W

    def restore_max():
        text = app.get_config(W.CONFIG_KEY)
        d = probe_tool.show_dialog(); pump(1.0); S['d'] = d
        rec = json.loads(text) if text else {}
        ng = rect(d.normalGeometry)
        maxed = d.isMaximized()
        d.showNormal(); pump(0.5)
        return gate(stored_maximised=rec.get('maximised') is True, restored_maximised=maxed,
                    normal_geometry_kept=rect(d.normalGeometry) == [rec.get(k) for k in ('x', 'y', 'width', 'height')]) | dict(
            stored=text, normal_geometry_while_max=ng, after_show_normal=rect(d.normalGeometry))
    step('30_G10_maximised_state_restored', restore_max)

    def fallbacks():
        out = {}
        cases = dict(off_screen=W.encode(60000, 60000, 700, 600, False), malformed='{"schema": "peoc.extractor_window/1", "x": "1"',
                     wrong_schema=json.dumps(dict(schema='other/9', x=0, y=0, width=700, height=600, maximised=False)),
                     bool_as_int=json.dumps(dict(schema=W.SCHEMA, x=True, y=0, width=700, height=600, maximised=False)),
                     huge=json.dumps(dict(schema=W.SCHEMA, x=0, y=0, width=10 ** 30, height=600, maximised=False)))
        keep = app.get_config(W.CONFIG_KEY)
        for name, text in cases.items():
            app.set_config(W.CONFIG_KEY, text)
            t = probe_tool.ProbeResistanceDialog(mw, pya.LayoutView.current())
            g = t.restore_geometry()
            fb = t.fit_to_screen() if g is None else None
            out[name] = dict(applied=g, reason=t.geometry_restore['reason'], default_used=fb is not None)
            t.shutdown(); t._destroy()
        app.set_config(W.CONFIG_KEY, keep)
        return gate(**{f'{k}_falls_back': v['applied'] is None and v['default_used'] for k, v in out.items()}) | out
    step('31_G10_unavailable_monitor_and_malformed_settings', fallbacks)


# ------------------------------------------------------------------ exit through the main window (aboutToQuit fires)
def at_quit(*_):
    from klayout_power_switch_extractor.ui import probe_tool
    d = probe_tool._DIALOG
    q = log.setdefault('at_quit', {})
    try:
        q['shutdown'] = list(d.lifecycle_log[-2:]) if d is not None else None
        q['timers_active'] = dict(watch=d._watch.isActive(), job=d._job_timer.isActive(), viewport=d.fields._vp_timer.isActive(),
                                  compare=bool(d.optimiser and getattr(d.optimiser, '_cmp_timer', None) and d.optimiser._cmp_timer.isActive()),
                                  optimiser=bool(d.optimiser and d.optimiser.timer.isActive()))
        q['jobs'] = dict(job=d.job is None, bn_job=getattr(d, 'bn_job', None) is None,
                         cmp_job=getattr(d.optimiser, 'cmp_job', None) is None if d.optimiser else None)
        q['stored_geometry'] = app.get_config('peoc-extractor-window')
    except Exception:
        q['error'] = traceback.format_exc()
    log['source_gds_unchanged'] = sha(SRC) == H0
    save()


def main():
    try:
        dict(p1=p1, p2=p2, p3=p3)[PHASE]()
    except Exception:
        log['errors'].append(traceback.format_exc())
    log['source_gds_unchanged'] = sha(SRC) == H0
    save()
    from klayout_power_switch_extractor.ui import probe_tool
    probe_tool._hook_quit()                          # connected before ours: the dialog's shutdown runs first
    app.aboutToQuit += at_quit
    mw.close()                                       # the normal exit path (File > Exit equivalent)


_t = pya.QTimer(); _t.setSingleShot(True); _t.timeout = main; _t.start(3000)
