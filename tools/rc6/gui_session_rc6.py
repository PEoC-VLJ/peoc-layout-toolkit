"""rc6 configuration hardening: short scripted KLayout session (NOT mouse-driven).
Run: PEOC_REPO=<repo> klayout_app -e -rm tools/rc6/gui_session_rc6.py
Output: docs/rc6_hardening/session/session.json (after every step). Works on copies in validation/rc6/session."""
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
OUT = ROOT / 'docs/rc6_hardening/session'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/rc6/session'
if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
app = pya.Application.instance(); mw = app.main_window()
SRC = ROOT / 'Examples/sa009/synthetic/two_metal_synthetic_layers.gds'
PROFILE_SYN = ROOT / 'Examples/sa009/synthetic_two_metal_profile.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = dict(layout=sha(SRC), profile=sha(PROFILE_SYN))
log = dict(schema='peoc.gui_session/2', milestone='rc6-config-hardening', mouse_driven=False, steps=[], errors=[])
_REAL_DIALOG = pya.QFileDialog


def pump(s=0.5):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def save():
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def step(n, title, fn):
    t = time.time()
    try:
        log['steps'].append(dict(n=n, title=title, ok=True, result=fn()))
    except Exception:
        log['steps'].append(dict(n=n, title=title, ok=False, error=traceback.format_exc())); log['errors'].append(f'step {n}')
    finally:
        pya.QFileDialog = _REAL_DIALOG
    log['steps'][-1]['wall_s'] = round(time.time() - t, 1)
    save()


def extract(d):
    d.tabs.setCurrentIndex(0); d.extract_btn.click(); pump(0.3); d.wait_for_job(600)
    t = time.time()
    while getattr(d, 'bn_job', None) is not None and time.time() - t < 300:
        pump(0.3)
    x = d.extraction
    return x['resistance']['R_eff_ohm'] if x and 'resistance' in x else None


def state(d):
    return dict(config=json.dumps(d.config_dict(), sort_keys=True), registry=sorted(u['digest'] for u in d.registry.user),
                selector=[s['key'] for s in d._tech_specs], selected=d._tech_spec()['key'])


def run():
    S = {}
    lay = WORK / SRC.name; shutil.copyfile(SRC, lay)
    mw.load_layout(str(lay), 0); pump(2.0); v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit(); pump(0.5)
    mw.menu().action('tools_menu.peoc_extractor').trigger(); pump(2.0)
    d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
             and w.windowTitle.startswith('Power-transistor resistance extractor'))

    def s1():
        p = WORK / 'user_profile.json'; shutil.copyfile(PROFILE_SYN, p)
        e = d.import_profile(str(p)); pump(0.3); S['key'] = f"user:{e['digest'][:12]}:nominal"
        keys = [s['key'] for s in d._tech_specs]; d.tech.setCurrentIndex(keys.index(S['key'])); pump(0.4)
        d.current.setValue(1.0); d.mesh.setValue(0.104); pump(0.3)
        S['R'] = extract(d)
        S['good'] = WORK / 'settings.json'; d.save_config(str(S['good']))
        S['cfg'] = json.loads(S['good'].read_text(encoding='utf8'))
        return dict(R=S['R'], profile=S['key'])
    step(1, 'Synthetic layout + user profile: baseline extraction and saved settings', s1)

    def refused(name, mutate):
        c = json.loads(json.dumps(S['cfg'])); mutate(c)
        fp = WORK / f'bad_{name}.json'; fp.write_bytes(json.dumps(c).encode('utf8'))
        before = state(d)
        try:
            r = d.load_config(str(fp)); exc = None
        except Exception as ex:
            r, exc = None, f'{type(ex).__name__}: {ex}'
        pump(0.3); after = state(d)
        return dict(returned=r, exception=exc, headline=d.headline.text[:140], details=d.output.toPlainText()[:400],
                    controls_unchanged=after['config'] == before['config'], registry_unchanged=after['registry'] == before['registry'],
                    selector_unchanged=after['selector'] == before['selector'] and after['selected'] == before['selected'])

    def s2():
        out = {k: refused(k, f) for k, f in (
            ('mesh_10e400', lambda c: c.update(mesh_um=10 ** 400)),
            ('current_minus_10e400', lambda c: c.update(current_ma=-10 ** 400)),
            ('segments_10e400', lambda c: c['mos'].update(segments=10 ** 400)),
            ('vmax_10e400', lambda c: c['fields'].update(vmax=10 ** 400)))}
        out['all_refused_cleanly'] = all(o['returned'] is None and o['exception'] is None and o['controls_unchanged'] for o in out.values())
        return out
    step(2, 'Huge JSON integers (10**400): refused with a problem list, no OverflowError, controls unchanged', s2)

    def s3():
        out = {k: refused(k, f) for k, f in (
            ('source_path_int', lambda c: c['source'].update(path=12)),
            ('source_path_list', lambda c: c['source'].update(path=['a', 'b'])),
            ('source_sha_bad', lambda c: c['source'].update(sha256='zz')),
            ('source_unsaved_text', lambda c: c['source'].update(unsaved_edits='yes')))}
        out['all_refused_cleanly'] = all(o['returned'] is None and o['exception'] is None and o['controls_unchanged'] for o in out.values())
        return out
    step(3, 'Malformed nested source metadata: refused before Path(...), controls unchanged', s3)

    def s4():
        p2 = WORK / 'user_profile_variant.json'
        raw = json.loads(PROFILE_SYN.read_text(encoding='utf8')); raw['conductors'][0]['sheet_resistance']['nominal'] *= 1.5
        raw['name'] = raw['name'] + ' (rc6 variant)'
        p2.write_bytes(json.dumps(raw, indent=1).encode('utf8'))
        from klayout_power_switch_extractor.profiles.registry import Registry
        dg2 = Registry().stage_file(str(p2))[0]['digest']
        prof = dict(S['cfg']['profile'], digest=dg2, value_set='nominal', path=str(p2))
        out = dict(variant_digest=dg2[:12], registered_before=dg2 in [u['digest'] for u in d.registry.user])
        out['unregistered_plus_invalid_mode'] = refused('staged_plus_bad_mode', lambda c: (c.update(profile=prof), c.update(mode='magic')))
        out['unregistered_plus_huge_mesh'] = refused('staged_plus_huge_mesh', lambda c: (c.update(profile=prof), c.update(mesh_um=10 ** 400)))
        out['registered_after_refusals'] = dg2 in [u['digest'] for u in d.registry.user]
        c = json.loads(json.dumps(S['cfg'])); c['profile'] = prof
        fp = WORK / 'staged_valid.json'; fp.write_bytes(json.dumps(c).encode('utf8'))
        r = d.load_config(str(fp)); pump(0.3)
        out['valid_staged'] = dict(returned=(r or '')[:140], registered=dg2 in [u['digest'] for u in d.registry.user],
                                   selected=d._tech_spec()['key'], expected=f'user:{dg2[:12]}:nominal')
        out['R_variant'] = extract(d)
        keys = [s['key'] for s in d._tech_specs]; d.tech.setCurrentIndex(keys.index(S['key'])); pump(0.4)
        return out
    step(4, 'Unregistered profile + another invalid field: refused, registry/selector/controls unchanged; valid file: registered only then', s4)

    def edit_in_dialog(written_name):
        """A fake modal save dialog that edits the geometry while it is open (as the user could), then returns a path."""
        target = WORK / written_name
        cv = pya.LayoutView.current().active_cellview(); ly = cv.layout(); top = cv.cell
        L, D = next(iter(d._stack.conductors.values())).gds.split('/')
        li = ly.layer(int(L), int(D)); bb = top.dbbox_per_layer(li); c = bb.center()

        class Fake:
            @staticmethod
            def getSaveFileName(*a):
                S['shape'] = top.shapes(li).insert(pya.DBox(c.x - 0.05, c.y - 0.05, c.x + 0.05, c.y + 0.05))
                return str(target)
        return Fake, target, (top, li)

    def undo_edit(where):
        top, li = where
        top.shapes(li).erase(S.pop('shape')); pump(0.8)

    def prep_fields():
        R = extract(d); f = d.fields; d.tabs.setCurrentIndex(1)
        f.mode.setCurrentIndex(next(i for i in range(f.mode.count) if 'heet current' in f.mode.itemText(i))); f.draw(); pump(0.4)
        return R, f

    def s5():
        out = {}
        for name, call in (('json', lambda f: d.export()), ('raw', lambda f: f.export_raw()), ('em', lambda f: f.export_em()),
                           ('image', lambda f: f.export_image())):
            R, f = prep_fields()
            Fake, target, where = edit_in_dialog(f'edited_during_dialog_{name}' + ('.png' if name == 'image' else '.json'))
            pya.QFileDialog = Fake
            try:
                r = call(f)
            finally:
                pya.QFileDialog = _REAL_DIALOG
            out[name] = dict(R_before=R, returned=r if isinstance(r, str) or r is None else str(r), written=target.is_file(),
                             result_cleared=d.extraction is None or f.fs is None, headline=d.headline.text[:140])
            undo_edit(where)
        out['all_refused_nothing_written'] = all(not o['written'] for o in out.values())
        return out
    step(5, 'Geometry edited while the modal save dialog is open: every export refused after the dialog, nothing written', s5)

    def s6():
        R, f = prep_fields()
        target = WORK / 'normal_dialog.json'

        class Fake:
            @staticmethod
            def getSaveFileName(*a):
                return str(target)
        pya.QFileDialog = Fake
        try:
            r = d.export()
        finally:
            pya.QFileDialog = _REAL_DIALOG
        return dict(R=R, returned=r, written=target.is_file(),
                    R_in_file=json.loads(target.read_text(encoding='utf8'))['resistance']['R_eff_ohm'] if target.is_file() else None)
    step(6, 'Control: dialog without an edit: export written', s6)


def finish():
    log['sources_unchanged'] = dict(layout=sha(SRC) == H0['layout'], profile=sha(PROFILE_SYN) == H0['profile'])
    save(); app.exit(0)


def main():
    try:
        run()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        finish()


_peoc_rc6_timer = pya.QTimer(); _peoc_rc6_timer.setSingleShot(True)
_peoc_rc6_timer.timeout = main; _peoc_rc6_timer.start(5000)
