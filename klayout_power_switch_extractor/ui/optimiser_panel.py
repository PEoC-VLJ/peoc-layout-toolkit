"""Metal3 shape optimisation tab of the extraction dialog (SA-006 workflow; SA-008 proof and progress display).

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
from ..resistance import presentation as pres

ROOT = Path(__file__).resolve().parents[2]


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _sha_or_none(p):
    try:
        return _sha(p)
    except Exception:
        return None


def _profile_digest(stack):
    """Profile identity of a stack: the registry digest, or the canonical profile's SHA-256 (same fallback as technology.py)."""
    prov = getattr(stack, 'provenance', None) or {}
    return prov.get('profile_digest') or prov.get('profile_sha256')


def _same_path(a, b):
    try:
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))
    except Exception:
        return False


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
        self.mesh = spin(0.02, 1.0, 0.15, 3, ' µm'); form.addRow('Mesh size', self.mesh)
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
        self.status.setStyleSheet('font-weight: bold; padding: 3px')
        self.proof = pya.QLabel('Capacity proof: validate the layout first'); self.proof.setWordWrap(True)
        self.counts = pya.QLabel(''); self.counts.setWordWrap(True)
        self.plot = pya.QLabel(); self.plot.setMinimumHeight(170)
        self.history = pya.QPlainTextEdit(); self.history.setReadOnly(True); self.history.setMinimumHeight(160)
        box = pya.QVBoxLayout(self)
        scope = pya.QLabel('Supported: PS_NG comb/header family only; fixed per-net Metal3 area; fixed current(s); bounded budget; '
                           'local search (no global optimum claimed). The source GDS is never modified.')
        scope.setWordWrap(True)
        box.addWidget(scope); box.addLayout(form); box.addLayout(btns); box.addWidget(self.status); box.addWidget(self.proof)
        box.addWidget(self.counts); box.addWidget(self.plot); box.addWidget(self.history)
        self.timer = pya.QTimer(self); self.timer.setInterval(1000); self.timer.timeout = lambda *_: self.poll()
        self.proofs = {}
        self.stage.currentIndexChanged = lambda *_: self.update_proof()
        self.i_ref.valueChanged = lambda *_: self.update_proof()
        self.i_low.valueChanged = lambda *_: self.update_proof()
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
        stack = getattr(self.dlg, '_stack', None)
        if stack is not None:                          # SA-009: optimisation is gated by the profile capability
            from ..profiles.technology import capability_report
            cap = capability_report(stack)['capabilities']['optimisation']
            if cap['status'] != 'AVAILABLE':
                self.valid.setText(f"[!] NOT_AVAILABLE for profile {stack.profile_id}: {cap['reason']}. Metal3 optimisation exists only "
                                   'for the IHP SG13G2 PS_NG family.')
                self.struct = None; self.proof.setText('Capacity proof: not applicable (profile)'); return None
        try:
            s = G.recognise(p)
        except G.UnsupportedLayout as exc:
            side = Path(p).with_suffix('.json')
            extra = (' This file has an optimisation provenance sidecar: it is a generated candidate (merged Metal3); open its '
                     'source layout to optimise again.' if side.is_file() else '')
            self.valid.setText(f'[!] UNSUPPORTED_LAYOUT: {exc}. Only the PS_NG comb/header family is optimised; arbitrary '
                               'geometry is not (passive / MOSFET extraction still works on it).' + extra)
            self.struct = None; self.proof.setText('Capacity proof: not applicable (unsupported layout)'); return None
        self.struct = s
        fingers = 10 * len(s.stripes_of('S')) * s.rows
        self.i_ref.setValue(0.6 * fingers); self.i_low.setValue(0.6 * fingers / 8)
        self.valid.setText(f"[OK] SUPPORTED: {s.name}, WA = {s.wa} \u00b5m, {len(s.stripes)} comb stripes, {s.rows} rows, "
                           f"Metal3 per net {s.metal3_area_by_net['S']:.3f} \u00b5m\u00b2 (frozen); {fingers} fingers assumed "
                           f"(10 per unit cell) for the default currents 0.6 / 0.075 mA per finger")
        if not qt_str(self.workdir):
            self.workdir.setText(str(ROOT / 'validation' / 'optimiser_runs' / f'{s.name}_{time.strftime("%Y%m%d_%H%M%S")}'))
        self.update_proof()
        return s

    def update_proof(self):
        """Drain-side capacity proof (geometry only) for both currents and the selected stage."""
        if self.struct is None:
            return None
        from ..optimisation import capacity_proof, geometry as G
        from ..profiles.canonical import load_canonical
        fam = G.Family(stations=4, groups=('near', 'mid', 'far') if qt_int(self.stage, 'currentIndex') == 1 else ())
        st = load_canonical()
        out = []
        self.proofs = {}
        for lab, w in (('I_ref', self.i_ref), ('I_low', self.i_low)):
            p = capacity_proof.drain_capacity_proof(self.struct, fam, float(qt_get(w, 'value', 0)) * 1e-3, stack=st)
            self.proofs[lab] = p
            out.append(f'{lab}: ' + pres.proof_text(p))
        self.proof.setText(f'Capacity proof (stage {fam.stage}, Metal3, drain side):\n' + '\n'.join(out))
        return self.proofs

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
            res = self.result or {}
            cls = res.get('classification') or (rec or {}).get('classification')
            term = res.get('termination') or (rec or {}).get('termination')
            ok = self.proc.returncode == 0 and self.result is not None and term != 'CANCELLED'
            head = ('[OK] finished' if ok else ('[!] cancelled by the user (best incumbent kept, if any)' if term == 'CANCELLED'
                                               else '[!] stopped / failed'))
            self.status.setText(f"{head}: {pres.OPT_CLASS_TEXT.get(cls, cls)} "
                                f"(termination: {term}); exit code {self.proc.returncode}; source GDS unchanged: {same}"
                                + ('' if self.result is not None else '. No final result was written (see workflow.log in the work directory).'))
            if res.get('capacity_proof'):
                self.proof.setText('Capacity proof (from the run):\n' + '\n'.join(f'{k}: ' + pres.proof_text(v) for k, v in res['capacity_proof'].items()))
            if fin.get('gds'):
                self.history.appendPlainText(f"final candidate: {fin.get('gds')} (export it with 'Export final GDS...')")

    def show_progress(self, rec):
        hist = [h for h in rec.get('history') or [] if (h.get('score') or {}).get('valid')]
        inc = rec.get('incumbent') or {}
        sc = inc.get('score') or {}
        hs = rec.get('history') or []
        if hs and not any('cache' in h for h in hs) and self.cfg:      # progress written without cache flags: use the archive
            ap = Path(self.cfg['workdir']) / 'archive.json'
            if ap.is_file():
                try:
                    hs = json.loads(ap.read_text(encoding='utf8'))
                except Exception:
                    pass
        n_cache = sum(1 for h in hs if h.get('cache') == 'HIT'); n_new = sum(1 for h in hs if h.get('cache') == 'MISS')
        n_rej = sum(1 for h in hs if str(h.get('status')).startswith('REJECTED')); n_dup = sum(1 for h in hs if h.get('status') == 'DUPLICATE_GEOMETRY')
        valid = [h['score'] for h in hs if (h.get('score') or {}).get('valid')]
        best_r = min((v['f'] for v in valid), default=None)
        feas = [v['f'] for v in valid if v.get('feasible')]
        viol = [v['violation'] for v in valid if v.get('violation') is not None]
        bf = rec.get('best_feasible') or {}
        self.status.setText(f"{rec.get('state')}: {rec.get('distinct_evaluations', 0)} / {rec.get('budget')} new evaluations, "
                            f"{rec.get('wall_s', 0):.0f} s" + (f"; termination {rec.get('termination')}" if rec.get('termination') else ''))
        kind = rec.get('problem') or ((self.cfg or {}).get('problem'))
        txt = (f"Proposals {len(hs)}: new evaluations {n_new}, from cache {n_cache}, rejected geometry {n_rej}, duplicates {n_dup}. "
               f"Best V_DS/I so far: {pres.eng(best_r, 'Ω', 6)}; current incumbent {pres.eng(sc.get('f'), 'Ω', 6)}. ")
        if kind == 'E':
            txt += (f"Best EM-feasible (scoped screening): {pres.eng((bf.get('score') or {}).get('f') or (min(feas) if feas else None), 'Ω', 6)}; "
                    f"minimum EM violation: {min(viol) if viol else 'n/a'}.")
        else:
            txt += 'Problem R: EM is reported per candidate but not constrained (no feasibility ranking).'
        self.counts.setText(txt)
        if kind == 'E':
            lines = ['seq  status                f [ohm]        EM-feasible  violation   accepted']
        else:
            lines = ['seq  status                f [ohm]        valid     (Problem R: EM not constrained)']
        for h in rec.get('history') or []:
            s = h.get('score') or {}
            if kind == 'E':
                lines.append(f"{h['seq']:>3}  {str(h.get('status')):<20}  {str(s.get('f'))[:13]:<13}  {str(s.get('feasible')):<11}  "
                             f"{str(s.get('violation'))[:9]:<9}  {'*' if h.get('accepted') else ''}")
            else:
                lines.append(f"{h['seq']:>3}  {str(h.get('status')):<20}  {str(s.get('f'))[:13]:<13}  {str(s.get('valid')):<8}"
                             f"  {'*' if h.get('accepted') else ''}")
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
    def _compare_job(self, point=None):
        final = self.final_gds()
        if not final:
            raise RuntimeError('no optimised layout yet')
        point = qt_int(self.point, 'currentIndex') if point is None else point
        return dict(mode='compare', baseline=self.cfg['gds'], final=final, current_a=self.cfg['currents_a'][point],
                    h_um=self.cfg['h_um'], workdir=self.cfg['workdir'])

    # ---- rc6 G6: freshness of a comparison. It may be computed while the window is closed or minimised and shown,
    # inspected or exported later: every later use is checked against the context recorded when it was started.
    def _compare_context(self, job, point, view):
        """Source layout (view, file, cell), solve-relevant geometry of that view (canonical profile layers; independent of the
        dialog's marker settings), SHA-256 of the baseline and optimised files, compare inputs and canonical profile digest."""
        from ..profiles.canonical import load_canonical
        from .geometry_snapshot import snapshot, relevant_layers
        try:
            st = load_canonical(); digest = _profile_digest(st)
        except Exception:
            st = None; digest = None
        layout = geom = None
        try:
            if view is not None and not view._destroyed():
                cv = view.active_cellview()
                if cv.is_valid() and _same_path(cv.filename(), job['baseline']):
                    layout = (os.path.normcase(os.path.abspath(cv.filename())), cv.cell.name)
                    geom = snapshot(cv.layout(), cv.cell, relevant_layers(st, [])) if st is not None else None
        except Exception:
            pass
        return dict(view=view, layout=layout, geometry=geom, baseline=job['baseline'], baseline_sha=_sha_or_none(job['baseline']),
                    final=job['final'], final_sha=_sha_or_none(job['final']), point=point,
                    inputs=(job['current_a'], job['h_um'], str(job['workdir'])), profile_digest=digest)

    def verify_compare(self, action='Compare', discard=True):
        """None if the comparison data still belong to the current source layout, geometry, files, inputs and profile; else
        a refusal text (fail closed: the data are discarded when discard=True)."""
        if not self.compare_data:
            return f'{action} refused: no comparison data (press Compare baseline / optimised).'
        ref = getattr(self, '_cmp_ctx', None)
        why = []
        if ref is None:
            why.append('the comparison has no recorded context')
        else:
            try:
                job = dict(baseline=self.cfg['gds'], final=self.final_gds(), current_a=self.cfg['currents_a'][ref['point']],
                           h_um=self.cfg['h_um'], workdir=self.cfg['workdir'])
                cur = self._compare_context(job, ref['point'], ref['view'])
            except Exception as exc:
                cur = None; why.append(f'the current context could not be read ({type(exc).__name__})')
            if cur is not None:
                if ref['layout'] is None or cur['layout'] != ref['layout']:
                    why.append('the source layout is no longer shown in its view (closed, or another layout or cell)')
                if ref['geometry'] is None or cur['geometry'] != ref['geometry']:
                    why.append('the source geometry changed or could not be verified')
                if ref['baseline_sha'] is None or cur['baseline_sha'] != ref['baseline_sha'] or not _same_path(cur['baseline'], ref['baseline']):
                    why.append('the baseline layout file changed')
                if ref['final_sha'] is None or cur['final_sha'] != ref['final_sha'] or not _same_path(cur['final'], ref['final']):
                    why.append('the optimised layout changed (file or optimisation result)')
                if cur['inputs'] != ref['inputs']:
                    why.append('the comparison inputs (current, mesh, work directory) changed')
                if ref['profile_digest'] is None or cur['profile_digest'] != ref['profile_digest']:
                    why.append('the technology profile changed')
            for d in self.compare_data:
                dg = _profile_digest(getattr(d.get('fs'), 'stack', None))
                if ref is not None and dg is not None and dg != ref['profile_digest']:
                    why.append(f"the {d.get('label')} field was computed with another profile"); break
        if not why:
            return None
        msg = f"{action} refused: {'; '.join(dict.fromkeys(why))}."
        if discard:
            self.compare_data = []; self._cmp_shown = None; self._cmp_ctx = None
            try:
                if getattr(self.dlg.fields, 'compare_owned', False):
                    self.dlg.fields.clear(restore=True)
            except Exception:
                pass
            self.status.setText(msg + ' The comparison was discarded: press Compare baseline / optimised again.')
        return msg

    def compute_compare(self, point=None):
        """Solve baseline and optimised layout at the same fixed current (in process; scripts and tests)."""
        from .extraction_job import compare_layouts
        j = self._compare_job(point)
        self.compare_data = []; self._cmp_shown = None
        self._cmp_ctx = self._compare_context(j, qt_int(self.point, 'currentIndex') if point is None else point, self.dlg.view)
        self.compare_data = compare_layouts(j['baseline'], j['final'], j['current_a'], j['h_um'], j['workdir'])
        return self.compare_data

    def start_compare_job(self, point=None):
        """rc4: the two solves (minutes for PS_NG50) run in a separate KLayout batch process; the window stays usable."""
        from .extraction_job import BackgroundExtraction
        if getattr(self, 'cmp_job', None) is not None:
            return
        self.compare_data = []; self._cmp_shown = None
        j = self._compare_job(point)
        self._cmp_ctx = self._compare_context(j, qt_int(self.point, 'currentIndex') if point is None else point, self.dlg.view)
        self.cmp_job = BackgroundExtraction(j)
        self.cmp_btn.setEnabled(False)
        self._cmp_timer = getattr(self, '_cmp_timer', None) or pya.QTimer(self)
        self._cmp_timer.setInterval(500); self._cmp_timer.timeout = lambda *_: self.poll_compare_job(); self._cmp_timer.start()
        self.poll_compare_job()

    def poll_compare_job(self):
        j = getattr(self, 'cmp_job', None)
        if j is None:
            return
        res = j.poll()
        if res is None:
            self.status.setText(f'Computing the comparison in the background ({j.elapsed():.0f} s): {j.stage()}. KLayout stays usable.')
            return
        self._cmp_timer.stop(); self.cmp_job = None; self.cmp_btn.setEnabled(True)
        st, payload = res
        if st != 'done':
            self.status.setText('compare failed in the background (details in the history)'); self.history.appendPlainText(str(payload)[-2000:])
            return
        self.compare_data = payload['compare_data']
        g = self.verify_compare('Comparison result')         # rc6 G6: the layout may have changed while it was computed
        if g:
            return
        may = getattr(self.dlg, 'may_draw', None)
        if may is not None and not may():                    # rc6: closed / minimised: keep the data, open and draw nothing
            self._cmp_shown = None
            self.status.setText('Comparison computed while the extractor window was closed or minimised: press Compare baseline / '
                                'optimised to show it (nothing was drawn or opened).')
            return
        self.compare()                                       # draws the baseline with the locked range

    def wait_for_compare(self, timeout_s=1200):
        """Scripted use: process events until the background comparison has finished."""
        import time as _t
        end = _t.time() + timeout_s
        while getattr(self, 'cmp_job', None) is not None and _t.time() < end:
            pya.Application.instance().process_events(); _t.sleep(0.05)
            j = getattr(self, 'cmp_job', None)
            if j is not None and j.proc.poll() is not None:
                self.poll_compare_job()
        return self.compare_data

    def show_compare(self, k, mode_index=2, view=None):
        """Draw entry k with the dialog's field panel; the first draw with 'Lock range' fixes the scale."""
        d = self.compare_data[k]
        if view is not None:
            self.dlg.view = view
        ctx = self.dlg._snapshot_context()
        self.dlg.fields.set_field(d['fs'], d['em'], None, ctx)
        self.dlg.fields.compare_owned = True                 # rc6 G6: validity follows verify_compare, not the extraction
        self.dlg.fields.mode.setCurrentIndex(mode_index)
        self.dlg.fields._explicit_view = view is not None   # do not switch back to the source tab for this draw
        try:
            return self.dlg.fields.draw()
        finally:
            self.dlg.fields._explicit_view = False

    def compare(self):
        try:
            if not self.compare_data:
                if getattr(self.dlg, 'background', False):
                    self.start_compare_job(); return
                self.compute_compare()
            if self.verify_compare('Compare'):            # rc6 G6: never show retained data that no longer belong to the layout
                return
            lines = []
            for d in self.compare_data:
                p = d['point']; s = d['scoped']
                lines.append(f"{d['label']}: R = {p['R_DS_on_ohm']:.6f} ohm at I = {p['bias']['ID_target_a'] * 1e3:.4g} mA; "
                             f"P_Metal3 = {p['power']['P_metal_by_layer_w'].get('30/0', 0) * 1e3:.4g} mW; scoped EM {s['status']} "
                             f"max {s['max_utilisation']:.3f} {s['max_utilisation_by_layer']}")
            first = not getattr(self, '_cmp_shown', None)
            if first:                                       # the first draw fixes the locked range for both layouts
                self.dlg.fields.lock.setChecked(True); self.dlg.fields.locked_scale = None; self.dlg.fields.locked_kref = None
                self._cmp_next = 0
                self.history.appendPlainText('\n'.join(lines))
            k = self._cmp_next
            views = self.__dict__.setdefault('_cmp_views', {})
            if first:
                views.clear(); views[0] = self.dlg.view
            if k not in views:                              # open the optimised layout in its own view (read only)
                mw = pya.Application.instance().main_window()
                if hasattr(self.dlg, 'register_analysis_path'):
                    self.dlg.register_analysis_path(self.compare_data[k]['gds'])   # never becomes the source layout
                mw.load_layout(str(self.compare_data[k]['gds']), 1)
                views[k] = pya.LayoutView.current(); views[k].max_hier(); views[k].zoom_fit()
            mw = pya.Application.instance().main_window()
            for i in range(mw.views()):
                if mw.view(i) is views[k] or mw.view(i) == views[k]:
                    mw.select_view(i)
            self.show_compare(k, view=views[k])
            self.dlg.view = views[0]                     # the dialog keeps working on the source layout
            self._cmp_shown = True; self._cmp_next = 1 - k
            d = self.compare_data[k]
            self.status.setText(f"Showing {d['label'].upper()}: |K| with the colour range locked for both layouts, same fixed current. "
                                f"Press Compare again to show the {'optimised' if k == 0 else 'baseline'} layout.")
        except Exception as exc:
            self.status.setText(f'compare failed: {type(exc).__name__}: {exc}')
