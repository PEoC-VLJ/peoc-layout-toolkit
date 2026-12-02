"""rc4 evidence: stability after the QPainter (image export) correction. Scripted, not mouse-driven.

Run in KLayout (GUI, user configuration):  klayout_app -e -rm tools/sa008/stability_rc4.py
Repeats the operations around the corrected export: export (with and without a drawn overlay), zoom / pan with the
debounced arrow refresh, layout switching, closing the source view, the analysis view and the 2.5D window while an
overlay exists, and the acceptance-test A10 path (edit -> invalidated -> undo -> extract again).
A native crash would end KLayout before `finished` is written; faulthandler records where.
Output: docs/SA-008/session_rc4/stability.json (+ validation/sa008/stability/faulthandler.txt)
"""
import faulthandler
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
WORK = ROOT / 'validation/sa008/stability'; WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
app = pya.Application.instance(); mw = app.main_window()
SRC = dict(passive=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', modified=ROOT / 'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = {k: sha(p) for k, p in SRC.items()}
log = dict(schema='peoc.stability/1', scripted=True, mouse_driven=False, checks=[], errors=[], finished=False)


def pump(s=0.5):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def save():
    (OUT / os.environ.get('PEOC_STAB_OUT', 'stability.json')).write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def check(name, fn):
    print(f'CHECK {name}', file=_FH, flush=True)
    t = time.time()
    try:
        res = fn(); log['checks'].append(dict(name=name, ok=True, wall_s=round(time.time() - t, 1), result=res))
    except Exception:
        log['checks'].append(dict(name=name, ok=False, error=traceback.format_exc())); log['errors'].append(name)
    save()


def open_copy(k, new_view=True):
    p = WORK / SRC[k].name; shutil.copyfile(SRC[k], p)
    mw.load_layout(str(p), 1 if new_view else 0); pump(2.0)
    v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5)
    return v


def view_index(v):
    for i in range(mw.views()):
        if mw.view(i) is v or mw.view(i) == v:
            return i
    return None


def run():
    open_copy('passive', new_view=False)
    mw.menu().action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))
    log['version'] = d.windowTitle

    def extract():
        d.tabs.setCurrentIndex(0); d.example_btn.click(); pump(0.6)
        d.extract_btn.click(); pump(0.3); d.wait_for_job(600)
        while getattr(d, 'bn_job', None) is not None:
            pump(0.3)
        return d.extraction['resistance']['R_eff_ohm'] if d.extraction else None

    check('setup: passive extract', lambda: dict(R=extract()))

    def repeated_export():
        out = []
        for k in range(12):
            if k % 3 == 1:
                d.fields.clear(restore=True); pump(0.2)            # export right after Clear: redraws first
            if k % 3 == 2:
                d.fields.layer.setCurrentIndex(k % d.fields.layer.count); d.fields.draw(); pump(0.2)
            f = WORK / f'export_{k:02d}.png'
            msg = d.fields.export_image(str(f)); pump(0.2)
            out.append(dict(k=k, ok=f.is_file() and f.stat().st_size > 10000, bytes=f.stat().st_size if f.is_file() else 0, msg=msg[:70]))
        d.fields.layer.setCurrentIndex(0)
        return dict(n=len(out), all_written=all(o['ok'] for o in out), exports=out)
    check('repeated export x12 (drawn, after Clear, after layer change)', repeated_export)

    def repeated_zoom():
        d.tabs.setCurrentIndex(1); d.fields.layer.setCurrentIndex(0); d.fields.draw(); pump(0.5)
        b = d.view.box(); counts = []; boxes = []
        initial = dict(layer=d.fields.layer.currentText, arrows=len(d.fields.arrow_markers))
        for k in range(20):
            f = 0.15 + 0.8 * ((k * 7) % 10) / 10.0; cx = b.left + b.width() * ((k * 3) % 10) / 10.0; cy = b.bottom + b.height() * ((k * 5) % 10) / 10.0
            w, h = b.width() * f, b.height() * f
            d.view.zoom_box(pya.DBox(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)); pump(0.15 if k % 4 else 0.7)   # bursts + settled
            counts.append(len(d.fields.arrow_markers)); vb = d.view.box(); boxes.append([round(vb.left, 1), round(vb.bottom, 1), round(vb.right, 1), round(vb.top, 1)])
            if k % 5 == 4:
                d.fields.export_image(str(WORK / f'zoom_export_{k:02d}.png')); pump(0.1)
        d.view.zoom_fit(); pump(0.8)
        return dict(initial=initial, n_zoom=20, arrow_counts=counts, view_boxes_um=boxes, settled_after=[k for k in range(20) if k % 4 == 0], arrows_after_zoom_fit=len(d.fields.arrow_markers), field=d.fields.fs.field_id)
    check('repeated zoom / pan x20 with debounced arrow refresh and exports', repeated_zoom)

    def layout_switching():
        src_view = d.view
        other = open_copy('modified'); pump(1.0)
        rec = []
        for k in range(8):
            target = src_view if k % 2 else other
            i = view_index(target); mw.select_view(i); pump(0.8)
            r_draw = d.fields.draw(); pump(0.2)
            msg = d.fields.export_image(str(WORK / f'switch_export_{k:02d}.png')); pump(0.2)
            rec.append(dict(k=k, front=Path(pya.LayoutView.current().active_cellview().filename()).name, source=d.source.text[:60],
                            has_result=d.extraction is not None, draw=r_draw is not None, export=str(msg)[:80]))
        return dict(switches=rec)
    check('layout switching x8 with Draw and Export on each', layout_switching)

    def close_views():
        res = {}
        # the analysis (2.5D) view and window, three times
        for k in range(3):
            i = view_index(d.view) if d.view is not None else None
            if i is not None:
                mw.select_view(i); pump(0.5)
            if d.extraction is None:
                extract()
            d.tabs.setCurrentIndex(1); d.fields.draw(); pump(0.3)
            msg = d.fields.open_d25(str(WORK / f'd25_{k}')); pump(2.0)
            w = getattr(d.fields, 'd25', None)
            if w is not None:
                try:
                    w.close(); pump(0.8)
                except RuntimeError:
                    pass
            for j in range(mw.views()):
                if mw.view(j).active_cellview().filename().endswith('field_analysis.gds'):
                    mw.select_view(j); pump(0.3); mw.close_current_view(); pump(0.8); break
            res[f'd25_cycle_{k}'] = dict(opened=w is not None, draw_after=d.fields.draw() is not None,
                                         export_after=str(d.fields.export_image(str(WORK / f'd25_export_{k}.png')))[:60])
        # close the SOURCE view while its overlay and arrows are drawn
        d.fields.draw(); pump(0.3)
        i = view_index(d.view); mw.select_view(i); pump(0.3)
        mw.close_current_view(); pump(1.5)
        res['after_source_view_closed'] = dict(
            headline=d.headline.text[:90], draw=str(d.fields.draw())[:60], export=str(d.fields.export_image(str(WORK / 'closed_export.png')))[:90],
            clear=str(d.fields.clear(restore=True)), views_left=mw.views())
        for _ in range(3):                                         # zoom events on the remaining view
            v = pya.LayoutView.current()
            if v is not None:
                v.zoom_fit(); pump(0.6)
        # close everything, reopen
        while mw.views() > 0:
            mw.close_current_view(); pump(0.4)
        pump(1.0)
        res['no_layout'] = dict(headline=d.headline.text[:80], draw=str(d.fields.draw())[:60],
                                export=str(d.fields.export_image(str(WORK / 'none_export.png')))[:90])
        return res
    check('view closure: 2.5D window + analysis view x3, source view with overlay, all views', close_views)

    def a10_undo_path():
        v = open_copy('modified', new_view=False); pump(1.0)
        R1 = extract()
        ly = v.active_cellview().layout(); top = v.active_cellview().cell
        v.transaction('rc4 stability: box on 10/0')
        top.shapes(ly.layer(10, 0)).insert(pya.DBox(1.0, 30.0, 2.0, 31.0))
        v.commit(); pump(1.5)
        invalid = d.headline.text
        mw.cm_undo(); pump(1.5)
        after_undo = d.headline.text
        R2 = extract()
        d.tabs.setCurrentIndex(1); drawn = d.fields.draw() is not None; pump(0.3)
        # second edit while unsaved edits exist, INSIDE the Metal2 bounding box: must still invalidate (shape count)
        bb = top.dbbox_per_layer(ly.layer(10, 0)); c = bb.center()
        v.transaction('rc4 stability: box inside the 10/0 bbox')
        top.shapes(ly.layer(10, 0)).insert(pya.DBox(c.x - 0.1, c.y - 0.1, c.x + 0.1, c.y + 0.1))
        v.commit(); pump(1.5)
        inside = dict(headline=d.headline.text[:100], result_cleared=d.extraction is None)
        mw.cm_undo(); pump(1.0)
        R3 = extract(); d.tabs.setCurrentIndex(1); drawn3 = d.fields.draw() is not None; pump(0.3)
        msg = d.fields.open_d25(str(WORK / 'd25_a11')); pump(2.0)
        w = getattr(d.fields, 'd25', None); d25_note = None
        if w is not None:
            try:
                w.close(); pump(0.5)
            except RuntimeError as exc:                     # KLayout already destroyed the window object (Python error, no crash)
                d25_note = str(exc)
        return dict(second_edit_inside_bbox=inside, R_after_second_undo=R3, draw_after_second_reextract=drawn3,
                    d25_close_note=d25_note, R_before=R1, invalidated_headline=invalid[:100], headline_after_undo=after_undo[:100], R_after_undo_and_extract=R2,
                    draw_after_reextract=drawn, d25_opened=w is not None, op_line_after=d.op_line.text[-80:])
    check('A10 path: Box edit invalidates, undo, Extract again, Draw, 2.5D', a10_undo_path)

    def reopen_same_file_immediately():
        """Same file closed and reopened at the same view index with NO event processing in between (the layout key is
        identical, the old view object is destroyed), then Extract at once: rc5 fix for the stale view reference."""
        out = []
        p = WORK / SRC['passive'].name; shutil.copyfile(SRC['passive'], p)
        for k in range(5):
            while mw.views() > 0:
                mw.close_current_view()
            mw.load_layout(str(p), 1)                              # same file, same index 0, no tick in between
            d.tabs.setCurrentIndex(0)
            d.extract_btn.click(); pump(0.3); d.wait_for_job(600)
            out.append(dict(k=k, R=d.extraction['resistance']['R_eff_ohm'] if d.extraction else None, headline=d.headline.text[:90]))
        return dict(runs=out, all_extracted=all(o['R'] is not None for o in out))
    check('reopen the same file with no event processing, Extract at once (x5)', reopen_same_file_immediately)


def main():
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        log['sources_unchanged'] = {k: sha(p) == H0[k] for k, p in SRC.items()}
        log['finished'] = True                                     # KLayout survived every check
        save()
        app.exit(0)


_peoc_st_timer = pya.QTimer(); _peoc_st_timer.setSingleShot(True)
_peoc_st_timer.timeout = main; _peoc_st_timer.start(5000)
