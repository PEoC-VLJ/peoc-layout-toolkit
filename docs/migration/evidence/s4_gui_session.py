"""Migration S4: native KLayout GUI extraction + field analysis on the two reference examples (scripted, not mouse driven).

    set PEOC_REPO= (unset in the process, so the installed macro must resolve the repository from the registry)
    "%APPDATA%/KLayout/klayout_app.exe" -e -t -rm docs/migration/evidence/s4_gui_session.py

Uses the user's normal KLayout home (installed autorun macro + Tools menu entry); -t: the configuration is not written on
exit. Layouts are opened from copies in PEOC_S4_OUT (default C:/Users/jduro/peoc_work/migration/s4); the originals are
hashed before and after. Writes session.json and screenshots to PEOC_S4_OUT only.
S1 configuration: SG13G2 target, A 9000/0 Metal2, B 9001/0 Metal1, h 0.1 um, 10 mA.
S2 configuration: MOSFET mode, gate marker 9002/0, body marker 9003/0, h 0.3 um, width segments 4, VDS 0.05 V, VGS 1.0 V, VBS 0.
"""
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

import pya

app = pya.Application.instance(); mw = app.main_window()
OUT = Path(os.environ.get('PEOC_S4_OUT', 'C:/Users/jduro/peoc_work/migration/s4')); OUT.mkdir(parents=True, exist_ok=True)
log = dict(schema='peoc.migration.s4/1', mouse_driven=False, klayout=app.version(), python=sys.version.split()[0],
           process_env_PEOC_REPO=os.environ.get('PEOC_REPO'), klayout_home=os.environ.get('KLAYOUT_HOME'), steps=[], errors=[])
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
REF = dict(passive=8.171074335544676, nmos=181.64727795917787)
TOL = 1e-5


def pump(s=0.6):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def save():
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def step(title, fn):
    t = time.time()
    try:
        res = fn(); log['steps'].append(dict(title=title, ok=True, wall_s=round(time.time() - t, 2), result=res))
    except Exception:
        log['steps'].append(dict(title=title, ok=False, error=traceback.format_exc())); log['errors'].append(traceback.format_exc())
    save()


def extract(d, timeout=900):
    t0 = time.time(); d.extract_btn.click(); pump(0.3)
    started = d.job is not None
    while d.job is not None and time.time() - t0 < timeout:
        pump(0.5)
    return dict(background_worker=started, wall_s=round(time.time() - t0, 2), headline=d.headline.text)


def fields(d, tag):
    d.tabs.setCurrentIndex(1); pump(0.4)
    fp = d.fields
    out = dict(field_id=getattr(fp.fs, 'field_id', None), layers=[fp.layer.itemText(i) for i in range(fp.layer.count)], draws={})
    for label in ('Electric potential [V]', 'Sheet current density |K| [mA/\u00b5m]'):
        fp.mode.setCurrentIndex([fp.mode.itemText(i) for i in range(fp.mode.count)].index(label))
        for li in range(fp.layer.count):
            fp.layer.setCurrentIndex(li); fp.draw(); pump(0.8)
            key = f'{label} | {fp.layer.currentText}'
            n = f'{tag}_field_{len(out["draws"]):02d}.png'
            img = fp.export_image(str(OUT / n))
            out['draws'][key] = dict(legend=fp.legend.text, image=img)
    mw.grab().save(str(OUT / f'{tag}_window_fields.png')); out['window'] = f'{tag}_window_fields.png'
    d.tabs.setCurrentIndex(0); pump(0.3)
    return out


def run():
    src = dict(passive=Path(REPO) / 'Examples/sa002_demo/drain_bus_probes.gds', nmos=Path(REPO) / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds')
    log['sources_sha256_before'] = {k: sha(p) for k, p in src.items()}
    cp = {k: OUT / p.name for k, p in src.items()}
    for k in src:
        shutil.copyfile(src[k], cp[k])
    mw.load_layout(str(cp['passive']), 0); pump(2.0)
    pya.LayoutView.current().zoom_fit()
    act = mw.menu().action('tools_menu.peoc_extractor')
    log['menu_entry'] = dict(present=act is not None, title=act.title if act else None)
    act.trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))
    mods = {n: getattr(sys.modules.get(n), '__file__', None) for n in (
        'klayout_power_switch_extractor', 'klayout_power_switch_extractor.ui.probe_tool',
        'klayout_power_switch_extractor.ui.extraction_job', 'klayout_power_switch_extractor.ui.field_panel',
        'klayout_power_switch_extractor.resistance.probe_extraction')}
    log['dialog'] = dict(title=d.windowTitle, technology=d.tech.currentText, module_files=mods,
                         all_from_clone=all(v and Path(v).resolve().as_posix().lower().startswith(REPO.lower()) for v in mods.values()))
    d.move(900, 40); pump(0.5)

    def passive():
        d.mode.setCurrentIndex(0); d._mode_changed()
        d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=10.0)
        d.grab().save(str(OUT / 's1_dialog_configured.png'))
        r = extract(d)
        R = d.extraction['resistance']['R_eff_ohm']
        r.update(technology=d.tech.currentText, R_eff_ohm=R, R_ref_ohm=REF['passive'], relative_difference=abs(R - REF['passive']) / REF['passive'],
                 status=d.extraction.get('status'), layout_note=d.extraction.get('layout'))
        r['verdict'] = 'PASS' if r['relative_difference'] <= TOL else 'FAIL'
        d.grab().save(str(OUT / 's1_dialog_result.png')); mw.grab().save(str(OUT / 's1_window_result.png'))
        r['details_text'] = d.output.toPlainText()[:3000]
        r['fields'] = fields(d, 's1')
        return r
    step('S4-passive: drain_bus_probes extraction (background worker) + field analysis', passive)

    def mosfet():
        mw.load_layout(str(cp['nmos']), 1); pump(2.0); pya.LayoutView.current().zoom_fit(); pump(1.0)
        d.set_mos_inputs(gate=(0, '9002/0'), body=(0, '9003/0'), vds=0.05, vgs=1.0, vbs=0.0, temperature=27.0, corner='mos_tt', segments=4)
        d.tech.setCurrentIndex(0); d._fill_layers(); d.layer_a.setCurrentIndex(0); d.layer_b.setCurrentIndex(0)
        d.marker_a.setText('9000/0'); d.marker_b.setText('9001/0'); d.mesh.setValue(0.3)
        d.grab().save(str(OUT / 's2_dialog_configured.png'))
        r = extract(d)
        pt = d.extraction['point']; R = pt['R_DS_on_ohm']
        r.update(technology=d.tech.currentText, R_DS_on_ohm=R, R_ref_ohm=REF['nmos'], relative_difference=abs(R - REF['nmos']) / REF['nmos'],
                 status=pt.get('status'), bias=pt.get('bias'), segments=d.segments.value, mesh_um=d.mesh.value)
        r['verdict'] = 'PASS' if r['relative_difference'] <= TOL else 'FAIL'
        d.grab().save(str(OUT / 's2_dialog_result.png')); mw.grab().save(str(OUT / 's2_window_result.png'))
        r['details_text'] = d.output.toPlainText()[:3000]
        r['fields'] = fields(d, 's2')
        return r
    step('S4-MOSFET: NMOS_NG1_W5_L013 extraction (background worker, LVS + PSP) + field analysis', mosfet)
    log['sources_sha256_after'] = {k: sha(p) for k, p in src.items()}
    log['sources_unchanged'] = log['sources_sha256_after'] == log['sources_sha256_before']


def resolve_repo():
    """Same order as the installed macro: process PEOC_REPO, then the registry user variable."""
    v = os.environ.get('PEOC_REPO')
    if v:
        return v, 'process'
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
        return winreg.QueryValueEx(k, 'PEOC_REPO')[0], 'registry'


REPO, REPO_SRC = resolve_repo(); REPO = Path(REPO).resolve().as_posix()
log['repo_resolution'] = dict(repo=REPO, source=REPO_SRC)


def main():
    t = time.time()
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        log['session_wall_s'] = round(time.time() - t, 1); save()
        _peoc_exit_timer.start(500)


_peoc_s4_timer = pya.QTimer(); _peoc_s4_timer.setSingleShot(True); _peoc_s4_timer.timeout = main; _peoc_s4_timer.start(6000)
_peoc_exit_timer = pya.QTimer(); _peoc_exit_timer.setSingleShot(True); _peoc_exit_timer.timeout = lambda: app.exit(0)
