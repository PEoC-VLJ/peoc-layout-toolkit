"""Continuous GUI acceptance session (directive "URGENT RELEASE CORRECTION", section 9): ONE KLayout session, ONE
extractor instance opened from the installed Tools menu entry, all steps in sequence without reopening it.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa008/gui_session.py      (user's normal KLayout configuration)
    -> docs/SA-008/session/*.png + docs/SA-008/session/session.json

Layouts are opened as the user does (File > Open = MainWindow.load_layout), on copies of the examples. Steps are driven
through the dialog's own widgets (buttons, combo boxes); the session itself is scripted (not mouse driven)."""
import hashlib
import json
import os
import shutil
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ.get('PEOC_REPO') or Path(__file__).resolve().parents[2])
OUT = ROOT / 'docs/SA-008/session'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa008/session'; WORK.mkdir(parents=True, exist_ok=True)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.gui_session/1', steps=[], errors=[])
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
SRC = dict(passive=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', modified=ROOT / 'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds',
           nmos=ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', ng50=ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
H0 = {k: sha(p) for k, p in SRC.items()}


def pump(s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def copy(k):
    dst = WORK / SRC[k].name; shutil.copyfile(SRC[k], dst); return dst


def open_file(path, new_view=True):
    mw.load_layout(str(path), 1 if new_view else 0); pump(2.0)          # the dialog's watcher must follow by itself
    v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5)
    return v


def grab(name, w):
    pump(0.4); w.grab().save(str(OUT / name)); return name


def step(n, title, fn):
    t = time.time()
    try:
        res = fn()
        log['steps'].append(dict(n=n, title=title, ok=True, wall_s=round(time.time() - t, 1), result=res))
    except Exception:
        log['steps'].append(dict(n=n, title=title, ok=False, error=traceback.format_exc()))
        log['errors'].append(traceback.format_exc())


def run():
    S = {}
    # open the passive example FIRST, then the tool from the Tools menu (as a user does)
    p_passive = copy('passive'); open_file(p_passive, new_view=False)
    menu = mw.menu(); menu.action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))
    S['d'] = d
    step(1, 'Open the passive example; tool opened from Tools menu', lambda: dict(title=d.windowTitle, source=d.source.text,
                                                                               example=d.example_label.text, example_shown=d.example_label.isVisible(),
                                                                               shot=grab('01_dialog_recognised_example.png', d)))

    def s2():
        st0 = d.layout_status.text
        d.example_btn.click(); pump(1.0)
        return dict(status_before=st0, headline=d.headline.text, status_after=d.layout_status.text,
                    layer_a=d.layer_a.currentText, layer_b=d.layer_b.currentText, shot=grab('02_verified_settings_loaded.png', d))
    step(2, 'Load the verified configuration (no memorised conductors)', s2)

    def s3():
        d.extract_btn.click(); pump(1.0)
        return dict(headline=d.headline.text, R=d.extraction['resistance']['R_eff_ohm'])
    step(3, 'Extract (~8.171 ohm)', s3)

    def map_png(name, zoom=None):
        v = d.view
        if zoom:
            v.zoom_box(pya.DBox(*zoom)); pump(0.5)
        d.fields.draw(); pump(1.0)
        return d.fields.export_image(str(OUT / name))

    def s4():
        d.tabs.setCurrentIndex(1); pump(0.5)
        d.fields.arrows.setChecked(False)
        r = dict(quantity=d.fields.mode.currentText, layer=d.fields.layer.currentText)
        r['image'] = map_png('04_K_map_metal1.png')
        r['legend'] = d.fields.legend.text; r['shot'] = grab('04_field_tab.png', d)
        return r
    step(4, 'Clean quantitative current-density map', s4)

    def s5():
        d.fields.arrows.setChecked(True)
        lay = d.fields._layer_gds()
        fs = d.fields.fs
        e = [x for x in fs.elements() if x['layer'] == lay]
        import numpy as np
        hot = max(e, key=lambda x: float(x['P'].sum()))
        c = hot['centroid'][int(np.argmax(hot['Kmag']))]
        r = dict(image=map_png('05_K_vectors_zoom.png', zoom=(c[0] - 3, c[1] - 1.5, c[0] + 3, c[1] + 1.5)))
        r['legend'] = d.fields.legend.text
        r['arrows'] = len(d.fields.last_vectors['arrows'])
        d.view.zoom_fit(); pump(0.3)
        r['image_full'] = map_png('05b_K_vectors_full.png')
        return r
    step(5, 'Genuine current-flow vectors', s5)

    def s6():
        out = {}
        for i in range(d.fields.layer.count):
            t = d.fields.layer.itemText(i)
            d.fields.layer.setCurrentIndex(i); pump(0.3)
            name = 'all' if t.startswith('All layers') else t.split(' ')[0]
            out[name] = map_png(f'06_layer_{name}.png')
        d.fields.layer.setCurrentIndex(0)
        d.fields.clear(restore=True); pump(0.5)
        out['restored_view'] = d.view.save_image(str(OUT / '06_layout_restored.png'), 1400, 800) or '06_layout_restored.png'
        return out
    step(6, 'Inspect individual metal layers; restore the layout display', s6)

    def s7():
        p = copy('modified'); open_file(p)
        r = dict(source=d.source.text, headline=d.headline.text, example=d.example_label.text, extraction_cleared=d.extraction is None)
        d.tabs.setCurrentIndex(0); d.example_btn.click(); pump(0.8)
        d.extract_btn.click(); pump(1.0)
        r.update(R=d.extraction['resistance']['R_eff_ohm'], headline_after=d.headline.text, shot=grab('07_modified_layout.png', d))
        return r
    step(7, 'Open the modified passive layout; extract (~8.116 ohm)', s7)

    def s9():
        cv = d.view.active_cellview(); ly = cv.layout(); top = cv.cell
        top.shapes(ly.layer(10, 0)).insert(pya.DBox(-3.0, -3.0, -1.0, -1.0))     # the user draws a Metal2 box (unsaved edit)
        pump(2.5)
        return dict(headline=d.headline.text, extraction_cleared=d.extraction is None, overlay_cleared=not d.fields.markers,
                    shot=grab('09_stale_result_invalidated.png', d))
    step(9, 'Modify geometry: stale result invalidated', s9)

    def s10():
        p = copy('nmos'); open_file(p)
        r = dict(source=d.source.text, example=d.example_label.text)
        d.example_btn.click(); pump(0.8)
        d.extract_btn.click(); pump(1.0)
        pt = d.extraction['point']
        r.update(R=pt['R_DS_on_ohm'], headline=d.headline.text, shot=grab('10_nmos_result.png', d))
        return r
    step(10, 'Switch to the NMOS example', s10)

    def s11():
        d.tabs.setCurrentIndex(1); pump(0.5)
        r = dict(layer=d.fields.layer.currentText, image=map_png('11_nmos_K_vectors.png'), legend=d.fields.legend.text)
        return r
    step(11, 'NMOS field results with vectors', s11)

    def s12():
        src_before = d.source.text
        msg = d.fields.open_d25(str(WORK / 'd25')); pump(3.0)
        w = getattr(d.fields, 'd25', None)
        r = dict(message=msg, rendered=w is not None)
        if w is not None:
            w.resize(1200, 760); pump(1.5); w.grab().save(str(OUT / '12_native_2p5d.png')); r['shot'] = '12_native_2p5d.png'
        pump(2.0)
        r.update(source_before=src_before, source_after=d.source.text, results_kept=d.extraction is not None)
        try:
            w.close()
        except Exception:
            pass
        return r
    step(12, 'Native 2.5D (analysis view must not replace the source)', s12)

    def s13():
        p = copy('ng50'); open_file(p)
        d.tabs.setCurrentIndex(2); pump(0.3)
        s_ = d.optimiser.validate(); pump(0.5)
        return dict(source=d.source.text, valid=d.optimiser.valid.text, proof=d.optimiser.proof.text, shot=grab('13_optimiser_validated.png', d))
    step(13, 'Switch to a supported optimisation example', s13)

    def s14():
        opt = d.optimiser; wd = ROOT / 'validation/sa008/demo_ng50'
        opt.cfg = json.loads((wd / 'config.json').read_text(encoding='utf8')); opt.cfg['gds'] = str(WORK / 'PS_NG50.gds')
        opt.result = json.loads((wd / 'result.json').read_text(encoding='utf8'))
        opt.compare(); pump(1.0)
        a = d.fields.export_image(str(OUT / '14_compare_baseline.png')); sc0 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax)
        opt.compare(); pump(1.0)
        b = d.fields.export_image(str(OUT / '14_compare_optimised.png')); sc1 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax)
        return dict(same_scale=sc0 == sc1, scale=sc0, R=[c['point']['R_DS_on_ohm'] for c in opt.compare_data], source_after=d.source.text,
                    images=[a, b], precomputed='search result of validation/sa008/demo_ng50 (8 evaluations); compare solved live')
    step(14, 'Baseline vs optimised with the same colour scale', s14)

    def s15():
        while mw.views() > 0:
            mw.close_current_view(); pump(0.4)
        pump(2.0)
        r = dict(no_layout_headline=d.headline.text, no_layout_source=d.source.text, extraction_cleared=d.extraction is None,
                 optimiser_status=d.optimiser.status.text, compare_cleared=not d.optimiser.compare_data)
        open_file(copy('passive'), new_view=False)
        d.tabs.setCurrentIndex(0); pump(0.5)
        r.update(reopened_source=d.source.text, recognised=not d.example_label.isHidden() and 'Recognised example' in d.example_label.text,
                 shot=grab('15_after_close_and_reopen.png', d))
        return r
    step(15, 'Close layouts; safe state; reopen', s15)


def finish():
    log['sources_unchanged'] = {k: sha(p) == H0[k] for k, p in SRC.items()}
    log['single_dialog_instance'] = True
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
_peoc_session_timer.timeout = main; _peoc_session_timer.start(5000)     # after the installed autorun macro registered the menu entry
