"""SA-008 Test H: fresh-process launch with an isolated, empty KLayout home (the user's configuration is not used).

Run by tools/sa008/fresh_launch.ps1 (KLAYOUT_HOME = new temp folder; macro folder added with -j <repo>/resources).
Checks inside the new KLayout process: the Tools menu entry exists with the release label, triggering it opens the dialog
with the release title and the three tabs, and the package imports from this repository.
Writes docs/SA-008/evidence/test_h_fresh_launch.json."""
import json
import os
import sys
import time
from pathlib import Path

import pya

ROOT = Path(os.environ['PEOC_REPO'])
app = pya.Application.instance(); mw = app.main_window()
out = dict(schema='peoc.sa008.test_h/1', klayout=app.version(), klayout_home=os.environ.get('KLAYOUT_HOME'),
           python=sys.version.split()[0], checks={})


def pump(s):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


try:
    mw.load_layout(str(ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'), 0); pump(5.0)
    menu = mw.menu()

    def walk(path, depth=0):
        res = []
        for p in menu.items(path):
            res.append((p, menu.action(p).title))
            if depth < 3 and menu.is_menu(p):
                res += walk(p, depth + 1)
        return res
    entries = walk('')
    hit = [p for p, t in entries if t.startswith('Power-transistor resistance extractor')]
    out['checks']['tools_menu_entry'] = dict(found=bool(hit), path=hit[0] if hit else None,
                                             titles=[f'{p} | {t}' for p, t in entries if 'tools' in p or 'macro' in p.lower()][-12:])
    if hit:
        menu.action(hit[0]).trigger(); pump(3.0)
        dlgs = [w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()]
        d = next((w for w in dlgs if w.windowTitle.startswith('Power-transistor resistance extractor')), None)
        out['checks']['dialog'] = dict(opened=d is not None, title=d.windowTitle if d else None,
                                       tabs=[d.tabs.tabText(i) for i in range(d.tabs.count)] if d is not None and hasattr(d, 'tabs') else None)
        if d is not None:
            import klayout_power_switch_extractor as pkg
            out['checks']['package'] = dict(version=pkg.__version__, file=pkg.__file__,
                                            from_repository=Path(pkg.__file__).resolve().is_relative_to(ROOT.resolve()))
            d.grab().save(str(ROOT / 'docs/SA-008/screenshots/raw/00_fresh_launch_dialog.png'))
            d.close(); pump(0.5)
except Exception as exc:
    import traceback
    out['error'] = traceback.format_exc()
finally:
    (ROOT / 'docs/SA-008/evidence/test_h_fresh_launch.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    _peoc_quit = pya.QTimer(); _peoc_quit.setSingleShot(True); _peoc_quit.timeout = lambda: mw.close(); _peoc_quit.start(500)
    globals()['_peoc_quit_keep'] = _peoc_quit
