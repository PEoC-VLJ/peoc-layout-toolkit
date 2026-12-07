"""SA-012 final closeout: short SCRIPTED native KLayout verification of the corrected co-design tab (decision s.5).

No FEM-PSP evaluation: every evaluation uses the guarded STUB evaluator (PEOC_CODESIGN_ALLOW_STUB=1; no mesh, no solve, no
resistance). The field shown is a CONTROLLED TEST FIELD from the accepted rc6 GUI payload (validation/rc6/gui_session/
s1_payload.pkl), labelled as such: it checks the ownership and freshness controls, not physics. Prepare is geometry only.
The source view shows a COPY of PS_NG50; candidate GDS files live in the session folder; protected layouts and the closed
corrective ledger are hashed before and after (both must be unchanged). Screenshots: widget / layout-view renders only.

Checks: fixed scope display, operational accounting default, scientific mode refused by the closed ledger, unsupported
requests refused in the GUI and (bypassing the GUI check) in the worker, ordinary stub job lifecycle with job records and
process-tree memory samples, cancellation during a point, in-memory candidate edits refused before field draw / field export
/ design export, edit + undo and a fresh view of the verified GDS usable, archived vs session labelling, EM per mesh with
known violations, shutdown with a running worker."""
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
OUT = Path(os.environ['PEOC_CLOSEOUT_OUT']); OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa012/closeout_gui/work'
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
os.environ['PEOC_CODESIGN_RECORDS'] = str(WORK / 'job_records.jsonl')
FIELD = ROOT / 'validation/rc6/gui_session/s1_payload.pkl'

from klayout_power_switch_extractor.codesign import family, verification  # noqa: E402

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
PROTECTED = {k: ROOT / v['gds'] for k, v in family.VERIFIED.items()}
PROTECTED.update({f'baseline_{k}': ROOT / b['gds'] for k, b in verification.BASELINES.items()})
PROTECTED['corrective_ledger'] = ROOT / 'docs/SA-012/corrective/ledger.json'
PROTECTED['pilot_ledger'] = ROOT / 'docs/SA-012/ledger.json'
H0 = {k: sha(p) for k, p in PROTECTED.items()}
SRC_COPY = WORK / 'PS_NG50_view_copy.gds'
shutil.copyfile(PROTECTED['O50'], SRC_COPY)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.sa012.codesign_closeout_session/1', mouse_driven=False, hands_on_acceptance=False, fem_psp_evaluations=0,
           note='scripted evidence in a real KLayout GUI process; stub evaluator only; screenshots are widget / layout-view renders',
           klayout=app.version(), protected_sha256_before=H0, steps=[], errors=[])
S = {}


def redact(text):
    """Privacy: home folder -> '~', user and host names -> REDACTED (this evidence is committed and published)."""
    import re
    home = str(Path.home())
    for h in (home.replace('\\', '\\\\'), home, home.replace('\\', '/')):
        text = text.replace(h, '~')
    for k in ('USERNAME', 'COMPUTERNAME'):
        v = os.environ.get(k)
        if v and len(v) > 2:
            text = re.sub(re.escape(v), 'REDACTED', text, flags=re.IGNORECASE)
    return text


def save():
    (OUT / 'session.json').write_text(redact(json.dumps(log, indent=1, default=str)), encoding='utf8', newline='\n')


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
    try:
        d.tabs.setCurrentWidget(d._codesign_scroll); pump(0.2)       # the co-design tab, not the field tab
        w = cd.scope_lab if group == 'top' else cd.groups[group]
        d._codesign_scroll.ensureWidgetVisible(w, 0, 0)
    except Exception:
        pass
    pump(0.4)
    return shot(name, d)


def wait_job(timeout=600):
    end = time.time() + timeout
    while cd.job is not None and time.time() < end:
        pump(0.2)
    return cd.job is None


def table(t):
    return [[qt_str(t.item(r, c), 'text') if t.item(r, c) is not None else '' for c in range(qt_int(t, 'columnCount'))]
            for r in range(qt_int(t, 'rowCount'))]


def select_design(name):
    names = list(cd.prepared['designs'])
    cd.dtable.clearSelection(); cd.dtable.selectRow(names.index(name)); pump(0.1)


def records():
    p = WORK / 'job_records.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines()] if p.is_file() else []


from klayout_power_switch_extractor.ui import probe_tool  # noqa: E402
from klayout_power_switch_extractor.ui.qtcompat import qt_get, qt_int, qt_str  # noqa: E402

mw.load_layout(str(SRC_COPY), 0); pump(0.5)
d = probe_tool.show_dialog(); pump(0.8)
cd = d.codesign
S['src_view'] = mw.current_view()


def open_tab():
    m = d.set_workflow('codesign'); pump(0.5)
    st = {r[0]: r[2] for r in table(cd.legal)}
    w = qt_str(cd.w_tot, 'text'); sc = qt_str(cd.scope_lab, 'text')
    return gate(mode=m == 'codesign', w_tot_fixed_label=isinstance(cd.w_tot, pya.QLabel) and '250' in w and 'fixed' in w,
                l_fixed='0.13' in qt_str(cd.l_lab, 'text'), profile_bound='bound to ihp_sg13g2_spec_rev1p2' in sc,
                operational_default=cd.accounting == 'operational' and qt_int(cd.acct, 'currentIndex') == 0,
                o40_not_runnable=st.get('40') == 'LEGAL_NOT_VERIFIED') | dict(
        w_tot=w, scope=sc, accounting=qt_str(cd.acct, 'currentText'), screenshot=gshot('01_fixed_scope', 'top'))


step('01_fixed_scope_and_operational_default', open_tab)


def unsupported():
    n0 = len(records())
    g1 = cd._start('prepare', organisations=['O40']); pump(0.2); m1 = qt_str(cd.status)
    cd.job_extra = dict(profile=dict(profile_id='gf180mcu_user', value_set='target', digest=None))
    g2 = cd._start('prepare', organisations=['O25']); pump(0.2); m2 = qt_str(cd.status)
    cd.job_extra = {}
    no_job = cd.job is None and len(records()) == n0
    # the worker boundary on its own: the GUI check is bypassed for this step only
    real = cd._refuse_request
    cd._refuse_request = lambda job: None
    try:
        cd._start('prepare', organisations=['O25'], w_tot_um=200.0); ok = wait_job(300); pump(0.3)
    finally:
        cd._refuse_request = real
    m3 = qt_str(cd.status)
    wd = Path(cd._session_dir()) / 'designs'
    return gate(gui_refused_org=g1 is False and 'O40' in m1 and 'outside the verified scope' in m1,
                gui_refused_profile=g2 is False and 'gf180mcu_user' in m2, no_worker_started=no_job,
                worker_refused=ok and 'refused by the worker' in m3 and 'W_tot 200' in m3,
                nothing_generated=not wd.exists() or not any(wd.iterdir()), not_prepared=cd.prepared is None) | dict(
        gui_org=m1, gui_profile=m2, worker=m3, screenshot=gshot('02_unsupported_refused', 'top'))


step('02_unsupported_requests_refused', unsupported)


def prepare():
    cd.prepare(); ok = wait_job(600); pump(0.3)
    rows = table(cd.dtable)
    snaps = all((x.get('snapshot') or {}).get('snapshot') for x in cd.prepared['designs'].values()) if cd.prepared else False
    return gate(finished=ok, four=len(rows) == 4, verified=all(r[6] == 'VERIFIED' for r in rows),
                full_hashes=all(len(r[4]) == 64 for r in rows), snapshots=snaps) | dict(
        designs=rows, screenshot=gshot('03_prepared', 'designs'))


step('03_prepare_geometry_only', prepare)


def scientific_refused():
    h = sha(PROTECTED['corrective_ledger'])
    cd.acct.setCurrentIndex(1); pump(0.2)
    select_design('CM_O25_taper')
    cd.evaluate(); pump(0.2); m = qt_str(cd.status)
    started = cd.job is not None
    cd.acct.setCurrentIndex(0); pump(0.2)
    return gate(refused='ledger is closed' in m and '16/16' in m, no_worker=not started, ledger_unchanged=sha(PROTECTED['corrective_ledger']) == h,
                back_to_operational=cd.accounting == 'operational') | dict(message=m, screenshot=gshot('04_scientific_refused', 'evaluation'))


step('04_scientific_mode_obeys_closed_ledger', scientific_refused)


def ordinary_job():
    n0 = len(records())
    cd.job_extra = dict(evaluator='stub', stub_seconds=4.0, stub_field_payload=str(FIELD))
    select_design('CM_O25_taper'); cd.cur.item(0).setCheckState(pya.Qt.Checked); cd.cur.item(1).setCheckState(pya.Qt.Unchecked)
    cd.mesh.setCurrentIndex(0)
    cd.evaluate(); pump(0.3)
    started = cd.job is not None
    S['memory_obj'] = cd.job
    ok = wait_job(300); pump(0.3)
    r = cd.results.get('CM_O25_taper') or {}
    p = (r.get('points') or [{}])[0]
    recs = records()[n0:]
    mem = S['memory_obj'].memory_text() if S.get('memory_obj') is not None else ''
    prog = qt_str(cd.progress)
    return gate(started=started, finished=ok, stub_ok=p.get('eval_status') == 'STUB_OK', no_resistance=p.get('R_DS_on_ohm') is None,
                operational=(p.get('provenance') or {}).get('accounting') == 'operational',
                job_records=[x['event'] for x in recs] == ['start', 'end'] and recs[-1].get('status') == 'done',
                memory_sampled=S['memory_obj'].rss_samples > 0 and S['memory_obj'].peak_additional_rss > 0 and 'MiB peak' in prog,
                ledger_unchanged=sha(PROTECTED['corrective_ledger']) == H0['corrective_ledger']) | dict(
        point={k: v for k, v in p.items() if not k.startswith('_')}, job_records=recs, memory=mem, progress=prog,
        results_table=table(cd.rtable), screenshot=gshot('05_operational_stub_job', 'evaluation'))


step('05_ordinary_operational_job_lifecycle', ordinary_job)


def cancel_point():
    n0 = len(records())
    cd.job_extra = dict(evaluator='stub', stub_seconds=120.0)
    select_design('CM_O25V2CAP_taper'); cd.evaluate(); pump(0.3)
    end = time.time() + 120
    while cd.job is not None and time.time() < end and 'STUB point' not in cd.job.stage():
        pump(0.3)
    stage = cd.job.stage() if cd.job is not None else None
    t0 = time.time(); cd.cancel(); ok = wait_job(60); dt = time.time() - t0; pump(0.3)
    r = cd.results.get('CM_O25V2CAP_taper') or {}
    recs = records()[n0:]
    cd.job_extra = dict(evaluator='stub', stub_seconds=0.5, stub_field_payload=str(FIELD))
    return gate(in_point=stage is not None and 'STUB point' in stage, stopped=ok and dt < 30,
                cancelled=r.get('status') == 'CANCELLED' or 'CM_O25V2CAP_taper' not in cd.results,
                records=[x['event'] for x in recs] == ['start', 'end'] and recs[-1].get('cancelled') is True) | dict(stage=stage, stop_s=round(dt, 2), progress=qt_str(cd.progress),
                                                                             status=qt_str(cd.status), job_records=recs)


step('06_cancel_during_point', cancel_point)


def in_memory():
    name = 'CM_O25_taper'
    cd.rtable.selectRow(0); pump(0.1)
    m0 = cd.show_field(); pump(1.0)
    v = cd.views.get(name)
    valid0 = d.fields._valid()[0]
    s0 = shot('07_controlled_field_on_candidate', view=v)
    cv = v.active_cellview(); ly = cv.layout(); top = cv.cell
    li = ly.layer(30, 0)
    box = top.shapes(li).insert(pya.Box(0, 0, 2000, 2000))           # unsaved in-memory edit of the candidate
    pump(0.3)
    st, why = d.fields._valid()
    src = d.view; d.fields._explicit_view = True; d.view = v
    try:
        drew = d.fields.draw(); pump(0.3)
    finally:
        d.fields._explicit_view = False; d.view = src
    legend = qt_str(d.fields.legend)
    fexp = d.fields.export_raw(str(WORK / 'field_raw_stale.json'))
    select_design(name)
    dexp = cd.export(str(WORK / 'export' / 'edited.gds'))
    sfield = cd.show_field(); pump(0.3)
    s1 = gshot('08_in_memory_edit_refused', 'field')
    top.shapes(li).erase(box); pump(0.3)                               # edit + undo: identical geometry
    st2 = d.fields._valid()[0] if d.fields.fs is not None else None
    m2 = cd.show_field(); pump(0.6); st3 = d.fields._valid()[0]
    t = WORK / 'export' / 'after_undo.gds'
    man = cd.export(str(t))
    return gate(valid_before=valid0 == 'VALID', stale_after_edit=st == 'STALE' and any('in-memory' in str(w) for w in why),
                draw_refused=drew is None or 'STALE' in legend or 'refused' in legend,
                field_export_refused='refused' in str(fexp) and not (WORK / 'field_raw_stale.json').exists(),
                design_export_refused='refused' in str(dexp) and not (WORK / 'export' / 'edited.gds').exists(),
                show_field_refused='refused' in str(sfield),
                valid_after_undo=st3 == 'VALID', export_after_undo=isinstance(man, dict) and sha(t) == man['sha256']
                and man['geometry_snapshot'] == cd.prepared['designs'][name]['snapshot']) | dict(
        first=m0, why=why, legend=legend[:300], field_export=str(fexp)[:300], design_export=str(dexp)[:300], show_field=str(sfield)[:300],
        after_undo=[st2, m2], manifest_keys=sorted(man) if isinstance(man, dict) else str(man)[:200], screenshots=[s0, s1])


step('07_in_memory_geometry_freshness', in_memory)


def fresh_view():
    name = 'CM_O25_taper'
    v = cd.views.get(name)
    cv = v.active_cellview(); top = cv.cell
    top.shapes(cv.layout().layer(30, 0)).insert(pya.Box(0, 0, 1000, 1000))
    refused = cd.show_field(); pump(0.3)
    idx = None
    for i in range(mw.views()):
        if mw.view(i) is v or mw.view(i) == v:
            idx = i
    if idx is not None:
        v.cellview(0).layout().dbu                                       # touch before close
        mw.select_view(idx); mw.close_current_view(); pump(0.5)      # discard the edited view (unsaved edits dropped)
    cd.views.pop(name, None)
    m = cd.show_field(); pump(0.8)                                     # opens a fresh view of the verified candidate GDS
    st = d.fields._valid()[0]
    s = shot('09_fresh_view_usable', view=cd.views.get(name))
    return gate(edited_refused='refused' in str(refused), fresh_view_valid=st == 'VALID' and 'refused' not in str(m)) | dict(
        refused=str(refused)[:300], message=str(m)[:300], screenshot=s)


step('08_fresh_view_of_verified_gds_usable', fresh_view)


def presentation():
    cd.load_accepted(); pump(0.3)
    cd.fam.setCurrentIndex(0); cd.rank_mesh.setCurrentIndex(1); pump(0.3)
    rk, em, e30 = table(cd.rank), table(cd.emrank), qt_str(cd.em30, 'toPlainText')
    s1 = gshot('10_archived_rankings_em_per_mesh', 'rankings')
    cd.fam.setCurrentIndex(1); pump(0.3)
    em2 = table(cd.emrank)
    s2 = gshot('11_original_family_one_mesh', 'rankings')
    cd.fam.setCurrentIndex(0); pump(0.2)
    v2 = [r for r in em if r[1].startswith('CM_O25V2CAP')]
    dd = [r for r in em2 if r[1] == 'D_O25_analytic_taper']
    return gate(archived=all(r[2] == 'ARCHIVED' for r in rk) and all(r[2] == 'ARCHIVED' for r in em),
                op_and_mesh_shown=all(r[4] == '30' and r[5] == '0.075' for r in rk) and all(r[3] == '3.75' and r[4] == '0.075' for r in em),
                stub_not_ranked=not any('(session)' in r[1] for r in rk),
                v2cap_unknown_not_ranked=len(v2) == 2 and all(r[0] == 'not ranked' and r[5] == 'EM_UNKNOWN' for r in v2),
                known_violations_30mA=e30.count('28 required Metal3 FAIL, 720 other-layer FAIL') == 2 and '5 required Metal3 UNKNOWN' in e30,
                no_mesh_mixing=bool(dd) and dd[0][5] == 'NOT_AVAILABLE_AT_THIS_MESH') | dict(
        ranking=rk, em=em, em_30mA=e30, original_em=em2, screenshots=[s1, s2])


step('09_archived_vs_session_and_em_presentation', presentation)


def shutdown():
    cd.job_extra = dict(evaluator='stub', stub_seconds=300.0)
    select_design('CM_O25_uniform'); cd.evaluate(); pump(1.5)
    pid = cd.job.proc.pid if cd.job is not None else None
    log['worker_pid_at_shutdown'] = pid
    d.shutdown(); pump(0.5)
    return gate(worker_was_running=pid is not None, job_cleared=cd.job is None) | dict(pid=pid)


step('10_shutdown_with_running_worker', shutdown)

log['protected_sha256_after'] = {k: sha(p) for k, p in PROTECTED.items()}
log['originals_and_ledgers_unchanged'] = log['protected_sha256_after'] == H0
log['job_records'] = records()
log['codesign_events'] = cd.events[-80:]
save()
app.exit(0)
