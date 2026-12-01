"""Final delivery: clean KLayout renders for presentation figures (raw images; composed by compose_figures.py).

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa008/klayout_figures.py
    -> docs/SA-008/figures/raw/*.png + docs/SA-008/figures/raw/render_log.json

Renders use LayoutView.save_image (layout canvas only, no window chrome). Field maps come from the release dialog's own
Compare (fixed current, one locked colour range), on copies of the examples."""
import hashlib
import json
import shutil
import sys
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'docs/SA-008/figures/raw'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa008/figures'; WORK.mkdir(parents=True, exist_ok=True)
LYP = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp'
app = pya.Application.instance(); mw = app.main_window()
log = dict(renders={}, errors=[])
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pump(s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def open_view(path):
    mw.load_layout(str(path), 1)
    v = pya.LayoutView.current(); v.load_layer_props(str(LYP), True); v.max_hier(); v.zoom_fit(); pump(0.8)
    return v


def only_layers(v, keep, solid=False):
    it = v.begin_layers()
    while not it.at_end():
        lp = it.current()
        lp.visible = (lp.source_layer, lp.source_datatype) in keep
        if solid and lp.visible:                      # presentation: solid Metal3 fill instead of the hatched style
            lp.dither_pattern = 0; lp.fill_color = 0x7fa7e0; lp.frame_color = 0x1c5cab; lp.width = 1
        v.set_layer_properties(it, lp); it.next()


def save(v, name, w=1800, h=1100, box=None):
    if box is not None:
        v.zoom_box(box)
    pump(0.8)
    v.save_image(str(OUT / name), w, h)
    log['renders'][name] = dict(width=w, height=h, box=str(box) if box else 'fit')


try:
    src = {k: ROOT / p for k, p in dict(ng10='Examples/sa003_nmos/NMOS_NG10_W5_L013.gds', ng200='Examples/sa005_benchmarks/PS_NG200.gds',
                                         ng200_taper='Examples/sa005_benchmarks/PS_NG200_TAPER.gds',
                                         ng200_elow2='Examples/sa006_results/PS_NG200_Elow2.gds', ng50='Examples/sa005_benchmarks/PS_NG50.gds').items()}
    h0 = {k: sha(p) for k, p in src.items()}
    copies = {}
    for k, p in src.items():
        copies[k] = WORK / p.name; shutil.copyfile(p, copies[k])
        if p.with_suffix('.json').is_file():
            shutil.copyfile(p.with_suffix('.json'), copies[k].with_suffix('.json'))
    # 1 multifinger layout (all layers) and the NG200 power switch overview
    v = open_view(copies['ng10']); save(v, 'layout_NMOS_NG10_all_layers.png')
    v = open_view(copies['ng200']); save(v, 'layout_PS_NG200_all_layers.png')
    # 2 Metal3 geometry: uniform / manual taper / automated Elow2 (Metal3 + pads markers only), same zoom
    boxes = {}
    for k in ('ng200', 'ng200_taper', 'ng200_elow2'):
        v = open_view(copies[k]); only_layers(v, {(30, 0)}, solid=True); pump(0.3)
        if 'box' not in boxes:
            boxes['box'] = v.box()
        save(v, f'metal3_{k}.png', box=boxes['box'])
    # 3 |K| maps: PS_NG50 uniform vs automated (demo run of this release), same fixed current, one locked range
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    v = open_view(copies['ng50'])
    d = ProbeResistanceDialog(mw, v); d.fit_to_screen(); d.show(); pump(0.8)
    opt = d.optimiser; d.tabs.setCurrentIndex(2); opt.validate()
    wd = ROOT / 'validation/sa008/demo_ng50'
    opt.cfg = json.loads((wd / 'config.json').read_text(encoding='utf8')); opt.cfg['gds'] = str(copies['ng50'])
    opt.result = json.loads((wd / 'result.json').read_text(encoding='utf8'))
    opt.compare(); pump(1.0)
    views = opt._cmp_views
    sc = d.fields.locked_scale
    log['K_scale'] = dict(vmin=sc.vmin, vmax=sc.vmax, unit=sc.unit, nbins=sc.nbins, cmap=sc.cmap)
    for k, lab in ((0, 'uniform'), (1, 'automated')):
        if k == 1:
            opt.compare(); pump(1.0)
        vk = opt._cmp_views[k]
        only_layers(vk, {(30, 0)}); vk.zoom_fit(); pump(0.5)
        save(vk, f'K_PS_NG50_{lab}_30mA.png')
        log[f'R_{lab}'] = opt.compare_data[k]['point']['R_DS_on_ohm']
        log[f'EM_{lab}'] = (opt.compare_data[k]['scoped']['status'], opt.compare_data[k]['scoped']['max_utilisation'])
    d.close()
    log['sources_unchanged'] = {k: sha(p) == h0[k] for k, p in src.items()}
except Exception:
    log['errors'].append(traceback.format_exc())
finally:
    (OUT / 'render_log.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
    app.exit(0)
