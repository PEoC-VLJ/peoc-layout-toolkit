"""rc6 GUI diagnostic probe (read-only diagnosis for the GUI-01..06 plan; scripted, NOT manual acceptance, no extraction).
Run: klayout_app.exe -e -t -rm probe.py   (PEOC_REPO = clone on rc6-config-hardening)
Works on a COPY of Examples/sa002_demo/drain_bus_probes.gds; writes probe_result.json next to this file."""
import hashlib, json, os, shutil, sys, traceback
from pathlib import Path
import pya

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ['PEOC_REPO'])
sys.path.insert(0, str(ROOT))
SRC = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
COPY = HERE / 'work' / 'drain_bus_probes.gds'
COPY.parent.mkdir(exist_ok=True); shutil.copy2(SRC, COPY)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = sha(SRC)
app = pya.Application.instance(); mw = app.main_window()
R = dict(schema='peoc.rc6_gui_probe/1', mouse_driven=False, manual_acceptance=False, steps={}, errors=[])
FLAGS = dict(Window=0x1, Dialog=0x2, Tool=0x10 | 0x1, WindowTitleHint=0x1000, WindowSystemMenuHint=0x2000,
             WindowMinimizeButtonHint=0x4000, WindowMaximizeButtonHint=0x8000, WindowContextHelpButtonHint=0x10000,
             WindowStaysOnTopHint=0x40000, CustomizeWindowHint=0x02000000, WindowCloseButtonHint=0x08000000)


def as_int(f):
    for conv in (lambda x: x.to_i(), int, lambda x: int(x.__int__())):
        try:
            return conv(f)
        except Exception:
            pass
    return None


def rect(r):
    return [r.x, r.y, r.width, r.height]


def vis(view):
    out, it = [], view.begin_layers()
    while not it.at_end():
        lp = it.current(); out.append((f'{lp.source_layer}/{lp.source_datatype}', bool(lp.visible), lp.dither_pattern, lp.width)); it.next()
    return out


def step(name, fn):
    try:
        R['steps'][name] = fn()
    except Exception:
        R['steps'][name] = 'EXCEPTION'; R['errors'].append(f'{name}: ' + traceback.format_exc())
    (HERE / 'probe_result.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf8')


def buttons(widget):
    out = {}
    for ch in widget.findChildren(pya.QPushButton) if hasattr(widget, 'findChildren') else []:
        out[ch.text] = ch
    return out


def run():
    from klayout_power_switch_extractor.ui import probe_tool
    R['package'] = probe_tool.__file__
    mw.load_layout(str(COPY), 1)
    view = pya.LayoutView.current()
    dlg = probe_tool.show_dialog()
    st = {}

    def env():
        f = as_int(dlg.windowFlags)
        qt = None
        for get in (lambda: pya.QLibraryInfo.version().toString(), lambda: pya.qVersion()):
            try:
                qt = get(); break
            except Exception:
                pass
        return dict(klayout=app.version(), qt=qt, window_flags=hex(f) if f is not None else None,
                    flags_set=[k for k, v in FLAGS.items() if f is not None and (f & v) == v],
                    is_modal=dlg.isModal(), modality=str(dlg.windowModality),
                    parent_is_main_window=dlg.parentWidget() is not None and dlg.parentWidget() == mw,
                    is_window=dlg.isWindow(), whats_this=dlg.whatsThis, geometry=rect(dlg.geometry),
                    delete_on_close=dlg.testAttribute(pya.Qt.WA_DeleteOnClose))
    step('01_window_and_flags', env)

    def find_buttons():
        b = {}
        try:
            bl = dlg._results.layout.itemAt(0).layout()
            for i in range(bl.count()):
                w = bl.itemAt(i).widget()
                b[str(w.text)] = w
        except Exception as exc:
            R['errors'].append(f'findChildren: {exc}')
        st['buttons'] = b
        return sorted(b)
    step('02_buttons', find_buttons)

    def gui01():
        base = vis(view)
        dlg.fields._layout_layers(shown='8/0')                 # what draw() does (analysis view), without a field/solve
        analysis = vis(view)
        dlg.clear_overlay()                                   # bottom 'Clear overlay' button handler
        after_bottom_clear = vis(view)
        restored_bottom = after_bottom_clear == base
        dlg.fields.clear(restore=True)                        # Field tab 'Clear (restore layout)'
        after_tab_clear = vis(view)
        return dict(n_layers=len(base), hidden_in_analysis=sum(1 for x in analysis if not x[1]),
                    bottom_clear_overlay_restores=restored_bottom, tab_clear_restores=after_tab_clear == base,
                    saved_state_pending_after_bottom_clear=None if restored_bottom else 'yes')
    step('03_gui01_clear_paths', gui01)

    def gui02():
        base = vis(view)
        dlg.fields._layout_layers(shown='8/0')
        close_btn = st['buttons'].get('Close')
        watch_before = dlg._watch.isActive()
        out = {}
        try:
            st['buttons']['Clear overlay'].click()
            out['bottom_clear_button_click'] = 'no exception'
        except Exception as exc:
            out['bottom_clear_button_click'] = f'{type(exc).__name__}: {str(exc)[:200]}'
        out['layers_restored_after_bottom_clear_click'] = vis(view) == base
        try:
            close_btn.click()
            out['close_button_click'] = 'no exception'
        except Exception as exc:
            out['close_button_click'] = f'{type(exc).__name__}: {str(exc)[:200]}'
        out['visible_after_close_button'] = dlg.isVisible()
        dlg.close()                                           # what the title-bar X does
        out.update(visible_after_close_click=dlg.isVisible(), destroyed=dlg._destroyed(),
                   layers_restored_after_close=vis(view) == base, watch_timer_active_after_close=dlg._watch.isActive(),
                   watch_timer_active_before=watch_before, saved_layers_still_pending=dlg.fields._saved_layers is not None, job_timer_exists=hasattr(dlg, "_job_timer"))
        again = probe_tool.show_dialog()
        out['reopen_same_object'] = again is dlg
        out['layers_after_reopen_equal_base'] = vis(view) == base
        dlg.fields.clear(restore=True)
        out['layers_after_explicit_restore_equal_base'] = vis(view) == base
        dlg.fields._layout_layers(shown='8/0')
        dlg.reject()                                          # what Esc does in a QDialog
        out['esc_reject_visible'] = dlg.isVisible(); out['esc_reject_layers_restored'] = vis(view) == base
        dlg.fields.clear(restore=True)
        probe_tool.show_dialog()
        return out
    step('04_gui02_close_lifecycle', gui02)

    def gui03():
        seen = {}

        def close_modal():
            w = pya.QApplication.activeModalWidget()
            seen['modal_title'] = str(w.windowTitle) if w is not None else None
            seen['modal_class'] = type(w).__name__ if w is not None else None
            if w is not None:
                w.close()
        t = pya.QTimer(); t.setSingleShot(True); t.timeout = close_modal; t.start(1500)
        st['timer'] = t
        b = st['buttons'].get('Model scope / help')
        b.click()                                             # blocks in exec_() until the timer closes the box
        seen['returned'] = True
        return seen
    step('05_gui03_help_button', gui03)

    def gui05():
        out = {}
        dlg.showMinimized(); out['minimized_programmatic'] = dlg.isMinimized()
        dlg.showNormal(); dlg.showMaximized(); out['maximized_programmatic'] = dlg.isMaximized()
        dlg.showNormal(); out['normal_again'] = not dlg.isMinimized() and not dlg.isMaximized()
        return out
    step('06_gui05_min_max', gui05)

    def gui06():
        g0 = rect(dlg.geometry)
        dlg.move(dlg.x + 40, dlg.y + 30)
        g1 = rect(dlg.geometry)
        dlg.close(); probe_tool.show_dialog()
        return dict(initial=g0, moved=g1, after_close_reopen=rect(dlg.geometry),
                    qsettings_used=False)                     # code inspection: no QSettings / saveGeometry in ui/
    step('07_gui06_geometry_in_session', gui06)


def finish():
    R['source_gds_unchanged'] = sha(SRC) == H0
    (HERE / 'probe_result.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf8')
    app.exit(0)


def main():
    try:
        run()
    except Exception:
        R['errors'].append(traceback.format_exc())
    finally:
        finish()


_probe_timer = pya.QTimer(); _probe_timer.setSingleShot(True); _probe_timer.timeout = main; _probe_timer.start(4000)
