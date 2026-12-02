"""SA-009 test F: one continuous KLayout session (scripted through the dialog's widgets; NOT mouse-driven).

Run:  klayout_app -e -rm tools/sa009/gui_session_sa009.py      (the user's normal KLayout, Tools entry, display scaling)
Steps: SG13G2 baseline -> GF180 profile on a GF180 fixture (fields, unavailable capabilities refused) -> invalid profile
import refused -> user profile import on an unrecognised layout -> geometry edit inside a bounding box -> cancel and
restart -> source switch with a wrong profile -> saved settings on another layout -> draw/clear/export -> close/reopen.
Output: docs/SA-009/session/session.json (written after every step) + PNG screenshots; faulthandler trace in
validation/sa009/session/faulthandler.txt. Fixtures are copied; originals are hash-checked at the end."""
import faulthandler
import hashlib
import json
import os
import shutil
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ.get('PEOC_REPO') or Path(__file__).resolve().parents[2])
OUT = ROOT / 'docs/SA-009/session'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa009/session'; WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
app = pya.Application.instance(); mw = app.main_window()
SRC = dict(sg13=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', gf=ROOT / 'Examples/sa009/gf180/series_m1_v1_m2.gds',
           syn=ROOT / 'Examples/sa009/synthetic/two_metal_synthetic_layers.gds')
PROFILE_SYN = ROOT / 'Examples/sa009/synthetic_two_metal_profile.json'
TEMPLATE = ROOT / 'klayout_power_switch_extractor/profiles/templates/passive_profile_template.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = {k: sha(p) for k, p in SRC.items()}
H0['profile_syn'] = sha(PROFILE_SYN)
log = dict(schema='peoc.gui_session/2', milestone='SA-009', mouse_driven=False, steps=[], errors=[])
REF = json.loads((ROOT / 'docs/SA-009/evidence/gf180_references.json').read_text(encoding='utf8'))


def pump(s=0.5):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def save():
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def step(n, title, fn):
    print(f'STEP {n} start', file=_FH, flush=True)
    t = time.time()
    try:
        res = fn(); log['steps'].append(dict(n=n, title=title, ok=True, wall_s=round(time.time() - t, 1), result=res))
    except Exception:
        log['steps'].append(dict(n=n, title=title, ok=False, error=traceback.format_exc())); log['errors'].append(f'step {n}')
    save()


def grab(name, w):
    pump(0.4); w.grab().save(str(OUT / name)); return name


def window_shot(name):
    pump(0.4); mw.grab().save(str(OUT / name)); return name


def copy(k):
    dst = WORK / SRC[k].name; shutil.copyfile(SRC[k], dst); return dst


def open_file(path, new_view=True):
    mw.load_layout(str(path), 1 if new_view else 0); pump(2.0)
    v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5); return v


def select_profile(d, key):
    keys = [s['key'] for s in d._tech_specs]
    d.tech.setCurrentIndex(keys.index(key)); pump(0.5)
    return d._tech_spec()['key']


def extract(d, timeout=600):
    d.tabs.setCurrentIndex(0)
    d.extract_btn.click(); pump(0.3)
    started = d.job is not None
    d.wait_for_job(timeout)
    t = time.time()
    while getattr(d, 'bn_job', None) is not None and time.time() - t < 300:
        pump(0.3)
    return dict(background=started, headline=d.headline.text[:160])


def k_mode(f):
    """Select the sheet-current |K| map (index 0 is 'Display off')."""
    i = next(i for i in range(f.mode.count) if 'heet current' in f.mode.itemText(i))
    f.mode.setCurrentIndex(i); return i


def R(d):
    x = d.extraction
    return x['resistance']['R_eff_ohm'] if x and 'resistance' in x else None


def run():
    S = {}
    open_file(copy('sg13'), new_view=False)
    S['layers0'] = [(lp.source_layer, lp.source_datatype, lp.visible, lp.dither_pattern, lp.width) for lp in _layers(pya.LayoutView.current())]
    mw.menu().action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))

    def s1():
        return dict(title=d.windowTitle, profiles=[d.tech.itemText(i) for i in range(d.tech.count)], selected=d._tech_spec()['key'],
                    capabilities=d.tech_note.text, shot=grab('01_dialog_profiles.png', d), window=window_shot('01_window.png'))
    step(1, 'Open SG13G2 example, tool from the Tools menu: profile list and capability summary', s1)

    def s2():
        d.example_btn.click(); pump(0.8)
        r = extract(d); r.update(R=R(d), digest=d.extraction['technology']['provenance'].get('profile_digest'), shot=grab('02_sg13g2_result.png', d))
        return r
    step(2, 'SG13G2 baseline in the GUI (background worker)', s2)

    def s3():
        open_file(copy('gf')); pump(1.0)
        key = select_profile(d, 'gf180mcu_1p6m_tm9k_mimB:nominal')
        d.current.setValue(1.0); d.mesh.setValue(0.052); d.layer_a.setCurrentIndex(0); d.layer_b.setCurrentIndex(0); pump(0.5)
        probs = d.check_inputs()
        r = extract(d)
        ref = next(x['R_ohm'] for x in REF['cases']['2_series_M1_V1_M2']['fem_levels'] if x['h_um'] == 0.052)
        fvm = REF['cases']['2_series_M1_V1_M2']['reference_R_ohm']
        r.update(profile=key, input_problems=probs, layout_check=d.layout_status.text, capabilities=d.tech_note.text, R=R(d),
                 R_headless_same_mesh=ref, identical_to_headless=R(d) == ref, rel_diff_to_independent_reference=(R(d) - fvm) / fvm,
                 em=(d.fields.em or {}).get('status'), shot=grab('03_gf180_result.png', d))
        return r
    step(3, 'Switch to GF180MCU: GF180 fixture, verified profile, background extraction', s3)

    def s4():
        f = d.fields; d.tabs.setCurrentIndex(1); pump(0.3)
        k_mode(f); f.draw(); pump(0.8)
        out = dict(k_legend=f.legend.text[:300], k_markers=len(f.markers), arrows=len(f.arrow_markers))
        out['k_image'] = f.export_image(str(OUT / '04_gf180_K.png'))
        modes = [f.mode.itemText(i) for i in range(f.mode.count)]
        em_i = next((i for i, m in enumerate(modes) if 'EM' in m), None)
        if em_i is not None:
            f.mode.setCurrentIndex(em_i); f.draw(); pump(0.5); out['em_legend'] = f.legend.text[:300]
            k_mode(f)
        out['d25'] = f.open_d25(str(WORK / 'd25_gf180'))
        d.tabs.setCurrentIndex(0); d.mode.setCurrentIndex(1); pump(0.5)
        out['mos_input_check'] = [p for p in d.check_inputs() if 'MOSFET mode is not available' in p]
        d.mode.setCurrentIndex(0); pump(0.3)
        d.tabs.setCurrentIndex(2); pump(0.3); d.optimiser.validate(); pump(0.5)
        out['optimiser'] = d.optimiser.valid.text[:200]
        out['shot'] = grab('04_gf180_unavailable.png', d); d.tabs.setCurrentIndex(0)
        return out
    step(4, 'GF180 fields drawn; EM, 2.5D, MOSFET and optimisation shown as not available', s4)

    def s5():
        before = d._tech_spec()['key']
        e = d.import_profile(str(TEMPLATE)); pump(0.5)
        return dict(returned=e, headline=d.headline.text[:200], details=d.output.toPlainText()[:600], selection_unchanged=d._tech_spec()['key'] == before,
                    shot=grab('05_invalid_profile_refused.png', d))
    step(5, 'Import an incomplete profile (template): refused with reasons, nothing changed', s5)

    def s6():
        p = WORK / 'my_two_metal_profile.json'; shutil.copyfile(PROFILE_SYN, p)
        e = d.import_profile(str(p)); pump(0.5)
        open_file(copy('syn')); pump(1.0)
        select_profile(d, f"user:{e['digest'][:12]}:nominal")
        d.current.setValue(1.0); d.mesh.setValue(0.104); d.layer_a.setCurrentIndex(0); d.layer_b.setCurrentIndex(0); pump(0.5)
        r = extract(d)
        r.update(imported=dict(name=e['name'], state=e['validation_state'], value_sets=e['value_sets']), R=R(d), recognised_example=d.example_label.isVisible(),
                 capabilities=d.tech_note.text, layout_check=d.layout_status.text)
        d.tabs.setCurrentIndex(1); k_mode(d.fields); d.fields.draw(); pump(0.6)
        r['fields_layers'] = [d.fields.layer.itemText(i) for i in range(d.fields.layer.count)]
        r['image'] = d.fields.export_image(str(OUT / '06_user_profile_K.png'))
        f = d.fields; jm = next(i for i in range(f.mode.count) if 'Volume current' in f.mode.itemText(i))
        f.mode.setCurrentIndex(jm); r['J_by_layer'] = {}
        for i in range(f.layer.count):
            f.layer.setCurrentIndex(i); r['J_by_layer'][f.layer.itemText(i)[:30]] = (f.draw() is not None, f.legend.text[:160]); pump(0.3)
        k_mode(f); f.layer.setCurrentIndex(0); f.draw(); pump(0.3)
        r['settings'] = d.save_config(str(WORK / 'synthetic_settings.json'))
        r['shot'] = grab('06_user_profile_result.png', d); r['window'] = window_shot('06_window_user_profile.png')
        d.tabs.setCurrentIndex(0)
        return r
    step(6, 'Import the user profile, analyse the unrecognised layout (no preset), fields, save settings', s6)

    def s7():
        v = pya.LayoutView.current(); cv = v.active_cellview(); ly = cv.layout(); top = cv.cell
        r0 = R(d)
        bb = top.dbbox_per_layer(ly.layer(211, 0)); c = bb.center()
        v.transaction('SA-009 edit inside the bounding box')
        top.shapes(ly.layer(211, 0)).insert(pya.DBox(c.x - 0.05, c.y - 0.05, c.x + 0.05, c.y + 0.05))
        v.commit(); pump(2.0)
        out = dict(R_before=r0, cleared=d.extraction is None, headline_after_edit=d.headline.text[:160])
        mw.cm_undo(); pump(1.0)
        out.update(extract(d)); out['R_after_undo_and_extract'] = R(d)
        d.tabs.setCurrentIndex(1); k_mode(d.fields); out['draw_after'] = d.fields.draw() is not None; pump(0.4); d.tabs.setCurrentIndex(0)
        out['shot'] = grab('07_after_edit_undo_extract.png', d)
        return out
    step(7, 'Geometry edit inside a bounding box invalidates; undo and Extract again', s7)

    def s8():
        d.tabs.setCurrentIndex(0); d.mesh.setValue(0.026); pump(0.3)
        d.extract_btn.click(); pump(0.3)
        running = d.job is not None
        d.cancel_btn.click(); pump(0.8)
        out = dict(running=running, cancel_headline=d.headline.text[:120], job_gone=d.job is None)
        out.update(extract(d)); out['R_restart'] = R(d)
        d.mesh.setValue(0.104); pump(0.2)
        return out
    step(8, 'Cancel a running job and restart it', s8)

    def s9():
        for i in range(mw.views()):
            if Path(mw.view(i).active_cellview().filename()).name == SRC['sg13'].name:
                mw.select_view(i); pump(1.5)
        out = dict(source=d.source.text[:80], cleared=d.extraction is None, profile_still=d._tech_spec()['key'],
                   layout_check_wrong_profile=d.layout_status.text[:300])
        out['wrong_profile_run'] = extract(d)
        select_profile(d, 'sg13g2:target'); d.example_btn.click(); pump(0.8)
        out['load_settings_other_layout'] = d.load_config(str(WORK / 'synthetic_settings.json')); pump(0.5)
        out['profile_after_load'] = d._tech_spec()['key']
        select_profile(d, 'sg13g2:target'); d.example_btn.click(); pump(0.8)
        out.update(extract(d)); out['R_sg13g2'] = R(d)
        out['shot'] = grab('09_source_switch.png', d)
        return out
    step(9, 'Switch source to the SG13G2 layout: wrong profile refused, settings warn, SG13G2 again', s9)

    def s10():
        f = d.fields; d.tabs.setCurrentIndex(1); k_mode(f); pump(0.3)
        before = S['layers0']                     # the user's display before any Draw (step 1), not the dimmed state of an earlier Draw
        f.draw(); pump(0.5); f.clear(restore=True); pump(0.4)
        after = [(lp.source_layer, lp.source_datatype, lp.visible, lp.dither_pattern, lp.width) for lp in _layers(d.view)]
        out = dict(restored=before == after, differences=[(a, b) for a, b in zip(before, after) if a != b][:5], export_after_clear=f.export_image(str(OUT / '10_export_after_clear.png')))
        d.tabs.setCurrentIndex(0)
        d.export(str(WORK / 'result_sg13g2.json')) if hasattr(d, 'export') else None
        out['json_written'] = (WORK / 'result_sg13g2.json').is_file()
        return out
    step(10, 'Draw / Clear restores the layout display; export image and JSON', s10)

    def s11():
        while mw.views() > 0:
            mw.close_current_view(); pump(0.4)
        pump(1.5)
        out = dict(no_layout=d.headline.text[:100], cleared=d.extraction is None)
        open_file(copy('gf'), new_view=False); pump(1.0)
        out.update(reopened=d.source.text[:80], profile=d._tech_spec()['key'], shot=grab('11_reopen.png', d))
        return out
    step(11, 'Close all layouts and reopen', s11)


def _layers(view):
    out = []; it = view.begin_layers()
    while not it.at_end():
        out.append(it.current()); it.next()
    return out


def finish():
    log['sources_unchanged'] = {k: (sha(p) == H0[k]) for k, p in SRC.items()}
    log['sources_unchanged']['profile_syn'] = sha(PROFILE_SYN) == H0['profile_syn']
    save()
    app.exit(0)


def main():
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        finish()


_peoc_s9_timer = pya.QTimer(); _peoc_s9_timer.setSingleShot(True)
_peoc_s9_timer.timeout = main; _peoc_s9_timer.start(5000)
