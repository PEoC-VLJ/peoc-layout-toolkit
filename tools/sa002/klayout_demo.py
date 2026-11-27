"""SA-002 functional demonstration inside the KLayout GUI, with screenshots.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa002/klayout_demo.py

Opens Examples/sa002_demo/drain_bus_probes.gds, registers the Tools menu entry,
opens the probe dialog, runs three extractions and saves screenshots of the main
window and of the dialog to docs/SA-002/screenshots/, plus the exported JSON
results to docs/SA-002/evidence/. Only application windows are captured.
"""
import sys, time, json, zipfile, traceback
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / 'docs/SA-002/screenshots'; SHOTS.mkdir(parents=True, exist_ok=True)
EVID = ROOT / 'docs/SA-002/evidence'; EVID.mkdir(parents=True, exist_ok=True)
log = []
app = pya.Application.instance(); mw = app.main_window()


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def shot(widget, name):
    pump(0.5)
    widget.grab().save(str(SHOTS / name))
    log.append(name)


try:
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    mw.resize(1500, 950); mw.show(); pump()
    lyp = ROOT / 'validation/sa002/sg13g2.lyp'
    if not lyp.is_file():
        lyp.parent.mkdir(parents=True, exist_ok=True)
        z = zipfile.ZipFile(ROOT / 'IHP-Open-PDK-main/IHP-Open-PDK-main.zip')
        lyp.write_bytes(z.read('IHP-Open-PDK-main/ihp-sg13g2/libs.tech/klayout/tech/sg13g2.lyp'))
    gds = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    mw.load_layout(str(gds), 0)
    view = pya.LayoutView.current()
    view.load_layer_props(str(lyp), True)
    # Make the probe markers stand out
    it = view.begin_layers()
    while not it.at_end():
        lp = it.current()
        if lp.source_layer in (9000, 9001, 9002):
            lp.fill_color = lp.frame_color = {9000: 0xff2020, 9001: 0x20c020, 9002: 0xffa000}[lp.source_layer]
            lp.dither_pattern = 1; lp.width = 2; lp.name = {9000: 'Probe A', 9001: 'Probe B', 9002: 'Probe C'}[lp.source_layer]
            view.set_layer_properties(it, lp)
        it.next()
    view.zoom_box(pya.DBox(-6.5, -1.6, 5.2, 5.2)); pump()
    menu = mw.menu()
    action = pya.Action(); action.title = 'Probe-to-probe resistance (SA-002)'
    menu.insert_item('tools_menu.end', 'peoc_probe_resistance', action)
    shot(mw, '01_layout_with_probe_markers.png')

    dlg = ProbeResistanceDialog(mw, view)
    action.on_triggered = lambda: dlg.show()
    dlg.move(1520, 40); dlg.show(); pump()
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1',
                   mesh_um=0.1, current_ma=10.0, overlay=1)
    shot(dlg, '02_dialog_configured.png')
    dlg.run(); pump(1.0)
    shot(dlg, '03_result_dialog.png')
    shot(mw, '04_potential_overlay.png')
    dlg.export(str(EVID / 'demo_drain_bus.json'))
    dlg.overlay.setCurrentIndex(2); dlg.draw_overlay(); pump()
    shot(mw, '05_sheet_current_overlay.png')
    dlg.clear_overlay()

    # Diagnostic case: probe C is on a source finger; the only path is through the transistors.
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9002/0', layer_a='Metal2', layer_b='Metal1', overlay=0)
    dlg.run(); pump()
    shot(dlg, '06_diagnostic_semiconductor_path.png')
    dlg.export(str(EVID / 'demo_source_finger_diagnostic.json'))

    # Ambiguity case: automatic binding on a marker over Metal1 and Metal2
    dlg.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', overlay=0)
    dlg.layer_a.setCurrentIndex(0); dlg.layer_b.setCurrentIndex(0)
    dlg.run(); pump()
    shot(dlg, '07_automatic_binding.png')

    # Test I in the GUI: inverter.gds, markers 1000/0 and 1001/0, illustrative GF180
    mw.load_layout(str(ROOT / 'Examples/inverter.gds'), 1)
    view2 = pya.LayoutView.current(); view2.zoom_fit(); pump()
    dlg.view = view2
    dlg.source.setText(dlg._source_text())
    dlg.set_inputs(technology=3, marker_a='1000/0', marker_b='1001/0', mesh_um=0.1, current_ma=0.0, overlay=1)
    dlg.run(); pump(1.0)
    shot(dlg, '08_inverter_gf180_illustrative.png')
    shot(mw, '09_inverter_overlay.png')
    dlg.export(str(EVID / 'demo_inverter_illustrative.json'))
except Exception:
    log.append(traceback.format_exc())
finally:
    (EVID / 'klayout_demo_log.json').write_text(json.dumps(dict(klayout=pya.Application.instance().version(), steps=log), indent=2))
    app.exit(0)
