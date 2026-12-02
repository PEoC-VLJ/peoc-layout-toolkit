"""rc4 continuous GUI session (directive "rc3 User Acceptance Failure", section 10): ONE KLayout session, the extractor
opened from the installed Tools menu entry, every step in sequence. SCRIPTED through the dialog's own widgets and KLayout's
API, not mouse driven (no claim of manual usability verification).

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa008/gui_session_rc4.py
    -> docs/SA-008/session_rc4/*.png + session.json

Responsiveness is measured with a 100 ms QTimer that runs for the whole session: during an extraction the largest gap
between its ticks shows whether the KLayout event loop kept running (rc3: the whole extraction blocked it)."""
import hashlib
import json
import os
import shutil
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ.get('PEOC_REPO') or Path(__file__).resolve().parents[2])
OUT = ROOT / 'docs/SA-008/session_rc4'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa008/session_rc4'; WORK.mkdir(parents=True, exist_ok=True)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.gui_session/2', mouse_driven=False, steps=[], errors=[])
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
SRC = dict(passive=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', modified=ROOT / 'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds',
           nmos=ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', ng50=ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
H0 = {k: sha(p) for k, p in SRC.items()}
TICKS = []
import faulthandler
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)    # native crashes leave a trace
STOP = int(os.environ.get('PEOC_SESSION_STOP', '99'))


def _tick():
    TICKS.append(time.time())


_tick_timer = pya.QTimer(); _tick_timer.timeout += _tick; _tick_timer.start(100)


def max_gap(t0, t1):
    ts = [t for t in TICKS if t0 <= t <= t1]
    ts = [t0] + ts + [t1]
    return round(max(b - a for a, b in zip(ts, ts[1:])), 3), len(ts) - 2


def pump(s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def copy(k):
    dst = WORK / SRC[k].name; shutil.copyfile(SRC[k], dst); return dst


def open_file(path, new_view=True):
    mw.load_layout(str(path), 1 if new_view else 0); pump(2.0)
    v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5)
    return v


def grab(name, w):
    pump(0.4); w.grab().save(str(OUT / name)); return name


def window_shot(name):
    pump(0.4); mw.grab().save(str(OUT / name)); return name


def step(n, title, fn):
    if n > STOP:
        return
    t = time.time()
    print(f'STEP {n} start', file=_FH, flush=True)
    try:
        res = fn()
        log['steps'].append(dict(n=n, title=title, ok=True, wall_s=round(time.time() - t, 1), result=res))
    except Exception:
        log['steps'].append(dict(n=n, title=title, ok=False, error=traceback.format_exc()))
        log['errors'].append(f'step {n}: ' + traceback.format_exc())
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')    # after every step


def extract(d, timeout=1200):
    t0 = time.time()
    d.extract_btn.click(); pump(0.3)
    started = d.job is not None
    pid = d.job.proc.pid if started else None
    heads = []
    end = t0 + timeout
    while d.job is not None and time.time() < end:
        pump(0.5); heads.append(d.headline.text)
    t1 = time.time()
    gap, n = max_gap(t0, t1)
    return dict(background=started, worker_pid=pid, wall_s=round(t1 - t0, 1), max_event_loop_gap_s=gap, ticks=n,
                stage_messages=sorted(set(h for h in heads if h.startswith('Running')))[:6], headline=d.headline.text,
                apply_timing_s={k: round(v, 2) for k, v in (getattr(d, 'apply_timing', None) or {}).items()})


def current_view_file():
    v = pya.LayoutView.current()
    return Path(v.active_cellview().filename()).name if v and v.active_cellview().is_valid() else None


def layer_state(view):
    out = []; it = view.begin_layers()
    while not it.at_end():
        lp = it.current(); out.append((lp.source_layer, lp.source_datatype, lp.visible, lp.dither_pattern, lp.width)); it.next()
    return out


def make_unrecognised():
    """An independently drawn layout that is not in the example registry: L-shaped Metal1 lead, Via1 array, Metal2 strap."""
    ly = pya.Layout(); ly.dbu = 0.001; top = ly.create_cell('UNRECOGNISED_TEST')
    m1, m2, v1 = ly.layer(8, 0), ly.layer(10, 0), ly.layer(19, 0)
    pa, pb = ly.layer(9000, 0), ly.layer(9001, 0)
    um = lambda *b: pya.DBox(*b)
    top.shapes(m1).insert(um(0, 0, 12, 0.8)); top.shapes(m1).insert(um(11.2, 0, 12, 6))        # L-shaped Metal1, 0.8 um wide
    top.shapes(m2).insert(um(10.6, 5.0, 24, 6.6))                                              # Metal2 strap, 1.6 um wide
    for k in range(3):
        for j in range(2):
            x = 11.35 + 0.25 * j; y = 5.2 + 0.4 * k
            top.shapes(v1).insert(um(x, y, x + 0.19, y + 0.19))
    top.shapes(pa).insert(um(0.0, 0.0, 0.6, 0.8))       # probe A over Metal1 only
    top.shapes(pb).insert(um(23.2, 5.0, 24.0, 6.6))     # probe B over Metal2 only
    p = WORK / 'unrecognised_L_bus.gds'; ly.write(str(p)); return p


def run():
    S = {}
    p_passive = copy('passive'); open_file(p_passive, new_view=False)
    menu = mw.menu(); menu.action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))
    S['d'] = d
    S['layers0'] = layer_state(pya.LayoutView.current())        # the user's layer display before any Draw

    def s1():
        return dict(title=d.windowTitle, size=[d.width, d.height], screen=[mw.width, mw.height], source=d.source.text,
                    recognised='Recognised example' in d.example_label.text, op_line=d.op_line.text,
                    shot=grab('01_dialog_compact.png', d), window=window_shot('01_window.png'))
    step(1, 'Open passive example, tool from Tools menu (compact dialog)', s1)

    def s2():
        d.mesh.setValue(0.123); d.close(); pump(0.5)
        menu.action('tools_menu.peoc_extractor').trigger(); pump(1.5)
        dialogs = [w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
                   and w.windowTitle.startswith('Power-transistor resistance extractor')]
        same = len(dialogs) == 1 and dialogs[0] is d
        return dict(single_instance=same, mesh_kept=abs(d.mesh.value - 0.123) < 1e-9)
    step(2, 'Close and reopen from the Tools menu: same dialog, settings kept', s2)

    def s3():
        d.example_btn.click(); pump(0.8)
        r = extract(d)
        r.update(R=d.extraction['resistance']['R_eff_ohm'], op_line=d.op_line.text, shot=grab('03_passive_result.png', d))
        t = time.time()                                       # phase 2: the bottleneck report arrives after the result
        while getattr(d, 'bn_job', None) is not None and time.time() - t < 120:
            pump(0.3)
        r['bottleneck_report_delivered'] = d.fields.bottlenecks is not None and d.fields.bottlenecks.get('field_id') == d.fields.fs.field_id
        r['bottleneck_report_after_result_s'] = round(time.time() - t, 1)
        return r
    step(3, 'Load verified settings, Extract in the background (passive 8.171 ohm)', s3)

    def s4():
        d.example_btn.click(); pump(0.5)
        return dict(headline=d.headline.text, result_kept=d.extraction is not None)
    step(4, 'Load verified settings again: no contradictory headline', s4)

    def s5():
        mark = lambda m: print('  s5 ' + m, file=_FH, flush=True)
        d.tabs.setCurrentIndex(1); mark('tab'); pump(0.3)
        d.view.zoom_fit(); mark('zoom_fit'); pump(0.3)
        d.fields.draw(); mark('draw'); pump(0.8); mark('pumped')
        v = d.fields.last_vectors
        r = dict(layer=d.fields.layer.currentText, arrows_full_view=len(v['arrows']), sampling=v['sampling'], pitch_um=v['pitch_um'],
                 legend=d.fields.legend.text, current_view=current_view_file())
        mark('vectors read')
        r['image'] = d.fields.export_image(str(OUT / '05_full_view_K_vectors.png')); mark('exported')
        r['window'] = window_shot('05_window_full_view.png')
        return r
    step(5, 'Full-layout view: element-aware arrows on the narrow finger', s5)

    def s6():
        lay = d.fields._layer_gds(); fs = d.fields.fs
        import numpy as np
        e = [x for x in fs.elements() if x['layer'] == lay]
        hot = max(e, key=lambda x: float(x['P'].sum())); c = hot['centroid'][int(np.argmax(hot['Kmag']))]
        n0 = len(d.fields.arrow_markers)
        d.view.zoom_box(pya.DBox(c[0] - 3, c[1] - 1.5, c[0] + 3, c[1] + 1.5)); pump(1.5)      # no Draw: the arrows follow
        n1 = len(d.fields.arrow_markers)
        r = dict(arrows_before=n0, arrows_after_zoom_without_draw=n1, pitch_after=d.fields.last_vectors['pitch_um'])
        r['image'] = d.fields.export_image(str(OUT / '06_zoom_arrows_follow.png'))
        d.view.zoom_fit(); pump(1.5)
        r['arrows_after_zoom_fit'] = len(d.fields.arrow_markers)
        return r
    step(6, 'Zoom without pressing Draw: arrows re-sampled (debounced), solution unchanged', s6)

    def s7():
        before = S['layers0']                       # the original display (step 1), not the dimmed state of the previous Draw
        out = dict(draws=[])
        for k in range(2):
            for i in range(d.fields.layer.count):
                d.fields.layer.setCurrentIndex(i); d.fields.draw(); pump(0.4)
                out['draws'].append(dict(layer=d.fields.layer.currentText.split(' ')[0], markers=len(d.fields.markers),
                                         arrows=len(d.fields.arrow_markers), field=d.fields.fs.field_id))
            d.tabs.setCurrentIndex(0); pump(0.3); d.tabs.setCurrentIndex(1); pump(0.3)
        d.fields.layer.setCurrentIndex(0); d.fields.draw(); pump(0.3)
        d.fields.clear(restore=True); pump(0.4)
        after = layer_state(d.view)
        out['layers_restored_exactly'] = after == before
        out['layer_differences'] = [(a, b) for a, b in zip(before, after) if a != b][:10] + ([('count', len(before), len(after))] if len(before) != len(after) else [])
        out['shot'] = window_shot('07_after_clear_restored.png')
        return out
    step(7, 'Repeated Draw / layer switching / tab switching / Clear restores the original layer display', s7)

    def s8():
        d.fields.layer.setCurrentIndex(0); d.fields.draw(); pump(0.5)
        msg = d.fields.open_d25(str(WORK / 'd25_passive')); pump(3.0)
        w = getattr(d.fields, 'd25', None)
        r = dict(message=msg, front_view_after_2p5d=current_view_file())
        if w is not None:
            w.resize(1200, 760); pump(1.5); w.grab().save(str(OUT / '08_native_2p5d_passive.png')); r['shot'] = '08_native_2p5d_passive.png'
        # the user clicks the analysis layout's tab, then presses Draw (rc3: the overlay went to the hidden source tab)
        for i in range(mw.views()):
            if mw.view(i).active_cellview().filename().endswith('field_analysis.gds'):
                mw.select_view(i); pump(0.8)
        r['front_view_before_draw'] = current_view_file()
        d.fields.draw(); pump(0.8)
        r['front_view_after_draw'] = current_view_file(); r['markers'] = len(d.fields.markers)
        r['window'] = window_shot('08_draw_from_analysis_tab.png')
        try:
            w.close()
        except Exception:
            pass
        r['source_line'] = d.source.text
        return r
    step(8, 'Native 2.5D, then Draw while the analysis tab is in front', s8)

    def s9():
        d.fields.clear(restore=True); pump(0.3)
        msg = d.fields.export_image(str(OUT / '09_export_after_clear.png'))
        return dict(message=msg, exists=(OUT / '09_export_after_clear.png').is_file())
    step(9, 'Export image after Clear (draws the field first)', s9)

    def s10():
        p = make_unrecognised(); open_file(p)
        d.tabs.setCurrentIndex(0); pump(0.3)
        d.mode.setCurrentIndex(0); d.mesh.setValue(0.1); d.current.setValue(1.0)
        d.layer_a.setCurrentIndex(0); d.layer_b.setCurrentIndex(0); pump(1.0)        # conductors: auto
        r = dict(recognised='Recognised example' in d.example_label.text and not d.example_label.isHidden(), layout_check=d.layout_status.text)
        r.update(extract(d)); r['R'] = d.extraction['resistance']['R_eff_ohm'] if d.extraction else None
        r['shot'] = grab('10_unrecognised_layout.png', d)
        d.tabs.setCurrentIndex(1); d.fields.draw(); pump(0.6)
        r['image'] = d.fields.export_image(str(OUT / '10_unrecognised_K_vectors.png'))
        r['arrows'] = len(d.fields.arrow_markers)
        return r
    step(10, 'Unrecognised, independently drawn layout: normal workflow (auto conductors)', s10)

    def s11():
        p = copy('modified'); open_file(p)
        d.tabs.setCurrentIndex(0); d.example_btn.click(); pump(0.6)
        r = extract(d); r['R'] = d.extraction['resistance']['R_eff_ohm']
        return r
    step(11, 'Modified passive layout (8.116 ohm)', s11)

    def s12():
        cv = d.view.active_cellview(); ly = cv.layout(); top = cv.cell
        top.shapes(ly.layer(10, 0)).insert(pya.DBox(-3.0, -3.0, -1.0, -1.0)); pump(2.5)
        return dict(headline=d.headline.text, cleared=d.extraction is None, note='shape inserted through the API (same layout '
                    'change signal as the Box tool); not a mouse-drawn box')
    step(12, 'Geometry change invalidates the result', s12)

    def s13():
        p = copy('nmos'); open_file(p)
        r = dict(layout_check_before=d.layout_status.text)
        d.example_btn.click(); pump(0.6)
        r.update(extract(d)); r['R'] = d.extraction['point']['R_DS_on_ohm']; r['details_shot'] = grab('13_nmos_result.png', d)
        r['loss_split'] = [l for l in d.output.toPlainText().split('\n') if 'Ω' in l and '%' in l][:8]
        d.tabs.setCurrentIndex(1); d.fields.draw(); pump(0.6)
        r['image'] = d.fields.export_image(str(OUT / '13_nmos_K_vectors.png'))
        msg = d.fields.open_d25(str(WORK / 'd25_nmos')); pump(3.0)
        w = getattr(d.fields, 'd25', None)
        if w is not None:
            w.resize(1200, 760); pump(1.5); w.grab().save(str(OUT / '13_native_2p5d_nmos.png'))
            try:
                w.close()
            except Exception:
                pass
        r['d25'] = msg[:160]; r['front_view_after_2p5d'] = current_view_file()
        return r
    step(13, 'NMOS extraction (background), vectors, native 2.5D', s13)

    def s14():
        p = copy('ng50'); open_file(p); d.tabs.setCurrentIndex(0); pump(0.8)
        r = dict(layout_check_after_switch=d.layout_status.text)
        d.example_btn.click(); pump(0.6)
        d.extract_btn.click(); pump(6.0)
        r['running_headline'] = d.headline.text; r['running'] = d.job is not None
        pid = d.job.proc.pid if d.job else None
        d.cancel_btn.click(); pump(1.0)
        r['cancel_headline'] = d.headline.text; r['cancelled_job_gone'] = d.job is None
        try:
            import subprocess
            alive = subprocess.run(['tasklist', '/FI', f'PID eq {pid}'], capture_output=True, text=True).stdout
            r['worker_process_still_running'] = str(pid) in alive
        except Exception as exc:
            r['worker_process_check'] = str(exc)
        r['run'] = extract(d)
        r['R'] = d.extraction['point']['R_DS_on_ohm'] if d.extraction else None
        r['shot'] = grab('14_ps_ng50_result.png', d); r['window'] = window_shot('14_window_ps_ng50.png')
        return r
    step(14, 'PS_NG50: Extract stays responsive; Cancel; full run', s14)

    def s15():
        d.tabs.setCurrentIndex(2); pump(0.3)
        d.optimiser.validate(); pump(0.5)
        return dict(valid=d.optimiser.valid.text[:200], shot=grab('15_optimiser_validated.png', d))
    step(15, 'Metal3 optimisation: Validate layout', s15)

    def s16():
        opt = d.optimiser; wd = ROOT / 'validation/sa008/demo_ng50'
        opt.cfg = json.loads((wd / 'config.json').read_text(encoding='utf8')); opt.cfg['gds'] = str(WORK / 'PS_NG50.gds')
        opt.result = json.loads((wd / 'result.json').read_text(encoding='utf8'))
        t0 = time.time()
        opt.compare(); pump(1.0)                              # starts the two solves in the background process
        background = getattr(opt, 'cmp_job', None) is not None; status_while = opt.status.text
        opt.wait_for_compare(); t1 = time.time()
        gap, n = max_gap(t0, t1)
        a = d.fields.export_image(str(OUT / '16_compare_baseline.png'))
        s0 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax, d.fields.locked_kref)
        opt.compare(); pump(1.0)
        b = d.fields.export_image(str(OUT / '16_compare_optimised.png'))
        s1 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax, d.fields.locked_kref)
        return dict(background=background, status_while_running=status_while, wall_s=round(t1 - t0, 1), max_event_loop_gap_s=gap,
                    same_colour_and_arrow_scale=s0 == s1, scale=s0, R=[c['point']['R_DS_on_ohm'] for c in opt.compare_data], images=[a, b])
    step(16, 'Baseline vs optimised: shared colour and arrow scale', s16)

    def s17():
        while mw.views() > 0:
            mw.close_current_view(); pump(0.4)
        pump(2.0)
        r = dict(no_layout_headline=d.headline.text, cleared=d.extraction is None)
        open_file(copy('passive'), new_view=False); d.tabs.setCurrentIndex(0); pump(0.6)
        r.update(reopened=d.source.text, recognised='Recognised example' in d.example_label.text, shot=grab('17_reopen.png', d))
        return r
    step(17, 'Close all layouts, reopen', s17)


def finish():
    log['sources_unchanged'] = {k: sha(p) == H0[k] for k, p in SRC.items()}
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
    app.exit(0)


def main():
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        finish()


_peoc_session_timer = pya.QTimer(); _peoc_session_timer.setSingleShot(True)
_peoc_session_timer.timeout = main; _peoc_session_timer.start(5000)
