"""Device + Metal3 co-design tab of the KLayout extractor (SA-012 WP5).

A separate workflow next to Manual probes and the Resistance Explorer (the fixed-device Metal3 optimiser is unchanged).
Scope: the verified SG13G2 LV NMOS PS_NG50 generator family only (codesign.family). Arbitrary imported layouts are not
regenerable here and are never presented as such.

Workflow: Prepare (legality of finger organisations, per-net Metal3 budgets, lower-layer resource tables, uniform and
legal-taper designs with exact per-net Metal3, DRC/LVS verification status; geometry only, separate KLayout batch process)
-> Evaluate (matched-current FEM-PSP of selected VERIFIED designs at the chosen currents and mesh; separate process,
streamed, cancellable) -> separate resistance and scoped-EM rankings per study family -> baseline / candidate preview,
field viewer, non-destructive export with a manifest.

Freshness (fail closed) is verified at completion, reuse, Draw and Export: profile digest, organisation source SHA-256,
candidate file SHA-256, evaluated GDS SHA-256 and geometry hash (codesign.presentation.stale_reasons / result_stale).
Source layouts, the anchor and the baselines are never written.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pya

from ..codesign import presentation as P
from .explorer_job import BackgroundExplorer
from .qtcompat import qt_get, qt_int, qt_str

OP_TEXT = ('<span style="color:#1b5e20"><b>Operating point:</b> MOSFET, official PSP103 (mos_tt, 27 °C, V_GS 1.2 V, V_BS 0); '
           'matched drain current and mesh set in the co-design tab (nonlinear: never rescaled).</span>')
CURRENTS = [(0.030, '30 mA (primary, resistance ranking)'), (0.00375, '3.75 mA (EM screen)')]
MESHES = [(0.15, 'h = 0.15 µm (coarse)'), (0.075, 'h = 0.075 µm (fine)')]
ORGS = ('O25', 'O25V2CAP')


class BackgroundCodesign(BackgroundExplorer):
    """One running co-design worker (same lifecycle, limits, cancellation and process-tree stop as the Explorer worker).

    Memory: the additional resident memory of the worker's whole process tree (the KLayout batch worker and its ngspice
    children) is sampled on EVERY poll, not only when a limit is set (SA-012 final s.3 F4: the earlier monitor sampled
    nothing without a memory limit and reported 0)."""
    WORKER = 'codesign_worker.py'
    PREFIX = 'peoc_codesign_job_'

    def __init__(self, *a, **k):
        self.rss_samples = 0
        super().__init__(*a, **k)

    def _additional_rss(self):
        from ..codesign.operations import tree_rss_bytes
        try:
            base = int(Path(self.job['rss0']).read_text(encoding='utf8'))
        except Exception:
            return 0                                    # the worker has not recorded its baseline yet: no sample
        cur = tree_rss_bytes(self.proc.pid)
        if not cur:
            return 0
        self.rss_samples += 1
        add = max(0, cur - base)
        self.peak_additional_rss = max(self.peak_additional_rss, add)
        return add

    def _limit(self):
        self._additional_rss()                          # always sampled
        return super()._limit()

    def memory_text(self):
        if not self.rss_samples:
            return 'not sampled (the worker ended before its memory could be read)'
        return (f'{self.peak_additional_rss / 2 ** 20:.0f} MiB peak additional memory of the worker process tree '
                f'({self.rss_samples} samples, every {CodesignPanel.POLL_MS} ms; limit {self.limits.get("worker_rss_bytes", 0) / 2 ** 30:.0f} GiB)')


def _table(headers, height=None):
    t = pya.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(pya.QAbstractItemView.SelectRows)
    t.setEditTriggers(pya.QAbstractItemView.NoEditTriggers)
    if height:
        t.setMinimumHeight(height)
    return t


def _fill(table, rows):
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            table.setItem(r, c, pya.QTableWidgetItem('' if v is None else str(v)))
    try:
        table.resizeColumnsToContents()
    except Exception:
        pass


class CodesignPanel(pya.QWidget):
    POLL_MS = 400

    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dlg = dialog
        self.job = None; self.job_kind = None; self.job_ctx = None; self._cancel_t = None
        self.prepared = None; self.prep_ctx = None
        self.results = {}; self.result_ctx = None
        self.accepted = None
        self.field_owner = None                     # (design name, point index) of the field shown in Field analysis
        self.views = {}; self.events = []
        self.accounting = 'operational'             # SA-012 final F1: never the closed campaign ledger unless chosen explicitly
        self.worker_options = {}
        self.job_extra = {}                          # test hook (e.g. evaluator='stub' with PEOC_CODESIGN_ALLOW_STUB=1)
        self.last_job_record = None
        self._session = None
        self._timer = pya.QTimer(self); self._timer.setInterval(self.POLL_MS); self._timer.timeout = lambda *_: self.poll()
        lay = pya.QVBoxLayout(self)
        scope = pya.QLabel(P.SCOPE); scope.setWordWrap(True); scope.setStyleSheet('color: #52514e')
        lay.addWidget(scope)
        self.scope_lab = pya.QLabel(''); self.scope_lab.setWordWrap(True); self.scope_lab.setStyleSheet('color: #0d47a1')
        lay.addWidget(self.scope_lab)
        # ---------------------------------------------------------------- device and budgets
        g1 = pya.QGroupBox('Device family, legality and budgets'); f1 = pya.QFormLayout(g1)
        self.w_tot = pya.QLabel('250 µm (fixed: the verified family; other widths are not generated or evaluated)')
        f1.addRow('Total width W_tot', self.w_tot)
        self.l_lab = pya.QLabel('0.13 µm (fixed; L sweeps are not part of this workflow)'); f1.addRow('Gate length L', self.l_lab)
        self.env_lab = pya.QLabel(''); self.env_lab.setWordWrap(True); f1.addRow('Envelope / reference planes', self.env_lab)
        self.legal = _table(['N_f', 'W_f (µm)', 'status', 'verified source', 'reasons'], 150); f1.addRow('Finger organisations (W_tot = 250 µm)', self.legal)
        self.budget_lab = pya.QLabel(''); self.budget_lab.setWordWrap(True); f1.addRow('Metal3 budgets', self.budget_lab)
        self.res = _table(['org', 'Metal1 µm² (Δ O50)', 'Metal2 µm² (Δ O50)', 'Metal3 µm²', 'Cont (Δ)', 'Via1 (Δ)', 'Via2 (Δ)', 'bbox'], 95)
        f1.addRow('Lower-layer resources', self.res)
        self.orgs = pya.QListWidget(); self.orgs.setMaximumHeight(52)
        for k, o in enumerate(ORGS):                # addItem: the list owns its items (a Python-owned item would be deleted)
            self.orgs.addItem(o); self.orgs.item(k).setCheckState(pya.Qt.Checked)
        f1.addRow('Organisations to generate', self.orgs)
        lay.addWidget(g1)
        # ---------------------------------------------------------------- designs
        g2 = pya.QGroupBox('Designs (uniform and legal taper; per-net Metal3 = O50 anchor, exact DBU²)'); v2 = pya.QVBoxLayout(g2)
        self.dtable = _table(['design', 'kind', 'status', 'geometry hash', 'GDS SHA-256', 'area error DBU²', 'DRC/LVS'], 130)
        v2.addWidget(self.dtable)
        row = pya.QHBoxLayout()
        self.prep_btn = pya.QPushButton('Prepare designs'); self.prep_btn.clicked = lambda *_: self.prepare()
        self.base_combo = pya.QComboBox()
        for k, t in (('A', 'Baseline A (O50 uniform)'), ('B', 'Baseline B (O50 Method C, strongest incumbent)')):
            self.base_combo.addItem(t)
        self.base_btn = pya.QPushButton('Preview baseline'); self.base_btn.clicked = lambda *_: self.preview_baseline()
        self.cand_btn = pya.QPushButton('Preview selected design'); self.cand_btn.clicked = lambda *_: self.preview_candidate()
        for w in (self.prep_btn, self.base_combo, self.base_btn, self.cand_btn):
            row.addWidget(w)
        v2.addLayout(row)
        lay.addWidget(g2)
        # ---------------------------------------------------------------- evaluation
        g3 = pya.QGroupBox('Matched-current evaluation (official PSP103; separate process)'); f3 = pya.QFormLayout(g3)
        self.cur = pya.QListWidget(); self.cur.setMaximumHeight(52)
        for i, (a, t) in enumerate(CURRENTS):
            self.cur.addItem(t); self.cur.item(i).setCheckState(pya.Qt.Checked if i == 0 else pya.Qt.Unchecked)
        f3.addRow('Drain currents', self.cur)
        self.mesh = pya.QComboBox()
        for _, t in MESHES:
            self.mesh.addItem(t)
        f3.addRow('Mesh', self.mesh)
        self.timeout = pya.QSpinBox(); self.timeout.setRange(60, 1800); self.timeout.setValue(1800); self.timeout.setSuffix(' s')
        f3.addRow('Time limit per operating point', self.timeout)
        from ..codesign.operations import MODES
        self.acct = pya.QComboBox()
        for k in ('operational', 'scientific_verification'):
            self.acct.addItem(MODES[k])
        self.acct.currentIndexChanged = lambda *_: self._set_accounting()
        f3.addRow('Accounting', self.acct)
        row3 = pya.QHBoxLayout()
        self.ev_btn = pya.QPushButton('Evaluate selected designs'); self.ev_btn.clicked = lambda *_: self.evaluate()
        self.cancel_btn = pya.QPushButton('Cancel'); self.cancel_btn.setEnabled(False); self.cancel_btn.clicked = lambda *_: self.cancel()
        row3.addWidget(self.ev_btn); row3.addWidget(self.cancel_btn)
        f3.addRow('', row3)
        self.progress = pya.QLabel('Idle.'); self.progress.setWordWrap(True); f3.addRow('Progress', self.progress)
        self.rtable = _table(['design', 'I (mA)', 'h (µm)', 'status', 'R_DS(on) Ω', 'R_ideal Ω', 'R_excess Ω', 'setpoint', 'KCL',
                              'P balance', 'EM (status, known violations, unresolved)', 'wall s', 'provenance'], 110)
        f3.addRow('Evaluations of this session', self.rtable)
        lay.addWidget(g3)
        # ---------------------------------------------------------------- rankings
        g4 = pya.QGroupBox('Rankings (resistance and scoped EM are separate; study families are never mixed)'); f4 = pya.QFormLayout(g4)
        self.fam = pya.QComboBox()
        for k in ('per_net_matched', 'total_area_original'):
            self.fam.addItem(P.FAMILY_TEXT[k])
        self.fam.currentIndexChanged = lambda *_: self.show_rankings()
        f4.addRow('Study family', self.fam)
        self.rank_mesh = pya.QComboBox()
        for _, t in MESHES:
            self.rank_mesh.addItem(t)
        self.rank_mesh.setCurrentIndex(1)
        self.rank_mesh.currentIndexChanged = lambda *_: self.show_rankings()
        f4.addRow('Ranking mesh', self.rank_mesh)
        rowa = pya.QHBoxLayout()
        self.acc_btn = pya.QPushButton('Load accepted SA-012 results (no solve)'); self.acc_btn.clicked = lambda *_: self.load_accepted()
        rowa.addWidget(self.acc_btn); f4.addRow('', rowa)
        self.rank = _table(['rank', 'design', 'source', 'R_DS(on) Ω', 'I (mA)', 'h (µm)', 'DRC/LVS'], 130)
        f4.addRow('Resistance', self.rank)
        self.emrank = _table(['rank', 'design', 'source', 'I (mA)', 'h (µm)', 'EM status', 'max utilisation',
                              'known violations / unresolved'], 110)
        f4.addRow('Scoped EM', self.emrank)
        self.em30 = pya.QPlainTextEdit(); self.em30.setReadOnly(True); self.em30.setMaximumHeight(90)
        f4.addRow('EM at 30 mA (same mesh)', self.em30)
        self.paired = pya.QPlainTextEdit(); self.paired.setReadOnly(True); self.paired.setMaximumHeight(90)
        f4.addRow('Paired vs A and B', self.paired)
        lay.addWidget(g4)
        # ---------------------------------------------------------------- field, export
        g5 = pya.QGroupBox('Field viewer and export'); h5 = pya.QHBoxLayout(g5)
        self.field_btn = pya.QPushButton('Show field of selected evaluation'); self.field_btn.clicked = lambda *_: self.show_field()
        self.export_btn = pya.QPushButton('Export selected design (GDS + manifest)'); self.export_btn.clicked = lambda *_: self.export()
        h5.addWidget(self.field_btn); h5.addWidget(self.export_btn)
        lay.addWidget(g5)
        self.status = pya.QLabel(''); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.groups = dict(device=g1, designs=g2, evaluation=g3, rankings=g4, field=g5)
        lay.addStretch(1)
        self.refresh_static()

    # ============================================================================================ basics
    def log_event(self, text):
        self.events.append(f'{time.strftime("%H:%M:%S")} {text}')

    def say(self, text, head=True):
        self.status.setText(text)
        if head and hasattr(self.dlg, '_set_head'):
            try:
                self.dlg._set_head(text)
            except Exception:
                pass
        return text

    def _session_dir(self):
        if self._session is None:
            self._session = Path(tempfile.mkdtemp(prefix='peoc_codesign_'))
        return self._session

    def refresh_static(self):
        """Legality, budgets and resources computed in process (geometry only, fast)."""
        from ..codesign import contract, family
        try:
            _fill(self.legal, P.legality_rows(family.enumerate_organisations()))
            self.scope_lab.setText(P.scope_text(self.profile(), self.active_profile_id()))
            self.budget_lab.setText(P.budget_text(contract.budgets()))
            _fill(self.res, P.resource_rows(contract.organisation_resources()))
            F = family.FAMILY
            x0, y0, x1, y1 = F['envelope_bbox_um']
            self.env_lab.setText(f"bbox ({x0:g}, {y0:g}; {x1:g}, {y1:g}) µm; {F['unit_cells']} unit cells, WA {F['wa_um']:g} µm; "
                                 f"reference planes = the anchor's D/S Metal3 pads and G/B Metal2 pads (fixed). Feed: {F['feed']}")
        except Exception as exc:
            self.say(f'[!] Co-design tables could not be computed: {type(exc).__name__}: {exc}')

    @staticmethod
    def profile():
        from ..codesign.scope import canonical_profile
        return canonical_profile()

    def active_profile_id(self):
        st = getattr(self.dlg, '_stack', None)
        return getattr(st, 'profile_id', None)

    def _set_accounting(self):
        self.accounting = ('operational', 'scientific_verification')[min(1, qt_int(self.acct, 'currentIndex'))]
        self.log_event(f'accounting mode: {self.accounting}')
        return self.accounting

    def _refuse_request(self, job):
        """Same backend-boundary check as the worker (codesign.scope), applied before a worker starts."""
        from ..codesign.scope import check
        why = check(job, allow_stub=os.environ.get('PEOC_CODESIGN_ALLOW_STUB') == '1')
        if why:
            self.log_event(f"request refused: {'; '.join(why)}")
            return self.say(f"[!] {job['kind'].capitalize()} refused (outside the verified scope): {'; '.join(why)}.")
        return None

    @staticmethod
    def _checked(item):
        cs = qt_get(item, 'checkState')
        return cs == pya.Qt.Checked or (hasattr(cs, 'to_i') and cs.to_i() == 2) or cs == 2

    def selected_orgs(self):
        return [qt_str(self.orgs.item(i), 'text') for i in range(qt_int(self.orgs, 'count')) if self._checked(self.orgs.item(i))]

    def selected_currents(self):
        return [CURRENTS[i][0] for i in range(qt_int(self.cur, 'count')) if self._checked(self.cur.item(i))]

    def mesh_h(self):
        return MESHES[qt_int(self.mesh, 'currentIndex')][0]

    def _rows(self, table):
        return sorted({qt_int(i, 'row') for i in qt_get(table, 'selectedItems', [])})

    def selected_designs(self):
        names = list((self.prepared or {}).get('designs', {}))
        return [names[r] for r in self._rows(self.dtable) if r < len(names)]

    # ============================================================================================ freshness
    def verify(self, action, discard=True):
        """None if the prepared designs (and results) still belong to the current files and profile; else a refusal text."""
        if self.prepared is None:
            return self.say(f'[!] {action} refused: no prepared designs (press Prepare designs).')
        why = P.stale_reasons(self.prep_ctx, P.context(self.prepared['designs']), self.prepared['designs'])
        if not why:
            return None
        msg = f"[!] {action} refused: {'; '.join(why)}."
        if not discard:
            return msg
        self._invalidate(msg)
        return self.say(msg + ' The prepared designs and their results were discarded: press Prepare designs again.')

    def _invalidate(self, why):
        self.log_event(f'invalidated: {why}')
        self._release_field()
        self.prepared = None; self.prep_ctx = None; self.results = {}; self.result_ctx = None
        _fill(self.dtable, []); _fill(self.rtable, [])

    def verify_field(self, action, discard=True):
        """Field panel hook for a co-design-owned field."""
        own = self.field_owner
        if own is None or own[0] not in self.results:
            return f'{action} refused: the co-design field was discarded.'
        g = self.verify(action, discard=discard)
        if g:
            return g
        d = self.prepared['designs'].get(own[0])
        why = P.result_stale(d, self.results[own[0]])
        v = self.views.get(own[0])
        try:
            cv = v.active_cellview() if v is not None and not v._destroyed() else None
            shown = cv is not None and cv.is_valid() and os.path.normcase(os.path.abspath(cv.filename())) == \
                os.path.normcase(os.path.abspath(d['gds']))
        except Exception:
            shown = False
        if not shown:
            why.append('the candidate layout is no longer shown in its own view')
        else:
            why += self._view_geometry_stale(v, d)
        return f"{action} refused: {'; '.join(why)}." if why else None

    @staticmethod
    def _view_geometry_stale(v, d):
        """In-memory check of the candidate shown in view v against the prepared candidate snapshot (unsaved edits included)."""
        try:
            cv = v.active_cellview()
            return P.view_stale(d, cv.layout(), cv.cell)
        except Exception as exc:
            return [f'the candidate geometry in the view could not be read ({type(exc).__name__})']

    def _open_candidate_views_stale(self, name, d):
        """Reasons from every still-open view of this candidate (an export must not suggest that edited geometry is exported)."""
        v = self.views.get(name)
        try:
            if v is None or v._destroyed():
                return []
            cv = v.active_cellview()
            if not (cv is not None and cv.is_valid() and os.path.normcase(os.path.abspath(cv.filename())) ==
                    os.path.normcase(os.path.abspath(d['gds']))):
                return []
        except Exception:
            return []
        return self._view_geometry_stale(v, d)

    # ============================================================================================ jobs
    def _start(self, kind, **job):
        if self.job is not None:
            return self.say('[!] A co-design job is already running: wait for it or press Cancel.') and False
        from ..codesign.operations import WORKER_TREE_RSS_BYTES, record
        job = dict(dict(kind=kind, workdir=str(self._session_dir()), profile=self.profile(), w_tot_um=250.0, l_um=0.13),
                   **dict(self.job_extra, **job))
        if self._refuse_request(job):
            return False
        n = max(1, len(job.get('names') or []) * len(job.get('currents_a') or []))
        lim = dict(run_seconds=int(job.get('timeout_s', 1800)) * n + 600) if kind == 'evaluate' else dict(run_seconds=1800)
        lim['worker_rss_bytes'] = WORKER_TREE_RSS_BYTES
        try:
            self.job = BackgroundCodesign(job, limits=lim, **self.worker_options)
        except Exception as exc:
            self.job = None
            return self.say(f'[!] The co-design worker was not started: {type(exc).__name__}: {str(exc)[:200]}') and False
        self.job_kind = kind; self._cancel_t = None
        self.last_job_record = record('start', kind=kind, accounting=job.get('accounting', 'operational'), names=job.get('names'),
                                      currents_a=job.get('currents_a'), h_um=job.get('h_um'), evaluator=job.get('evaluator', 'fem_psp'),
                                      job_dir=str(self.job.dir), limits=lim)
        self.job_ctx = dict(t0=time.time(), context=P.context((self.prepared or {}).get('designs')),
                            designs=dict((self.prepared or {}).get('designs') or {}), names=job.get('names'))
        for w in (self.prep_btn, self.ev_btn, self.export_btn, self.field_btn):
            w.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.log_event(f'job {kind} started')
        self._timer.start(); self.poll()
        return True

    def prepare(self):
        orgs = self.selected_orgs()
        if not orgs:
            return self.say('[!] Prepare: select at least one verified organisation.')
        self._invalidate('new preparation')
        return self._start('prepare', organisations=orgs)

    def evaluate(self):
        g = self.verify('Evaluate')
        if g:
            return None
        names = self.selected_designs() or list(self.prepared['designs'])
        bad = [n for n in names if (self.prepared['designs'][n].get('verification') or {}).get('status') != 'VERIFIED']
        if bad:
            return self.say(f"[!] Evaluate refused: {', '.join(bad)} have no pinned DRC/LVS bundle on these exact bytes "
                            '(only VERIFIED designs are evaluated; ranking needs DRC/LVS first).')
        cur = self.selected_currents()
        if not cur:
            return self.say('[!] Evaluate: select at least one drain current.')
        from ..codesign.operations import accounting_refusal, preflight
        g = accounting_refusal(self.accounting, len(names) * len(cur))
        if g:                                           # scientific mode with the closed ledger: nothing starts
            self.log_event(g)
            return self.say('[!] ' + g)
        why, _ = preflight(self._session_dir())
        if why:
            return self.say(f"[!] Evaluate refused (resource safeguard): {'; '.join(why)}.")
        return self._start('evaluate', designs=self.prepared['designs'], names=names, currents_a=cur, h_um=self.mesh_h(),
                           timeout_s=float(qt_int(self.timeout, 'value', 1800)), accounting=self.accounting,
                           ledger_category='gui_electrical')

    def cancel(self, why='cancelled by the user'):
        if self.job is None:
            return None
        self.job.request_cancel(); self._cancel_t = time.time()
        self.progress.setText(f'Cancel requested ({why}); the current solve finishes or is stopped after {self.job.GRACE_S:.0f} s ...')
        self.log_event(f'cancel requested: {why}')
        return why

    def poll(self):
        if self.job is None:
            self._timer.stop(); return None
        j = self.job
        if self._cancel_t is not None and time.time() - self._cancel_t > j.GRACE_S and j.proc.poll() is None:
            j.stop(grace_s=0.0); self.log_event(f'worker tree ended after the grace period: {j.stop_report}')
        res = j.poll()
        if res is None:
            n = len(j.records()) if self.job_kind == 'evaluate' else 0
            self.progress.setText(f'{self.job_kind}: {j.stage()} ({j.elapsed():.0f} s; {n} operating points done). '
                                  'KLayout stays usable; Cancel stops it.')
            return None
        status, payload = res
        kind, ctx = self.job_kind, self.job_ctx
        recs = j.records() if kind == 'evaluate' else []
        self.job = None; self.job_kind = None; self._timer.stop()
        stop = j.stop_report
        mem = j.memory_text()
        from ..codesign.operations import record
        self.last_job_record = record('end', kind=kind, status=status, limit_stop=j.limit_stop, stop=stop, memory=mem,
                                      peak_additional_tree_rss_bytes=j.peak_additional_rss, wall_s=j.elapsed(), operating_points=len(recs),
                                      refused=(payload.get('reasons') if isinstance(payload, dict) and payload.get('refused') else None),
                                      cancelled=bool(isinstance(payload, dict) and payload.get('cancelled')) or self._cancel_t is not None)
        j.cleanup()
        for w in (self.prep_btn, self.ev_btn, self.export_btn, self.field_btn):
            w.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.log_event(f'job {kind} ended: {status}')
        self.progress.setText(f'{kind} ended: {status} ({mem}).')
        if status != 'done':
            self.say(f'[!] Co-design {kind} failed or was stopped; {len(recs)} operating points had completed.')
            if hasattr(self.dlg, 'output'):
                self.dlg.output.setPlainText(f'Co-design {kind} failed:\n{str(payload)[-3000:]}' + (f'\nStop report: {stop}' if stop else ''))
            return 'failed'
        if payload.get('refused'):                      # backend boundary (codesign.scope): nothing generated or evaluated
            return self.say(f"[!] Co-design {kind} refused by the worker (outside the verified scope): "
                            f"{'; '.join(payload.get('reasons') or [])}.") and 'refused'
        if kind == 'prepare':
            return self._apply_prepare(payload, ctx)
        return self._apply_evaluation(payload, ctx)

    def _apply_prepare(self, payload, ctx):
        if payload.get('cancelled'):
            return self.say('Prepare cancelled: nothing kept.') and 'cancelled'
        cur = P.context(payload['designs'])
        why = P.stale_reasons(ctx['context'], cur, payload['designs'])
        if why:                                         # profile or sources changed while the job ran
            return self.say(f"[!] Prepare result refused: {'; '.join(why)}.") and 'stale'
        self.prepared = payload; self.prep_ctx = cur
        _fill(self.dtable, P.design_rows(payload['designs']))
        _fill(self.legal, P.legality_rows(payload['organisations']))
        _fill(self.res, P.resource_rows(payload['resources']))
        self.budget_lab.setText(P.budget_text(payload['budgets']))
        n_ok = sum(1 for d in payload['designs'].values() if (d.get('verification') or {}).get('status') == 'VERIFIED')
        self.say(f"Prepared {len(payload['designs'])} designs ({n_ok} VERIFIED by a pinned DRC/LVS bundle on the exact bytes). "
                 'Select designs and press Evaluate, or load the accepted results.')
        return 'done'

    def _apply_evaluation(self, payload, ctx):
        g = self.verify('Evaluation result')            # files and profile still those of the preparation
        if g:
            return 'stale'
        if ctx['context'].get('profile_digest') != self.prep_ctx.get('profile_digest'):
            return self.say('[!] Evaluation result refused: the technology profile changed while it ran.') and 'stale'
        kept, refused = 0, []
        for name, r in payload['results'].items():
            d = self.prepared['designs'].get(name)
            if r.get('status') in ('STALE_REFUSED', 'REFUSED_NOT_VERIFIED') or P.result_stale(d, r):
                refused.append(f"{name}: {r.get('status')} {'; '.join(P.result_stale(d, r))}"); continue
            self.results[name] = r; kept += 1
        _fill(self.rtable, P.result_rows(self.results))
        self.result_ctx = P.context(self.prepared['designs'])
        self.show_rankings()
        msg = f'Evaluation finished: {kept} designs kept' + (' (cancelled: remaining points not run)' if payload.get('cancelled') else '')
        self.say(msg + (f"; refused: {' | '.join(refused)}" if refused else '.'))
        return 'done'

    # ============================================================================================ rankings
    def records(self):
        """Ranking records: the accepted SA-012 payload (ARCHIVED, if loaded) plus this session's evaluations (SESSION), each with
        its own operating point, mesh, EM points and provenance. STUB points carry no resistance and are never ranked."""
        from ..codesign.payloads import _row, known_violations
        recs = [dict(r) for r in ((self.accepted or {}).get('records') or [])]
        for name, r in self.results.items():
            ok = [p for p in r.get('points') or [] if p.get('eval_status') == 'OK']
            if not ok:
                continue
            by = {(round(p.get('I_target_a', 0), 6), p.get('mesh_h_um')): p for p in ok}
            ems = [dict(I_a=round(p.get('I_target_a', 0), 6), h_um=p.get('mesh_h_um'), status=(p.get('em') or {}).get('status'),
                        max_utilisation=(p.get('em') or {}).get('max_utilisation'), violations=known_violations((p.get('em') or {}).get('counts')))
                   for p in ok if (p.get('em') or {}).get('status')]
            fp = {((p.get('provenance') or {}).get('fingerprints') or {}).get('code') for p in ok}
            row = _row(name + ' (session)', 'per_net_matched', self.prepared['designs'][name]['organisation'],
                       coarse=by.get((0.03, 0.15)), fine=by.get((0.03, 0.075)), validation=r.get('verification'),
                       geometry_hash=r.get('geometry_hash'), note='evaluated in this session', em_points=ems,
                       source='SESSION (evaluated in this session)',
                       provenance=dict(code_fingerprints=sorted(str(x) for x in fp), profile=(self.prepared or {}).get('profile')))
            recs.append(row)
        return recs

    def show_rankings(self):
        from ..codesign import ranking
        from ..codesign.payloads import em_text
        fam = ('per_net_matched', 'total_area_original')[qt_int(self.fam, 'currentIndex')]
        h = MESHES[qt_int(self.rank_mesh, 'currentIndex')][0]
        recs = self.records()
        rr = []
        for r in recs:                                # rank at the selected mesh only (never mixed)
            v = r.get('R_fine') if h == 0.075 else r.get('R_coarse')
            if r['family'] == fam and v is not None:
                rr.append(dict(r, R_ohm=v, mesh_h_um=h))
        try:
            _fill(self.rank, P.ranking_rows(ranking.resistance_ranking(rr, fam, h)))
        except ValueError as exc:
            _fill(self.rank, []); self.say(f'[!] {exc}')
        _fill(self.emrank, P.em_rows(ranking.em_ranking(recs, fam, h_um=h, current_a=0.00375)))
        hi = []
        for r in recs:
            if r['family'] != fam:
                continue
            e = ranking.em_point(r, 0.03, h)
            hi.append(f"{r['name']} [{'ARCHIVED' if str(r.get('source', '')).startswith('ARCHIVED') else 'SESSION'}]: "
                      + (em_text(e) if e else 'NOT_AVAILABLE_AT_THIS_MESH'))
        nl = chr(10)
        self.em30.setPlainText(f'30 mA, h = {h:g} µm (EM_FAIL / EM_UNKNOWN are never ranked):' + nl + nl.join(hi))
        self.paired.setPlainText(P.paired_text(recs, fam) + (nl + '(original total-area study: shown separately, NOT the primary contract)'
                                                             if fam == 'total_area_original' else ''))
        return fam

    def load_accepted(self):
        from ..codesign.payloads import accepted
        try:
            self.accepted = accepted()
        except Exception as exc:
            return self.say(f'[!] Accepted results not loaded: {type(exc).__name__}: {exc}')
        self.show_rankings()
        return self.say(f"Loaded {len(self.accepted['records'])} accepted SA-012 records (no solve). Families are ranked separately.")

    # ============================================================================================ views, field, export
    def _open_view(self, path, key):
        mw = pya.Application.instance().main_window()
        if hasattr(self.dlg, 'register_analysis_path'):
            self.dlg.register_analysis_path(path)        # an analysis view never becomes the source layout
        src_view = getattr(self.dlg, 'view', None)
        mw.load_layout(str(path), 1)
        v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit()
        self.views[key] = v
        if src_view is not None:
            self.dlg.view = src_view
        return v

    def preview_baseline(self):
        from ..codesign.verification import BASELINES, baseline_path
        key = ('A', 'B')[qt_int(self.base_combo, 'currentIndex')]
        p, h, ok = baseline_path(key)
        if not ok:
            return self.say(f'[!] Baseline {key} refused: file missing or SHA-256 differs from the recorded {BASELINES[key]["sha256"]}.')
        self._open_view(p, f'baseline_{key}')
        return self.say(f"Showing {BASELINES[key]['label']} read-only ({p.name}, SHA-256 {h[:12]}).")

    def preview_candidate(self):
        names = self.selected_designs()
        if not names:
            return self.say('[!] Preview: select a design row first.')
        g = self.verify('Preview')
        if g:
            return g
        d = self.prepared['designs'][names[0]]
        self._open_view(d['gds'], names[0])
        return self.say(f"Showing {names[0]} ({d.get('kind_text')}), geometry {d['geometry_hash'][:12]}, "
                        f"DRC/LVS {(d.get('verification') or {}).get('status')}.")

    def _selected_result(self):
        rows = self._rows(self.rtable)
        flat = [(n, k) for n, r in self.results.items() for k, _ in enumerate(r.get('points') or [])]
        return flat[rows[0]] if rows and rows[0] < len(flat) else (flat[0] if flat else None)

    def show_field(self):
        sel = self._selected_result()
        if sel is None:
            return self.say('[!] No evaluation with a field: evaluate a design first.')
        g = self.verify('Show field')
        if g:
            return g
        name, k = sel
        pt = self.results[name]['points'][k]
        fs = pt.get('_field')
        if fs is None:
            return self.say(f'[!] {name}: no field stored for this operating point ({pt.get("eval_status")}).')
        d = self.prepared['designs'][name]
        v = self.views.get(name)
        try:
            alive = v is not None and not v._destroyed()
        except Exception:
            alive = False
        if not alive:
            v = self._open_view(d['gds'], name)
        why = self._view_geometry_stale(v, d)          # F3: the displayed candidate must be the evaluated geometry
        if why:
            self.log_event(f"show field refused: {'; '.join(why)}")
            return self.say(f"[!] Show field refused: {'; '.join(why)}. Close the edited view (or undo the edits) and try again.")
        f = self.dlg.fields
        f.set_field(fs, pt.get('_em_screen'), None, dict(gds_sha256=d['gds_sha256'], inputs_key=None))
        f.codesign_owned = True
        self.field_owner = (name, k)
        f.mode.setCurrentIndex(2)
        self.dlg.tabs.setCurrentWidget(self.dlg._field_scroll)
        src = self.dlg.view
        f._explicit_view = True; self.dlg.view = v
        try:
            if self.dlg.may_draw():
                f.draw()
        finally:
            f._explicit_view = False; self.dlg.view = src
        self.log_event(f'field shown: {name} point {k}')
        lab = f" [{pt['field_label']}]" if pt.get('field_label') else ''
        return self.say(f"Field of {name} at {pt.get('I_target_a', 0) * 1e3:.4g} mA (h {pt.get('mesh_h_um')} µm){lab} shown on the "
                        'candidate view; it is re-verified (files and in-memory geometry) before every redraw and export.', head=False)

    def _release_field(self):
        f = getattr(self.dlg, 'fields', None)
        if f is not None and getattr(f, 'codesign_owned', False):
            try:
                f.set_field(None)
            except Exception:
                pass
            f.codesign_owned = False
        self.field_owner = None

    def release(self):
        self._release_field()

    def export(self, target=None):
        from ..codesign.export import ExportRefused, export_candidate
        names = self.selected_designs()
        if not names:
            return self.say('[!] Export: select a design row first.')
        g = self.verify('Export')
        if g:
            return g
        name = names[0]
        d = self.prepared['designs'][name]
        if (d.get('verification') or {}).get('status') != 'VERIFIED':
            return self.say(f"[!] Export refused: {name} is not VERIFIED ({(d.get('verification') or {}).get('reason', '-')}).")
        vs = self._open_candidate_views_stale(name, d)
        if vs:
            return self.say(f"[!] Export refused: {'; '.join(vs)}. The export copies the evaluated file bytes; close the edited "
                            'view or undo the edits first.')
        r = self.results.get(name)
        if r is not None and P.result_stale(d, r):
            return self.say(f"[!] Export refused: the stored result of {name} does not belong to the prepared design.")
        if target is None:
            target = pya.QFileDialog.getSaveFileName(self, 'Export co-design candidate', f'{name}.gds', 'GDS (*.gds)')
            if not target:
                return None
            g = self.verify('Export')                   # the file dialog ran an event loop: check again
            if g:
                return g
            vs = self._open_candidate_views_stale(name, d)
            if vs:
                return self.say(f"[!] Export refused: {'; '.join(vs)}.")
        summ = None
        if r is not None:
            summ = [{k: v for k, v in p.items() if not k.startswith('_')} for p in r.get('points') or []]
        try:
            man = export_candidate(d, target, result=summ, profile_digest=self.prep_ctx.get('profile_digest'),
                                   provenance=dict(profile=(self.prepared or {}).get('profile'), source=d.get('identity'),
                                                   solver=[p.get('provenance') for p in (summ or [])] or 'not evaluated in this session',
                                                   snapshot=d.get('snapshot')))
        except ExportRefused as exc:
            return self.say(f'[!] Export refused: {exc}')
        self.log_event(f'exported {name} -> {target}')
        self.say(f"Exported {name} to {target} (SHA-256 {man['sha256'][:12]}, DRC/LVS {man['verification']['status']}); "
                 'manifest written next to it. The source layouts were not touched.')
        return man

    def shutdown(self):
        done = []
        try:
            self._timer.stop()
        except Exception:
            pass
        if self.job is not None:
            try:
                self.job.stop(grace_s=2.0); self.job.cleanup(); done.append('codesign worker stopped')
            except Exception as exc:
                done.append(f'codesign stop failed: {type(exc).__name__}')
            self.job = None
        self._release_field()
        if self._session:
            import shutil
            shutil.rmtree(self._session, ignore_errors=True)
        return done
