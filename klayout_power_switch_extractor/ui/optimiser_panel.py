"""SA-006 KLayout workflow: Metal3 shape optimisation tab of the probe/MOSFET extraction dialog.

The optimisation runs in a separate Python process (klayout_power_switch_extractor.optimisation.workflow)
so the GUI stays responsive; this panel writes its configuration, polls the progress file,
shows objective/constraint history and termination status, cancels through a cancel file,
exports the final GDS (never the source) only to an explicitly chosen path, and compares the
baseline with the optimised layout at the same fixed current with identical numerical colour
scales (field panel of the dialog, locked range). Unsupported layouts are reported, not
optimised."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pya

from .qtcompat import qt_get, qt_int, qt_str

ROOT = Path(__file__).resolve().parents[2]


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def default_python():
    return os.environ.get('PEOC_PYTHON') or shutil.which('python') or 'python'


class OptimiserPanel(pya.QWidget):
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dlg = dialog
        self.proc = None; self.cfg = None; self.result = None; self.struct = None; self.compare_data = []
        self.source_sha = None
        form = pya.QFormLayout()
        self.src = pya.QLabel('-'); form.addRow('Source layout', self.src)
        self.validate_btn = pya.QPushButton('Validate layout'); self.validate_btn.clicked = lambda *_: self.validate()
        self.valid = pya.QLabel('not validated'); self.valid.setWordWrap(True)
        form.addRow(self.validate_btn, self.valid)
        self.stage = pya.QComboBox()
        self.stage.addItem('Stage 1: header shapes only (4 stations, symmetric)')
        self.stage.addItem('Stage 2: header + comb-stripe lead allocation (groups near / mid / far)')
        form.addRow('Parameter family', self.stage)
        self.problem = pya.QComboBox()
        self.problem.addItem('R: minimise V_DS/I at fixed current (EM reported, not constrained)')
        self.problem.addItem('E: EM-constrained (feasibility first, then V_DS/I)')
        form.addRow('Objective / EM mode', self.problem)
        def spin(lo, hi, val, dec, suffix):
            s = pya.QDoubleSpinBox(); s.setDecimals(dec); s.setRange(lo, hi); s.setValue(val); s.setSuffix(suffix); return s
        self.i_ref = spin(0.001, 1e4, 30.0, 4, ' mA'); self.i_low = spin(0.001, 1e4, 3.75, 4, ' mA')
        form.addRow('I_ref (reference load)', self.i_ref); form.addRow('I_low (lower load)', self.i_low)
        self.point = pya.QComboBox(); self.point.addItem('optimise at I_ref'); self.point.addItem('optimise at I_low')
        form.addRow('Operating point', self.point)
        self.area = pya.QLabel('per-net Metal3 area frozen to the source (union area)'); form.addRow('Area budget', self.area)
        self.budget = pya.QSpinBox(); self.budget.setRange(1, 500); self.budget.setValue(8)
        form.addRow('Evaluation budget (distinct)', self.budget)
        self.mesh = spin(0.02, 1.0, 0.15, 3, ' um'); form.addRow('Mesh size', self.mesh)
        self.python = pya.QLineEdit(default_python()); form.addRow('Python (numpy, scipy, klayout)', self.python)
        self.workdir = pya.QLineEdit(''); form.addRow('Work directory', self.workdir)
        self.out = pya.QLineEdit(''); self.out.setPlaceholderText('empty = do not export (choose explicitly)')
        form.addRow('Output GDS (new file)', self.out)
        btns = pya.QHBoxLayout()
        self.start_btn = pya.QPushButton('Start optimisation'); self.start_btn.clicked = lambda *_: self.start()
        self.cancel_btn = pya.QPushButton('Cancel'); self.cancel_btn.clicked = lambda *_: self.cancel()
        self.export_btn = pya.QPushButton('Export final GDS...'); self.export_btn.clicked = lambda *_: self.export_final()
        self.arch_btn = pya.QPushButton('Export archive...'); self.arch_btn.clicked = lambda *_: self.export_archive()
        self.cmp_btn = pya.QPushButton('Compare baseline / optimised'); self.cmp_btn.clicked = lambda *_: self.compare()
        for b in (self.start_btn, self.cancel_btn, self.export_btn, self.arch_btn, self.cmp_btn):
            btns.addWidget(b)
        self.status = pya.QLabel('idle'); self.status.setWordWrap(True)
        self.plot = pya.QLabel(); self.plot.setMinimumHeight(170)
        self.history = pya.QPlainTextEdit(); self.history.setReadOnly(True); self.history.setMinimumHeight(160)
        box = pya.QVBoxLayout(self)
        box.addLayout(form); box.addLayout(btns); box.addWidget(self.status); box.addWidget(self.plot); box.addWidget(self.history)
        self.timer = pya.QTimer(self); self.timer.setInterval(1000); self.timer.timeout = lambda *_: self.poll()
        self.refresh_source()

    # ------------------------------------------------------------------ helpers
    def _path(self):
        try:
            p = self.dlg._cellview().filename()
            return p if p and Path(p).is_file() else None
        except Exception:
            return None

    def refresh_source(self):
        p = self._path()
        self.src.setText(p or '(no saved layout in the current view)')
        return p

    def validate(self):
        from ..optimisation import geometry as G
        p = self.refresh_source()
        if not p:
            self.valid.setText('UNSUPPORTED: the current view has no layout file'); self.struct = None; return None
        try:
            s = G.recognise(p)
        except G.UnsupportedLayout as exc:
            self.valid.setText(f'UNSUPPORTED_LAYOUT: {exc}. Only the PS_NG comb/header family is optimised; '
                               'arbitrary geometry is not.'); self.struct = None; return None
        self.struct = s
        fingers = 10 * len(s.stripes_of('S')) * s.rows
        self.i_ref.setValue(0.6 * fingers); self.i_low.setValue(0.6 * fingers / 8)
        self.valid.setText(f"SUPPORTED: {s.name}, WA = {s.wa} um, {len(s.stripes)} comb stripes, {s.rows} rows, "
                           f"Metal3 per net {s.metal3_area_by_net['S']:.3f} um^2 (frozen); {fingers} fingers assumed "
                           f"(10 per unit cell) for the default currents 0.6 / 0.075 mA per finger")
        if not qt_str(self.workdir):
            self.workdir.setText(str(ROOT / 'validation' / 'sa006' / 'gui' / f'{s.name}_{time.strftime("%Y%m%d_%H%M%S")}'))
        return s

    # ------------------------------------------------------------------ run
    def start(self):
        if self.proc is not None and self.proc.poll() is None:
            self.status.setText('already running'); return
        s = self.struct or self.validate()
        if s is None:
            return
        wd = Path(qt_str(self.workdir)); wd.mkdir(parents=True, exist_ok=True)
        out = qt_str(self.out).strip()
        if out and Path(out).resolve() == Path(s.gds).resolve():
            self.status.setText('Refused: the output must be a new file, not the source layout'); return
        self.source_sha = _sha(s.gds)
        self.cfg = dict(gds=s.gds, workdir=str(wd), stage=qt_int(self.stage, 'currentIndex') + 1,
                        problem='R' if qt_int(self.problem, 'currentIndex') == 0 else 'E', point=qt_int(self.point, 'currentIndex'),
                        currents_a=[float(qt_get(self.i_ref, 'value', 0)) * 1e-3, float(qt_get(self.i_low, 'value', 0)) * 1e-3],
                        budget=int(qt_get(self.budget, 'value', 8)), h_um=float(qt_get(self.mesh, 'value', 0.15)),
                        cache_dir=str(wd / 'cache'), progress=str(wd / 'progress.json'), cancel_file=str(wd / 'CANCEL'),
                        label=f'gui_{s.name}', output_gds=out or None)
        (wd / 'config.json').write_text(json.dumps(self.cfg, indent=1), encoding='utf8')
        self.log = open(wd / 'workflow.log', 'w', encoding='utf8')
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONHOME', 'PYTHONPATH', 'PYTHONSTARTUP')}   # KLayout's embedded
        self.proc = subprocess.Popen([qt_str(self.python), '-m', 'klayout_power_switch_extractor.optimisation.workflow', str(wd / 'config.json')],
                                     cwd=str(ROOT), stdout=self.log, stderr=subprocess.STDOUT, env=env)       # Python must not leak in
        self.t0 = time.time(); self.result = None
        self.status.setText(f'running (pid {self.proc.pid}) ...'); self.timer.start()

    def cancel(self):
        if self.cfg:
            Path(self.cfg['cancel_file']).write_text('cancel requested from the KLayout dialog', encoding='utf8')
            self.status.setText('cancellation requested: the run stops after the current evaluation; the best incumbent is kept')

    def poll(self):
        if not self.cfg:
            return
        p = Path(self.cfg['progress'])
        rec = None
        if p.is_file():
            try:
                rec = json.loads(p.read_text(encoding='utf8'))
            except Exception:
                rec = None
        done = self.proc is not None and self.proc.poll() is not None
        if rec:
            self.show_progress(rec)
        if done:
            self.timer.stop()
            try:
                self.log.close()
            except Exception:
                pass
            rp = Path(self.cfg['workdir']) / 'result.json'
            self.result = json.loads(rp.read_text(encoding='utf8')) if rp.is_file() else None
            same = _sha(self.cfg['gds']) == self.source_sha
            fin = (self.result or {}).get('final') or {}
            self.status.setText(f"finished: {(rec or {}).get('termination')} / {(rec or {}).get('classification')}; "
                                f"exit {self.proc.returncode}; source SHA-256 unchanged: {same}; final GDS: {fin.get('exported_gds') or fin.get('gds')}")

    def show_progress(self, rec):
        hist = [h for h in rec.get('history') or [] if (h.get('score') or {}).get('valid')]
        inc = rec.get('incumbent') or {}
        sc = inc.get('score') or {}
        self.status.setText(f"{rec.get('state')}: {rec.get('distinct_evaluations', 0)} / {rec.get('budget')} distinct evaluations, "
                            f"incumbent f = {sc.get('f')} ohm, feasible {sc.get('feasible')}, violation {sc.get('violation')}, "
                            f"termination {rec.get('termination')}, {rec.get('wall_s', 0):.0f} s")
        lines = ['seq  status                f [ohm]        feasible  violation   accepted']
        for h in rec.get('history') or []:
            s = h.get('score') or {}
            lines.append(f"{h['seq']:>3}  {str(h.get('status')):<20}  {str(s.get('f'))[:13]:<13}  {str(s.get('feasible')):<8}  "
                         f"{str(s.get('violation'))[:9]:<9}  {'*' if h.get('accepted') else ''}")
        self.history.setPlainText('\n'.join(lines))
        self.draw_history([h['score']['f'] for h in hist])

    def draw_history(self, fs):
        w, h = 520, 160
        img = pya.QImage(w, h, pya.QImage.Format_RGB32); img.fill(0xffffffff)
        if len(fs) >= 1:
            pa = pya.QPainter(img)
            lo, hi = min(fs), max(fs)
            span = (hi - lo) or abs(hi) * 1e-6 or 1.0
            X = lambda i: 40 + int((w - 60) * i / max(1, len(fs) - 1))
            Y = lambda v: 10 + int((h - 30) * (hi - v) / span)
            pa.setPen(pya.QPen(pya.QColor(160, 160, 160)))
            pa.drawLine(40, h - 20, w - 20, h - 20); pa.drawLine(40, 10, 40, h - 20)
            best = []
            b = None
            for v in fs:
                b = v if b is None else min(b, v); best.append(b)
            pa.setPen(pya.QPen(pya.QColor(120, 160, 220)))
            for i in range(1, len(fs)):
                pa.drawLine(X(i - 1), Y(fs[i - 1]), X(i), Y(fs[i]))
            pa.setPen(pya.QPen(pya.QColor(200, 60, 40)))
            for i in range(1, len(best)):
                pa.drawLine(X(i - 1), Y(best[i - 1]), X(i), Y(best[i]))
            pa.setPen(pya.QPen(pya.QColor(0, 0, 0)))
            pa.drawText(44, 22, f'f = V_DS/I [ohm]: {hi:.6g} (top) .. {lo:.6g} (bottom); blue = evaluated, red = best so far')
            pa.end()
        self.plot.setPixmap(pya.QPixmap.fromImage(img))

    # ------------------------------------------------------------------ outputs
    def final_gds(self):
        fin = (self.result or {}).get('final') or {}
        return fin.get('gds')

    def export_final(self, path=None):
        src = self.final_gds()
        if not src:
            self.status.setText('no final candidate yet'); return None
        if path is None:
            path = pya.QFileDialog.getSaveFileName(self, 'Save optimised layout (new file)', str(Path(src).name), 'GDS (*.gds)')
        if not path:
            return None
        if Path(path).resolve() == Path(self.cfg['gds']).resolve():
            self.status.setText('Refused: will not overwrite the source layout'); return None
        shutil.copyfile(src, path)
        prov = json.loads(Path(src).with_suffix('.json').read_text(encoding='utf8'))
        prov.update(search=dict(termination=self.result.get('termination'), classification=self.result.get('classification'),
                                config=self.cfg))
        Path(path).with_suffix('.json').write_text(json.dumps(prov, indent=1, default=str), encoding='utf8')
        self.status.setText(f'exported {path} (+ provenance JSON)')
        return path

    def export_archive(self, directory=None):
        if not self.cfg:
            return None
        if directory is None:
            directory = pya.QFileDialog.getExistingDirectory(self, 'Export candidate archive and final metrics')
        if not directory:
            return None
        d = Path(directory); d.mkdir(parents=True, exist_ok=True)
        for n in ('archive.json', 'result.json', 'config.json', 'progress.json'):
            p = Path(self.cfg['workdir']) / n
            if p.is_file():
                shutil.copyfile(p, d / n)
        return str(d)

    # ------------------------------------------------------------------ before / after
    def compute_compare(self, point=None):
        """Solve baseline and optimised layout at the same fixed current (in process)."""
        from ..optimisation import evaluate as E, geometry as G, em_scope
        from ..resistance import em_screening
        final = self.final_gds()
        if not final:
            raise RuntimeError('no optimised layout yet')
        point = qt_int(self.point, 'currentIndex') if point is None else point
        i_t = self.cfg['currents_a'][point]
        self.compare_data = []
        for label, gds in (('baseline', self.cfg['gds']), ('optimised', final)):
            from ..optimisation import provenance
            struct, _cand, desc = provenance.load(gds)
            ev = E.Evaluator(struct, E.EvalSettings(currents_a=(i_t,), h_um=self.cfg['h_um']), Path(self.cfg['workdir']) / 'compare', keep=True)
            x = ev._extraction(Path(gds), f'cmp_{label}', ev.settings)
            x.prepare()
            c = x.solve_fixed_current(i_t, 1.2, 0.0, keep_fields=True)
            fs = c['_field']
            scoped = em_scope.evaluate(fs, struct, desc, ev.stack, net_current_a=i_t)
            self.compare_data.append(dict(label=label, gds=gds, fs=fs, em=em_screening.screen(fs), scoped=scoped, point=c))
        return self.compare_data

    def show_compare(self, k, mode_index=2, view=None):
        """Draw entry k with the dialog's field panel; the first draw with 'Lock range' fixes the scale."""
        d = self.compare_data[k]
        if view is not None:
            self.dlg.view = view
        ctx = self.dlg._snapshot_context()
        self.dlg.fields.set_field(d['fs'], d['em'], None, ctx)
        self.dlg.fields.mode.setCurrentIndex(mode_index)
        return self.dlg.fields.draw()

    def compare(self):
        try:
            if not self.compare_data:
                self.compute_compare()
            lines = []
            for d in self.compare_data:
                p = d['point']; s = d['scoped']
                lines.append(f"{d['label']}: R = {p['R_DS_on_ohm']:.6f} ohm at I = {p['bias']['ID_target_a'] * 1e3:.4g} mA; "
                             f"P_Metal3 = {p['power']['P_metal_by_layer_w'].get('30/0', 0) * 1e3:.4g} mW; scoped EM {s['status']} "
                             f"max {s['max_utilisation']:.3f} {s['max_utilisation_by_layer']}")
            self.dlg.fields.lock.setChecked(True); self.dlg.fields.locked_scale = None
            self.show_compare(0)
            self.history.appendPlainText('\n'.join(lines))
            self.status.setText('baseline drawn with a locked colour range; select the optimised view and press again to draw it '
                                'with the SAME range (show_compare(1))')
        except Exception as exc:
            self.status.setText(f'compare failed: {type(exc).__name__}: {exc}')
