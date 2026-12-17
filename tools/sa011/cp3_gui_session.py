"""SA-011 CP3 row H: a real, SCRIPTED KLayout session of the Resistance Explorer (decision s.8).

SCRIPTED, NOT MOUSE-DRIVEN: this is NOT the hands-on acceptance (which is not a gate). Started by
tools/sa011/run_cp3_gui_session.py with a disposable KLAYOUT_HOME and PEOC_EXPLORER_LEDGER = the CP3 ledger.
Layouts are COPIES (validation/sa011/cp3_gui/work); the originals are hashed before and after.

Covered: manual extraction; mode switching; discovery on an unlabelled layout (PS_NG10, Metal3 grid) and its preview;
exhaustive ranking (12 selected candidates, 66 pairs) with cancel -> partial -> resume; reference map (1 map, 23 queries)
and its drawing; selection from the table and from the layout; selected-pair verification with production extraction and
the field viewer; clear and layer restore; save / load (and a refused file) and export; completion while minimised (no
automatic overlay); geometry edit, file change and profile change -> stale refusal; worker cleanup at shutdown.
Output: docs/SA-011/checkpoint3/gui_session/session.json (rewritten after every step) and screenshots (*.png)."""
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
PHASE = os.environ.get('PEOC_CP3_PHASE', 'full')     # full | lifecycle (no new map: reuses attempt-1 evidence)
OUT = ROOT / 'docs/SA-011/checkpoint3/gui_session' / PHASE; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa011/cp3_gui/work' / PHASE
if WORK.exists():
    shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
_FH = open(WORK / 'faulthandler.txt', 'w'); faulthandler.enable(_FH, all_threads=True)
SRC = dict(bus=ROOT / 'Examples/sa011/sg13g2/explorer_bus.gds', ng10=ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = {k: sha(p) for k, p in SRC.items()}
COPY = {k: WORK / p.name for k, p in SRC.items()}
for k in SRC:
    shutil.copyfile(SRC[k], COPY[k])
app = pya.Application.instance(); mw = app.main_window()
log = dict(schema='peoc.sa011.cp3_gui_session/1', phase=PHASE, mouse_driven=False, hands_on_acceptance=False,
           note='scripted evidence in a real KLayout GUI process; hands-on acceptance is separate and not a gate',
           klayout=app.version(), klayout_home=os.environ.get('KLAYOUT_HOME'), ledger=os.environ.get('PEOC_EXPLORER_LEDGER'),
           originals_sha256_before=H0, steps=[], errors=[])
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


def head():
    return qt_str(d.headline)[:400]


def wait_job(timeout=600, on_tick=None):
    end = time.time() + timeout
    while ex.job is not None and time.time() < end:
        pump(0.1)
        if on_tick:
            on_tick()
    return ex.job is None


def layers(view):
    out = []
    it = view.begin_layers()
    while not it.at_end():
        lp = it.current(); out.append((str(lp.source), bool(lp.visible), lp.dither_pattern, lp.width, bool(lp.transparent))); it.next()
    return out


def shot(name, widget=None):
    p = OUT / f'{name}.png'
    try:
        if widget is None:
            v = mw.current_view(); v.save_image(str(p), 1200, 900)
        else:
            px = widget.grab(); px.save(str(p), 'PNG')
        return p.name
    except Exception as exc:
        return f'screenshot failed: {type(exc).__name__}: {exc}'


def find_index(combo, pred):
    for i in range(qt_int(combo, 'count')):
        if pred(i):
            return i
    return -1


from klayout_power_switch_extractor.ui import probe_tool  # noqa: E402
from klayout_power_switch_extractor.ui.qtcompat import qt_get, qt_int, qt_str  # noqa: E402

# ================================================================================================ 1 manual extraction
mw.load_layout(str(COPY['bus']), 0); pump(0.5)
d = probe_tool.show_dialog(); pump(0.8)
ex = d.explorer
S['bus_view'] = mw.current_view()
S['bus_base_layers'] = layers(S['bus_view'])         # before any overlay


def manual():
    d.set_workflow('manual'); pump(0.2)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal3', mesh_um=0.25,
                 current_ma=10.0)
    pump(0.4)
    from klayout_power_switch_extractor.explorer.ledger import cp3_ledger
    cp3_ledger(os.environ['PEOC_EXPLORER_LEDGER']).charge('production_manual_total', fixture='gui_session_manual',
                                                          note='manual extraction in the KLayout session (explorer_bus copy, h 0.25)')
    d.tabs.setCurrentIndex(0); d.extract_btn.click(); pump(0.3)
    d.wait_for_job(600)
    t = time.time()
    while getattr(d, 'bn_job', None) is not None and time.time() - t < 300:
        pump(0.3)
    x = d.extraction or {}
    R = (x.get('resistance') or {}).get('R_eff_ohm')
    S['manual_R'] = R; S['manual_key'] = d.inputs_key()
    return gate(solved=R is not None and R > 0, explorer_available=ex is not None) | dict(R_ohm=R, headline=head(),
                                                                                         screenshot=shot('01_manual_dialog', d))


step('01_manual_extraction', manual)


# ================================================================================================ 2 mode switch, discovery
def to_explorer():
    overlay_before = len(d.fields.markers)
    m = d.set_workflow('explorer'); pump(0.4)
    tabs = [d.tabs.tabText(i) for i in range(qt_int(d.tabs, 'count'))]
    st = dict(mode=m == 'explorer', tabs=tabs == ['Resistance Explorer', 'Field analysis'],
              manual_buttons_disabled=not qt_get(d.extract_btn, 'isEnabled') and not qt_get(d.export_btn, 'isEnabled'),
              manual_result_kept=d.extraction is not None and d.inputs_key() == S['manual_key'],
              no_field_overlay=len(d.fields.markers) == 0, layers_restored=layers(mw.current_view()) == S['bus_base_layers'])
    m2 = d.set_workflow('manual'); pump(0.4)                # round trip on the same layout: the manual result is kept
    rt = dict(back_to_manual=m2 == 'manual', manual_result_after_round_trip=d.extraction is not None
              and (d.extraction.get('resistance') or {}).get('R_eff_ohm') == S['manual_R'],
              reuse_check_after_round_trip=d.verify_current('Reuse') is None)
    m3 = d.set_workflow('explorer'); pump(0.4)
    return gate(**st, **rt, explorer_again=m3 == 'explorer') | dict(tabs=tabs, manual_overlay_markers_before=overlay_before)


step('02_switch_to_explorer', to_explorer)


def discover_unlabelled():
    mw.load_layout(str(COPY['ng10']), 1); pump(0.8)              # a NEW view: layout switch
    S['ng10_view'] = mw.current_view(); S['ng10_base_layers'] = layers(S['ng10_view'])
    d.watch_layout(); pump(0.9)
    ex.refresh_profiles('sg13g2:target'); pump(0.2)
    ex.set_layers(['Metal3']); ex.pitch.setValue(3.0); ex.side.setValue(0.3); ex.sep.setValue(1.5); ex.mesh.setValue(0.15)
    ex.roi.setText('-12,-14,18,19'); ex.mk.setText(''); ex.lb.setText(''); ex.man.setText(''); ex.excl.setText('')
    ex.acc_a.setText(''); ex.acc_b.setText('')
    pump(0.2)
    started = ex.discover()
    done = wait_job(180)
    disc = ex.discovery or {}
    cnt = disc.get('counts') or {}
    S['n_cands'] = len(ex.cands or [])
    return gate(started=bool(started), finished=done, candidates=S['n_cands'] == 24, all_grid=cnt.get('by_origin') == {'GRID': 24},
                rejected_recorded=sum((cnt.get('rejected_by_reason') or {}).values()) > 0,
                unsearched_recorded=disc.get('unsearched') is not None, table_rows=qt_int(ex.ctable, 'rowCount') == S['n_cands'],
                preview_markers=len(ex.markers) >= S['n_cands'], source_unchanged=sha(COPY['ng10']) == H0['ng10'],
                stable_ids=all(len(c.stable_id) >= 16 for c in ex.cands or [])) | dict(
        counts=cnt, unsearched=disc.get('unsearched'), headline=head(), screenshot_view=shot('02_discovery_preview'),
        screenshot_panel=shot('02_discovery_panel', d))


step('03_discovery_unlabelled_ps_ng10', discover_unlabelled)


# ================================================================================================ 3 exhaustive + cancel/resume
def exhaustive_cancel_resume():
    ex.mode.setCurrentIndex(0); ex.subset.setChecked(True)
    rows = list(range(0, 6)) + list(range(11, 17))
    got = ex.select_candidate_rows(rows); pump(0.2)
    cfg = ex.config()
    ex.run_preflight(); wait_job(180)
    pf = ex.preflight_rec or {}
    S['pf_exh'] = pf
    ex.evaluate()
    state = dict(cancelled=False)

    def maybe_cancel():
        if not state['cancelled'] and ex.job is not None and len(ex.job.records()) >= 3:
            ex.cancel(); state['cancelled'] = True; state['records_at_cancel'] = len(ex.job.records())
    done = wait_job(900, maybe_cancel)
    r1 = ex.result or {}
    recs = r1.get('records') or []
    canc = [x for x in recs if x['status'] == 'CANCELLED']
    ranked_ids = {(y['a'], y['b']) for g in r1.get('rankings') or [] for y in g['ranked']}
    part = dict(completion=r1.get('completion'), cancelled=len(canc), ok=sum(1 for x in recs if x['status'] == 'OK'),
                cancelled_never_open=all(x['status'] == 'CANCELLED' for x in canc), cancelled_not_ranked=not any((x['a'], x['b']) in ranked_ids for x in canc),
                resume_enabled=bool(qt_get(ex.resume_btn, 'isEnabled')), headline=head())
    shot('03_partial_panel', d)
    ex.evaluate(resume=True); done2 = wait_job(900)
    r2 = ex.result or {}
    recs2 = r2.get('records') or []
    cls = {}
    for x in recs2:
        cls[x['status']] = cls.get(x['status'], 0) + 1
    S['exh'] = r2
    ranked2 = {(y['a'], y['b']) for g in r2.get('rankings') or [] for y in g['ranked']}
    refused = [x for x in recs2 if x['status'] != 'OK']
    return gate(subset_rows=got == rows, preflight_ok=bool(pf.get('ok')), requested_66=pf.get('requested_pairs') == 66,
                cancel_sent=state['cancelled'], partial=part['completion'] == 'CANCELLED' and part['cancelled'] > 0,
                cancelled_never_open=part['cancelled_never_open'], cancelled_not_ranked=part['cancelled_not_ranked'],
                resumed_complete=done and done2 and r2.get('completion') == 'COMPLETE', all_66=len(recs2) == 66,
                none_cancelled=cls.get('CANCELLED', 0) == 0, refused_not_ranked=not any((x['a'], x['b']) in ranked2 for x in refused),
                open_states_separate=sum(v for k, v in cls.items() if k.startswith('OPEN') or k == 'DISCONNECTED') > 0,
                labels=r2.get('labels') == ['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL'],
                scope_statement=bool(r2.get('scope_statement'))) | dict(
        preflight=dict(requested_pairs=pf.get('requested_pairs'), estimate=pf.get('estimate'), refusals=pf.get('refusals')),
        records_at_cancel=state.get('records_at_cancel'), partial=part, status_counts=cls, coverage=r2.get('coverage'),
        near_tie_groups=[g.get('near_tie_groups') for g in r2.get('rankings') or []], tie_basis=r2.get('tie_basis'),
        n_ranking_groups=len(r2.get('rankings') or []), headline=head(), screenshot=shot('04_exhaustive_panel', d))


if PHASE == 'full':
    step('04_exhaustive_cancel_partial_resume', exhaustive_cancel_resume)


# ================================================================================================ 4 map
def ref_map():
    ex.subset.setChecked(False)
    ex.mode.setCurrentIndex(2)
    ref_i = 17                                              # C18 (drain-side Metal3 pad, 9.0, 13.0)
    ex.ref.setCurrentIndex(ref_i); pump(0.2)
    S['ref'] = ex.cands[ref_i].stable_id
    ex.run_preflight(); wait_job(180)
    pf = ex.preflight_rec or {}
    ex.evaluate(); done = wait_job(900)
    r = ex.result or {}
    S['map'] = r
    recs = r.get('records') or []
    cls = {}
    for x in recs:
        cls[x['status']] = cls.get(x['status'], 0) + 1
    n_markers = len(ex.markers)
    legend = qt_str(ex.legend)
    return gate(preflight_ok=bool(pf.get('ok')), queries=pf.get('requested_pairs') == 23, done=done and r.get('completion') == 'COMPLETE',
                mode_map=r.get('mode') == 'map' and r.get('reference') == S['ref'], drawn=n_markers >= 23,
                legend_ohm='Ω' in legend, open_separate=sum(v for k, v in cls.items() if k.startswith('OPEN') or k == 'DISCONNECTED') > 0) | dict(
        status_counts=cls, markers=n_markers, legend=legend[:600], headline=head(), screenshot_view=shot('05_map_view'),
        screenshot_panel=shot('05_map_panel', d))


if PHASE == 'full':
    step('05_reference_map', ref_map)


def selection():
    ex.select_pair_row(0); pump(0.3)
    from_table = list(ex.selected)
    c = ex.cands[12]                                       # C13 (6.0, 10.0): pick inside its footprint
    xs = [p[0] for p in c.footprint]; ys = [p[1] for p in c.footprint]
    picked = ex.pick_at(sum(xs) / len(xs), sum(ys) / len(ys)); pump(0.3)
    miss = ex.pick_at(-100.0, -100.0)
    mode_ok = ex.set_pick_mode(True); ex.set_pick_mode(False)
    return gate(table_selects_pair=len(from_table) == 2, layout_pick_pair=picked == [S['ref'], c.stable_id], miss_no_change=miss is None,
                pick_tool_registered=bool(mode_ok)) | dict(from_table=from_table, picked=picked, label=qt_str(ex.sel_label))


if PHASE == 'full':
    step('06_selection_table_and_layout', selection)


# ================================================================================================ 5 pair verification + field
def pair_verify():
    ex.select([S['ref'], ex.cands[12].stable_id]); pump(0.2)
    ex.verify_pair(); done = wait_job(900)
    p = ex.pair or {}
    cm = p.get('common_mesh') or {}; pr = p.get('production') or {}
    S['pair'] = p
    ex.field_src.setCurrentIndex(0); ex.show_field(); pump(1.0)
    f = d.fields
    shown = dict(explorer_owned=getattr(f, 'explorer_owned', False), fs=f.fs is not None, markers=len(f.markers),
                 current_tab=d.tabs.tabText(qt_int(d.tabs, 'currentIndex')))
    shot('07_field_view'); shot('07_field_panel', d)
    ex.field_src.setCurrentIndex(1); ex.show_field(); pump(1.0)
    prod_shown = f.fs is not None and getattr(f, 'explorer_owned', False)
    warn = [str(w)[:160] for w in (getattr(f.fs, 'warnings', None) or [])][:5] if f.fs is not None else []
    return gate(done=done, ok=p.get('status') == 'OK', labels=p.get('labels') == ['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL'],
                production_ok=pr.get('status') == 'OK', separate=('R_ohm' in cm and 'R_ohm' in pr),
                difference_measured='measured_relative_difference' in pr,
                derived_copy_not_source=(pr.get('derived_copy') or {}).get('sha256') not in (H0['ng10'], None),
                field_shown=shown['explorer_owned'] and shown['fs'], production_field_shown=prod_shown,
                losses=bool(p.get('loss_contributions'))) | dict(
        common_mesh_R=cm.get('R_ohm'), production_R=pr.get('R_ohm'), measured_relative_difference=pr.get('measured_relative_difference'),
        difference_note=pr.get('difference_note'), field=shown, field_warnings=warn, fields_record=p.get('fields'), headline=head())


if PHASE == 'full':
    step('07_pair_verification_and_field', pair_verify)


# ================================================================================================ 6 clear and layer restore
def clear_restore():
    view = S['ng10_view']
    d.clear_overlay(); pump(0.4)
    after = layers(view)
    return gate(markers_cleared=len(ex.markers) == 0 and len(d.fields.markers) == 0, layers_restored=after == S['ng10_base_layers'],
                results_kept=ex.result is not None) | dict(n_layers=len(after))


if PHASE == 'full':
    step('08_clear_and_layer_restore', clear_restore)


# ================================================================================================ 7 export, save/load
def export_save_load():
    ex.draw(); pump(0.3)
    exp = WORK / 'export'
    msg = ex.export(str(exp))
    files = sorted(p.name for p in exp.iterdir()) if exp.is_dir() else []
    man = json.loads((exp / 'MANIFEST.json').read_text(encoding='utf8')) if (exp / 'MANIFEST.json').is_file() else {}
    ok_sha = all(sha(exp / f) == h for f, h in (man.get('files') or {}).items())
    for f in files:                                         # example tables for the evidence bundle
        shutil.copyfile(exp / f, OUT / f'export_{f}')
    cfgp = WORK / 'explorer_settings.json'
    ex.subset.setChecked(False); ex.mode.setCurrentIndex(2); ex.ref.setCurrentIndex(17); pump(0.2)
    ref_saved = ex.cands[17].stable_id
    s_msg = ex.save_config(str(cfgp))
    saved = json.loads(cfgp.read_text(encoding='utf8'))
    bad = WORK / 'bad_settings.json'
    bad.write_text(json.dumps(dict(saved, mesh_um=-1.0, layers=['NoSuchMetal'])), encoding='utf8')
    before = (qt_get(ex.mesh, 'value'), ex.selected_layers(), ex.result is not None)
    refused = ex.load_config(str(bad)); pump(0.2)
    unchanged = (qt_get(ex.mesh, 'value'), ex.selected_layers(), ex.result is not None) == before
    loaded = ex.load_config(str(cfgp)); pump(0.3)
    after_cfg = ex.config()
    disc_ok = bool(ex.discover()) and wait_job(180) and ex.discovery is not None
    ref_restored = ex.config()['evaluation']['reference'] == ref_saved
    shutil.copyfile(cfgp, OUT / 'example_explorer_settings.json')
    # manual settings file semantics: the manual settings save is unchanged (no explorer key in it)
    man_p = WORK / 'manual_settings.json'
    try:
        d.save_config(str(man_p))
        man_cfg = json.loads(man_p.read_text(encoding='utf8'))
        manual_clean = 'peoc.explorer_config' not in json.dumps(man_cfg)
    except Exception as exc:
        manual_clean = f'not checked: {type(exc).__name__}'
    return gate(exported=msg.startswith('Explorer export written'), files=len(files) >= 6, manifest_sha=ok_sha and bool(man.get('files')),
                saved=bool(s_msg) and saved.get('schema') == 'peoc.explorer_config/1', bad_refused=refused is None and unchanged,
                loaded=bool(loaded), round_trip=after_cfg['mesh_um'] == saved['mesh_um'] and after_cfg['layers'] == saved['layers']
                and after_cfg['pitch_um'] == saved['pitch_um'],
                discover_after_loading_map_settings=disc_ok, map_reference_restored=ref_restored) | dict(
        files=files, export_message=msg[:300], save_message=s_msg, load_head=str(loaded)[:300], manual_settings_check=manual_clean)


def small_exhaustive():
    """lifecycle phase: one exhaustive pair (C12-C13; 1 solve) so that export carries a result (no map is repeated)."""
    ex.mode.setCurrentIndex(0); ex.subset.setChecked(True); ex.select_candidate_rows([11, 12]); pump(0.2)
    ex.run_preflight(); wait_job(180)
    ex.evaluate(); done = wait_job(600)
    r = ex.result or {}
    return gate(done=done, complete=r.get('completion') == 'COMPLETE', one_pair=len(r.get('records') or []) == 1) | dict(
        records=[{k: x.get(k) for k in ('status', 'R', 'residual')} for x in r.get('records') or []])


if PHASE == 'lifecycle':
    step('04b_small_exhaustive_for_export', small_exhaustive)
step('09_export_save_load', export_save_load)


# ================================================================================================ 8 completion while minimised
def minimised_completion():
    """A job that completes while the window is minimised draws nothing (discovery normally draws its preview)."""
    ex.clear_graphics(); base = layers(S['ng10_view'])
    started = ex.discover()
    d.showMinimized(); pump(0.4)
    done = wait_job(300)
    pump(0.5)
    st = dict(markers=len(ex.markers), may_draw=d.may_draw(), discovery_kept=ex.discovery is not None,
              layers_same=layers(S['ng10_view']) == base, headline=head())
    d.showNormal(); pump(0.6)
    drawn = ex.draw(); pump(0.3)
    st['markers_after_draw'] = len(ex.markers)
    return gate(started=bool(started), done=done, no_auto_overlay=st['markers'] == 0, minimised=st['may_draw'] is False,
                result_kept=st['discovery_kept'], layers_untouched=st['layers_same'],
                draw_after_restore=drawn is None and len(ex.markers) > 0) | st


step('10_completion_while_minimised', minimised_completion)


# ================================================================================================ 9 stale refusal
def stale_geometry():
    ex.clear_graphics()
    had = ex.discovery is not None and ex.frozen is not None
    ly = S['ng10_view'].active_cellview().layout(); top = S['ng10_view'].active_cellview().cell
    li = ly.layer(30, 0)                                    # Metal3: solve-relevant
    top.shapes(li).insert(pya.DBox(9.0, 12.0, 9.5, 12.5)); pump(0.2)
    d.watch_layout(); pump(1.0)
    invalid = had and ex.discovery is None and ex.frozen is None
    draw = ex.draw()
    exp = ex.export(str(WORK / 'export_stale'))
    return gate(invalidated_on_edit=invalid, draw_refused=ex.discovery is None and len(ex.markers) == 0,
                export_refused=str(exp).startswith('Export refused'), source_unchanged=sha(COPY['ng10']) == H0['ng10']) | dict(
        headline=head(), draw=str(draw)[:200], export=str(exp)[:200])


step('11_stale_geometry_edit', stale_geometry)


def stale_profile_and_file():
    # undo the in-memory edit by reloading the copy (fresh layout), rediscover, then change the profile
    mw.load_layout(str(COPY['ng10']), 0); pump(0.8); S['ng10_view'] = mw.current_view()
    d.watch_layout(); pump(0.9)
    ex.refresh_profiles('sg13g2:target'); ex.set_layers(['Metal3']); pump(0.2)
    ex.discover(); wait_job(180)
    have = ex.discovery is not None
    keys = [s['key'] for s in ex._specs]
    other = next((k for k in keys if k != 'sg13g2:target' and k.startswith('sg13g2')), None) or next(k for k in keys if k != 'sg13g2:target')
    ex.tech.setCurrentIndex(keys.index(other)); pump(0.4)
    g1 = ex.verify('Draw', clear=False)
    ex.draw()
    prof_refused = ex.discovery is None or (g1 is not None)
    # file change on disk (a copy of the copy is modified; the view's file changes)
    ex.tech.setCurrentIndex(keys.index('sg13g2:target')); pump(0.3)
    ex.set_layers(['Metal3']); ex.discover(); wait_job(180)
    have2 = ex.discovery is not None
    with open(COPY['ng10'], 'ab') as fh:                    # the analysed SOURCE COPY changes on disk (original untouched)
        fh.write(b'\0' * 2048)
    g2 = ex.verify('Export', clear=False)
    exp = ex.export(str(WORK / 'export_file_changed'))
    return gate(discovered=have and have2, profile_change_refused=prof_refused, file_change_refused=g2 is not None and str(exp).startswith('Export refused'),
                original_unchanged=sha(SRC['ng10']) == H0['ng10']) | dict(other_profile=other, profile_refusal=str(g1)[:300],
                                                                          file_refusal=str(g2)[:300], export=str(exp)[:200])


step('12_stale_profile_and_file_change', stale_profile_and_file)


# ================================================================================================ 10 back to manual, shutdown
def back_to_manual():
    mw.select_view([i for i in range(mw.views()) if mw.view(i) is S['bus_view']][0]); pump(0.5)
    d.watch_layout(); pump(0.9)
    m = d.set_workflow('manual'); pump(0.4)
    tabs = [d.tabs.tabText(i) for i in range(qt_int(d.tabs, 'count'))]
    return gate(mode=m == 'manual', tabs=tabs[:2] == ['Extraction', 'Field analysis'], explorer_graphics_released=len(ex.markers) == 0,
                manual_extract_enabled=bool(qt_get(d.extract_btn, 'isEnabled'))) | dict(
        tabs=tabs, headline=head(), manual_result_after_layout_switches=d.extraction is not None,
        note='unchanged rc6 manual behaviour: selecting another layout clears the manual result; the mode round trip on '
             'the same layout keeps it (step 02)')


step('13_back_to_manual', back_to_manual)


def shutdown_cleanup():
    d.set_workflow('explorer'); pump(0.3)
    mw.select_view([i for i in range(mw.views()) if mw.view(i) is S['ng10_view']][0]); pump(0.5); d.watch_layout(); pump(0.9)
    shutil.copyfile(SRC['ng10'], WORK / 'PS_NG10_b.gds')
    mw.load_layout(str(WORK / 'PS_NG10_b.gds'), 0); pump(0.8); d.watch_layout(); pump(0.9)
    ex.refresh_profiles('sg13g2:target'); ex.set_layers(['Metal3']); pump(0.2)
    ex.discover(); pump(1.5)
    pid = ex.job.proc.pid if ex.job is not None else None
    log['worker_pid_at_shutdown'] = pid
    d.shutdown(); pump(0.5)
    return gate(worker_was_running=pid is not None, job_cleared=ex.job is None) | dict(pid=pid)


step('14_shutdown_with_running_worker', shutdown_cleanup)

log['originals_sha256_after'] = {k: sha(p) for k, p in SRC.items()}
log['originals_unchanged'] = log['originals_sha256_after'] == H0
log['explorer_events'] = ex.events[-80:]
save()
app.exit(0)
