"""SA-013 WP6: short SCRIPTED native KLayout session of the Multilayer & Via co-design tab (decision s.7/s.8).

No FEM-PSP evaluation: every evaluation uses the guarded STUB evaluator (PEOC_CODESIGN_ALLOW_STUB=1; no mesh, no solve, no
resistance). The field shown is a CONTROLLED TEST FIELD from the accepted rc6 GUI payload, labelled as such: it checks the
ownership and freshness controls, not physics. Generation is geometry only. Rankings come from the archived SA-013 pilot
records (no solve). The source view shows a COPY of PS_NG50; candidate GDS files live in the session folder; references,
sources and ledgers are hashed before and after (all must be unchanged). Screenshots: widget / layout-view renders only."""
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
OUT = Path(os.environ['PEOC_WP6_OUT']); OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa013/wp6_gui/work'
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
os.environ['PEOC_CODESIGN_RECORDS'] = str(WORK / 'job_records.jsonl')
FIELD = ROOT / 'validation/rc6/gui_session/s1_payload.pkl'

from klayout_power_switch_extractor.mlcodesign import references as REF  # noqa: E402

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
PROTECTED = {f'ref_{k}': ROOT / v['gds'] for k, v in REF.REFERENCES.items()}
PROTECTED.update(ng50_source=ROOT / REF.NG50_SOURCE, sa013_pilot_ledger=ROOT / 'docs/SA-013/pilot/ledger.json',
                 sa012_corrective_ledger=ROOT / 'docs/SA-012/corrective/ledger.json', sa012_pilot_ledger=ROOT / 'docs/SA-012/ledger.json',
                 frozen_manifest=ROOT / REF.FROZEN_MANIFEST[0])
H0 = {k: sha(p) for k, p in PROTECTED.items()}
SRC_COPY = WORK / 'PS_NG50_view_copy.gds'
shutil.copyfile(PROTECTED['ng50_source'], SRC_COPY)
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.sa013.wp6_gui_session/1', mouse_driven=False, hands_on_acceptance=False, fem_psp_evaluations=0,
           note='scripted evidence in a real KLayout GUI process; stub evaluator only; screenshots are widget / layout-view renders',
           klayout=app.version(), protected_sha256_before=H0, steps=[], errors=[])
S = {}


def redact(text):
    """Privacy: home folder -> '~', user and host names -> REDACTED (this evidence is committed)."""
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
        d.tabs.setCurrentWidget(d._mlcodesign_scroll); pump(0.2)
        d._mlcodesign_scroll.ensureWidgetVisible(mc.groups[group], 0, 0)
    except Exception:
        pass
    pump(0.4)
    return shot(name, d)


def wait_job(timeout=600):
    end = time.time() + timeout
    while mc.job is not None and time.time() < end:
        pump(0.2)
    return mc.job is None


def table(t):
    return [[qt_str(t.item(r, c), 'text') if t.item(r, c) is not None else '' for c in range(qt_int(t, 'columnCount'))]
            for r in range(qt_int(t, 'rowCount'))]


def select(name):
    names = list(mc.prepared['candidates'])
    mc.ctable.clearSelection(); mc.ctable.selectRow(names.index(name)); pump(0.1)


def records():
    p = WORK / 'job_records.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines()] if p.is_file() else []


def configure(org, contract):
    mc.org.setCurrentIndex(('O50_B', 'O25_taper').index(org)); pump(0.2)
    mc.contract.setCurrentIndex(('A', 'B').index(contract)); pump(0.2)


from klayout_power_switch_extractor.ui import probe_tool  # noqa: E402
from klayout_power_switch_extractor.ui.qtcompat import qt_int, qt_str  # noqa: E402

mw.load_layout(str(SRC_COPY), 0); pump(0.5)
d = probe_tool.show_dialog(); pump(0.8)
mc = d.mlcodesign


def open_tab():
    modes = list(getattr(d, '_modes', []))
    m = d.set_workflow('mlcodesign'); pump(0.5)
    configure('O50_B', 'A')
    budget_a = table(mc.budget)
    return gate(mode=m == 'mlcodesign', all_workflows_kept=modes == ['manual', 'explorer', 'codesign', 'mlcodesign'],
                identity_shown='e202a24fc2c7' in qt_str(mc.ident, 'text') and 'Fixed devices' in qt_str(mc.ident, 'text'),
                contract_a_zero=all(v == '0' for r in budget_a for v in r) and not mc.budget.isEnabled(),
                operational_default=mc.accounting == 'operational') | dict(
        modes=modes, identity=qt_str(mc.ident, 'text'), limit=qt_str(mc.limit_lab, 'text'), screenshot=gshot('01_configuration', 'config'))


step('01_tab_configuration_and_workflows_kept', open_tab)


def unsupported():
    n0 = len(records())
    configure('O50_B', 'B')
    mc.budget.setItem(0, 1, pya.QTableWidgetItem('99'))            # Metal2 S above the frozen limit 30.95 um2
    g1 = mc.prepare(); pump(0.2); m1 = qt_str(mc.status)
    no_job = mc.job is None and len(records()) == n0
    real = mc._refuse_request
    mc._refuse_request = lambda job: None                          # the worker boundary on its own
    try:
        mc._start('prepare', organisation='PS_NG10', contract='B', recipes=['B_M1'], budgets=mc.budgets()); ok = wait_job(300); pump(0.3)
    finally:
        mc._refuse_request = real
    m2 = qt_str(mc.status)
    s = gshot('02_unsupported_refused', 'config')
    mc.refresh_static()
    return gate(gui_refused_budget=g1 is False and 'exceeds the frozen Contract B limit' in m1, no_worker_started=no_job,
                worker_refused=ok and 'refused by the worker' in m2 and 'PS_NG10' in m2, not_prepared=mc.prepared is None) | dict(
        gui=m1, worker=m2, screenshot=s)


step('02_unsupported_requests_refused', unsupported)


def generate_o25_a():
    configure('O25_taper', 'A')
    mc.prepare(); ok = wait_job(600); pump(0.3)
    rows = {r[0]: r for r in table(mc.ctable)}
    diag = qt_str(mc.diag, 'toPlainText')
    select('O25_taper:A6'); mc.evaluate(); pump(0.2); m = qt_str(mc.status)
    return gate(finished=ok, a6_not_representable=rows['O25_taper:A6'][2] == 'NOT_REPRESENTABLE' and rows['O25_taper:A6'][3] == 'LEGAL',
                a2_rejected=rows['O25_taper:A2'][2] == 'REJECTED', ref_verified=rows['O25_taper:REF'][6] == 'VERIFIED',
                diagnostic_precise='touch two finger contact groups' in diag and 'Contract A resource mismatch' in diag,
                evaluate_refused='not evaluable' in m and mc.job is None) | dict(
        candidates=list(rows.values()), diagnostics=diag, evaluate=m, screenshot=gshot('03_o25_contract_a_statuses', 'candidates'))


step('03_o25_contract_a_four_statuses', generate_o25_a)


def generate_o50_b():
    configure('O50_B', 'B')
    mc.prepare(); ok = wait_job(600); pump(0.3)
    rows = {r[0]: r for r in table(mc.ctable)}
    return gate(finished=ok, four=len(rows) == 4, expanded=all(r[1] == 'expanded' for k, r in rows.items() if not k.endswith('REF')),
                inheritance=rows['O50_B:B_M2V2'][6] == 'VERIFIED' and rows['O50_B:B_COMB'][6] == 'VERIFIED' and rows['O50_B:B_M1'][6] == 'NOT_VERIFIED',
                increments='+75.65 µm², +120 cuts' in rows['O50_B:B_COMB'][7]) | dict(
        candidates=list(rows.values()), screenshot=gshot('04_o50_contract_b_candidates', 'candidates'))


step('04_o50_contract_b_generation', generate_o50_b)


def scientific_refused():
    h = sha(PROTECTED['sa013_pilot_ledger'])
    mc.acct.setCurrentIndex(1); pump(0.2)
    select('O50_B:REF'); mc.evaluate(); pump(0.2); m = qt_str(mc.status)
    started = mc.job is not None
    mc.acct.setCurrentIndex(0); pump(0.2)
    return gate(refused='closed' in m and '39/41' in m, no_worker=not started, ledger_unchanged=sha(PROTECTED['sa013_pilot_ledger']) == h,
                back_to_operational=mc.accounting == 'operational') | dict(message=m, screenshot=gshot('05_scientific_refused', 'evaluation'))


step('05_scientific_mode_refused', scientific_refused)


def ordinary_job():
    n0 = len(records())
    mc.job_extra = dict(evaluator='stub', stub_seconds=3.0, stub_field_payload=str(FIELD))
    select('O50_B:B_M2V2'); mc.cur.item(0).setCheckState(pya.Qt.Checked); mc.cur.item(1).setCheckState(pya.Qt.Unchecked)
    mc.mesh.setCurrentIndex(0)
    mc.evaluate(); pump(0.3)
    started = mc.job is not None
    S['job'] = mc.job
    ok = wait_job(300); pump(0.3)
    r = mc.results.get('O50_B:B_M2V2') or {}
    p = (r.get('points') or [{}])[0]
    recs = records()[n0:]
    return gate(started=started, finished=ok, stub_ok=p.get('eval_status') == 'STUB_OK', no_resistance=p.get('R_DS_on_ohm') is None,
                operational=(p.get('provenance') or {}).get('accounting') == 'operational',
                job_records=[x['event'] for x in recs] == ['start', 'end'] and recs[-1].get('status') == 'done',
                memory_sampled=S['job'].rss_samples > 0,
                stub_not_ranked=not table(mc.rank_exp)) | dict(
        point={k: v for k, v in p.items() if not k.startswith('_')}, job_records=recs, memory=S['job'].memory_text(),
        results_table=table(mc.rtable), screenshot=gshot('06_operational_stub_job', 'evaluation'))


step('06_ordinary_operational_job_lifecycle', ordinary_job)


def cancel_point():
    n0 = len(records())
    mc.job_extra = dict(evaluator='stub', stub_seconds=120.0)
    select('O50_B:B_COMB'); mc.evaluate(); pump(0.3)
    end = time.time() + 120
    while mc.job is not None and time.time() < end and 'STUB point' not in mc.job.stage():
        pump(0.3)
    stage = mc.job.stage() if mc.job is not None else None
    t0 = time.time(); mc.cancel(); ok = wait_job(60); dt = time.time() - t0; pump(0.3)
    recs = records()[n0:]
    mc.job_extra = dict(evaluator='stub', stub_seconds=0.5, stub_field_payload=str(FIELD))
    r = mc.results.get('O50_B:B_COMB') or {}
    return gate(in_point=stage is not None and 'STUB point' in stage, stopped=ok and dt < 30,
                cancelled=r.get('status') == 'CANCELLED' or 'O50_B:B_COMB' not in mc.results,
                records=[x['event'] for x in recs] == ['start', 'end'] and recs[-1].get('cancelled') is True) | dict(
        stage=stage, stop_s=round(dt, 2), status=qt_str(mc.status), job_records=recs)


step('07_cancel_during_point', cancel_point)


def in_memory():
    name = 'O50_B:B_M2V2'
    mc.rtable.selectRow(0); pump(0.1)
    m0 = mc.show_field(); pump(1.0)
    v = mc.views.get(name)
    valid0 = d.fields._valid()[0]
    s0 = shot('08_controlled_field_on_candidate', view=v)
    cv = v.active_cellview(); ly = cv.layout(); top = cv.cell
    li = ly.layer(10, 0)
    box = top.shapes(li).insert(pya.Box(0, 0, 2000, 2000))            # unsaved in-memory Metal2 edit of the candidate
    pump(0.3)
    st, why = d.fields._valid()
    fexp = d.fields.export_raw(str(WORK / 'field_raw_stale.json'))
    select(name)
    dexp = mc.export(str(WORK / 'export' / 'edited.gds'))
    sfield = mc.show_field(); pump(0.3)
    s1 = gshot('09_in_memory_edit_refused', 'field')
    top.shapes(li).erase(box); pump(0.3)                                # edit + undo: identical geometry
    m2 = mc.show_field(); pump(0.6); st3 = d.fields._valid()[0]
    t = WORK / 'export' / 'after_undo.gds'
    man = mc.export(str(t))
    select('O50_B:B_M1')
    t2 = WORK / 'export' / 'b_m1_new.gds'
    man2 = mc.export(str(t2))
    return gate(valid_before=valid0 == 'VALID', stale_after_edit=st == 'STALE' and any('in-memory' in str(w) for w in why),
                field_export_refused='refused' in str(fexp) and not (WORK / 'field_raw_stale.json').exists(),
                design_export_refused='refused' in str(dexp) and not (WORK / 'export' / 'edited.gds').exists(),
                show_field_refused='refused' in str(sfield), valid_after_undo=st3 == 'VALID',
                export_verified=isinstance(man, dict) and sha(t) == man['sha256'] and man['verification']['status'] == 'VERIFIED',
                export_new_not_verified=isinstance(man2, dict) and man2['verification']['status'] == 'NOT_VERIFIED') | dict(
        first=m0, why=why, field_export=str(fexp)[:300], design_export=str(dexp)[:300], show_field=str(sfield)[:300], after_undo=m2,
        manifest_note=(man2 or {}).get('verification_note') if isinstance(man2, dict) else str(man2)[:300], screenshots=[s0, s1])


step('08_in_memory_geometry_freshness_and_export', in_memory)


def rankings():
    mc.load_archived(); pump(0.3)
    mc.rank_mesh.setCurrentIndex(1); pump(0.3)
    fx, ex, em, e30 = table(mc.rank_fixed), table(mc.rank_exp), table(mc.emrank), table(mc.em30)
    s1 = gshot('10_o50_rankings_archived', 'rankings')
    pvm = table(mc.pvm); loss = table(mc.losses)
    return gate(fixed_only_a=[r[1] for r in fx] == ['O50_B:A6'], expanded_b=[r[1] for r in ex] == ['O50_B:B_COMB', 'O50_B:B_M2V2'],
                archived=all(r[2] == 'ARCHIVED' for r in fx + ex), per_resource_shown=all(r[6] != '-' for r in ex),
                em_unknown_not_ranked=all(r[0] == 'not ranked' for r in em if 'B_' in r[1]) and any('(10/0)' in r[3] for r in em),
                em30_none_ranked=all(r[0] == 'not ranked' for r in e30), pvm=bool(pvm) and all(r[2] != '-' for r in pvm),
                losses=bool(loss)) | dict(
        fixed=fx, expanded=ex, em=em, em_30mA=e30, predicted_vs_measured=pvm, losses=loss, screenshot=s1)


step('09_archived_rankings_separate', rankings)


def sensitivity():
    configure('O25_taper', 'B'); mc.show_rankings(); pump(0.3)
    mc.rank_fixed.clearSelection(); mc.rank_exp.clearSelection()
    m = mc.show_sensitivity(); pump(0.3)
    rows = table(mc.sens)
    cats = [r[2] for r in rows]
    s = gshot('11_sensitivity_categories', 'sensitivity')
    return gate(reference_row='O25_taper:REF' in m, exact_passive_na=any('exact passive' in c for c in cats),
                frozen=sum('frozen-current' in c for c in cats) >= 3,
                verified_only_metal1=[r[0] for r in rows if c_ver(r[2])] == ['dR/dln(rho Metal1)'],
                provisional=any('provisional' in c for c in cats)) | dict(message=m, rows=rows, screenshot=s)


def c_ver(c):
    return c.startswith('verified local nonlinear')


step('10_sensitivity_categories', sensitivity)


def mode_switch():
    had = d.fields.mlcodesign_owned
    d.set_workflow('manual'); pump(0.4)
    released = not d.fields.mlcodesign_owned and d.fields.fs is None
    d.set_workflow('codesign'); pump(0.3); d.set_workflow('explorer'); pump(0.3); d.set_workflow('mlcodesign'); pump(0.4)
    kept = mc.prepared is not None and bool(mc.results)
    return gate(field_released_on_switch=released, results_kept=kept, back=d.workflow() == 'mlcodesign') | dict(had_field=had)


step('11_mode_switch_releases_field', mode_switch)


def shutdown():
    mc.job_extra = dict(evaluator='stub', stub_seconds=300.0)
    configure('O50_B', 'B')
    select('O50_B:REF'); mc.evaluate(); pump(1.5)
    pid = mc.job.proc.pid if mc.job is not None else None
    log['worker_pid_at_shutdown'] = pid
    d.shutdown(); pump(0.5)
    return gate(worker_was_running=pid is not None, job_cleared=mc.job is None) | dict(pid=pid)


step('12_shutdown_with_running_worker', shutdown)

log['protected_sha256_after'] = {k: sha(p) for k, p in PROTECTED.items()}
log['originals_and_ledgers_unchanged'] = log['protected_sha256_after'] == H0
log['job_records'] = records()
log['events'] = mc.events[-80:]
save()
app.exit(0)
