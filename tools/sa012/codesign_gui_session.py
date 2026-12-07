"""SA-012 WP5: a real, SCRIPTED KLayout session of the Device + Metal3 co-design tab (decision s.8 / s.9).

SCRIPTED, NOT MOUSE-DRIVEN (not a hands-on acceptance). Started by tools/sa012/run_codesign_gui_session.py with a disposable
KLAYOUT_HOME. The source layout shown is a COPY (validation/sa012/codesign_gui/work); every protected layout (anchor,
organisation sources, baselines A/B) is hashed before and after.

GUI electrical allowance (corrective ledger, category gui_electrical, cap 2): exactly two charged operating points -
  (1) one completed matched-current evaluation (CM_O25_taper, 30 mA, h 0.15 um) shown in the field viewer, cross-checked
      against the corrective campaign's record of the same identity;
  (2) one evaluation cancelled DURING its solve (CM_O25V2CAP_taper, 30 mA, h 0.15 um): cooperative cancel, then the worker's
      own process tree is ended after the grace period; recorded as aborted.
Everything else (prepare, accepted payloads, previews, rankings, export, stale refusals, shutdown) runs no solve.
Screenshots: widget renders (QWidget.grab) and layout-view renders (LayoutView.save_image) only; never the desktop."""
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
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools/sa012'))
DRY = os.environ.get('PEOC_CODESIGN_DRY') == '1'          # rehearsal: no electrical step, output outside docs/
OUT = (ROOT / 'validation/sa012/codesign_gui/dry') if DRY else (ROOT / 'docs/SA-012/wp5/gui_session'); OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa012/codesign_gui/work'
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)

from klayout_power_switch_extractor.codesign import family, verification  # noqa: E402

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
PROTECTED = {k: ROOT / v['gds'] for k, v in family.VERIFIED.items()}
PROTECTED.update({f'baseline_{k}': ROOT / b['gds'] for k, b in verification.BASELINES.items()})
H0 = {k: sha(p) for k, p in PROTECTED.items()}
SRC_COPY = WORK / 'PS_NG50_view_copy.gds'
shutil.copyfile(PROTECTED['O50'], SRC_COPY)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.sa012.codesign_gui_session/1', mouse_driven=False, hands_on_acceptance=False,
           note='scripted evidence in a real KLayout GUI process; screenshots are widget / layout-view renders only',
           klayout=app.version(), klayout_home=os.environ.get('KLAYOUT_HOME'), protected_sha256_before=H0, steps=[], errors=[])
S = {}


def save():
    (OUT / 'session.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')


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


def shot(name, widget=None, view=None):
    p = OUT / f'{name}.png'
    try:
        if widget is not None:
            widget.grab().save(str(p), 'PNG')
        else:
            (view or mw.current_view()).save_image(str(p), 1200, 900)
        return p.name
    except Exception as exc:
        return f'screenshot failed: {type(exc).__name__}: {exc}'


def gshot(name, group):
    """Scroll the co-design tab to a section and render the dialog as displayed (widget render, not the desktop)."""
    try:
        d._codesign_scroll.ensureWidgetVisible(cd.groups[group], 0, 0)
    except Exception:
        pass
    pump(0.4)
    return shot(name, d)


def wait_job(timeout=1800, on_tick=None):
    end = time.time() + timeout
    while cd.job is not None and time.time() < end:
        pump(0.2)
        if on_tick and on_tick():
            break
    return cd.job is None


def table(t):
    return [[qt_str(t.item(r, c), 'text') if t.item(r, c) is not None else '' for c in range(qt_int(t, 'columnCount'))]
            for r in range(qt_int(t, 'rowCount'))]


def select_design(name):
    names = list(cd.prepared['designs'])
    cd.dtable.clearSelection(); cd.dtable.selectRow(names.index(name)); pump(0.1)


def ledger():
    from ledger import CorrectiveLedger
    return CorrectiveLedger.open()


from klayout_power_switch_extractor.ui import probe_tool  # noqa: E402
from klayout_power_switch_extractor.ui.qtcompat import qt_get, qt_int, qt_str  # noqa: E402

mw.load_layout(str(SRC_COPY), 0); pump(0.5)
d = probe_tool.show_dialog(); pump(0.8)
cd = d.codesign
S['src_view'] = mw.current_view()
log['ledger_before'] = dict(ledger().data['totals'])


def open_tab():
    m = d.set_workflow('codesign'); pump(0.5)
    tabs = [d.tabs.tabText(i) for i in range(qt_int(d.tabs, 'count'))]
    leg = table(cd.legal)
    st = {r[0]: r[2] for r in leg}
    return gate(available=cd is not None, mode=m == 'codesign', tabs=tabs == ['Device + Metal3 co-design', 'Field analysis'],
                manual_buttons_disabled=not qt_get(d.extract_btn, 'isEnabled'), o25_verified=st.get('25') == 'VERIFIED',
                o50_verified=st.get('50') == 'VERIFIED', o40_legal_not_verified=st.get('40') == 'LEGAL_NOT_VERIFIED',
                resources_shown=qt_int(cd.res, 'rowCount') == 3) | dict(
        tabs=tabs, legality=leg, budgets=qt_str(cd.budget_lab), resources=table(cd.res), screenshot=gshot('01_codesign_tab', 'device'))


step('01_open_codesign_tab', open_tab)


def prepare():
    cd.prepare(); ok = wait_job(600); pump(0.3)
    rows = table(cd.dtable)
    return gate(finished=ok, four_designs=len(rows) == 4, all_verified=all(r[6] == 'VERIFIED' for r in rows),
                exact=all(r[5] == 'S 0 / D 0' for r in rows)) | dict(designs=rows, status=qt_str(cd.status), screenshot=gshot('02_prepared', 'designs'))


step('02_prepare_designs', prepare)


def accepted():
    cd.load_accepted(); pump(0.3)
    cd.fam.setCurrentIndex(0); cd.rank_mesh.setCurrentIndex(0); pump(0.3)
    r_coarse = table(cd.rank)
    cd.rank_mesh.setCurrentIndex(1); pump(0.3)
    r_fine = table(cd.rank); em = table(cd.emrank); pair = qt_str(cd.paired, 'toPlainText')
    s1 = gshot('03_rankings_per_net_matched', 'rankings')
    cd.fam.setCurrentIndex(1); pump(0.3)
    t_fine = table(cd.rank); t_em = table(cd.emrank)
    s2 = gshot('04_rankings_total_area_original', 'rankings')
    cd.fam.setCurrentIndex(0); pump(0.2)
    pn_names = {r[1] for r in r_coarse + r_fine}; ta_names = {r[1] for r in t_fine}
    v2 = [r for r in t_em if r[1] == 'C_O25V2CAP_uniform']
    return gate(per_net_ranked=len(r_coarse) >= 2, families_not_mixed=not (pn_names & {'C_O25_uniform', 'D_O25_analytic_taper'})
                and not any(n.startswith('CM_') for n in ta_names),
                v2cap_em_unknown_not_ranked=bool(v2) and v2[0][2] == 'EM_UNKNOWN' and v2[0][0] == 'not ranked') | dict(
        per_net_coarse=r_coarse, per_net_fine=r_fine, per_net_em=em, paired=pair, total_area_fine=t_fine, total_area_em=t_em,
        screenshots=[s1, s2])


step('03_accepted_results_and_rankings', accepted)


def previews():
    cd.base_combo.setCurrentIndex(1); m1 = cd.preview_baseline(); pump(0.8)
    s1 = shot('05_preview_baseline_B', view=mw.current_view())
    select_design('CM_O25_taper'); m2 = cd.preview_candidate(); pump(0.8)
    s2 = shot('06_preview_CM_O25_taper', view=mw.current_view())
    src_kept = d.view is S['src_view'] or d.view == S['src_view']
    return gate(baseline_ok='Showing' in str(m1), candidate_ok='Showing' in str(m2), source_view_kept=src_kept) | dict(
        baseline=m1, candidate=m2, screenshots=[s1, s2])


step('04_baseline_and_candidate_preview', previews)


def evaluate_complete():
    led0 = dict(ledger().data['totals'])
    select_design('CM_O25_taper'); cd.cur.item(0).setCheckState(pya.Qt.Checked); cd.cur.item(1).setCheckState(pya.Qt.Unchecked)
    cd.mesh.setCurrentIndex(0)
    cd.evaluate(); ok = wait_job(1800); pump(0.3)
    r = cd.results.get('CM_O25_taper') or {}
    p = (r.get('points') or [{}])[0]
    camp = json.loads((ROOT / 'docs/SA-012/corrective/coarse.json').read_text(encoding='utf8'))['rows']['CM_O25_taper']
    Rc = camp['record']['points'][0]['R_DS_on_ohm']
    led1 = dict(ledger().data['totals'])
    S['eval_point'] = p
    return gate(finished=ok, ok=p.get('eval_status') == 'OK', field_kept=p.get('_field') is not None,
                matches_campaign=p.get('R_DS_on_ohm') is not None and abs(p['R_DS_on_ohm'] - Rc) <= 1e-9 * Rc,
                charged_once=led1['gui_electrical'] - led0['gui_electrical'] == 1) | dict(
        R_gui=p.get('R_DS_on_ohm'), R_campaign=Rc, geometry_hash=r.get('geometry_hash'), gds_sha256=r.get('gds_sha256'),
        numerics={k: p.get(k) for k in ('setpoint_relative_error', 'kcl_max_relative', 'power_balance_relative')},
        wall_s=p.get('wall_s'), peak_rss_bytes=p.get('peak_rss_bytes'), results_table=table(cd.rtable),
        screenshot=gshot('07_evaluation_complete', 'evaluation'))


if not DRY:
    step('05_evaluate_one_point', evaluate_complete)


def field():
    cd.rtable.selectRow(0); pump(0.1)
    m = cd.show_field(); pump(1.0)
    v = cd.views.get('CM_O25_taper')
    s1 = shot('08_field_on_candidate_view', view=v)
    s2 = shot('09_field_panel', d)
    return gate(owned=bool(getattr(d.fields, 'codesign_owned', False)), drawn=len(d.fields.markers) > 0,
                valid=d.fields._valid()[0] == 'VALID', source_view_kept=d.view is S['src_view'] or d.view == S['src_view']) | dict(
        message=m, legend=qt_str(d.fields.legend)[:400], screenshots=[s1, s2])


if not DRY:
    step('06_field_viewer', field)


def export_ok():
    select_design('CM_O25_taper')
    t = WORK / 'export' / 'CM_O25_taper_export.gds'
    man = cd.export(str(t)); pump(0.2)
    again = cd.export(str(t))
    over = cd.export(str(PROTECTED['O25']))
    mf = Path(str(t) + '.manifest.json')
    return gate(exported=isinstance(man, dict) and t.is_file() and mf.is_file(), sha_matches=isinstance(man, dict) and sha(t) == man['sha256'],
                result_in_manifest=isinstance(man, dict) and bool(man.get('result')),
                no_overwrite='refused' in str(again), source_protected='refused' in str(over)) | dict(
        manifest=(json.loads(mf.read_text(encoding='utf8')) if mf.is_file() else None), again=str(again)[:200], over=str(over)[:200],
        screenshot=gshot('10_export', 'field'))


step('07_safe_export', export_ok)


def cancel_during_solve():
    led0 = dict(ledger().data['totals'])
    select_design('CM_O25V2CAP_taper'); cd.evaluate(); pump(0.5)
    pid = cd.job.proc.pid if cd.job is not None else None
    # wait until the worker has charged the point and is inside its solve, then cancel
    end = time.time() + 300
    while cd.job is not None and time.time() < end and 'matched-current FEM-PSP solve' not in cd.job.stage():
        pump(0.3)
    time.sleep(8.0); pump(0.2)
    stage = cd.job.stage() if cd.job is not None else None
    s1 = gshot('11_cancel_requested', 'evaluation') if cd.cancel() else None
    ok = wait_job(120); pump(0.3)
    led = ledger()
    evs = [i for i, e in enumerate(led.data['events']) if e.get('category') == 'gui_electrical']
    last = evs[-1] if evs else None
    if last is not None and led.data['events'][last].get('status') == 'CHARGED':
        led.complete(last, status='ABORTED_BY_CANCEL', note='cancelled during the solve; worker process tree ended after the grace '
                     'period (no result)', iterations='NOT_RECORDED')
    led1 = dict(ledger().data['totals'])
    return gate(stopped=ok, was_solving=stage is not None and 'solve' in stage, no_result_kept='CM_O25V2CAP_taper' not in cd.results,
                charged_once=led1['gui_electrical'] - led0['gui_electrical'] == 1) | dict(
        worker_pid=pid, stage_at_cancel=stage, progress=qt_str(cd.progress), status=qt_str(cd.status), screenshot=s1,
        ledger_event=led.data['events'][last] if last is not None else None)


if not DRY:
    step('08_cancel_during_solve', cancel_during_solve)


def stale():
    d.fields.mode.setCurrentIndex(2); cd.rtable.selectRow(0)
    cd.show_field(); pump(0.6)
    before = d.fields._valid()[0]
    g = cd.prepared['designs']['CM_O25_taper']['gds']
    with open(g, 'ab') as fh:                                  # the candidate file in the session folder changes on disk
        fh.write(b'\0' * 64)
    st, why = d.fields._valid()
    v = cd.views.get('CM_O25_taper'); d.fields._explicit_view = True; src = d.view; d.view = v
    try:
        d.fields.draw(); pump(0.3)
    finally:
        d.fields._explicit_view = False; d.view = src
    legend = qt_str(d.fields.legend)
    if cd.prepared:
        select_design('CM_O25_taper')
    exp = cd.export(str(WORK / 'export' / 'stale.gds'))
    s = gshot('12_stale_refused', 'field')
    return gate(valid_before=before == 'VALID', stale_after=st == 'STALE', draw_refused='STALE' in legend,
                export_refused='refused' in str(exp) and not (WORK / 'export' / 'stale.gds').exists(),
                discarded=cd.prepared is None and not cd.results) | dict(why=why, legend=legend[:300], export=str(exp)[:300], screenshot=s)


step('09_stale_file_refused', stale)


def back_and_shutdown():
    m = d.set_workflow('manual'); pump(0.3)
    released = not getattr(d.fields, 'codesign_owned', False)
    d.set_workflow('codesign'); pump(0.3)
    cd.prepare(); pump(1.5)
    pid = cd.job.proc.pid if cd.job is not None else None
    log['worker_pid_at_shutdown'] = pid
    d.shutdown(); pump(0.5)
    return gate(manual=m == 'manual', field_released=released, worker_was_running=pid is not None, job_cleared=cd.job is None) | dict(pid=pid)


step('10_switch_back_and_shutdown_with_running_worker', back_and_shutdown)

log['protected_sha256_after'] = {k: sha(p) for k, p in PROTECTED.items()}
log['originals_unchanged'] = log['protected_sha256_after'] == H0
log['ledger_after'] = dict(ledger().data['totals'])
log['codesign_events'] = cd.events[-60:]
save()
app.exit(0)
