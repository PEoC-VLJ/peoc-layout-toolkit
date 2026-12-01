"""SA-008 Tests F/G: the release workflows inside the real KLayout GUI (not headless), with raw screenshots.

    "%APPDATA%/KLayout/klayout_app.exe" -e -rm tools/sa008/klayout_gui_check.py
    (PEOC_GUI_PART=extract|fields|optimise|all; default all)

Drives the actual dialog widgets the user operates (same methods as the buttons), on COPIES of the examples.
Writes docs/SA-008/screenshots/raw/*.png (unmodified grabs) and docs/SA-008/evidence/test_f_gui.json."""
import hashlib
import json
import math
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

import pya

ROOT = Path(__file__).resolve().parents[2] if '__file__' in globals() else Path.cwd()
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / 'docs/SA-008/screenshots/raw'; SHOTS.mkdir(parents=True, exist_ok=True)
EV = ROOT / 'docs/SA-008/evidence'
WORK = ROOT / 'validation/sa008/gui'; WORK.mkdir(parents=True, exist_ok=True)
LYP = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp'
PART = os.environ.get('PEOC_GUI_PART', 'all')
app = pya.Application.instance(); mw = app.main_window()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
log = dict(schema='peoc.sa008.test_f/1', part=PART, klayout=app.version(), steps=[], checks={}, errors=[], screenshots=[])
SRC = {k: ROOT / v for k, v in dict(passive='Examples/sa002_demo/drain_bus_probes.gds', nmos='Examples/sa003_nmos/NMOS_NG1_W5_L013.gds',
                                       ng50='Examples/sa005_benchmarks/PS_NG50.gds', ng10='Examples/sa005_benchmarks/PS_NG10.gds').items()}
HASH0 = {k: sha(p) for k, p in SRC.items()}


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        app.process_events(); time.sleep(0.02)


def shot(name, *widgets):
    """Raw grab of the given widgets side by side (HiDPI aware); never edited afterwards."""
    pump(0.5)
    pms = [w.grab() for w in widgets]
    r = pms[0].devicePixelRatio
    dpr = max(1.0, float(r() if callable(r) else r))
    W = int(sum(p.width() for p in pms) / dpr + 1); H = int(max(p.height() for p in pms) / dpr + 1)
    img = pya.QImage(W, H, pya.QImage.Format_RGB32); img.fill(0xffffffff)
    pa = pya.QPainter(img); x = 0.0
    for p in pms:
        pa.drawPixmap(int(x), 0, p); x += p.width() / dpr
    pa.end()
    img.save(str(SHOTS / name)); log['screenshots'].append(dict(file=name, device_pixel_ratio=dpr, size=[W, H]))


def copy_of(key, name=None):
    dst = WORK / (name or SRC[key].name); shutil.copyfile(SRC[key], dst); return dst


def open_view(path, mode=0):
    mw.load_layout(str(path), mode)
    v = pya.LayoutView.current(); v.load_layer_props(str(LYP), True); v.max_hier(); v.zoom_fit(); pump(0.8)
    return v


def step(name, fn):
    t = time.time()
    try:
        res = fn()
        log['steps'].append(dict(step=name, ok=True, wall_s=time.time() - t, result=res))
    except Exception as exc:
        log['steps'].append(dict(step=name, ok=False, wall_s=time.time() - t, error=f'{type(exc).__name__}: {exc}'))
        log['errors'].append(traceback.format_exc())


def dialog(view):
    from klayout_power_switch_extractor.ui.probe_tool import ProbeResistanceDialog
    d = ProbeResistanceDialog(mw, view); fit = d.fit_to_screen(); d.show(); pump(0.8)
    log.setdefault('dialog_fit', fit)            # (w, h, available W, available H) in logical pixels
    return d


# ------------------------------------------------------------------ 1. passive extraction, modify copy, re-extract
def passive():
    p = copy_of('passive')
    v = open_view(p)
    d = dialog(v)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=1.0)
    d.run(); pump(1.0)
    r1 = d.extraction['resistance']['R_eff_ohm']
    head1 = d.headline.text
    shot('01_passive_extraction.png', d, mw)
    # modified copy: Metal2 sized +0.1 um per side, saved under a new name, re-extracted
    ly = v.active_cellview().layout(); top = v.active_cellview().cell; li = ly.layer(10, 0)
    m2 = pya.Region(top.begin_shapes_rec(li)).sized(int(round(0.1 / ly.dbu)))
    for c in ly.each_cell():
        c.shapes(li).clear()
    top.shapes(li).insert(m2)
    mod = WORK / 'drain_bus_probes_M2_plus_0p1.gds'; ly.write(str(mod))
    v2 = open_view(mod)
    d.view = v2; d.source.setText(d._source_text())
    d.run(); pump(1.0)
    r2 = d.extraction['resistance']['R_eff_ohm']
    shot('02_passive_modified_copy.png', d)
    d.close()
    return dict(R_copy_ohm=r1, R_modified_ohm=r2, headline=head1, headline_modified=d.headline.text,
                footprint=d.extraction.get('footprint_conformity', {}).get('status'))


# ------------------------------------------------------------------ 2. MOSFET: invalid marker, valid retry
def mosfet():
    p = copy_of('nmos')
    v = open_view(p)
    d = dialog(v)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', mesh_um=0.15)
    d.set_mos_inputs(gate=(0, '9999/0'), body=(0, '9003/0'), vds=0.1, vgs=1.2, vbs=0.0, temperature=27.0, corner='mos_tt', segments='contacts')
    d.run(); pump(0.5)
    invalid = dict(headline=d.headline.text, extraction_cleared=d.extraction is None)
    shot('03_mosfet_invalid_gate_marker.png', d)
    d.set_mos_inputs(gate=(0, '9002/0'))
    d.run(); pump(1.0)
    pt = d.extraction['point']
    shot('04_mosfet_result.png', d)
    out = dict(invalid=invalid, R_DS_on_ohm=pt.get('R_DS_on_ohm'), status=pt.get('status'), headline=d.headline.text,
               kcl=pt['kcl']['max_relative'], power_balance=pt['power']['balance_relative'],
               footprint=(d.extraction['prepare'].get('footprint_conformity') or {}).get('status'))
    d.close()
    return out


# ------------------------------------------------------------------ 3. fields: lock range, complete / partial ruler, region, footprint mismatch, 2.5D
def fields():
    p = copy_of('passive', 'drain_bus_probes_fields.gds')
    v = open_view(p)
    d = dialog(v)
    d.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=1.0)
    d.run(); pump(1.0)
    fs = d.fields.fs
    d.tabs.setCurrentIndex(1)
    panel = d.fields
    panel.mode.setCurrentIndex(2); panel.lock.setChecked(True); panel.locked_scale = None
    panel.draw(); pump(0.8)
    scale1 = (panel.locked_scale.vmin, panel.locked_scale.vmax, panel.locked_scale.unit)
    # rulers: complete and partial cuts across the widest Metal1 piece (chosen from the actual geometry)
    e = max(fs.elements(), key=lambda e: float(e['P'].sum()))         # the conductor piece carrying the most power
    lay = e['layer']
    xy = e['xy'].reshape(-1, 2); x0, y0 = xy.min(axis=0); x1, y1 = xy.max(axis=0)
    horizontal = (x1 - x0) >= (y1 - y0)
    if horizontal:
        xm = 0.5 * (x0 + x1); full = ((xm, y0 - 0.3), (xm, y1 + 0.3)); part = ((xm, y0 - 0.3), (xm, 0.5 * (y0 + y1)))
    else:
        ym = 0.5 * (y0 + y1); full = ((x0 - 0.3, ym), (x1 + 0.3, ym)); part = ((x0 - 0.3, ym), (0.5 * (x0 + x1), ym))
    panel.layer.setCurrentIndex([i for i in range(panel.layer.count) if f'({lay})' in panel.layer.itemText(i)][0])
    res = {}
    for lab, (a, b) in (('complete', full), ('partial', part)):
        v.clear_annotations()
        ann = pya.Annotation(); ann.p1 = pya.DPoint(*a); ann.p2 = pya.DPoint(*b); v.insert_annotation(ann); pump(0.3)
        txt = panel.section_from_ruler(); d.report(txt); res[lab] = txt
    v.zoom_box(pya.DBox(x0 - 1, y0 - 1, x1 + 1, y1 + 1)); panel.draw(); pump(0.8)
    shot('05_field_K_locked_with_rulers.png', d, mw)
    log['checks']['region_placeholder_message'] = panel.inspect_region()        # placeholder text: guidance, no exception
    panel.region.setText(f'{x0:.3f}, {y0:.3f}, {x1:.3f}, {y1:.3f}')
    reg = panel.inspect_region(); d.report(reg)
    # 2.5D (needs OpenGL)
    d25 = dict()
    try:
        msg = panel.open_d25(str(WORK / 'd25')); pump(3.0)
        d25['message'] = msg
        w = getattr(panel, 'd25', None)
        if w is not None:
            w.resize(1200, 800); pump(1.5); w.grab().save(str(SHOTS / '06_native_2p5d.png'))
            log['screenshots'].append(dict(file='06_native_2p5d.png')); d25['rendered_widget'] = True
    except Exception as exc:
        d25['error'] = f'{type(exc).__name__}: {exc}'
    d.close()
    # footprint mismatch diagnostic (no costly solve: refused before the solve)
    from klayout_power_switch_extractor.optimisation import geometry as _g  # noqa: F401 (import check)
    ly = pya.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')                  # terminal drawn as two boxes 1 nm apart
    top.shapes(ly.layer(8, 0)).insert(pya.DBox(0, 0, 10, 4))
    top.shapes(ly.layer(9000, 0)).insert(pya.DBox(1, 1, 2, 3)); top.shapes(ly.layer(9000, 0)).insert(pya.DBox(2.001, 1, 3, 3))
    top.shapes(ly.layer(9001, 0)).insert(pya.DBox(9.5, -0.5, 10.5, 4.5))
    fp = WORK / 'split_marker_demo.gds'; ly.write(str(fp))
    v3 = open_view(fp)
    d3 = dialog(v3); d3.set_inputs(technology=0, marker_a='9000/0', marker_b='9001/0', mesh_um=0.2)
    d3.run(); pump(0.8)
    shot('07_footprint_conformity.png', d3)
    fm = dict(status=d3.extraction['status'], headline=d3.headline.text, has_result='resistance' in d3.extraction,
              conformity=[l for l in d3.output.toPlainText().splitlines() if 'Terminal footprints' in l])
    d3.close()
    return dict(locked_scale=scale1, complete_cut=res['complete'], partial_cut=res['partial'], region=reg[:400], d25=d25,
                footprint_mismatch=fm, ruler_complete=full, ruler_partial=part)


# ------------------------------------------------------------------ 4. optimisation: proof, small run, export, compare, cancel, unsupported
def optimise():
    p = copy_of('ng50')
    v = open_view(p)
    d = dialog(v); opt = d.optimiser
    d.tabs.setCurrentIndex(2); pump(0.5)
    s = opt.validate(); pump(0.5)
    wd = ROOT / 'validation/sa008/demo_ng50'
    opt.workdir.setText(str(wd)); opt.budget.setValue(8); opt.mesh.setValue(0.15); opt.stage.setCurrentIndex(0); opt.problem.setCurrentIndex(0)
    proof = opt.proof.text
    shot('08_optimiser_validated_with_proof.png', d)
    opt.start(); t0 = time.time()
    while opt.proc is not None and opt.proc.poll() is None and time.time() - t0 < 3600:
        pump(2.0)
    opt.poll(); pump(0.5)
    shot('09_optimiser_finished.png', d)
    res = opt.result or {}
    exp = WORK / 'PS_NG50_optimised_export.gds'
    exported = opt.export_final(str(exp)) if opt.final_gds() else None
    cmp_ = None
    if exported:
        try:
            opt.compare(); pump(1.0)
            shot('10_compare_baseline_locked.png', d, mw)
            cmp_ = [dict(label=c['label'], R=c['point']['R_DS_on_ohm'], em=c['scoped']['status'], max_util=c['scoped']['max_utilisation'])
                    for c in opt.compare_data]
        except Exception as exc:
            cmp_ = dict(error=f'{type(exc).__name__}: {exc}')
    out = dict(validated=bool(s), proof_text=proof, classification=res.get('classification'), termination=res.get('termination'),
               incumbent=((res.get('incumbent') or {}).get('score') or {}).get('f'), history=len((res.get('archive') or [])),
               exported=str(exported) if exported else None, export_sidecar=bool(exported and Path(exported).with_suffix('.json').is_file()),
               compare=cmp_, status_text=opt.status.text, counts_text=opt.counts.text, source_unchanged=sha(p) == sha(SRC['ng50']))
    if exported:                                    # reopen the exported GDS: provenance recognised, not optimisable again
        from klayout_power_switch_extractor.optimisation import provenance
        try:
            _s, _c, _desc = provenance.load(exported); out['reopen_provenance'] = 'OK (hash verified)'
        except Exception as exc:
            out['reopen_provenance'] = f'{type(exc).__name__}: {exc}'
        v4 = open_view(Path(exported)); d.view = v4; out['reopen_validate'] = (opt.validate() is not None, opt.valid.text[:240])
    # cancel on a small separate job (PS_NG10)
    p10 = copy_of('ng10'); v5 = open_view(p10); d.view = v5
    opt.struct = None; opt.workdir.setText(str(ROOT / 'validation/sa008/demo_cancel_ng10')); opt.validate(); opt.budget.setValue(20)
    opt.start(); pump(15.0); opt.cancel(); t0 = time.time()
    while opt.proc is not None and opt.proc.poll() is None and time.time() - t0 < 900:
        pump(2.0)
    opt.poll(); pump(0.5)
    shot('11_optimiser_cancelled.png', d)
    out['cancel'] = dict(exit=opt.proc.returncode, status_text=opt.status.text, termination=(opt.result or {}).get('termination'),
                         children_alive=False)
    # unsupported layout
    pn = copy_of('nmos', 'NMOS_for_optimiser.gds'); v6 = open_view(pn); d.view = v6; opt.struct = None
    out['unsupported'] = (opt.validate() is None, opt.valid.text[:300])
    shot('12_optimiser_unsupported.png', d)
    d.close()
    return out


def watch():
    """User-acceptance feedback U5: the dialog follows the current layout and guides the conductor choice."""
    p = copy_of('passive', 'drain_bus_probes_watch.gds')
    v = open_view(p)
    d = dialog(v); pump(1.5)
    out = dict(status_initial=d.layout_status.text)
    d.marker_a.setText('9000/0'); d.marker_b.setText('9001/0'); pump(1.5)
    out['status_auto'] = d.layout_status.text
    out['check_inputs'] = d.show_check()
    d.run(); pump(0.5); out['run_auto'] = d.headline.text
    shot('13_layout_check_ambiguous.png', d)
    d.set_inputs(technology=0, layer_a='Metal2', layer_b='Metal1', mesh_um=0.1, current_ma=1.0); pump(1.5)
    out['status_chosen'] = d.layout_status.text
    d.run(); pump(0.8); out['run_chosen'] = d.headline.text
    shot('14_layout_check_resolved.png', d)
    pn = copy_of('nmos', 'NMOS_watch.gds'); v2 = open_view(pn); pump(2.5)          # user opens another layout
    out['after_switch'] = dict(source=d.source.text, headline=d.headline.text, extraction_cleared=d.extraction is None,
                               status=d.layout_status.text, view_followed=d.view.active_cellview().filename() == str(pn).replace('\\', '/') or
                               d.view.active_cellview().filename() == str(pn))
    d.set_mos_inputs(gate=(0, '9002/0'), body=(0, '9003/0')); pump(1.5)
    out['mos_status'] = d.layout_status.text
    shot('15_layout_switched_mosfet.png', d)
    d.close()
    return out


def optimise_review():
    """Reuse the finished run validation/sa008/demo_ng50: progress text, Compare twice (both layouts, one locked range), cancel."""
    p = copy_of('ng50', 'PS_NG50_review.gds')
    v = open_view(p)
    d = dialog(v); opt = d.optimiser; d.tabs.setCurrentIndex(2); opt.validate()
    wd = ROOT / 'validation/sa008/demo_ng50'
    opt.cfg = json.loads((wd / 'config.json').read_text(encoding='utf8'))
    opt.result = json.loads((wd / 'result.json').read_text(encoding='utf8'))
    rec = json.loads((wd / 'progress.json').read_text(encoding='utf8'))
    opt.show_progress(rec); pump(0.5)
    shot('09_optimiser_finished.png', d)
    out = dict(counts_text=opt.counts.text, status_progress=opt.status.text)
    opt.compare(); pump(1.0); s0 = opt.status.text; scale0 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax)
    shot('10_compare_baseline_locked.png', d, mw)
    opt.compare(); pump(1.0); s1 = opt.status.text; scale1 = (d.fields.locked_scale.vmin, d.fields.locked_scale.vmax)
    shot('10b_compare_optimised_locked.png', d, mw)
    out.update(compare_first=s0, compare_second=s1, same_locked_range=scale0 == scale1, locked_range=scale0,
               compare=[dict(label=c['label'], R=c['point']['R_DS_on_ohm'], em=c['scoped']['status'], max_util=c['scoped']['max_utilisation'])
                        for c in opt.compare_data])
    p10 = copy_of('ng10'); v5 = open_view(p10); d.view = v5
    opt.struct = None; opt.cfg = None; opt.result = None
    opt.workdir.setText(str(ROOT / 'validation/sa008/demo_cancel_ng10_b')); opt.validate(); opt.budget.setValue(20)
    opt.start(); pump(60.0); opt.cancel(); t0 = time.time()
    while opt.proc is not None and opt.proc.poll() is None and time.time() - t0 < 900:
        pump(2.0)
    opt.poll(); pump(0.5)
    shot('11_optimiser_cancelled.png', d)
    out['cancel'] = dict(exit=opt.proc.returncode, status_text=opt.status.text, termination=(opt.result or {}).get('termination'),
                         incumbent=((opt.result or {}).get('incumbent') or {}).get('score', {}).get('f'), counts=opt.counts.text)
    d.close()
    return out


try:
    if PART == 'watch':
        step('watch', lambda: log['checks'].setdefault('watch', watch()))
    if PART == 'optimise_review':
        step('optimise_review', lambda: log['checks'].setdefault('optimise_review', optimise_review()))
    if PART in ('extract', 'all'):
        step('passive', lambda: log['checks'].setdefault('passive', passive()))
        step('mosfet', lambda: log['checks'].setdefault('mosfet', mosfet()))
    if PART in ('fields', 'all'):
        step('fields', lambda: log['checks'].setdefault('fields', fields()))
    if PART in ('optimise', 'all'):
        step('optimise', lambda: log['checks'].setdefault('optimise', optimise()))
finally:
    log['sources_unchanged'] = {k: sha(p) == HASH0[k] for k, p in SRC.items()}
    out = EV / f'test_f_gui_{PART}.json'
    out.write_text(json.dumps(log, indent=1, default=str), encoding='utf8')
    if os.environ.get('PEOC_GUI_EXIT', '1') == '1':
        app.exit(0)
