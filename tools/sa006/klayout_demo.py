"""SA-006 Test L: the optimisation workflow inside the KLayout GUI, with screenshots.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa006/klayout_demo.py

PS_NG50 (supported layout): validate, automatic stage-1 Problem-R optimisation with a small
declared budget (fresh cache, separate process), progress/history display, explicit export of
the new GDS, baseline vs optimised overlays at the same fixed current with identical locked
colour ranges (|K|, Joule power density, EM utilisation), Metal3 before/after geometry, archive
export, unsupported-layout refusal, source checksum unchanged."""
import sys, time, json, hashlib, traceback, os
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / 'docs/SA-006/screenshots'; SHOTS.mkdir(parents=True, exist_ok=True)
EVID = ROOT / 'docs/SA-006/evidence'; EVID.mkdir(parents=True, exist_ok=True)
GDS = ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'
UNSUP = ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds'
LYP = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp'
WD = ROOT / 'validation/sa006/gui_demo'
OUT = WD / 'export/PS_NG50_gui_optimised.gds'
log = dict(steps=[], checks={})
app = pya.Application.instance(); mw = app.main_window()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FULL = pya.DBox(-11.5, -13.5, 42.5, 18.5)
PADS = pya.DBox(-2.0, -9.0, 12.0, 3.0)


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def composite(name, *widgets):
    pump(0.5)
    pms = [w.grab() for w in widgets]
    r = pms[0].devicePixelRatio                               # HiDPI: grabs are in device pixels, painting in logical ones
    dpr = max(1.0, float(r() if callable(r) else r))
    W = int(sum(p.width() for p in pms) / dpr + 1); H = int(max(p.height() for p in pms) / dpr + 1)
    img = pya.QImage(W, H, pya.QImage.Format_RGB32); img.fill(0xffffffff)
    painter = pya.QPainter(img); x = 0.0
    for p in pms:
        painter.drawPixmap(int(x), 0, p); x += p.width() / dpr
    painter.end()
    img.save(str(SHOTS / name)); log['steps'].append(name)


def only_metal3(view, on=True):
    it = view.begin_layers()
    while not it.at_end():
        lp = it.current()
        lp.visible = (not on) or (lp.source_layer == 30 and lp.source_datatype == 0) or lp.source_layer in (9000, 9001)
        view.set_layer_properties(it, lp)
        it.next()


before = sha(GDS)
try:
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    from klayout_power_switch_extractor.ui.qtcompat import qt_str
    mw.resize(1250, 900); mw.show(); pump()
    # ---- unsupported layout is refused
    mw.load_layout(str(UNSUP), 0); v0 = pya.LayoutView.current(); v0.load_layer_props(str(LYP), True)
    dlg = ProbeResistanceDialog(mw, v0); dlg.resize(820, 980); dlg.move(1260, 10); dlg.show(); pump()
    panel = dlg.optimiser
    dlg.tabs.setCurrentIndex(2)
    panel.validate(); log['checks']['unsupported'] = qt_str(panel.valid)
    composite('01_unsupported_layout_refused.png', dlg)
    # ---- supported benchmark
    mw.load_layout(str(GDS), 0); view1 = pya.LayoutView.current(); view1.load_layer_props(str(LYP), True); view1.zoom_box(FULL)
    dlg.view = view1
    panel.workdir.setText(str(WD / 'run')); panel.out.setText(str(OUT))
    panel.validate(); log['checks']['supported'] = qt_str(panel.valid)
    panel.stage.setCurrentIndex(0); panel.problem.setCurrentIndex(0); panel.point.setCurrentIndex(0); panel.budget.setValue(8)
    panel.python.setText(os.environ.get('PEOC_PYTHON') or r'C:\Python313\python.exe')
    composite('02_optimiser_configured.png', mw, dlg)
    t0 = time.time(); panel.start(); mid = False
    while panel.proc is not None and panel.proc.poll() is None and time.time() - t0 < 3 * 3600:
        pump(1.0)
        pr = Path(panel.cfg['progress'])
        if not mid and pr.is_file():
            try:
                if json.loads(pr.read_text()).get('distinct_evaluations', 0) >= 3:
                    composite('03_optimisation_running_progress.png', mw, dlg); mid = True
            except Exception:
                pass
    pump(2.0); panel.poll(); pump(0.5)
    log['run_s'] = time.time() - t0
    log['checks']['status'] = qt_str(panel.status)
    res = panel.result or {}
    log['result'] = {k: res.get(k) for k in ('termination', 'classification', 'distinct_evaluations', 'incumbent', 'final', 'cache')}
    composite('04_optimisation_finished_history.png', mw, dlg)
    # ---- archive export
    log['archive_export'] = panel.export_archive(str(EVID / 'gui_demo'))
    # ---- before/after at the same fixed current, identical locked ranges
    panel.compute_compare(point=0)
    log['compare'] = [dict(label=d['label'], gds=d['gds'], R=d['point']['R_DS_on_ohm'], P_metal3_w=d['point']['power']['P_metal_by_layer_w'].get('30/0'),
                           scoped_em=d['scoped']['status'], scoped_max=d['scoped']['max_utilisation'],
                           scoped_by_layer=d['scoped']['max_utilisation_by_layer'], field_id=d['fs'].field_id) for d in panel.compare_data]
    final = panel.final_gds()
    mw.load_layout(str(final), 1); view2 = pya.LayoutView.current(); view2.load_layer_props(str(LYP), True); view2.zoom_box(FULL)
    i1 = [mw.view(i) for i in range(mw.views())].index(view1) if hasattr(mw, 'views') else 0
    scales = {}
    for mode, name in ((2, 'sheet_current_K'), (5, 'joule_power'), (6, 'em_utilisation')):
        dlg.fields.lock.setChecked(True); dlg.fields.locked_scale = None
        for k, view in ((0, view1), (1, view2)):
            idx = [mw.view(i) for i in range(mw.views())].index(view)
            mw.select_view(idx); pump(0.3)
            view.zoom_box(FULL)
            dlg.tabs.setCurrentIndex(1)                      # field-analysis tab: legend with the numerical range visible
            rec = panel.show_compare(k, mode, view)
            sc = rec['scale'] if rec else None
            scales.setdefault(name, []).append(None if sc is None else (sc.vmin, sc.vmax, sc.unit, sc.fixed))
            composite(f'{5 + (mode == 5) * 2 + (mode == 6) * 4 + k:02d}_{name}_{"baseline" if k == 0 else "optimised"}_fixed_scale.png', mw, dlg)
            dlg.fields.clear()
    log['checks']['identical_scales'] = {n: dict(values=v, identical=len({str(x[:3]) for x in v}) == 1,
                                               note='(vmin, vmax, unit) compared; the first draw fixes the locked range') for n, v in scales.items()}
    # ---- geometry before / after (Metal3 only)
    dlg.tabs.setCurrentIndex(2)
    for k, view in ((0, view1), (1, view2)):
        idx = [mw.view(i) for i in range(mw.views())].index(view); mw.select_view(idx)
        only_metal3(view, True); view.zoom_box(FULL); pump(0.5)
        composite(f'{13 + k:02d}_metal3_geometry_{"baseline" if k == 0 else "optimised"}.png', mw)
        only_metal3(view, False)
    log['exported'] = dict(path=str(OUT), exists=OUT.is_file(), sha256=sha(OUT) if OUT.is_file() else None,
                           provenance=OUT.with_suffix('.json').is_file())
except Exception:
    log['error'] = traceback.format_exc()
finally:
    log['gds'] = dict(sha256_before=before, sha256_after=sha(GDS), unchanged=before == sha(GDS))
    log['klayout'] = pya.Application.instance().version()
    (EVID / 'test_l_klayout_demo_log.json').write_text(json.dumps(log, indent=1, default=str))
    app.exit(0)
