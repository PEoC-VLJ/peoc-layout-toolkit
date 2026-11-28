"""SA-004 Test J (2.5D part): render the analysis layout written by the demo through the
official d25 z() script and save camera views. Re-runnable on its own:

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa004/klayout_d25_views.py
"""
import json, time, traceback
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
D = ROOT / 'docs/SA-004/evidence/d25'; SHOTS = ROOT / 'docs/SA-004/screenshots'
app = pya.Application.instance(); mw = app.main_window(); log = dict(steps=[])


def pump(s=1.0):
    t = time.time()
    while time.time() - t < s:
        app.process_events(); time.sleep(0.02)


try:
    mw.resize(900, 600); mw.show(); pump()
    mw.load_layout(str(D / 'field_analysis.gds'), 1); pump()
    pya.Macro(str(D / 'field_analysis.lyd25')).run(); pump(2)
    d25 = pya.LayoutView.current().open_d25_view(); d25.resize(1300, 850); pump(2)
    d25.grab().save(str(SHOTS / '13_native_2p5d_default_camera.png')); log['steps'].append('default')
    kids = d25.findChildren()
    log['children'] = sorted({type(k).__name__ for k in kids})
    btns = [k for k in kids if hasattr(k, 'inherits') and k.inherits('QAbstractButton') and hasattr(k, 'click')]
    def prop(b, n):
        v = getattr(b, n, None)
        return v() if callable(v) else v
    log['buttons'] = [dict(cls=type(b).__name__, name=prop(b, 'objectName'), tip=prop(b, 'toolTip'), text=prop(b, 'text')) for b in btns]
    (ROOT / 'docs/SA-004/evidence/test_j_d25_log.json').write_text(json.dumps(log, indent=1, default=str))
    cams = {prop(b, 'objectName'): b for b in btns if str(prop(b, 'objectName')).startswith('fit_')}
    log['camera_buttons'] = sorted(cams)
    for name in ('fit_front', 'fit_top', 'fit_left'):
        cams[name].click(); pump(1.2)
        d25.grab().save(str(SHOTS / f'14_native_2p5d_{name}_z1.png')); log['steps'].append(name)
    # display-only vertical exaggeration (labelled): the Z scale line edit of the 2.5D view
    edits = [k for k in kids if type(k).__name__ == 'QLineEdit_Native']
    log['line_edits'] = [prop(e, 'objectName') for e in edits]
    z = [e for e in edits if prop(e, 'objectName') == 'vzoom_factor']
    if z:
        z[0].setText('5'); z[0].setFocus()
        for t in (pya.QEvent.KeyPress, pya.QEvent.KeyRelease):
            pya.QApplication.sendEvent(z[0], pya.QKeyEvent(t, pya.Qt.Key_Return.to_i(), pya.Qt.NoModifier))
        pump(1.0)
        cams['fit_front'].click(); pump(1.2)
        d25.grab().save(str(SHOTS / '15_native_2p5d_front_z5_display_exaggeration.png')); log['steps'].append('z5 (display exaggeration only)')
    img = d25.grab().toImage()
    log['distinct_sampled_colours'] = len({img.pixel(x, y) for x in range(0, img.width(), 23) for y in range(0, img.height(), 23)})
    log['opengl'] = 'rendered (non-uniform framebuffer)' if log['distinct_sampled_colours'] > 5 else 'SUSPECT: uniform image'
except Exception:
    log['error'] = traceback.format_exc()
finally:
    (ROOT / 'docs/SA-004/evidence/test_j_d25_log.json').write_text(json.dumps(log, indent=1, default=str))
    app.exit(0)
