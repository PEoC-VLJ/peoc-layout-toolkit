"""Reproduce the user's field display (acceptance step U7) and measure what was drawn.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa008/repro_visual.py
    -> docs/SA-008/evidence/visual_root_cause/*.png + repro.json

Same example and settings as U5/U7 (drain_bus_probes, A Metal2, B Metal1, h 0.1 um, I_A 1 mA), the dialog's default
display mode, all layers drawn over the original layout; then each quantity per layer with value statistics."""
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pya

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'docs/SA-008/evidence/visual_root_cause'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa008/repro'; WORK.mkdir(parents=True, exist_ok=True)
app = pya.Application.instance(); mw = app.main_window()
log = dict()


def pump(s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


try:
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    from klayout_power_switch_extractor.resistance import field_display as fd
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'; p = WORK / src.name; shutil.copyfile(src, p)
    mw.load_layout(str(p), 0); v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(1)
    d = ProbeResistanceDialog(mw, v); d.fit_to_screen(); d.show(); pump(1)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=1.0)
    d.run(); pump(1)
    panel = d.fields; d.tabs.setCurrentIndex(1)
    log['default_display_mode'] = panel.mode.currentText
    log['only_layer_default'] = panel.only_layer.isChecked()
    panel.lock.setChecked(True); panel.locked_scale = None
    panel.draw(); pump(1)
    v.save_image(str(OUT / 'u7_default_mode_all_layers.png'), 1600, 900)
    log['u7_legend'] = panel.legend.text
    fs = panel.fs
    stats = {}
    for mode in ('potential', 'sheet_current', 'power_density'):
        vals = fd.element_values(fs, mode)
        per = {}
        for e, val, s in vals:
            ok = val[s == 'ok']
            name = fs.stack.conductor_by_gds(e['layer']).name
            q = per.setdefault(name, [])
            q.append(ok)
        stats[mode] = {}
        for name, arrs in per.items():
            a = np.concatenate(arrs) * fd.MODES[mode]['scale']
            stats[mode][name] = dict(n=int(len(a)), min=float(a.min()), p50=float(np.median(a)), p95=float(np.percentile(a, 95)),
                                     max=float(a.max()), unit=fd.MODES[mode]['unit'])
        rec = fd.display_records(fs, mode, nbins=12)
        sc = rec['scale']
        bins = np.array([r['bin'] for r in rec['records'] if r['status'] == 'ok'])
        stats[mode]['_scale'] = dict(vmin=sc.vmin, vmax=sc.vmax, unit=sc.unit, top_two_bins_fraction=float(np.mean(bins >= 10)))
    log['stats'] = stats
    for mode, idx in (('sheet_current', 2),):
        panel.lock.setChecked(False); panel.mode.setCurrentIndex(idx); panel.draw(); pump(1)
        v.save_image(str(OUT / 'u7_sheet_current_all_layers.png'), 1600, 900)
        log['sheet_current_legend'] = panel.legend.text
    d.close()
except Exception:
    import traceback
    log['error'] = traceback.format_exc()
finally:
    (OUT / 'repro.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
    app.exit(0)
