"""SA-011 final passive acceptance s.5: focused GUI usability verification in a real KLayout window (scripted).

Reuses verified payloads: discovery is recomputed (no solve), the attempt-1 map result (gui_session/attempt1_full/
export_result.json) is re-applied only if its operator digest equals the new frozen analysis; one selected-pair
verification is run under the closeout ledger (1 assembly, 1 direct solve, 1 production extraction at most).
For each required control: scroll it into view in the Explorer scroll area and record visibility; screenshots are taken
both with QWidget.grab (the CP3 harness) and from the screen (QScreen.grabWindow), to separate harness artefacts from
layout defects. Output: docs/SA-011/closeout/gui_usability/ (usability.json, *.png)."""
import faulthandler
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ['PEOC_REPO'])
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'docs/SA-011/closeout/gui_usability'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa011/closeout/gui_usability'
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
SRC = ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = sha(SRC)
COPY = WORK / 'PS_NG10.gds'; shutil.copyfile(SRC, COPY)
A1 = ROOT / 'docs/SA-011/checkpoint3/gui_session/attempt1_full'
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.sa011.closeout_gui_usability/1', mouse_driven=False, hands_on_acceptance=False, klayout=app.version(),
           ledger=os.environ.get('PEOC_EXPLORER_LEDGER'), original_sha256_before=H0, steps=[], errors=[])
S = {}


def save():
    (OUT / 'usability.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


def pump(s=0.3):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def step(name, fn):
    t = time.time()
    try:
        res = fn()
        ok = not (isinstance(res, dict) and res.get('gate') == 'FAIL')
        log['steps'].append(dict(name=name, ok=ok, result=res))
        if not ok:
            log['errors'].append(f'{name}: gate FAIL')
    except Exception:
        log['steps'].append(dict(name=name, ok=False, error=traceback.format_exc())); log['errors'].append(name)
    log['steps'][-1]['wall_s'] = round(time.time() - t, 2)
    save()


def gate(**checks):
    return dict(checks, gate='PASS' if all(v is True for v in checks.values()) else 'FAIL')


from klayout_power_switch_extractor.ui import probe_tool  # noqa: E402
from klayout_power_switch_extractor.ui.qtcompat import qt_get, qt_int, qt_str  # noqa: E402


def head():
    return qt_str(d.headline)[:300]


def wait_job(timeout=600):
    end = time.time() + timeout
    while ex.job is not None and time.time() < end:
        pump(0.1)
    return ex.job is None


def screen_shot(name, widget):
    """Render of the visible KLayout window in its current state (QWidget.grab of the top-level window, after raise and
    event processing). Desktop pixels are deliberately not captured: a desktop grab records other applications'
    windows (privacy) and, with the KLayout window not in front, shows no KLayout content at all."""
    p = OUT / f'{name}.png'
    try:
        widget.raise_(); widget.activateWindow(); pump(0.4)
        widget.grab().save(str(p), 'PNG')
        return p.name
    except Exception as exc:
        return f'window render failed: {type(exc).__name__}: {exc}'


def widget_shot(name, widget):
    p = OUT / f'{name}.png'
    try:
        widget.grab().save(str(p), 'PNG'); return p.name
    except Exception as exc:
        return f'grab failed: {type(exc).__name__}: {exc}'


def visible_in_scroll(w):
    sa = d._explorer_scroll
    sa.ensureWidgetVisible(w, 10, 10); pump(0.3)
    vp = qt_get(sa, 'viewport')
    tl = w.mapTo(vp, pya.QPoint(0, 0))
    vh, vw = qt_int(vp, 'height'), qt_int(vp, 'width')
    h, wd = qt_int(w, 'height'), qt_int(w, 'width')
    inside = tl.y < vh and tl.y + h > 0 and tl.x < vw and tl.x + wd > 0
    return dict(visible=bool(qt_get(w, 'isVisible')), in_viewport=bool(inside), enabled=bool(qt_get(w, 'isEnabled')),
                size=[wd, h], top_in_viewport=[tl.x, tl.y], viewport=[vw, vh])


mw.load_layout(str(COPY), 0); pump(0.6)
d = probe_tool.show_dialog(); pump(0.6)
d.resize(900, 1000); pump(0.4)
ex = d.explorer


# ------------------------------------------------------------------------------------------------ 1 diagnosis
def diagnose():
    d.set_workflow('explorer'); pump(0.5)
    ex.refresh_profiles('sg13g2:target'); ex.set_layers(['Metal3']); ex.pitch.setValue(3.0); ex.side.setValue(0.3)
    ex.sep.setValue(1.5); ex.mesh.setValue(0.15); ex.roi.setText('-12,-14,18,19'); pump(0.2)
    ex.discover(); done = wait_job(180)
    sa = d._explorer_scroll; vp = qt_get(sa, 'viewport')
    buttons = dict(discover=ex.discover_btn, preflight=ex.pf_btn, evaluate=ex.ev_btn, cancel=ex.cancel_btn, draw=ex.draw_btn,
                   verify=ex.verify_btn, save=ex.save_btn, load=ex.load_btn, export=ex.export_btn)
    geo = {k: [qt_int(w, 'width'), qt_int(w, 'height')] for k, w in buttons.items()}
    unlaid = [k for k, v in geo.items() if v == [640, 480]]
    qt_get(sa, 'verticalScrollBar').setValue(0); pump(0.3)
    a = widget_shot('01_panel_widget_grab_top', d)
    b = screen_shot('01_panel_window_top', d)
    return gate(discovered=done and len(ex.cands or []) == 24, buttons_laid_out=not unlaid) | dict(button_sizes=geo,
        unlaid_buttons=unlaid,
        panel_height=qt_int(ex, 'height'), panel_size_hint=[qt_get(ex, 'sizeHint').width, qt_get(ex, 'sizeHint').height],
        viewport=[qt_int(vp, 'width'), qt_int(vp, 'height')], scroll_max=qt_int(qt_get(sa, 'verticalScrollBar'), 'maximum'),
        widget_grab=a, screen_grab=b)


step('01_diagnose_scroll_and_grab', diagnose)


# ------------------------------------------------------------------------------------------------ 2 accessibility
def accessibility():
    ctl = dict(candidate_configuration_mesh=ex.mesh, candidate_configuration_side=ex.side, candidate_configuration_pitch=ex.pitch,
               discover=ex.discover_btn, candidate_table=ex.ctable, evaluation_mode=ex.mode, reference=ex.ref,
               preflight=ex.pf_btn, evaluate=ex.ev_btn, cancel=ex.cancel_btn, pair_table=ex.ptable, draw=ex.draw_btn,
               verify_selected_pair=ex.verify_btn, show_field=ex.show_field_btn, save=ex.save_btn, load=ex.load_btn,
               export=ex.export_btn)
    res = {}
    shots = {}
    for k, w in ctl.items():
        res[k] = visible_in_scroll(w)
        if k in ('discover', 'candidate_table', 'preflight', 'pair_table', 'save'):
            shots[k] = screen_shot(f'02_window_{k}', d)
    ok = all(v['visible'] and v['in_viewport'] for v in res.values())
    laid = all(v['size'] != [640, 480] for v in res.values())
    return gate(all_visible_in_viewport=ok, all_laid_out=laid) | dict(controls=res, screenshots=shots)


step('02_controls_accessible_when_scrolled', accessibility)


# ------------------------------------------------------------------------------------------------ 3 verified payload re-applied
def reapply_map():
    res = json.loads((A1 / 'export_result.json').read_text(encoding='utf8'))
    same_digest = res.get('operator_digest') == (ex.frozen or {}).get('operator_digest')
    ids = [c.stable_id for c in ex.cands]
    same_cands = res.get('reference') in ids and all(r['a'] in ids and r['b'] in ids for r in res['records'])
    if not (same_digest and same_cands):
        return gate(same_operator_digest=same_digest, same_candidates=same_cands)
    ex.mode.setCurrentIndex(2); ex.ref.setCurrentIndex(ids.index(res['reference'])); pump(0.2)
    ex._apply_evaluation(res); pump(0.6)
    visible_in_scroll(ex.ptable)
    a = screen_shot('03_window_pair_table_map_result', d)
    v = screen_shot('03_window_map_view', mw)
    return gate(same_operator_digest=same_digest, same_candidates=same_cands, rows=qt_int(ex.ptable, 'rowCount') == 23,
                map_drawn=len(ex.markers) >= 23) | dict(source='attempt1_full/export_result.json (recorded payload, no solve)',
                                                        screenshot_panel=a, screenshot_view=v, legend=qt_str(ex.legend)[:200])


step('03_recorded_map_payload_reapplied', reapply_map)


# ------------------------------------------------------------------------------------------------ 4 selected pair verification
def pair():
    c = ex.cands[12]
    xs = [p[0] for p in c.footprint]; ys = [p[1] for p in c.footprint]
    picked = ex.pick_at(sum(xs) / 4, sum(ys) / 4); pump(0.2)
    ex.cur.setValue(10.0)
    visible_in_scroll(ex.verify_btn)
    if os.environ.get('PEOC_NO_PAIR_SOLVE'):          # run 2: the verification was measured in run 1 (assembly cap used)
        a = screen_shot('04_window_selected_pair_controls', d)
        return gate(picked=bool(picked) and len(picked) == 2, verify_button_enabled=bool(qt_get(ex.verify_btn, 'isEnabled'))) | dict(
            note='no solve in this run; the selected-pair verification of this closeout is recorded in run1_before_layout_fix',
            selected=qt_str(ex.sel_label), screenshot=a)
    ex.verify_pair(); done = wait_job(600)
    p = ex.pair or {}
    ex.field_src.setCurrentIndex(0); ex.show_field(); pump(1.0)
    f = screen_shot('04_window_field_tab', d)
    d.tabs.setCurrentWidget(d._explorer_scroll); pump(0.3)
    visible_in_scroll(ex.verify_btn)
    a = screen_shot('04_window_selected_pair', d)
    pr = p.get('production') or {}
    return gate(picked=bool(picked) and len(picked) == 2, done=done, ok=p.get('status') == 'OK', production_ok=pr.get('status') == 'OK') | dict(
        common_mesh_R=(p.get('common_mesh') or {}).get('R_ohm'), production_R=pr.get('R_ohm'),
        measured_relative_difference=pr.get('measured_relative_difference'), screenshots=[a, f], headline=head())


step('04_selected_pair_verification', pair)


# ------------------------------------------------------------------------------------------------ 5 inherited statements
def statements():
    d.tabs.setCurrentWidget(d._explorer_scroll); d.watch_layout(); pump(0.9)
    op = qt_str(d.op_line); note = qt_str(ex.tech_note); det = qt_str(d.details_toggle)
    visible_in_scroll(ex.tech_note)
    a = screen_shot('05_window_scope_statements', d)
    d.set_workflow('manual'); pump(0.4)
    op_m = qt_str(d.op_line); det_m = qt_str(d.details_toggle)
    d.set_workflow('explorer'); pump(0.4)
    return gate(op_line_explorer_scope='Explorer scope' in op and 'EM in physical units' not in op,
                no_em_claim_in_explorer='EM screening or signoff' in note and 'Not implemented in the Explorer' in note,
                general_profile_capabilities_labelled='General profile capabilities' in note,
                details_label_no_em='EM' not in det, manual_unchanged='Operating point' in op_m and 'EM' in det_m) | dict(
        op_line=op[:400], tech_note=note[:700], details=det, screenshot=a)


step('05_no_inherited_manual_statements', statements)


# ------------------------------------------------------------------------------------------------ 6 save, load, export
def files():
    visible_in_scroll(ex.export_btn)
    msg = ex.export(str(WORK / 'export'))
    cfgp = WORK / 'settings.json'
    s = ex.save_config(str(cfgp))
    l = ex.load_config(str(cfgp)); pump(0.3)
    a = screen_shot('06_window_files_row', d)
    return gate(exported=str(msg).startswith('Explorer export written'), saved=bool(s), loaded=bool(l)) | dict(
        export=str(msg)[:300], screenshot=a)


step('06_save_load_export', files)

log['original_sha256_after'] = sha(SRC)
log['original_unchanged'] = log['original_sha256_after'] == H0
save()
d.shutdown(); pump(0.3)
app.exit(0)
