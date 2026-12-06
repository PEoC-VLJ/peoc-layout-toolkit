"""Runs inside a fresh KLayout process (autorun macro, started by verify_release_install_rc6.py).

Records: KLayout version, whether the Tools menu entry exists, the dialog title (version reporting), the package
version and folder, and whether the package was imported from PEOC_REPO. Writes $PEOC_CHECK_OUT and quits.
"""
import json
import os
import sys
import time
from pathlib import Path

import pya

OUT = Path(os.environ['PEOC_CHECK_OUT'])
REPO = Path(os.environ.get('PEOC_REPO', '.'))
app = pya.Application.instance(); mw = app.main_window()
out = dict(schema='peoc.rc6_release_install_check/1', klayout=app.version(), python=sys.version.split()[0],
           peoc_repo_is_package=None, checks={})


def pump(s):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


try:
    gds = os.environ.get('PEOC_CHECK_GDS')
    if gds:
        mw.load_layout(gds, 0); pump(3.0)
    menu = mw.menu()

    def walk(path, depth=0):
        res = []
        for p in menu.items(path):
            res.append((p, menu.action(p).title))
            if depth < 3 and menu.is_menu(p):
                res += walk(p, depth + 1)
        return res
    hit = [p for p, t in walk('') if t.startswith('Power-transistor resistance extractor')]
    out['checks']['tools_menu_entry'] = bool(hit)
    if hit:
        menu.action(hit[0]).trigger(); pump(3.0)
        d = next((w for w in pya.QApplication.topLevelWidgets()
                  if isinstance(w, pya.QDialog) and w.isVisible() and w.windowTitle.startswith('Power-transistor resistance extractor')), None)
        out['checks']['dialog_title'] = d.windowTitle if d is not None else None
        mod = sys.modules.get('klayout_power_switch_extractor')
        if mod is not None:
            f = Path(mod.__file__).resolve()
            out['checks']['package_version'] = mod.__version__
            out['checks']['package_from_peoc_repo'] = f.is_relative_to(REPO.resolve())
        if d is not None:
            d.close(); pump(0.5)
except Exception:
    import traceback
    out['error'] = traceback.format_exc()
finally:
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    _peoc_quit = pya.QTimer(); _peoc_quit.setSingleShot(True); _peoc_quit.timeout = lambda: mw.close(); _peoc_quit.start(500)
    globals()['_peoc_quit_keep'] = _peoc_quit
