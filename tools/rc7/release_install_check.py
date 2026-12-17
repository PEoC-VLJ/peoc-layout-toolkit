"""Runs inside a fresh KLayout process (autorun macro, started by verify_release_install_rc7.py).

Records: KLayout version, the Tools menu entry, the dialog title (version), the package version and folder, and -- when
the package provides them -- the workflows: Workflow selector modes, Metal3 optimisation tab, and that switching to every
mode works without an exception (no extraction, no solve, no job). Writes $PEOC_CHECK_OUT and quits.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import pya

OUT = Path(os.environ['PEOC_CHECK_OUT'])
REPO = Path(os.environ.get('PEOC_REPO', '.'))
app = pya.Application.instance(); mw = app.main_window()
out = dict(schema='peoc.rc7_release_install_check/1', klayout=app.version(), python=sys.version.split()[0], checks={})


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
            out['checks']['package_version'] = mod.__version__
            out['checks']['package_from_peoc_repo'] = Path(mod.__file__).resolve().is_relative_to(REPO.resolve())
        pt = sys.modules.get('klayout_power_switch_extractor.ui.probe_tool')
        dlg = getattr(pt, '_DIALOG', None) if pt is not None else None
        if dlg is not None and os.environ.get('PEOC_CHECK_WORKFLOWS') == '1':
            wf = dict(modes=list(getattr(dlg, '_modes', [])),
                      tabs=[dlg.tabs.tabText(i) for i in range(dlg.tabs.count)],
                      panels={k: getattr(dlg, k, None) is not None for k in ('explorer', 'codesign', 'mlcodesign')},
                      switched={})
            for m in wf['modes'] + ['manual']:
                try:
                    dlg.set_workflow(m); pump(1.5)
                    wf['switched'][m] = True
                except Exception:
                    wf['switched'][m] = traceback.format_exc()[-600:]
            if getattr(dlg, 'mlcodesign', None) is not None:   # pinned references visible to the panel (identity only)
                txt = dlg.mlcodesign.ident.text if hasattr(dlg.mlcodesign, 'ident') else ''
                wf['mlcodesign_identity_shown'] = bool(txt) and 'unavailable' not in txt.lower()
            out['checks']['workflows'] = wf
        if d is not None:
            d.close(); pump(0.5)
except Exception:
    out['error'] = traceback.format_exc()
finally:
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    _peoc_quit = pya.QTimer(); _peoc_quit.setSingleShot(True); _peoc_quit.timeout = lambda: mw.close(); _peoc_quit.start(500)
    globals()['_peoc_quit_keep'] = _peoc_quit
