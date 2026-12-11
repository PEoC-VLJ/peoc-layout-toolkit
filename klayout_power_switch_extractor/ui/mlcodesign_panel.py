"""Multilayer & Via co-design tab of the KLayout extractor (SA-013 WP6).

A separate workflow next to Manual probes, the Metal3 optimiser, the Resistance Explorer and the Device + Metal3 co-design
(all unchanged). Scope: the audited SG13G2 LV NMOS references of SA-013 and the audited legal routing recipes (mlcodesign).

Workflow: Configure (reference, Contract A fixed / B expanded resources, per-net per-layer area and per-type via budgets)
-> Generate candidates (separate KLayout batch process; deterministic; construction, representability, budget and DRC/LVS
statuses kept apart; resource deltas; frozen-current predictions) -> Evaluate (matched-current FEM-PSP of selected evaluable
candidates; separate process; cancellable; operational accounting independent of every campaign ledger) -> separate
resistance (fixed / expanded) and scoped-EM rankings, loss contributions, predicted vs measured, labelled sensitivities
-> preview, field viewer, non-destructive export with a manifest.

Freshness (fail closed) is verified at completion, reuse, Draw and Export: profile digest, pinned reference bytes, frozen
configuration digest, candidate file SHA-256 and in-memory candidate geometry. Source layouts and references are never written.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pya

from ..mlcodesign import presentation as P
from .codesign_panel import BackgroundCodesign, _fill, _table
from .qtcompat import qt_get, qt_int, qt_str

OP_TEXT = ('<span style="color:#1b5e20"><b>Operating point:</b> MOSFET, official PSP103 (mos_tt, 27 °C, V_GS 1.2 V, V_BS 0); '
           'matched drain current and mesh set in the multilayer co-design tab (nonlinear: never rescaled).</span>')
CURRENTS = [(0.030, '30 mA (primary, resistance ranking)'), (0.00375, '3.75 mA (EM screen)')]
MESHES = [(0.15, 'h = 0.15 µm (coarse)'), (0.075, 'h = 0.075 µm (fine)')]
ORGS = ('O50_B', 'O25_taper')
CONTRACTS = (('A', 'Contract A: fixed resources (every per-net area and cut count equal to the reference)'),
             ('B', 'Contract B: expanded resources within the per-net budgets below'))


class BackgroundMlCodesign(BackgroundCodesign):
    WORKER = 'mlcodesign_worker.py'
    PREFIX = 'peoc_mlcodesign_job_'


class MlCodesignPanel(pya.QWidget):
    POLL_MS = 400

    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dlg = dialog
        self.job = None; self.job_kind = None; self.job_ctx = None; self._cancel_t = None
        self.prepared = None; self.prep_ctx = None
        self.results = {}
        self.archived = None
        self.field_owner = None
        self.views = {}; self.events = []
        self.accounting = 'operational'
        self.worker_options = {}
        self.job_extra = {}                          # test hook (e.g. evaluator='stub' with PEOC_CODESIGN_ALLOW_STUB=1)
        self.last_job_record = None
        self._session = None
        self._rank_rows = []
        self._timer = pya.QTimer(self); self._timer.setInterval(self.POLL_MS); self._timer.timeout = lambda *_: self.poll()
        lay = pya.QVBoxLayout(self)
        scope = pya.QLabel(P.SCOPE); scope.setWordWrap(True); scope.setStyleSheet('color: #52514e'); lay.addWidget(scope)
        # ---------------------------------------------------------------- configuration
        g1 = pya.QGroupBox('Configuration (frozen at Generate)'); f1 = pya.QFormLayout(g1)
        self.org = pya.QComboBox()
        for o in ORGS:
            self.org.addItem(o)
        self.org.currentIndexChanged = lambda *_: self.refresh_static()
        f1.addRow('Reference organisation', self.org)
        self.ident = pya.QLabel(''); self.ident.setWordWrap(True); f1.addRow('Identity / fixed devices / planes', self.ident)
        self.contract = pya.QComboBox()
        for _, t in CONTRACTS:
            self.contract.addItem(t)
        self.contract.currentIndexChanged = lambda *_: self.refresh_static()
        f1.addRow('Resource contract', self.contract)
        self.budget = pya.QTableWidget(2, len(P.BUDGET_KEYS))
        self.budget.setHorizontalHeaderLabels(['Metal1 µm²', 'Metal2 µm²', 'Metal3 µm²', 'Via1 cuts', 'Via2 cuts'])
        self.budget.setVerticalHeaderLabels(['S', 'D']); self.budget.setMaximumHeight(90)
        f1.addRow('Per-net increments (budget)', self.budget)
        self.limit_lab = pya.QLabel(''); self.limit_lab.setWordWrap(True); f1.addRow('Frozen Contract B limit', self.limit_lab)
        self.recipes = pya.QListWidget(); self.recipes.setMaximumHeight(100)
        f1.addRow('Audited recipes', self.recipes)
        row = pya.QHBoxLayout()
        self.gen_btn = pya.QPushButton('Generate candidates'); self.gen_btn.clicked = lambda *_: self.prepare()
        row.addWidget(self.gen_btn); f1.addRow('', row)
        lay.addWidget(g1)
        # ---------------------------------------------------------------- candidates
        g2 = pya.QGroupBox('Candidates (fixed and expanded kept apart; four statuses per candidate)'); v2 = pya.QVBoxLayout(g2)
        self.ctable = _table(['candidate', 'class', 'status', 'construction', 'representability', 'budget', 'DRC/LVS',
                              'Δ resources', 'predicted ΔR Ω (frozen)', 'GDS SHA-256'], 150)
        v2.addWidget(self.ctable)
        self.diag = pya.QPlainTextEdit(); self.diag.setReadOnly(True); self.diag.setMaximumHeight(80); v2.addWidget(self.diag)
        row2 = pya.QHBoxLayout()
        self.ref_btn = pya.QPushButton('Preview reference'); self.ref_btn.clicked = lambda *_: self.preview_reference()
        self.cand_btn = pya.QPushButton('Preview selected candidate'); self.cand_btn.clicked = lambda *_: self.preview_candidate()
        row2.addWidget(self.ref_btn); row2.addWidget(self.cand_btn); v2.addLayout(row2)
        lay.addWidget(g2)
        # ---------------------------------------------------------------- evaluation
        g3 = pya.QGroupBox('Matched-current evaluation (official PSP103; separate process)'); f3 = pya.QFormLayout(g3)
        self.cur = pya.QListWidget(); self.cur.setMaximumHeight(52)
        for i, (_, t) in enumerate(CURRENTS):
            self.cur.addItem(t); self.cur.item(i).setCheckState(pya.Qt.Checked if i == 0 else pya.Qt.Unchecked)
        f3.addRow('Drain currents', self.cur)
        self.mesh = pya.QComboBox()
        for _, t in MESHES:
            self.mesh.addItem(t)
        f3.addRow('Mesh', self.mesh)
        self.timeout = pya.QSpinBox(); self.timeout.setRange(60, 1800); self.timeout.setValue(1800); self.timeout.setSuffix(' s')
        f3.addRow('Time limit per operating point', self.timeout)
        self.acct = pya.QComboBox()
        self.acct.addItem('Normal operation (independent job record; not charged to any campaign)')
        self.acct.addItem('Scientific verification (SA-013 pilot ledger: closed, no interactive allocation)')
        self.acct.currentIndexChanged = lambda *_: self._set_accounting()
        f3.addRow('Accounting', self.acct)
        row3 = pya.QHBoxLayout()
        self.ev_btn = pya.QPushButton('Evaluate selected candidates'); self.ev_btn.clicked = lambda *_: self.evaluate()
        self.cancel_btn = pya.QPushButton('Cancel'); self.cancel_btn.setEnabled(False); self.cancel_btn.clicked = lambda *_: self.cancel()
        row3.addWidget(self.ev_btn); row3.addWidget(self.cancel_btn); f3.addRow('', row3)
        self.progress = pya.QLabel('Idle.'); self.progress.setWordWrap(True); f3.addRow('Progress', self.progress)
        self.rtable = _table(['candidate', 'I (mA)', 'h (µm)', 'status', 'R_DS(on) Ω', 'R_excess Ω', 'setpoint', 'KCL', 'P balance',
                              'EM (status, known violations, unresolved)', 'provenance'], 110)
        f3.addRow('Evaluations of this session', self.rtable)
        lay.addWidget(g3)
        # ---------------------------------------------------------------- rankings
        g4 = pya.QGroupBox('Rankings (resistance and scoped EM separate; one organisation, current and mesh at a time)'); f4 = pya.QFormLayout(g4)
        self.rank_mesh = pya.QComboBox()
        for _, t in MESHES:
            self.rank_mesh.addItem(t)
        self.rank_mesh.setCurrentIndex(1); self.rank_mesh.currentIndexChanged = lambda *_: self.show_rankings()
        f4.addRow('Ranking mesh', self.rank_mesh)
        self.arch_btn = pya.QPushButton('Load archived SA-013 pilot results (no solve)'); self.arch_btn.clicked = lambda *_: self.load_archived()
        f4.addRow('', self.arch_btn)
        hdr = ['rank', 'candidate', 'source', 'R_DS(on) Ω', 'ΔR measured Ω', 'vs reference', 'Ω per µm²', 'Ω per cut', 'DRC/LVS', 'EM']
        self.rank_fixed = _table(hdr, 100); f4.addRow('Resistance, fixed resources (A), 30 mA', self.rank_fixed)
        self.rank_exp = _table(hdr, 100); f4.addRow('Resistance, expanded resources (B), 30 mA', self.rank_exp)
        self.emrank = _table(['rank', 'candidate', 'source', 'EM (status; known violations; unresolved)'], 100)
        f4.addRow('Scoped EM at 3.75 mA', self.emrank)
        self.em30 = _table(['rank', 'candidate', 'source', 'EM (status; known violations; unresolved)'], 90)
        f4.addRow('Scoped EM at 30 mA', self.em30)
        self.losses = _table(['candidate', 'source', 'Metal1 mW', 'Metal2 mW', 'Metal3 mW', 'vias mW', 'devices mW'], 100)
        f4.addRow('Loss contributions (30 mA)', self.losses)
        self.pvm = _table(['candidate', 'source', 'predicted ΔR Ω', 'measured ΔR Ω', 'prediction'], 90)
        f4.addRow('Predicted vs measured', self.pvm)
        lay.addWidget(g4)
        # ---------------------------------------------------------------- sensitivity
        g5 = pya.QGroupBox('Sensitivity representations (categories are never merged)'); v5 = pya.QVBoxLayout(g5)
        from ..mlcodesign.sensitivity import LOSS_MAP_NOTE
        note = pya.QLabel(LOSS_MAP_NOTE); note.setWordWrap(True); note.setStyleSheet('color: #b71c1c'); v5.addWidget(note)
        self.sens_btn = pya.QPushButton('Show sensitivities of the selected ranking row'); self.sens_btn.clicked = lambda *_: self.show_sensitivity()
        v5.addWidget(self.sens_btn)
        self.sens = _table(['quantity', 'value Ω', 'category', 'note'], 140); v5.addWidget(self.sens)
        lay.addWidget(g5)
        # ---------------------------------------------------------------- field, export
        g6 = pya.QGroupBox('Field viewer and export'); h6 = pya.QHBoxLayout(g6)
        self.field_btn = pya.QPushButton('Show field of selected evaluation'); self.field_btn.clicked = lambda *_: self.show_field()
        self.export_btn = pya.QPushButton('Export selected candidate (GDS + manifest)'); self.export_btn.clicked = lambda *_: self.export()
        h6.addWidget(self.field_btn); h6.addWidget(self.export_btn)
        lay.addWidget(g6)
        self.status = pya.QLabel(''); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.groups = dict(config=g1, candidates=g2, evaluation=g3, rankings=g4, sensitivity=g5, field=g6)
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
            self._session = Path(tempfile.mkdtemp(prefix='peoc_mlcodesign_'))
        return self._session

    def organisation(self):
        return ORGS[min(len(ORGS) - 1, qt_int(self.org, 'currentIndex'))]

    def contract_key(self):
        return CONTRACTS[min(1, qt_int(self.contract, 'currentIndex'))][0]

    def refresh_static(self):
        """Identity, limits, budget table and recipe list of the selected reference / contract (geometry only, fast)."""
        from ..mlcodesign import references as REF
        from ..mlcodesign.recipes import RECIPES
        org, c = self.organisation(), self.contract_key()
        try:
            self.ident.setText(P.identity_text(REF.identity(org)))
            lim = REF.contract_b_limit(org)
            self.limit_lab.setText(P.limit_text(lim) + ' (Contract B budgets may not exceed it; Contract A budgets are 0)')
        except Exception as exc:
            self.say(f'[!] Reference {org} unavailable: {type(exc).__name__}: {exc}'); lim = REF.zero_budget()
        for r, n in enumerate(('S', 'D')):
            for k, key in enumerate(P.BUDGET_KEYS):
                v = lim[n][key] if c == 'B' else 0
                it = pya.QTableWidgetItem(f'{v:g}')
                self.budget.setItem(r, k, it)
        self.budget.setEnabled(c == 'B')
        self.recipes.clear()
        names = [k for k, v in RECIPES.items() if v['contract'] == c]
        for i, k in enumerate(names):
            self.recipes.addItem(RECIPES[k]['text']); self.recipes.item(i).setCheckState(pya.Qt.Checked)
        self._recipe_names = names

    def budgets(self):
        out = {}
        for r, n in enumerate(('S', 'D')):
            out[n] = {}
            for k, key in enumerate(P.BUDGET_KEYS):
                it = self.budget.item(r, k)
                t = qt_str(it, 'text') if it is not None else '0'
                try:
                    out[n][key] = float(t)
                except ValueError:
                    out[n][key] = t                     # refused at the backend boundary with its reason
        return out

    @staticmethod
    def profile():
        from ..codesign.scope import canonical_profile
        return canonical_profile()

    def _set_accounting(self):
        self.accounting = ('operational', 'scientific_verification')[min(1, qt_int(self.acct, 'currentIndex'))]
        self.log_event(f'accounting mode: {self.accounting}')
        return self.accounting

    @staticmethod
    def _checked(item):
        cs = qt_get(item, 'checkState')
        return cs == pya.Qt.Checked or (hasattr(cs, 'to_i') and cs.to_i() == 2) or cs == 2

    def selected_recipes(self):
        return [self._recipe_names[i] for i in range(qt_int(self.recipes, 'count')) if self._checked(self.recipes.item(i))]

    def selected_currents(self):
        return [CURRENTS[i][0] for i in range(qt_int(self.cur, 'count')) if self._checked(self.cur.item(i))]

    def mesh_h(self):
        return MESHES[qt_int(self.mesh, 'currentIndex')][0]

    def _rows(self, table):
        return sorted({qt_int(i, 'row') for i in qt_get(table, 'selectedItems', [])})

    def selected_candidates(self):
        names = list((self.prepared or {}).get('candidates', {}))
        return [names[r] for r in self._rows(self.ctable) if r < len(names)]

    def _refuse_request(self, job):
        from ..mlcodesign.scope import check
        why = check(job, allow_stub=os.environ.get('PEOC_CODESIGN_ALLOW_STUB') == '1')
        if why:
            self.log_event(f"request refused: {'; '.join(why)}")
            return self.say(f"[!] {job['kind'].capitalize()} refused (outside the supported scope): {'; '.join(why)}.")
        return None

    # ============================================================================================ freshness
    def verify(self, action, discard=True):
        if self.prepared is None:
            return self.say(f'[!] {action} refused: no candidates (press Generate candidates).')
        why = P.stale_reasons(self.prep_ctx, P.context(self.prepared['config'], self.prepared['candidates']), self.prepared['candidates'])
        if not why:
            return None
        msg = f"[!] {action} refused: {'; '.join(why)}."
        if not discard:
            return msg
        self._invalidate(msg)
        return self.say(msg + ' The candidates and their results were discarded: press Generate candidates again.')

    def _invalidate(self, why):
        self.log_event(f'invalidated: {why}')
        self._release_field()
        self.prepared = None; self.prep_ctx = None; self.results = {}
        _fill(self.ctable, []); _fill(self.rtable, []); self.diag.setPlainText('')
        self.show_rankings()

    def verify_field(self, action, discard=True):
        own = self.field_owner
        if own is None or own[0] not in self.results:
            return f'{action} refused: the multilayer co-design field was discarded.'
        g = self.verify(action, discard=discard)
        if g:
            return g
        c = self.prepared['candidates'].get(own[0])
        why = P.result_stale(c, self.results[own[0]])
        v = self.views.get(own[0])
        try:
            cv = v.active_cellview() if v is not None and not v._destroyed() else None
            shown = cv is not None and cv.is_valid() and os.path.normcase(os.path.abspath(cv.filename())) == \
                os.path.normcase(os.path.abspath(c['gds']))
        except Exception:
            shown = False
        if not shown:
            why.append('the candidate layout is no longer shown in its own view')
        else:
            why += self._view_geometry_stale(v, c)
        return f"{action} refused: {'; '.join(why)}." if why else None

    @staticmethod
    def _view_geometry_stale(v, c):
        from ..codesign.presentation import view_stale
        try:
            cv = v.active_cellview()
            return view_stale(c, cv.layout(), cv.cell)
        except Exception as exc:
            return [f'the candidate geometry in the view could not be read ({type(exc).__name__})']

    def _open_candidate_views_stale(self, name, c):
        v = self.views.get(name)
        try:
            if v is None or v._destroyed():
                return []
            cv = v.active_cellview()
            if not (cv is not None and cv.is_valid() and os.path.normcase(os.path.abspath(cv.filename())) ==
                    os.path.normcase(os.path.abspath(c['gds']))):
                return []
        except Exception:
            return []
        return self._view_geometry_stale(v, c)

    # ============================================================================================ jobs
    def _start(self, kind, **job):
        if self.job is not None:
            return self.say('[!] A multilayer co-design job is already running: wait for it or press Cancel.') and False
        from ..codesign.operations import WORKER_TREE_RSS_BYTES, record
        job = dict(dict(kind=kind, workdir=str(self._session_dir()), profile=self.profile()), **dict(self.job_extra, **job))
        if self._refuse_request(job):
            return False
        n = max(1, len(job.get('names') or []) * len(job.get('currents_a') or []))
        lim = dict(run_seconds=int(job.get('timeout_s', 1800)) * n + 600) if kind == 'evaluate' else dict(run_seconds=1800)
        lim['worker_rss_bytes'] = WORKER_TREE_RSS_BYTES
        try:
            self.job = BackgroundMlCodesign(job, limits=lim, **self.worker_options)
        except Exception as exc:
            self.job = None
            return self.say(f'[!] The multilayer co-design worker was not started: {type(exc).__name__}: {str(exc)[:200]}') and False
        self.job_kind = kind; self._cancel_t = None
        self.last_job_record = record('start', workflow='mlcodesign', kind=kind, accounting=job.get('accounting', 'operational'),
                                      names=job.get('names'), currents_a=job.get('currents_a'), h_um=job.get('h_um'),
                                      evaluator=job.get('evaluator', 'fem_psp'), job_dir=str(self.job.dir), limits=lim)
        self.job_ctx = dict(t0=time.time(), context=self.prep_ctx, names=job.get('names'))
        for w in (self.gen_btn, self.ev_btn, self.export_btn, self.field_btn):
            w.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.log_event(f'job {kind} started')
        self._timer.start(); self.poll()
        return True

    def prepare(self):
        rs = self.selected_recipes()
        if not rs:
            return self.say('[!] Generate: select at least one audited recipe.')
        self._invalidate('new generation')
        return self._start('prepare', organisation=self.organisation(), contract=self.contract_key(), recipes=rs, budgets=self.budgets())

    def evaluate(self):
        g = self.verify('Evaluate')
        if g:
            return None
        cands = self.prepared['candidates']
        names = self.selected_candidates() or [n for n, c in cands.items() if c.get('evaluable')]
        bad = [f"{n} ({cands[n].get('status')})" for n in names if not cands[n].get('evaluable')]
        if bad:
            return self.say(f"[!] Evaluate refused: {', '.join(bad)} are not evaluable (only construction-LEGAL, representable, "
                            'within-budget candidates are solved; the reasons are listed under the candidate table).')
        cur = self.selected_currents()
        if not cur:
            return self.say('[!] Evaluate: select at least one drain current.')
        from ..mlcodesign.job import accounting_refusal
        from ..codesign.operations import preflight
        g = accounting_refusal(self.accounting, len(names) * len(cur))
        if g:
            self.log_event(g)
            return self.say('[!] ' + g)
        why, _ = preflight(self._session_dir())
        if why:
            return self.say(f"[!] Evaluate refused (resource safeguard): {'; '.join(why)}.")
        return self._start('evaluate', config=self.prepared['config'], candidates=cands, names=names, currents_a=cur, h_um=self.mesh_h(),
                           timeout_s=float(qt_int(self.timeout, 'value', 1800)), accounting=self.accounting)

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
        stop, mem = j.stop_report, j.memory_text()
        from ..codesign.operations import record
        self.last_job_record = record('end', workflow='mlcodesign', kind=kind, status=status, limit_stop=j.limit_stop, stop=stop, memory=mem,
                                      peak_additional_tree_rss_bytes=j.peak_additional_rss, wall_s=j.elapsed(), operating_points=len(recs),
                                      refused=(payload.get('reasons') if isinstance(payload, dict) and payload.get('refused') else None),
                                      cancelled=bool(isinstance(payload, dict) and payload.get('cancelled')) or self._cancel_t is not None)
        j.cleanup()
        for w in (self.gen_btn, self.ev_btn, self.export_btn, self.field_btn):
            w.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.log_event(f'job {kind} ended: {status}')
        self.progress.setText(f'{kind} ended: {status} ({mem}).')
        if status != 'done':
            self.say(f'[!] Multilayer co-design {kind} failed or was stopped; {len(recs)} operating points had completed.')
            if hasattr(self.dlg, 'output'):
                self.dlg.output.setPlainText(f'Multilayer co-design {kind} failed:\n{str(payload)[-3000:]}' + (f'\nStop report: {stop}' if stop else ''))
            return 'failed'
        if payload.get('refused'):
            return self.say(f"[!] Multilayer co-design {kind} refused by the worker: {'; '.join(payload.get('reasons') or [])}.") and 'refused'
        if kind == 'prepare':
            return self._apply_prepare(payload)
        return self._apply_evaluation(payload, ctx)

    def _apply_prepare(self, payload):
        if payload.get('cancelled'):
            return self.say('Generation cancelled: nothing kept.') and 'cancelled'
        self.prepared = payload
        self.prep_ctx = P.context(payload['config'], payload['candidates'])
        why = P.stale_reasons(self.prep_ctx, self.prep_ctx, payload['candidates'])
        if why:
            self.prepared = None; self.prep_ctx = None
            return self.say(f"[!] Generation result refused: {'; '.join(why)}.") and 'stale'
        cs = payload['candidates']
        _fill(self.ctable, P.candidate_rows(cs))
        self.diag.setPlainText(P.diagnostics_text(cs))
        self.ident.setText(P.identity_text(payload['config']['reference'], payload['config']))
        n_ev = sum(1 for c in cs.values() if c.get('evaluable'))
        n_v = sum(1 for c in cs.values() if (c.get('verification') or {}).get('status') == 'VERIFIED')
        self.show_rankings()
        self.say(f"Generated {len(cs)} candidates (reference included): {n_ev} evaluable, {n_v} DRC/LVS VERIFIED on their exact bytes. "
                 'Select candidates and press Evaluate, or load the archived SA-013 pilot results.')
        return 'done'

    def _apply_evaluation(self, payload, ctx):
        g = self.verify('Evaluation result')
        if g:
            return 'stale'
        if (ctx.get('context') or {}).get('config_digest') != self.prep_ctx.get('config_digest') or \
                payload.get('config_digest') != self.prepared['config'].get('digest'):
            return self.say('[!] Evaluation result refused: the configuration changed while it ran.') and 'stale'
        kept, refused = 0, []
        for name, r in payload['results'].items():
            c = self.prepared['candidates'].get(name)
            if r.get('status') in ('STALE_REFUSED', 'REFUSED_NOT_EVALUABLE') or P.result_stale(c, r):
                refused.append(f"{name}: {r.get('status')} {'; '.join(P.result_stale(c, r))}"); continue
            self.results[name] = r; kept += 1
        _fill(self.rtable, P.result_rows(self.results))
        self.show_rankings()
        msg = f'Evaluation finished: {kept} candidates kept' + (' (cancelled: remaining points not run)' if payload.get('cancelled') else '')
        self.say(msg + (f"; refused: {' | '.join(refused)}" if refused else '.'))
        return 'done'

    # ============================================================================================ rankings
    def records(self):
        from ..mlcodesign.payloads import session_rows
        recs = [dict(r) for r in ((self.archived or {}).get('records') or [])]
        recs += session_rows(self.results, (self.prepared or {}).get('candidates'))
        return recs

    def show_rankings(self):
        from ..mlcodesign import ranking as RK
        org = self.organisation()
        h = MESHES[qt_int(self.rank_mesh, 'currentIndex')][0]
        recs = self.records()
        cands = (self.prepared or {}).get('candidates')
        fixed = RK.resistance_ranking(recs, org, 'fixed', 0.03, h)
        exp = RK.resistance_ranking(recs, org, 'expanded', 0.03, h)
        _fill(self.rank_fixed, P.ranking_rows(fixed, cands)); _fill(self.rank_exp, P.ranking_rows(exp, cands))
        self._rank_rows = [d['row'] for d in fixed + exp]
        ref = RK.reference_row(recs, org, 0.03, h)
        if ref is not None:
            self._rank_rows.append(ref)
        _fill(self.emrank, P.em_rows(*RK.em_ranking(recs, org, 0.00375, h)))
        _fill(self.em30, P.em_rows(*RK.em_ranking(recs, org, 0.03, h)))
        _fill(self.losses, P.loss_table(self._rank_rows))
        _fill(self.pvm, P.pvm_rows(RK.predicted_vs_measured(fixed + exp, cands)))
        return len(self._rank_rows)

    def load_archived(self):
        from ..mlcodesign.payloads import archived
        try:
            self.archived = archived()
        except Exception as exc:
            return self.say(f'[!] Archived results not loaded: {type(exc).__name__}: {exc}')
        self.show_rankings()
        failed = [a for a in self.archived['attempts'] if a['status'] != 'OK']
        return self.say(f"Loaded {len(self.archived['records'])} archived SA-013 pilot operating points (no solve); "
                        f"{len(failed)} archived attempts failed and are not ranked ("
                        + '; '.join(f"{a['name']} h {a['h_um']}: {a['status']}" for a in failed) + ').')

    def show_sensitivity(self):
        from ..mlcodesign.sensitivity import rows_for
        rows = self._rows(self.rank_fixed) and [self._rank_rows[i] for i in self._rows(self.rank_fixed) if i < len(self._rank_rows)]
        nf = qt_int(self.rank_fixed, 'rowCount')
        if not rows:
            sel = self._rows(self.rank_exp)
            rows = [self._rank_rows[nf + i] for i in sel if nf + i < len(self._rank_rows)]
        if not rows:
            rows = self._rank_rows[-1:]                 # the reference row (if any)
        if not rows:
            return self.say('[!] Sensitivity: load archived results or evaluate first, then select a ranking row.')
        r = rows[0]
        _fill(self.sens, P.sensitivity_rows(rows_for(r)))
        return self.say(f"Sensitivity representations of {r['name']} ({P.src(r)}, {r['I_a'] * 1e3:g} mA, h {r['h_um']} µm).", head=False)

    # ============================================================================================ views, field, export
    def _open_view(self, path, key):
        mw = pya.Application.instance().main_window()
        if hasattr(self.dlg, 'register_analysis_path'):
            self.dlg.register_analysis_path(path)
        src_view = getattr(self.dlg, 'view', None)
        mw.load_layout(str(path), 1)
        v = pya.LayoutView.current(); v.max_hier(); v.zoom_fit()
        self.views[key] = v
        if src_view is not None:
            self.dlg.view = src_view
        return v

    def preview_reference(self):
        from ..mlcodesign import references as REF
        org = self.organisation()
        try:
            p = REF.reference_gds(org)
        except Exception as exc:
            return self.say(f'[!] Reference {org} refused: {exc}')
        self._open_view(p, f'reference_{org}')
        return self.say(f"Showing the reference {org} read-only ({p.name}, SHA-256 {REF.REFERENCES[org]['sha256'][:12]}).")

    def preview_candidate(self):
        names = self.selected_candidates()
        if not names:
            return self.say('[!] Preview: select a candidate row first.')
        g = self.verify('Preview')
        if g:
            return g
        c = self.prepared['candidates'][names[0]]
        if not c.get('gds'):
            return self.say(f"[!] Preview: {names[0]} has no geometry ({c.get('status')}).")
        self._open_view(c['gds'], names[0])
        return self.say(f"Showing {names[0]} ({c.get('recipe_text')}): {c.get('status')}, DRC/LVS {(c.get('verification') or {}).get('status')}.")

    def _selected_result(self):
        rows = self._rows(self.rtable)
        flat = [(n, k) for n, r in self.results.items() for k, _ in enumerate(r.get('points') or [])]
        return flat[rows[0]] if rows and rows[0] < len(flat) else (flat[0] if flat else None)

    def show_field(self):
        sel = self._selected_result()
        if sel is None:
            return self.say('[!] No evaluation with a field: evaluate a candidate first.')
        g = self.verify('Show field')
        if g:
            return g
        name, k = sel
        pt = self.results[name]['points'][k]
        fs = pt.get('_field')
        if fs is None:
            return self.say(f'[!] {name}: no field stored for this operating point ({pt.get("eval_status")}).')
        c = self.prepared['candidates'][name]
        v = self.views.get(name)
        try:
            alive = v is not None and not v._destroyed()
        except Exception:
            alive = False
        if not alive:
            v = self._open_view(c['gds'], name)
        why = self._view_geometry_stale(v, c)
        if why:
            self.log_event(f"show field refused: {'; '.join(why)}")
            return self.say(f"[!] Show field refused: {'; '.join(why)}. Close the edited view (or undo the edits) and try again.")
        f = self.dlg.fields
        f.set_field(fs, pt.get('_em_screen'), None, dict(gds_sha256=c['gds_sha256'], inputs_key=None))
        f.mlcodesign_owned = True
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
                        'candidate view (loss-density maps are not sensitivity maps); re-verified before every redraw and export.', head=False)

    def _release_field(self):
        f = getattr(self.dlg, 'fields', None)
        if f is not None and getattr(f, 'mlcodesign_owned', False):
            try:
                f.set_field(None)
            except Exception:
                pass
            f.mlcodesign_owned = False
        self.field_owner = None

    def release(self):
        self._release_field()

    def export(self, target=None):
        from ..mlcodesign.export import EXPORTABLE, ExportRefused, export_candidate
        names = self.selected_candidates()
        if not names:
            return self.say('[!] Export: select a candidate row first.')
        g = self.verify('Export')
        if g:
            return g
        name = names[0]
        c = self.prepared['candidates'][name]
        if c.get('status') not in EXPORTABLE:
            return self.say(f"[!] Export refused: {name} is {c.get('status')} ({'; '.join(c.get('reasons') or []) or '-'}).")
        vs = self._open_candidate_views_stale(name, c)
        if vs:
            return self.say(f"[!] Export refused: {'; '.join(vs)}. The export copies the generated file bytes; close the edited view first.")
        r = self.results.get(name)
        if r is not None and P.result_stale(c, r):
            return self.say(f'[!] Export refused: the stored result of {name} does not belong to the prepared candidate.')
        if target is None:
            target = pya.QFileDialog.getSaveFileName(self, 'Export multilayer co-design candidate', f"{name.replace(':', '_')}.gds", 'GDS (*.gds)')
            if not target:
                return None
            g = self.verify('Export')
            if g:
                return g
            vs = self._open_candidate_views_stale(name, c)
            if vs:
                return self.say(f"[!] Export refused: {'; '.join(vs)}.")
        summ = [{k: v for k, v in p.items() if not k.startswith('_')} for p in (r or {}).get('points') or []] or None
        try:
            man = export_candidate(c, target, config=self.prepared['config'], results=summ,
                                   provenance=dict(profile=self.prepared['config'].get('profile'),
                                                   solver=[p.get('provenance') for p in (summ or [])] or 'not evaluated in this session'))
        except ExportRefused as exc:
            return self.say(f'[!] Export refused: {exc}')
        self.log_event(f'exported {name} -> {target}')
        self.say(f"Exported {name} to {target} (SHA-256 {man['sha256'][:12]}; DRC/LVS {man['verification']['status']}: "
                 f"{man['verification_note']}). Manifest written next to it; references and sources untouched.")
        return man

    def shutdown(self):
        done = []
        try:
            self._timer.stop()
        except Exception:
            pass
        if self.job is not None:
            try:
                self.job.stop(grace_s=2.0); self.job.cleanup(); done.append('mlcodesign worker stopped')
            except Exception as exc:
                done.append(f'mlcodesign stop failed: {type(exc).__name__}')
            self.job = None
        self._release_field()
        if self._session:
            import shutil
            shutil.rmtree(self._session, ignore_errors=True)
        return done
