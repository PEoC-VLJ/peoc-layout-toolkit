"""SA-009-C1 GUI session: the corrected refusal, export and configuration paths in one KLayout session.
Scripted through the dialog's widgets; NOT mouse-driven. Run: klayout_app -e -rm tools/sa009_c1/gui_session_c1.py
Output: docs/SA-009/corrections_c1/session/session.json (after every step) + screenshots."""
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
OUT = ROOT / 'docs/SA-009/corrections_c1/session'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa009_c1/session'; WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
app = pya.Application.instance(); mw = app.main_window()
SRC = dict(sg13=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', gf=ROOT / 'Examples/sa009/gf180/series_m1_v1_m2.gds',
           syn=ROOT / 'Examples/sa009/synthetic/two_metal_synthetic_layers.gds')
PROFILE_SYN = ROOT / 'Examples/sa009/synthetic_two_metal_profile.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = {k: sha(p) for k, p in SRC.items()}; H0['profile'] = sha(PROFILE_SYN)
log = dict(schema='peoc.gui_session/2', milestone='SA-009-C1', mouse_driven=False, steps=[], errors=[])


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
        log['steps'].append(dict(n=n, title=title, ok=True, wall_s=round(time.time() - t, 1), result=fn()))
    except Exception:
        log['steps'].append(dict(n=n, title=title, ok=False, error=traceback.format_exc())); log['errors'].append(f'step {n}')
    log['steps'][-1]['wall_s'] = round(time.time() - t, 1)
    save()


def grab(name, w):
    pump(0.3); w.grab().save(str(OUT / name)); return name


def copy(k):
    dst = WORK / SRC[k].name; shutil.copyfile(SRC[k], dst); return dst


def open_file(path, new_view=True):
    mw.load_layout(str(path), 1 if new_view else 0); pump(2.0)
    v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5); return v


def select(d, key):
    keys = [s['key'] for s in d._tech_specs]
    d.tech.setCurrentIndex(keys.index(key)); pump(0.4)
    return d._tech_spec()['key']


def k_mode(f):
    f.mode.setCurrentIndex(next(i for i in range(f.mode.count) if 'heet current' in f.mode.itemText(i)))


def extract(d):
    d.tabs.setCurrentIndex(0); d.extract_btn.click(); pump(0.3); d.wait_for_job(600)
    t = time.time()
    while getattr(d, 'bn_job', None) is not None and time.time() - t < 300:
        pump(0.3)
    x = d.extraction
    return x['resistance']['R_eff_ohm'] if x and 'resistance' in x else None


def view_of(name):
    for i in range(mw.views()):
        if Path(mw.view(i).active_cellview().filename()).name == name:
            return i
    return None


def run():
    S = {}
    open_file(copy('sg13'), new_view=False)
    mw.menu().action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))

    def s1():
        d.example_btn.click(); pump(0.6)
        return dict(R=extract(d), em_text_sg13g2=[l for l in d.output.toPlainText().splitlines() if 'EM SCREENING' in l][:1],
                    shot=grab('01_sg13g2.png', d))
    step(1, 'SG13G2 baseline; EM text with the SG13G2 reference conditions', s1)

    def s2():
        p = WORK / 'user_profile.json'; shutil.copyfile(PROFILE_SYN, p); S['p'] = p
        e = d.import_profile(str(p)); pump(0.3); S['user_key'] = f"user:{e['digest'][:12]}:nominal"
        select(d, 'sg13g2:target')
        raw = json.loads(p.read_text(encoding='utf8')); raw['conductors'][0]['sheet_resistance']['nominal'] = 0.5
        p.write_text(json.dumps(raw), encoding='utf8')                       # file changes after import
        keys = [s['key'] for s in d._tech_specs]
        d.tech.setCurrentIndex(keys.index(S['user_key'])); pump(0.5)          # re-select the changed profile
        out = dict(headline=d.headline.text[:200], selection_after=d._tech_spec()['key'], stack=d._stack.profile_id if d._stack else None)
        out['kept_previous_valid'] = out['selection_after'] == 'sg13g2:target' and out['stack'] == 'ihp_sg13g2_spec_rev1p2'
        # no previous valid selection: the dialog must block instead of substituting a technology
        d._good_key = None
        d.tech.setCurrentIndex(keys.index(S['user_key'])); pump(0.5)
        out['no_previous_valid'] = dict(stack=None if d._stack is None else d._stack.profile_id, problems=d.check_inputs()[:1],
                                        headline=d.headline.text[:160])
        d.extract_btn.click(); pump(0.5)
        out['extract_blocked'] = d.job is None and d.extraction is None
        shutil.copyfile(PROFILE_SYN, p)                                     # restore the original content (same digest)
        select(d, 'sg13g2:target'); out['restored_selection'] = d._tech_spec()['key']
        out['shot'] = grab('02_profile_refused_no_fallback.png', d)
        return out
    step(2, 'Changed profile file on re-selection: refused, previous selection kept; no previous: Extract blocked (no fallback)', s2)

    def s3():
        open_file(copy('syn')); pump(0.8)
        select(d, S['user_key']); d.current.setValue(1.0); d.mesh.setValue(0.104); pump(0.3)
        raw = json.loads(S['p'].read_text(encoding='utf8')); raw['conductors'][0]['sheet_resistance']['nominal'] = 0.5
        S['p'].write_text(json.dumps(raw), encoding='utf8')              # changed AFTER selection, BEFORE Extract
        d.extract_btn.click(); pump(0.5)
        out = dict(launch_headline=d.headline.text[:200], launched=d.job is not None)
        if d.job is not None:
            d.wait_for_job(600)
        shutil.copyfile(PROFILE_SYN, S['p'])
        out['R_after_restore'] = extract(d)
        return out
    step(3, 'Profile file changed between selection and Extract: worker launch refused (digest); restored: extraction OK', s3)

    def s4():
        v = pya.LayoutView.current(); cv = v.active_cellview(); ly = cv.layout(); top = cv.cell
        bb = top.dbbox_per_layer(ly.layer(211, 0)); c = bb.center()
        top.shapes(ly.layer(211, 0)).insert(pya.DBox(c.x - 0.05, c.y - 0.05, c.x + 0.05, c.y + 0.05))   # edit, NO event processing
        msg = d.export(str(WORK / 'between_ticks.json'))
        out = dict(export_returned=msg, file_written=(WORK / 'between_ticks.json').is_file(), cleared=d.extraction is None,
                   headline=d.headline.text[:160])
        mw.cm_undo(); pump(0.8)
        out['R_after_undo'] = extract(d)
        return out
    step(4, 'Edit between watcher ticks, then export at once: refused, result cleared; undo + Extract', s4)

    def s5():
        d._extract_snap = None                                             # simulate a missing snapshot
        out = dict(export_with_missing_snapshot=d.export(str(WORK / 'nosnap.json')), written=(WORK / 'nosnap.json').is_file())
        real = d._geometry_snapshot
        d._geometry_snapshot = lambda: None                                 # simulate an unreadable geometry at launch
        d.extract_btn.click(); pump(0.4)
        out['launch_without_snapshot'] = dict(headline=d.headline.text[:160], launched=d.job is not None)
        d._geometry_snapshot = real
        out['R_again'] = extract(d)
        return out
    step(5, 'Missing snapshot: export refused; launch without a readable snapshot refused (fail closed)', s5)

    def s6():
        f = d.fields; d.tabs.setCurrentIndex(1); k_mode(f); f.draw(); pump(0.4)
        d.mesh.setValue(0.052)                                             # settings change with the overlay drawn, no Extract
        out = dict(image_with_changed_settings=f.export_image(str(WORK / 'stale.png')), image_written=(WORK / 'stale.png').is_file())
        d.mesh.setValue(0.104); pump(0.2)
        out['R_reextract'] = extract(d)
        d.tabs.setCurrentIndex(1); k_mode(f); f.draw(); pump(0.4)
        out['normal_exports'] = dict(json=d.export(str(WORK / 'normal.json')), image=f.export_image(str(OUT / '06_normal_export.png'))[:60],
                                     raw=f.export_raw(str(WORK / 'normal_raw.json'))[:60], em=f.export_em(str(WORK / 'normal_em.json'))[:60])
        out['em_file_status'] = json.loads((WORK / 'normal_em.json').read_text(encoding='utf8'))['em_screening']['status']
        return out
    step(6, 'Overlay drawn + changed settings: image export refused; re-extract: all exports work', s6)

    def s7():
        select(d, 'gf180mcu_1p6m_tm9k_mimB:nominal')                       # profile switch, export immediately
        out = dict(export_after_profile_switch=d.export(str(WORK / 'after_profile.json')))
        select(d, S['user_key']); out['R'] = extract(d)
        mw.select_view(view_of(SRC['sg13'].name))                         # source switch, export with NO event processing
        out['export_after_source_switch'] = d.export(str(WORK / 'after_source.json'))
        pump(1.0)
        return out
    step(7, 'Profile switch and source switch followed by an immediate export: refused', s7)

    def s8():
        mw.select_view(view_of(SRC['syn'].name)); pump(1.0)
        select(d, S['user_key']); d.current.setValue(1.0); d.mesh.setValue(0.104); pump(0.3)
        extract(d); f = d.fields; d.tabs.setCurrentIndex(1); k_mode(f)
        up = next(i for i in range(f.layer.count) if '213/0' in f.layer.itemText(i)); f.layer.setCurrentIndex(up); f.draw(); pump(0.3)
        good = WORK / 'settings.json'; d.save_config(str(good)); cfg = json.loads(good.read_text(encoding='utf8'))
        before = json.dumps(d.config_dict(), sort_keys=True)
        bad = {}
        for name, change in (('mesh_out_of_range', lambda c: c.update(mesh_um=99.0)), ('unknown_mode', lambda c: c.update(mode='magic')),
                             ('bad_marker', lambda c: c['markers'].update(a='abc')), ('em_mode_not_available', lambda c: c['fields'].update(mode=6)),
                             ('nested_not_object', lambda c: c.update(mos=[1, 2])), ('marker_is_process_layer', lambda c: c['markers'].update(a='0211/0'))):
            c = json.loads(json.dumps(cfg)); change(c); fp = WORK / f'bad_{name}.json'; fp.write_text(json.dumps(c), encoding='utf8')
            r = d.load_config(str(fp)); pump(0.2)
            bad[name] = dict(returned=r, headline=d.headline.text[:120], unchanged=json.dumps(d.config_dict(), sort_keys=True) == before)
        f.layer.setCurrentIndex(0); pump(0.2)
        ok = d.load_config(str(good)); pump(0.3)
        R = extract(d); d.tabs.setCurrentIndex(1)
        out = dict(bad=bad, all_refused_atomically=all(b['returned'] is None and b['unchanged'] for b in bad.values()),
                   good=ok, R=R, layer_after_extract=f.layer.currentText[:40], layer_restored='213/0' in f.layer.currentText)
        out['shot'] = grab('08_config_round_trip.png', d)
        return out
    step(8, 'Settings: six malformed files refused atomically; valid round trip restores the field layer after Extract', s8)

    def s9():
        open_file(copy('gf')); pump(0.8)
        select(d, 'gf180mcu_1p6m_tm9k_mimB:nominal'); d.current.setValue(1.0); d.mesh.setValue(0.104); d.layer_a.setCurrentIndex(0); d.layer_b.setCurrentIndex(0)
        R = extract(d); txt = d.output.toPlainText()
        em_lines = [l for l in txt.splitlines() if 'EM SCREENING' in l]
        return dict(R=R, em_lines=em_lines, no_sg13g2_conditions='105' not in ' '.join(em_lines) and '11 years' not in txt,
                    shot=grab('09_gf180_em_not_available.png', d))
    step(9, 'GF180 details: EM NOT_AVAILABLE without borrowed SG13G2 conditions', s9)

    def s10():
        while mw.views() > 0:
            mw.close_current_view(); pump(0.3)
        pump(1.0)
        out = dict(no_layout=d.headline.text[:80], export_none=d.export(str(WORK / 'none.json')))
        open_file(copy('sg13'), new_view=False); pump(0.8)
        out['reopened'] = d.source.text[:60]
        return out
    step(10, 'Close all layouts (export refused), reopen', s10)


def finish():
    log['sources_unchanged'] = {k: sha(p) == H0[k] for k, p in SRC.items()}
    log['sources_unchanged']['profile'] = sha(PROFILE_SYN) == H0['profile']
    save(); app.exit(0)


def main():
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        finish()


_peoc_c1_timer = pya.QTimer(); _peoc_c1_timer.setSingleShot(True)
_peoc_c1_timer.timeout = main; _peoc_c1_timer.start(5000)
