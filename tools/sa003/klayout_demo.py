"""SA-003 functional demonstration inside the KLayout GUI, with screenshots.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa003/klayout_demo.py

Opens Examples/sa003_nmos/NMOS_NG10_W5_L013.gds (official PCell, DRC/LVS evidence in
docs/SA-003), opens the probe dialog in MOSFET mode, runs the coupled PSP/interconnect
extraction and saves screenshots of the main window and the dialog to
docs/SA-003/screenshots/ plus the exported JSON to docs/SA-003/evidence/.
The GDS file is only read (SHA-256 checked before and after).
"""
import sys, time, json, hashlib, traceback
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / 'docs/SA-003/screenshots'; SHOTS.mkdir(parents=True, exist_ok=True)
EVID = ROOT / 'docs/SA-003/evidence'; EVID.mkdir(parents=True, exist_ok=True)
GDS = ROOT / 'Examples/sa003_nmos/NMOS_NG10_W5_L013.gds'
LYP = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp'
log = []
app = pya.Application.instance(); mw = app.main_window()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def shot(widget, name):
    pump(0.5)
    widget.grab().save(str(SHOTS / name))
    log.append(name)


before = sha(GDS)
try:
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    mw.resize(1500, 950); mw.show(); pump()
    mw.load_layout(str(GDS), 0)
    view = pya.LayoutView.current()
    view.load_layer_props(str(LYP), True)
    names = {9000: 'Drain probe (9000/0)', 9001: 'Source probe (9001/0)', 9002: 'Gate marker (9002/0)', 9003: 'Body marker (9003/0)'}
    colours = {9000: 0xff2020, 9001: 0x20c020, 9002: 0xffa000, 9003: 0x8040ff}
    it = view.begin_layers()
    while not it.at_end():
        lp = it.current()
        if lp.source_layer in names:
            lp.fill_color = lp.frame_color = colours[lp.source_layer]
            lp.dither_pattern = 1; lp.width = 2; lp.name = names[lp.source_layer]
            view.set_layer_properties(it, lp)
        it.next()
    view.zoom_box(pya.DBox(-12.5, -9.0, 18.0, 12.6)); pump()
    menu = mw.menu()
    action = pya.Action(); action.title = 'Probe resistance / MOSFET R_DS(on) (SA-003)'
    menu.insert_item('tools_menu.end', 'peoc_probe_resistance', action)
    shot(mw, '01_layout_with_terminal_markers.png')
    view.zoom_box(pya.DBox(-1.0, -2.5, 6.5, 6.5)); pump()
    shot(mw, '02_fingers_routing_detail.png')
    view.zoom_box(pya.DBox(-12.5, -9.0, 18.0, 12.6)); pump()

    dlg = ProbeResistanceDialog(mw, view)
    action.on_triggered = lambda: dlg.show()
    dlg.move(1520, 20); dlg.show(); pump()
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', mesh_um=0.3, overlay=1)
    dlg.set_mos_inputs(gate=(0, '9002/0'), body=(0, '9003/0'), vds=0.05, vgs=1.0, vbs=0.0, temperature=27.0, corner='mos_tt', segments=4)
    shot(dlg, '03_dialog_mosfet_mode_configured.png')
    dlg.run(); pump(1.0)
    shot(dlg, '04_result_rdson_fingers.png')
    shot(mw, '05_potential_overlay.png')
    dlg.export(str(EVID / 'demo_mosfet_vgs1p0_vds50m.json'))
    dlg.overlay.setCurrentIndex(2); dlg.draw_overlay(); pump()
    shot(mw, '06_sheet_current_overlay.png')
    view.zoom_box(pya.DBox(-1.0, -2.5, 6.5, 6.5)); pump()
    shot(mw, '07_sheet_current_overlay_fingers.png')
    view.zoom_box(pya.DBox(-12.5, -9.0, 18.0, 12.6)); dlg.clear_overlay()

    # Second operating point, same prepared network (no remeshing)
    dlg.set_mos_inputs(vds=0.05, vgs=1.2)
    dlg.overlay.setCurrentIndex(0)
    dlg.run(); pump(1.0)
    shot(dlg, '08_result_vgs1p2.png')
    dlg.export(str(EVID / 'demo_mosfet_vgs1p2_vds50m.json'))

    # Same D/S markers in PASSIVE mode: the GUI keeps the two quantities apart
    dlg.mode.setCurrentIndex(0); dlg._mode_changed()
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', mesh_um=0.3, current_ma=0.0, overlay=0)
    dlg.run(); pump()
    shot(dlg, '09_passive_mode_same_terminals.png')

    # Diagnostic: gate binding missing (marker layer absent) -> explicit status, no resistance
    dlg.set_mos_inputs(gate=(0, '9999/0'), body=(0, '9003/0'), vds=0.05, vgs=1.0)
    dlg.clear_mos_cache()
    dlg.run(); pump()
    shot(dlg, '10_diagnostic_gate_marker_missing.png')
except Exception:
    log.append(traceback.format_exc())
finally:
    log.append(dict(gds_sha256_before=before, gds_sha256_after=sha(GDS), unchanged=before == sha(GDS)))
    (EVID / 'klayout_demo_log.json').write_text(json.dumps(dict(klayout=pya.Application.instance().version(), steps=log), indent=2))
    app.exit(0)
