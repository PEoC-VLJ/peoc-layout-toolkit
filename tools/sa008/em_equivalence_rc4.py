"""rc4 evidence: EM screening (and bottleneck report) of the background worker == the dialog's in-process path.

Run in KLayout (GUI, user configuration):  klayout_app -e -rm tools/sa008/em_equivalence_rc4.py
For every case the SAME dialog extracts twice on the same layout and settings:
  1. in process (d.background = False: the rc3 code path, GUI thread),
  2. in the background worker (d.background = True: klayout_app -b, result by pickle),
and every EM classification is compared item by item (cross-sections, vias, via arrays, pieces, contacts, counts, overall
status), plus R, field id and the bottleneck rankings. Output: docs/SA-008/session_rc4/em_equivalence.json
"""
import hashlib
import json
import os
import shutil
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(os.environ.get('PEOC_REPO') or Path(__file__).resolve().parents[2])
OUT = ROOT / 'docs/SA-008/session_rc4'; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / 'validation/sa008/em_equivalence'; WORK.mkdir(parents=True, exist_ok=True)
app = pya.Application.instance(); mw = app.main_window()
SRC = dict(passive=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds', modified=ROOT / 'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds',
           nmos=ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', ng50=ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H0 = {k: sha(p) for k, p in SRC.items()}
log = dict(schema='peoc.em_equivalence/1', scripted=True, cases=[], errors=[])


def pump(s=0.5):
    end = time.time() + s
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def r6(x):
    return None if x is None else float(f'{x:.12g}')


def classification(em):
    """Every individual EM classification of a report, as comparable records."""
    if em is None:
        return None
    return dict(
        status=em.get('status'), counts=em.get('counts'), reason=em.get('reason'),
        sections=[(s.get('layer_name'), s.get('net'), [r6(v) for v in (s.get('p0_um') or [])], [r6(v) for v in (s.get('p1_um') or [])],
                   s.get('status'), r6(s.get('utilisation'))) for s in em.get('sections', [])],
        vias=[(v.get('cut_id'), v.get('cut_name'), v.get('net'), v.get('status'), r6(v.get('utilisation'))) for v in em.get('vias', [])],
        arrays=[(a.get('cut_name') or a.get('cut_layer'), a.get('net'), a.get('n_cuts'), a.get('status')) for a in em.get('arrays', [])],
        pieces=[(p.get('layer_name') or p.get('layer'), p.get('net'), p.get('status')) for p in (em.get('pieces') or []) if isinstance(p, dict)],
        contacts=(em.get('contacts') or {}).get('status'))


def max_util_diff(a, b):
    d = 0.0
    for key in ('sections', 'vias'):
        for x, y in zip(a[key], b[key]):
            if x[-1] is not None and y[-1] is not None:
                d = max(d, abs(x[-1] - y[-1]))
    return d


def snapshot(d, mos):
    x = d.extraction
    if x is None:
        raise RuntimeError(f'no result; headline: {d.headline.text!r}; details: {d.output.toPlainText()[:600]!r}')
    R = x['point']['R_DS_on_ohm'] if mos else x['resistance']['R_eff_ohm']
    fs = d.fields.fs
    return dict(R=R, field_id=fs.field_id if fs else None, em=classification(d.fields.em),
                bottlenecks=(d.fields.bottlenecks or {}).get('rankings'))


def run_case(d, name, path, current_ma=None):
    only = os.environ.get('PEOC_EQ_CASES')
    if only and not any(t.strip() and t.strip() in name for t in only.split(';')):
        return
    case = dict(name=name)
    try:
        p = WORK / Path(path).name; shutil.copyfile(path, p)
        mw.load_layout(str(p), 1); pump(2.0); pya.LayoutView.current().max_hier(); pump(0.5)
        d.tabs.setCurrentIndex(0); pump(0.5)
        d.example_btn.click(); pump(0.8)
        if current_ma is not None:
            d.current.setValue(current_ma); pump(0.3)
        mos = d._mos()
        # 1) in process (GUI thread; the rc3 path)
        d.background = False; t = time.time()
        d.extract_btn.click(); pump(0.5)
        case['in_process_wall_s'] = round(time.time() - t, 1)
        a = snapshot(d, mos)
        # 2) background worker (rc4 default), then wait for the deferred bottleneck report
        d.background = True; t = time.time()
        d.extract_btn.click(); pump(0.3); d.wait_for_job(1800)
        while getattr(d, 'bn_job', None) is not None and time.time() - t < 1800:
            pump(0.3)
        case['worker_wall_s'] = round(time.time() - t, 1)
        b = snapshot(d, mos)
        case.update(
            R_in_process=a['R'], R_worker=b['R'], R_identical=a['R'] == b['R'],
            field_id_in_process=a['field_id'], field_id_worker=b['field_id'], field_id_identical=a['field_id'] == b['field_id'],
            em_status_in_process=a['em'] and a['em']['status'], em_status_worker=b['em'] and b['em']['status'],
            em_counts_in_process=a['em'] and a['em']['counts'], em_counts_worker=b['em'] and b['em']['counts'],
            n_sections=len(a['em']['sections']) if a['em'] else 0, n_vias=len(a['em']['vias']) if a['em'] else 0,
            n_arrays=len(a['em']['arrays']) if a['em'] else 0,
            em_classifications_identical=a['em'] == b['em'],
            max_abs_utilisation_difference=max_util_diff(a['em'], b['em']) if a['em'] and b['em'] else None,
            bottleneck_rankings_identical=a['bottlenecks'] == b['bottlenecks'],
            bottlenecks_present=dict(in_process=a['bottlenecks'] is not None, worker=b['bottlenecks'] is not None),
            classifications_in_process=a['em'], classifications_worker=b['em'])
        case['equivalent'] = bool(case['R_identical'] and case['field_id_identical'] and case['em_classifications_identical']
                                  and case['bottleneck_rankings_identical'])
    except Exception:
        case['error'] = traceback.format_exc(); log['errors'].append(f'{name}: ' + case['error'])
    log['cases'].append(case)
    (OUT / 'em_equivalence.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
    while mw.views() > 0:
        mw.close_current_view(); pump(0.3)


def main():
    try:
        mw.load_layout(str(WORK.parent / 'session_rc4' / 'drain_bus_probes.gds') if (WORK.parent / 'session_rc4' / 'drain_bus_probes.gds').is_file()
                       else str(SRC['passive']), 0); pump(1.5)
        mw.menu().action('tools_menu.peoc_extractor').trigger(); pump(2.0)
        d = next(w for w in pya.QApplication.topLevelWidgets() if isinstance(w, pya.QDialog) and w.isVisible()
                 and w.windowTitle.startswith('Power-transistor resistance extractor'))
        log['version'] = d.windowTitle
        while mw.views() > 0:
            mw.close_current_view(); pump(0.3)
        for _ in range(int(os.environ.get('PEOC_EQ_REPEAT', '1'))):        # debugging aid: repeat the passive pair
            run_case(d, 'passive drain bus, physical I_A = 1 mA', SRC['passive'], current_ma=1.0)
            run_case(d, 'passive drain bus, NORMALISED (I_A = 0)', SRC['passive'], current_ma=0.0)
        run_case(d, 'passive modified (Metal2 +0.1 um), I_A = 1 mA', SRC['modified'], current_ma=1.0)
        run_case(d, 'NMOS NG1 W5 L0.13, V_DS 0.1 V, V_GS 1.2 V', SRC['nmos'])
        run_case(d, 'PS_NG50, V_DS 0.1 V, V_GS 1.2 V', SRC['ng50'])
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        log['sources_unchanged'] = {k: sha(p) == H0[k] for k, p in SRC.items()}
        log['all_equivalent'] = bool(log['cases']) and all(c.get('equivalent') for c in log['cases'])
        (OUT / 'em_equivalence.json').write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
        app.exit(0)


_peoc_eq_timer = pya.QTimer(); _peoc_eq_timer.setSingleShot(True)
_peoc_eq_timer.timeout = main; _peoc_eq_timer.start(5000)
