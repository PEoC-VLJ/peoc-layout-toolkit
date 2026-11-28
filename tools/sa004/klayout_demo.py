"""SA-004 Test J: functional demonstration inside the KLayout GUI, with screenshots.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa004/klayout_demo.py

Realistic official-PCell SG13G2 NMOS (Examples/sa003_nmos/NMOS_NG10_W5_L013.gds), MOSFET
mode, contact-resolved width segmentation. Shows the six display modes, arrows, a Metal1
segment / Metal2 bus / via array inspection, checks the inspected numbers against the raw
exported JSON, a fixed-scale comparison of two operating points, the stale-overlay refusal
and the native 2.5D view. The GDS is only read (SHA-256 before/after).
"""
import sys, time, json, hashlib, traceback
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / 'docs/SA-004/screenshots'; SHOTS.mkdir(parents=True, exist_ok=True)
EVID = ROOT / 'docs/SA-004/evidence'; EVID.mkdir(parents=True, exist_ok=True)
GDS = ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds'
LYP = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp'
D25DIR = ROOT / 'docs/SA-004/evidence/d25'
log = dict(steps=[], checks={})
app = pya.Application.instance(); mw = app.main_window()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FULL = pya.DBox(-12.5, -9.0, 18.0, 12.6)
FINGERS = pya.DBox(-0.3, -0.5, 5.8, 5.6)


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def composite(name, *widgets):
    pump(0.5)
    pms = [w.grab() for w in widgets]
    W = sum(p.width() for p in pms); H = max(p.height() for p in pms)
    img = pya.QImage(W, H, pya.QImage.Format_RGB32); img.fill(0xffffffff)
    painter = pya.QPainter(img); x = 0
    for p in pms:
        painter.drawPixmap(x, 0, p); x += p.width()
    painter.end()
    img.save(str(SHOTS / name)); log['steps'].append(name)


def step(name, fn):
    try:
        out = fn(); log['steps'].append(dict(step=name, ok=True)); return out
    except Exception:
        log['steps'].append(dict(step=name, ok=False, error=traceback.format_exc())); return None


before = sha(GDS)
try:
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    from klayout_power_switch_extractor.resistance.field_analysis import clip_polygon_convex, ccw, _ring_area, _points_in_convex
    from klayout_power_switch_extractor.ui.qtcompat import qt_int, qt_str
    cnt = lambda w: qt_int(w, 'count')
    mw.resize(1250, 900); mw.show(); pump()
    mw.load_layout(str(GDS), 0)
    view = pya.LayoutView.current(); view.load_layer_props(str(LYP), True)
    view.zoom_box(FULL); pump()
    dlg = ProbeResistanceDialog(mw, view)
    dlg.resize(760, 900); dlg.move(1260, 10); dlg.show(); pump()
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', mesh_um=0.15)
    dlg.set_mos_inputs(gate=(0, '9002/0'), body=(0, '9003/0'), vds=0.1, vgs=1.2, vbs=0.0, temperature=27.0, corner='mos_tt', segments=14)
    t0 = time.time(); dlg.run(); pump(1.0); log['run_s'] = time.time() - t0
    point = dlg.extraction['point']; fs = dlg.fields.fs; em = dlg.extraction.get('em_screening')
    log['operating_point'] = dict(status=point['status'], R_DS_on_ohm=point['R_DS_on_ohm'], I_D_a=point['external']['currents_into_network_a']['D'],
                                  width_segments=point.get('width_segments'), field_id=fs.field_id if fs else None,
                                  em_status=em['status'] if em else None, em_counts=em.get('counts') if em else None)
    dlg.tabs.setCurrentIndex(0); composite('01_mosfet_result_and_field_summary.png', dlg)
    dlg.tabs.setCurrentIndex(1)
    panel = dlg.fields
    modes = [(1, '02_potential.png', FULL), (3, '03_voltage_vs_source.png', FULL), (2, '04_sheet_current_K.png', FINGERS),
             (4, '05_volume_current_J.png', FINGERS), (5, '06_joule_power_density.png', FINGERS), (6, '07_em_utilisation.png', FINGERS)]
    for idx, name, box in modes:
        panel.mode.setCurrentIndex(idx)
        if idx == 3:
            panel.reference.setCurrentIndex([panel.reference.itemText(i) for i in range(cnt(panel.reference))].index('S'))
        view.zoom_box(box); rec = panel.draw(); pump(0.8)
        log['checks'][name] = dict(counts=rec['counts'] if rec else None, legend=rec['legend'] if rec else None, text=qt_str(panel.legend))
        composite(name, mw, dlg)
    # arrows on |K|
    panel.mode.setCurrentIndex(2); panel.arrows.setChecked(True); panel.pitch.setValue(0.25)
    view.zoom_box(pya.DBox(1.9, 1.6, 3.6, 4.4)); panel.draw(); pump(0.8)
    composite('08_sheet_current_arrows_detail.png', mw, dlg)
    panel.arrows.setChecked(False)
    # ---- inspections: Metal1 drain stripe between contact rows, Metal2 drain bus, the most loaded via array
    lay_index = {panel.layer.itemText(i): i for i in range(cnt(panel.layer))}
    m1 = [k for k in lay_index if '(8/0)' in k][0]; m2 = [k for k in lay_index if '(10/0)' in k][0]
    insp = {}
    panel.layer.setCurrentIndex(lay_index[m1]); panel.region.setText('2.575, 2.76, 2.825, 2.94')
    insp['metal1_stripe_text'] = panel.inspect_region()
    insp['metal1_stripe'] = fs.region_average('8/0', [(2.575, 2.76), (2.825, 2.76), (2.825, 2.94), (2.575, 2.94)])
    panel.layer.setCurrentIndex(lay_index[m2]); panel.region.setText('6.0, 2.65, 8.0, 5.0')
    insp['metal2_bus_text'] = panel.inspect_region()
    insp['metal2_bus'] = fs.region_average('10/0', [(6.0, 2.65), (8.0, 2.65), (8.0, 5.0), (6.0, 5.0)])
    ann = pya.Annotation(); ann.p1 = pya.DPoint(6.0, 2.5); ann.p2 = pya.DPoint(6.0, 5.1); view.insert_annotation(ann)
    insp['metal2_bus_section_text'] = panel.section_from_ruler()
    worst = max(em['arrays'], key=lambda a: a['max_utilisation'] or 0)
    insp['via_array'] = {k: v for k, v in worst.items() if k != 'members'}
    panel.vias.setCurrentRow(0); insp['top_via_text'] = panel.inspect_via(0)
    log['inspections'] = insp
    panel.layer.setCurrentIndex(lay_index[m1]); panel.only_layer.setChecked(True)
    panel.mode.setCurrentIndex(6); view.zoom_box(pya.DBox(1.9, 1.6, 3.6, 5.6)); panel.draw(); panel.inspect_via(0); pump(0.8)
    composite('09_inspection_metal1_em_utilisation_via.png', mw, dlg)
    panel.mode.setCurrentIndex(2); view.zoom_box(FINGERS); panel.draw(); pump(0.8)
    composite('09b_metal1_only_sheet_current.png', mw, dlg)
    panel.only_layer.setChecked(False)
    # ---- raw export and agreement of the inspected numbers with the exported data
    raw_path = EVID / 'test_j_fields_raw.json'
    panel.export_raw(str(raw_path)); panel.export_em(str(EVID / 'test_j_em_bottlenecks.json'))
    raw = json.loads(raw_path.read_text())
    def avg_from_raw(layer, box):
        clip = ccw([(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])])
        a_t = km = 0.0
        for e in raw['elements']:
            if e['layer'] != layer or 'IDEAL_PATCH' in e['flags'] or 'FLOATING' in e['flags']:
                continue
            poly = clip_polygon_convex(ccw([tuple(p) for p in e['xy_um']]), clip)
            a = abs(_ring_area(poly)) if len(poly) >= 3 else 0.0
            if a > 1e-18:
                a_t += a; km += a * (e['K_a_per_um'][0] ** 2 + e['K_a_per_um'][1] ** 2) ** 0.5
        return km / a_t
    for key, layer, box in (('metal1_stripe', '8/0', (2.575, 2.76, 2.825, 2.94)), ('metal2_bus', '10/0', (6.0, 2.65, 8.0, 5.0))):
        gui = insp[key]['mean_of_magnitude_K_a_per_um']; exp = avg_from_raw(layer, box)
        log['checks'][f'{key}_gui_vs_raw_export_relative'] = abs(gui - exp) / exp
    via_raw = max(raw['vias'], key=lambda v: abs(v['current_a']))
    log['checks']['top_via_current_gui_vs_raw'] = dict(gui_list_first=panel._via_rows[0]['current_a'], raw_max=via_raw['current_a'])
    # ---- fixed-scale comparison of two operating points (same colour scale)
    panel.mode.setCurrentIndex(2); panel.lock.setChecked(True); view.zoom_box(FINGERS); panel.draw()
    composite('10_fixed_scale_vgs1p2_vds100m.png', mw, dlg)
    scale_a = (panel.locked_scale.vmin, panel.locked_scale.vmax)
    dlg.set_mos_inputs(vds=0.1, vgs=0.8); dlg.run(); pump(1.0)
    panel.mode.setCurrentIndex(2); view.zoom_box(FINGERS); panel.draw(); pump(0.8)
    composite('11_fixed_scale_vgs0p8_vds100m.png', mw, dlg)
    log['checks']['fixed_scale'] = dict(first=scale_a, second=(panel.locked_scale.vmin, panel.locked_scale.vmax),
                                        same=scale_a == (panel.locked_scale.vmin, panel.locked_scale.vmax),
                                        second_point=dict(R_DS_on_ohm=dlg.extraction['point']['R_DS_on_ohm'],
                                                          field_id=dlg.fields.fs.field_id))
    panel.lock.setChecked(False)
    # ---- stale overlay: change an input after the run -> drawing / inspection refused
    dlg.set_mos_inputs(vds=0.05)
    refused = panel.draw(); pump(0.5)
    log['checks']['stale_overlay'] = dict(draw_returned=refused, legend=qt_str(panel.legend), inspect=panel.inspect_region())
    composite('12_stale_overlay_refused.png', mw, dlg)
    dlg.set_mos_inputs(vds=0.1, vgs=1.2); dlg.run(); pump(1.0)
    # ---- native 2.5D (separate analysis layout, official z() script)
    panel.mode.setCurrentIndex(2); view.zoom_box(pya.DBox(-0.5, -0.5, 7.0, 5.8)); panel.draw()
    msg = panel.open_d25(str(D25DIR)); pump(3.0)
    log['d25'] = dict(message=msg, mapping=str(D25DIR / 'field_analysis_mapping.json'))
    d25 = getattr(panel, 'd25', None)
    if d25 is not None:
        d25.resize(1300, 850); pump(1.5)
        d25.grab().save(str(SHOTS / '13_native_2p5d_default_camera.png')); log['steps'].append('13_native_2p5d_default_camera.png')
        log['d25']['camera_views'] = 'tools/sa004/klayout_d25_views.py (camera presets fit_*)'
except Exception:
    log['error'] = traceback.format_exc()
finally:
    log['gds'] = dict(sha256_before=before, sha256_after=sha(GDS), unchanged=before == sha(GDS))
    log['klayout'] = pya.Application.instance().version()
    (EVID / 'test_j_klayout_demo_log.json').write_text(json.dumps(log, indent=1, default=str))
    app.exit(0)
