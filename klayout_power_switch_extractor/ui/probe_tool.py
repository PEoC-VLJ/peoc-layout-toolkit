"""KLayout dialog for marker-probe extraction (SA-002 passive, SA-003 MOSFET, SA-004 fields).

Two explicit modes, never mixed:
  * Passive interconnect resistance (bias-independent, 1 V normalisation).
  * MOSFET on-resistance R_DS(on) (bias-dependent): official LVS fingers + PSP at the
    entered operating point, coupled to the extracted metal/via network.
Runs on the layout in the current view (read only). The 'Field analysis' tab (SA-004)
draws quantitative maps (potential, voltage relative to a terminal, |K|, |J|, Joule power
density, EM utilisation) with view markers only (the layout is not changed), a colour bar,
fixed/locked ranges, region / cross-section / via inspection, raw exports and the native
2.5D view of a separate analysis layout.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import math

import pya

from ..profiles.registry import Registry, make_stack as registry_make_stack
from ..profiles.technology import ProfileError, capability_report, capability_text
from ..resistance.probe_extraction import extract_probe_resistance, ProbeSpec, to_json
from ..resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding, SUPPORTED_CORNERS
from .qtcompat import qt_get, qt_int, qt_str
from .field_panel import FieldPanel
from . import window_state
from ..resistance import presentation as pres
from .. import __version__
import json
import os

REGISTRY = Path(__file__).resolve().parents[2] / 'Examples' / 'library' / 'configs' / 'example_registry.json'
CANDIDATE_COLOURS = [(0xd03b3b, 'red'), (0x2a78d6, 'blue'), (0x0ca30c, 'green'), (0xeb6834, 'orange'), (0x6250d6, 'violet')]

MARKER_HELP = ('Terminals are marker boxes on their own layers (defaults: 9000/0 = probe A / drain, 9001/0 = probe B / source, '
               '9002/0 = gate, 9003/0 = body). Draw a box on the marker layer over the metal of the terminal (select the marker layer '
               'in the Layers panel, then the Box tool in the toolbar). '
               'If the box overlaps several metals, choose the conductor explicitly. Prefer axis-aligned boxes: other shapes may be '
               'refused by the footprint check.')

# SA-009: the technology selector is built from the profile registry (built-in verified profiles + imported user
# profiles). The former illustrative GF180 entry (Metal1 value derived from a resistivity) is no longer offered.
TECHNOLOGIES = [(label, spec['key']) for label, spec in Registry().entries()]      # built-ins (labels from the profiles)


def make_stack(spec):
    return registry_make_stack(spec)


def _colour(t):
    """t in [0,1] -> blue..red (int RGB)."""
    t = min(max(t, 0.0), 1.0)
    r = int(255 * min(1.0, 2 * t)); b = int(255 * min(1.0, 2 * (1 - t))); g = int(255 * (1 - abs(2 * t - 1)) * 0.85)
    return (r << 16) | (g << 8) | b


class ProbeResistanceDialog(pya.QDialog):
    def __init__(self, parent=None, view=None):
        super().__init__(parent)
        # rc6 GUI-03/04/05 (decision D3): an ordinary non-modal window owned by the KLayout main window, with minimise,
        # maximise and close buttons and without the context-help "?" button (it had no help content).
        self.setWindowFlags(pya.Qt.Window | pya.Qt.WindowTitleHint | pya.Qt.WindowSystemMenuHint | pya.Qt.WindowMinimizeButtonHint
                            | pya.Qt.WindowMaximizeButtonHint | pya.Qt.WindowCloseButtonHint)
        self.setModal(False)
        self._closed = False; self._in_poll = False; self._help = None; self._start_maximised = False
        self.lifecycle_log = []                       # rc6: close / reopen / shutdown notes (scripted evidence, Details panel)
        self.view = view or pya.LayoutView.current()
        self.extraction = None
        self.markers = []
        self.setWindowTitle(f'Power-transistor resistance extractor {__version__}')
        self._mos_cache = None
        task_box = pya.QGroupBox('Task'); form = pya.QFormLayout(task_box)
        term_box = pya.QGroupBox('Terminals (marker layer -> conductor)'); tform = pya.QFormLayout(term_box)
        num_box = pya.QGroupBox('Mesh, solver and excitation'); nform = pya.QFormLayout(num_box)
        self.source = pya.QLabel(self._source_text())
        form.addRow('Layout (read only)', self.source)
        self.mode = pya.QComboBox()
        self.mode.addItem('Passive interconnect resistance (bias-independent)')
        self.mode.addItem('MOSFET on-resistance R_DS(on) (bias-dependent, PSP)')
        self.mode.currentIndexChanged = lambda *_: self._mode_changed()
        form.addRow('Mode', self.mode)
        self.registry = Registry(); self._tech_specs = []
        self.tech = pya.QComboBox()
        self._refill_tech()
        self.tech.currentIndexChanged = lambda *_: self._fill_layers()
        tech_row = pya.QHBoxLayout(); tech_row.addWidget(self.tech, 1)
        self.import_btn = pya.QPushButton('Import profile...'); self.import_btn.clicked = lambda *_: self.import_profile()
        self.import_btn.setToolTip('Load a passive technology profile (JSON, schema peoc.technology/2). It is validated before use and '
                                   'always marked USER-DEFINED, unverified. Template: klayout_power_switch_extractor/profiles/templates.')
        tech_row.addWidget(self.import_btn)
        form.addRow('Technology', tech_row)
        cfg_row = pya.QHBoxLayout()
        self.save_cfg_btn = pya.QPushButton('Save settings...'); self.save_cfg_btn.clicked = lambda *_: self.report(self.save_config())
        self.load_cfg_btn = pya.QPushButton('Load settings...'); self.load_cfg_btn.clicked = lambda *_: self.load_config()
        for w in (self.save_cfg_btn, self.load_cfg_btn):
            w.setToolTip('Analysis settings (layout identity, profile and digest, markers, conductors, mode, bias/current, mesh, solver, '
                         'field display) as JSON. Settings, not results: press Extract after loading.')
            cfg_row.addWidget(w)
        cfg_row.addStretch(1)
        form.addRow('Analysis settings', cfg_row)
        self.example_label = pya.QLabel(''); self.example_label.setWordWrap(True); self.example_label.setTextFormat(pya.Qt.RichText)
        self.example_btn = pya.QPushButton('Load verified settings'); self.example_btn.clicked = lambda *_: self.load_example()
        self.example_label.setVisible(False); self.example_btn.setVisible(False)
        form.addRow(self.example_btn, self.example_label)
        tech_note = self.tech_note = pya.QLabel('Select a technology profile.')
        tech_note.setWordWrap(True); tech_note.setStyleSheet('color: #52514e')
        self.tech_toggle = self._toggle('What this technology profile supports', tech_note)
        form.addRow('', self.tech_toggle); form.addRow('', tech_note)
        self.marker_a = pya.QLineEdit('9000/0'); self.marker_b = pya.QLineEdit('9001/0')
        self.layer_a = pya.QComboBox(); self.layer_b = pya.QComboBox()
        self.label_a = pya.QLabel('Probe A marker (V = 1 V)'); self.label_b = pya.QLabel('Probe B marker (V = 0 V)')
        tform.addRow(self.label_a, self.marker_a); tform.addRow('    conductor', self.layer_a)
        tform.addRow(self.label_b, self.marker_b); tform.addRow('    conductor', self.layer_b)
        self.layout_status = pya.QLabel(''); self.layout_status.setWordWrap(True)
        self.layout_status.setTextFormat(pya.Qt.RichText); tform.addRow(self.layout_status)
        hint = self.marker_hint = pya.QLabel(MARKER_HELP); hint.setWordWrap(True); hint.setStyleSheet('color: #52514e')
        self.hint_toggle = self._toggle('How to place terminal markers', hint)
        tform.addRow(self.hint_toggle); tform.addRow(hint)
        self.mesh = pya.QDoubleSpinBox(); self.mesh.setDecimals(3); self.mesh.setRange(0.005, 10.0); self.mesh.setValue(0.2)
        self.mesh.setSuffix(' \u00b5m'); nform.addRow('Mesh size h', self.mesh)
        self.solver = pya.QComboBox(); self.solver.addItem('direct (sparse LU)'); self.solver.addItem('pcg (Jacobi CG)')
        self.common = pya.QCheckBox('Allow one probe to join several islands (intentional common terminal)')
        self.current = pya.QDoubleSpinBox(); self.current.setDecimals(3); self.current.setRange(0.0, 1e4); self.current.setValue(0.0)
        self.current.setSuffix(' mA')
        self.current.setSpecialValueText('0 = normalised (1 V, not physical)')
        nform.addRow('Physical current I_A (passive fields, EM)', self.current)
        adv = pya.QWidget(); af = pya.QFormLayout(adv); af.setContentsMargins(0, 0, 0, 0)
        af.addRow('Linear solver', self.solver); af.addRow('', self.common)
        self.adv_toggle = self._toggle('Advanced solver options', adv)
        nform.addRow(self.adv_toggle); nform.addRow(adv)
        # ---- MOSFET mode controls
        self.mos_box = pya.QGroupBox('MOSFET operating point (official LVS devices + PSP 103.6; gate and body are ideal bias nodes)')
        mf = pya.QFormLayout(self.mos_box)
        self.gate_mode = pya.QComboBox(); self.body_mode = pya.QComboBox()
        for combo in (self.gate_mode, self.body_mode):
            for item in ('marker -> LVS net', 'LVS net name', 'all recognised (assumption)'):
                combo.addItem(item)
        self.gate_ref = pya.QLineEdit('9002/0'); self.body_ref = pya.QLineEdit('9003/0')
        mf.addRow('Gate binding', self.gate_mode); mf.addRow('  marker / net', self.gate_ref)
        mf.addRow('Body binding', self.body_mode); mf.addRow('  marker / net', self.body_ref)
        def spin(lo, hi, val, dec, suffix):
            s = pya.QDoubleSpinBox(); s.setDecimals(dec); s.setRange(lo, hi); s.setValue(val); s.setSuffix(suffix); return s
        self.vds = spin(-2.0, 2.0, 0.05, 4, ' V'); self.vgs = spin(-2.0, 2.0, 1.0, 3, ' V'); self.vbs = spin(-2.0, 2.0, 0.0, 3, ' V')
        self.temp = spin(-60.0, 200.0, 27.0, 1, ' \u00b0C')
        mf.addRow('V_DS (external)', self.vds); mf.addRow('V_GS (external)', self.vgs); mf.addRow('V_BS (external)', self.vbs)
        mf.addRow('Temperature', self.temp)
        self.corner = pya.QComboBox()
        for c in SUPPORTED_CORNERS:
            self.corner.addItem(c)
        mf.addRow('Process corner', self.corner)
        self.segments = pya.QSpinBox(); self.segments.setRange(0, 64); self.segments.setValue(0)
        self.segments.setSpecialValueText('contacts (one segment per Contact row; default)')
        mf.addRow('Width segments per finger', self.segments)
        self.output = pya.QPlainTextEdit(); self.output.setReadOnly(True); self.output.setMinimumHeight(110)
        self.output.setMinimumWidth(520)
        mono = pya.QFont('Consolas'); mono.setPointSize(9); self.output.setFont(mono)
        self.output.setPlaceholderText('Details, numerical checks, EM screening and diagnostics of the last run appear here.')
        self.headline = pya.QLabel('No result yet: set the terminals and press Extract.'); self.headline.setWordWrap(True)
        self._set_head('No result yet: set the terminals and press Extract.')
        self.headline.setTextInteractionFlags(pya.Qt.TextSelectableByMouse)
        run = self.extract_btn = pya.QPushButton('Extract'); run.clicked = self.run; run.setDefault(True)
        self.cancel_btn = pya.QPushButton('Cancel run'); self.cancel_btn.clicked = lambda *_: self.cancel_job('cancelled by the user')
        self.cancel_btn.setEnabled(False)
        self.job = None; self.background = True       # Extract runs in a separate KLayout batch process (window stays responsive)
        self._job_timer = pya.QTimer(self); self._job_timer.setInterval(300); self._job_timer.timeout = lambda *_: self.poll_job()
        check = pya.QPushButton('Check inputs'); check.clicked = lambda *_: self.show_check()
        export = pya.QPushButton('Export JSON...'); export.clicked = self.export
        self.check_btn = check; self.export_btn = export
        clear = pya.QPushButton('Clear overlay'); clear.clicked = lambda *_: self.clear_overlay()
        about = pya.QPushButton('Model scope / help'); about.clicked = lambda *_: self.show_help()
        close = pya.QPushButton('Close'); close.clicked = lambda *_: self.close()     # rc6 GUI-02: never bind the native slot
        buttons = pya.QHBoxLayout()
        for b in (run, self.cancel_btn, check, export, clear, about, close):
            buttons.addWidget(b)
        self.tabs = pya.QTabWidget()
        page = self._page = pya.QWidget(self); pl = pya.QVBoxLayout(page)
        pl.addWidget(task_box); pl.addWidget(term_box); pl.addWidget(num_box); pl.addWidget(self.mos_box); pl.addStretch(1)
        self._scrolls = []                          # keep Python references (pya would delete them)

        def scrolled(w):
            sa = pya.QScrollArea(); sa.setWidget(w); sa.setWidgetResizable(True); sa.setFrameShape(pya.QFrame.NoFrame)
            self._scrolls.append(sa)
            return sa
        self._extraction_scroll = scrolled(page)
        self.tabs.addTab(self._extraction_scroll, 'Extraction')
        self.fields = FieldPanel(self)
        self.overlay = self.fields.mode            # SA-002/SA-003 compatibility: indices 0..2 unchanged
        self._field_scroll = scrolled(self.fields)
        self.tabs.addTab(self._field_scroll, 'Field analysis')
        self._opt_scroll = None
        try:                                        # Metal3 shape optimisation (separate process)
            from .optimiser_panel import OptimiserPanel
            self.optimiser = OptimiserPanel(self)
            self._opt_scroll = scrolled(self.optimiser)
            self.tabs.addTab(self._opt_scroll, 'Metal3 optimisation')
        except Exception as exc:                    # never break the extraction workflows
            self.optimiser = None
            self._optimiser_error = f'{type(exc).__name__}: {exc}'
        # SA-011 CP3 WP4: workflow selector. Manual probes is the default and unchanged; the Resistance Explorer is a
        # separate tab with its own settings, worker and graphics (passive linear, pair-equipotential only).
        self._workflow = 'manual'
        self.explorer = None; self._explorer_scroll = None
        try:
            from .explorer_panel import ExplorerPanel
            self.explorer = ExplorerPanel(self)
            self._explorer_scroll = scrolled(self.explorer)
        except Exception as exc:                    # never break the manual workflow
            self._explorer_error = f'{type(exc).__name__}: {exc}'
        # SA-012 WP5: Device + Metal3 co-design of the verified SG13G2 LV NMOS generator family (separate workflow, own worker)
        self.codesign = None; self._codesign_scroll = None
        try:
            from .codesign_panel import CodesignPanel
            self.codesign = CodesignPanel(self)
            self._codesign_scroll = scrolled(self.codesign)
        except Exception as exc:                    # never break the other workflows
            self._codesign_error = f'{type(exc).__name__}: {exc}'
        # SA-013 WP6: Multilayer & Via co-design of the audited references (separate workflow, own worker)
        self.mlcodesign = None; self._mlcodesign_scroll = None
        try:
            from .mlcodesign_panel import MlCodesignPanel
            self.mlcodesign = MlCodesignPanel(self)
            self._mlcodesign_scroll = scrolled(self.mlcodesign)
        except Exception as exc:                    # never break the other workflows
            self._mlcodesign_error = f'{type(exc).__name__}: {exc}'
        self.workflow_combo = pya.QComboBox()
        self.workflow_combo.addItem('Manual probes (marker terminals; default)')
        self.workflow_combo.addItem('Resistance Explorer (passive candidate search; PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL)')
        self._modes = ['manual', 'explorer']
        if self.codesign is not None:
            self.workflow_combo.addItem('Device + Metal3 co-design (verified SG13G2 LV NMOS generator family only)')
            self._modes.append('codesign')
        if self.mlcodesign is not None:
            self.workflow_combo.addItem('Multilayer & Via co-design (audited SG13G2 LV NMOS references and legal routing recipes)')
            self._modes.append('mlcodesign')
        self.workflow_combo.setEnabled(self.explorer is not None or self.codesign is not None or self.mlcodesign is not None)
        self.workflow_combo.currentIndexChanged = lambda *_: self.set_workflow(
            self._modes[min(len(self._modes) - 1, qt_int(self.workflow_combo, 'currentIndex'))])
        self.run_context = None
        results = self._results = pya.QWidget(self); rl = pya.QVBoxLayout(results); rl.setContentsMargins(0, 0, 0, 0)
        self.op_line = pya.QLabel(''); self.op_line.setWordWrap(True); self.op_line.setTextFormat(pya.Qt.RichText)
        self.details_toggle = self._toggle('Details (numerical checks, loss split, EM, diagnostics)', self.output, expanded=True)
        rl.addLayout(buttons); rl.addWidget(self.headline); rl.addWidget(self.op_line); rl.addWidget(self.details_toggle)
        rl.addWidget(self.output)
        self.splitter = pya.QSplitter(pya.Qt.Vertical, self)
        self.splitter.addWidget(self.tabs); self.splitter.addWidget(results)
        self.splitter.setStretchFactor(0, 3); self.splitter.setStretchFactor(1, 2); self.splitter.setChildrenCollapsible(False)
        box = pya.QVBoxLayout(self); box.setContentsMargins(8, 8, 8, 8)
        wf = pya.QHBoxLayout(); wf.addWidget(pya.QLabel('Workflow')); wf.addWidget(self.workflow_combo, 1)
        box.addLayout(wf)
        box.addWidget(self.splitter)
        self._fill_layers()
        self._mode_changed()
        # live layout watch (like the legacy toolkit): follow the current layout and its markers
        self._sig = None; self._layout_key = self._current_layout_key()
        for w in (self.marker_a, self.marker_b, self.gate_ref, self.body_ref):
            w.textChanged = lambda *_: self.update_marker_status()
        for c in (self.layer_a, self.layer_b, self.gate_mode, self.body_mode):
            c.currentIndexChanged = lambda *_: self.update_marker_status()
        self._watch = pya.QTimer(self); self._watch.setInterval(800); self._watch.timeout = lambda *_: self.watch_layout()
        self._watch.start()
        self._cand_markers = []
        self.recognise_example(self._layout_key)
        self.update_marker_status()

    # -------------------------------------------------------------- helpers
    HEAD_STYLES = dict(ok=('#2e7d32', '#eef7ee'), warn=('#ef6c00', '#fff4e5'), error=('#c62828', '#fdecea'), info=('#607d8b', '#f3f5f7'))

    def _set_head(self, text):
        """Result line: the text itself states the status ([OK] / [!]); the colour only repeats it."""
        t = str(text)
        kind = ('error' if t.startswith('[!] ERROR') else 'warn' if t.startswith('[!]') else
                'ok' if t.startswith(('[OK]', 'Passive resistance', 'MOSFET  R_DS')) else 'info')
        fg, bg = self.HEAD_STYLES[kind]
        self.headline.setStyleSheet(f'font-weight: bold; font-size: 11pt; padding: 6px; color: #1a1a1a; '
                                    f'background: {bg}; border-left: 6px solid {fg}')
        self.headline.setText(t)

    def _toggle(self, title, widget, expanded=False):
        """A flat 'disclosure' button that shows / hides `widget` (keeps the dialog compact)."""
        b = pya.QToolButton(); b.setCheckable(True); b.setChecked(expanded); b.setAutoRaise(True)
        b.setToolButtonStyle(pya.Qt.ToolButtonTextBesideIcon)
        b.setArrowType(pya.Qt.DownArrow if expanded else pya.Qt.RightArrow); b.setText(title)
        widget.setVisible(expanded)

        def flip(on):
            widget.setVisible(on); b.setArrowType(pya.Qt.DownArrow if on else pya.Qt.RightArrow)
        b.toggled = flip
        self._keep = getattr(self, '_keep', []) + [b, widget]
        return b

    def operating_point_text(self):
        """The operating point of the CURRENT inputs, and whether the shown result belongs to it."""
        if getattr(self, '_workflow', 'manual') == 'explorer' and getattr(self, 'explorer', None) is not None:
            from .explorer_logic import explorer_scope_line       # no inherited manual operating point or EM statement
            return explorer_scope_line(float(qt_get(self.explorer.cur, 'value', 0.0)))
        if self._mos():
            txt = (f"MOSFET at V_DS {qt_get(self.vds, 'value', 0):.4g} V, V_GS {qt_get(self.vgs, 'value', 0):.4g} V, "
                   f"V_BS {qt_get(self.vbs, 'value', 0):.4g} V, {qt_get(self.temp, 'value', 27):.4g} \u00b0C, "
                   f"{list(SUPPORTED_CORNERS)[qt_int(self.corner, 'currentIndex')]} (physical bias; nonlinear, never rescaled)")
            colour = '#2e7d32'
        elif float(qt_get(self.current, 'value', 0.0)) > 0:
            txt = (f"passive, physical current I_A = {float(qt_get(self.current, 'value', 0.0)):.4g} mA from A to B "
                   "(fields and EM in physical units; R does not depend on it)")
            colour = '#2e7d32'
        else:
            txt = ("passive, NORMALISED: 1 V between A and B. R does not depend on the excitation (linear model; accuracy set by "
                   "the mesh and the profile values); the field values are not a physical operating point and EM is not "
                   "applicable. Set I_A > 0 for physical fields.")
            colour = '#ef6c00'
        rc = getattr(self, 'run_context', None) or {}
        if self.extraction is not None and rc.get('inputs_key') is not None:
            txt += (' &nbsp;<i>(the result shown uses these settings)</i>' if rc['inputs_key'] == self.inputs_key() else
                    ' &nbsp;<b>[!] differs from the result shown: press Extract</b>')
            if rc['inputs_key'] != self.inputs_key():
                colour = '#ef6c00'
        return f'<span style="color:{colour}"><b>Operating point:</b> {txt}</span>'

    # -------------------------------------------------------------- SA-011 CP3: workflow selector
    def workflow(self):
        return self._workflow

    def set_workflow(self, mode):
        """Switch between the manual probes and the Resistance Explorer. The graphics of the mode that is left are released
        (overlays removed, layer display restored); settings and results of both modes are kept and verified at reuse."""
        modes = getattr(self, '_modes', ['manual', 'explorer', 'codesign'])
        if mode not in modes or (mode == 'explorer' and self.explorer is None) or \
                (mode == 'codesign' and getattr(self, 'codesign', None) is None) or \
                (mode == 'mlcodesign' and getattr(self, 'mlcodesign', None) is None):
            return self._workflow
        idx = modes.index(mode)
        if qt_int(self.workflow_combo, 'currentIndex') != idx:
            self.workflow_combo.blockSignals(True); self.workflow_combo.setCurrentIndex(idx)
            self.workflow_combo.blockSignals(False)
        if mode == self._workflow:
            return mode
        notes = []
        try:
            self._clear_highlights()
            n = self.fields.clear(restore=True)
            if n:
                notes.append(n)
            if getattr(self.fields, 'explorer_owned', False):          # an Explorer field never stays in manual mode
                self.fields.set_field(None); self.fields.explorer_owned = False
        except Exception as exc:
            notes.append(f'field overlay release: {type(exc).__name__}')
        if self.explorer is not None:
            try:
                self.explorer.release()
            except Exception as exc:
                notes.append(f'explorer release: {type(exc).__name__}')
        if getattr(self, 'codesign', None) is not None:          # a co-design field never stays in another workflow
            try:
                self.codesign.release()
            except Exception as exc:
                notes.append(f'codesign release: {type(exc).__name__}')
        if getattr(self, 'mlcodesign', None) is not None:        # SA-013 WP6: a multilayer field never stays in another workflow
            try:
                self.mlcodesign.release()
            except Exception as exc:
                notes.append(f'mlcodesign release: {type(exc).__name__}')
        self._workflow = mode
        cur = qt_get(self.tabs, 'currentWidget')
        while qt_int(self.tabs, 'count') > 0:
            self.tabs.removeTab(0)
        if mode == 'explorer':
            pages = [(self._explorer_scroll, 'Resistance Explorer'), (self._field_scroll, 'Field analysis')]
        elif mode == 'codesign':
            pages = [(self._codesign_scroll, 'Device + Metal3 co-design'), (self._field_scroll, 'Field analysis')]
        elif mode == 'mlcodesign':
            pages = [(self._mlcodesign_scroll, 'Multilayer && Via co-design'), (self._field_scroll, 'Field analysis')]
        else:
            pages = [(self._extraction_scroll, 'Extraction'), (self._field_scroll, 'Field analysis')]
            if self._opt_scroll is not None:
                pages.append((self._opt_scroll, 'Metal3 optimisation'))
        for w, t in pages:
            self.tabs.addTab(w, t)
        self.tabs.setCurrentWidget(pages[0][0] if cur not in [w for w, _ in pages] else cur)
        for b in (self.extract_btn, self.check_btn, self.export_btn):
            b.setEnabled(mode == 'manual' and self.job is None)
        self.details_toggle.setText('Details (coverage, numerical checks, diagnostics)' if mode != 'manual' else
                                    'Details (numerical checks, loss split, EM, diagnostics)')
        try:
            self._op_text = self.operating_point_text(); self.op_line.setText(self._op_text)
            if mode == 'codesign':                   # SA-012 WP5: the manual operating point does not apply to this workflow
                from .codesign_panel import OP_TEXT
                self.op_line.setText(OP_TEXT)
            elif mode == 'mlcodesign':
                from .mlcodesign_panel import OP_TEXT as ML_OP_TEXT
                self.op_line.setText(ML_OP_TEXT)
        except Exception:
            pass
        if mode == 'mlcodesign':
            self.mlcodesign.refresh_static()
            self._set_head('Multilayer & Via co-design: audited SG13G2 LV NMOS references and legal Metal1/Via1/Metal2/Via2 recipes '
                           'only. Configure, press Generate candidates, then Evaluate or Load archived SA-013 results.')
        elif mode == 'codesign':
            self.codesign.refresh_static()
            self._set_head('Device + Metal3 co-design: verified SG13G2 LV NMOS PS_NG50 family only. Press Prepare designs, then '
                           'Evaluate (matched current) or Load accepted SA-012 results. Manual settings and results are kept.')
        elif mode == 'explorer':
            self.explorer.refresh_profiles(); self.explorer.refresh_source()
            self._set_head('Resistance Explorer: PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL resistance between finite candidate footprints. '
                           'Set the scope, press Discover, Preflight, Evaluate. Manual settings and results are kept.')
        else:
            self._sig = None; self.update_marker_status()
            self._set_head('Manual probes: set the terminals and press Extract.' if self.extraction is None else
                           'Manual probes: the kept result is verified again before reuse; press Draw in Field analysis to show it.')
        self._log(f'workflow -> {mode}' + (f' ({"; ".join(notes)})' if notes else ''))
        return mode

    # -------------------------------------------------------------- rc6 window lifecycle (decision D1-D4)
    def may_draw(self):
        """Automatic drawing, layer hiding and view activation are allowed only while this window is open and not minimised."""
        try:
            return (not self._closed and not self._destroyed() and bool(qt_get(self, 'isVisible', False))
                    and not bool(qt_get(self, 'isMinimized', False)))
        except Exception:
            return False

    def keyPressEvent(self, ev):
        """D2: Esc does not close the extractor (Close and the title-bar X do); other keys keep the QDialog behaviour."""
        try:
            k = ev.key() if callable(getattr(ev, 'key', None)) else ev.key
            k = k.to_i() if hasattr(k, 'to_i') else int(k)
            esc = pya.Qt.Key_Escape
            if k == (esc.to_i() if hasattr(esc, 'to_i') else int(esc)):
                ev.accept(); return
        except Exception:
            pass
        super().keyPressEvent(ev)

    def closeEvent(self, ev):
        self._release_on_close('window closed')
        super().closeEvent(ev)

    def reject(self):                                # QDialog.close() and the title-bar X arrive here (Esc is filtered above)
        self._release_on_close('window closed')
        super().reject()

    def _log(self, text):
        self.lifecycle_log.append(text)

    def _release_on_close(self, why):
        """Idempotent. Graphics released, layer display restored, monitoring stopped; settings, valid results and running
        background jobs are kept (D1: a job that completes while the window is closed stores its result, draws nothing)."""
        if self._closed:
            return None
        self._closed = True
        self.save_geometry()
        notes = []
        try:
            self._watch.stop()
        except Exception:
            pass
        try:
            self._clear_highlights()
        except Exception as exc:
            notes.append(f'highlights: {type(exc).__name__}')
        try:
            n = self.fields.release()
            if n:
                notes.append(n)
        except Exception as exc:
            notes.append(f'overlay release failed: {type(exc).__name__}: {str(exc)[:120]}')
        try:
            if self.explorer is not None:
                self.explorer.release()
        except Exception as exc:
            notes.append(f'explorer release: {type(exc).__name__}')
        try:
            if self._help is not None and not self._help._destroyed():
                self._help.hide()
        except Exception:
            pass
        self._log(f'{why}: overlay and highlights removed, layer display restored, monitoring stopped'
                  + (f' ({"; ".join(notes)})' if notes else ''))
        return notes

    def reopen(self):
        """Called when the Tools entry shows a closed window again: monitoring resumes and the kept result is verified in
        full (fail closed). Nothing is redrawn automatically: the user presses Draw."""
        if not self._closed:
            return None
        self._closed = False
        self._watch.start()
        self.watch_layout()
        msg = None
        if self.extraction is not None and not self._is_analysis(self._current_layout_key()):
            msg = self.verify_current('Reuse after reopening')
            if msg is None:
                self.report('Window reopened: the kept result was verified against the current layout, geometry, file, settings '
                            'and profile. The overlay is not redrawn automatically: press Draw in Field analysis.')
        self._log('reopened: ' + (msg or ('result verified' if self.extraction is not None else 'no result')))
        return msg

    def save_geometry(self):
        """D4: the NORMAL geometry (never a minimised one) and the maximised state, in KLayout's own configuration."""
        try:
            g = qt_get(self, 'normalGeometry', None)
            if g is None or qt_get(g, 'width', 0) <= 0:
                g = qt_get(self, 'geometry', None)
            ws = qt_get(self, 'windowState', 0)
            ws = ws.to_i() if hasattr(ws, 'to_i') else int(ws)
            mx = pya.Qt.WindowMaximized; mx = mx.to_i() if hasattr(mx, 'to_i') else int(mx)
            text = window_state.encode(int(qt_get(g, 'x')), int(qt_get(g, 'y')), int(qt_get(g, 'width')), int(qt_get(g, 'height')),
                                       bool(ws & mx))
            if text:
                pya.Application.instance().set_config(window_state.CONFIG_KEY, text)
            return text
        except Exception as exc:
            self._log(f'geometry not saved: {type(exc).__name__}')
            return None

    @staticmethod
    def _screens():
        out = []
        try:
            for sc in pya.QGuiApplication.screens():
                a = qt_get(sc, 'availableGeometry')
                out.append((int(qt_get(a, 'x')), int(qt_get(a, 'y')), int(qt_get(a, 'width')), int(qt_get(a, 'height'))))
        except Exception:
            pass
        return out

    def restore_geometry(self):
        """Stored geometry if it is valid and on an available screen; else None (the caller uses fit_to_screen)."""
        try:
            text = pya.Application.instance().get_config(window_state.CONFIG_KEY)
        except Exception:
            text = None
        g, why = window_state.place(text, self._screens())
        self.geometry_restore = dict(applied=g, reason=why)
        if g is None:
            return None
        self.setGeometry(g['x'], g['y'], g['width'], g['height'])
        self.splitter.setSizes([int(0.62 * g['height']), int(0.38 * g['height'])])
        self._start_maximised = g['maximised']
        return g

    def show_window(self):
        """Show (or bring back) the window: restores a minimised window to its previous normal or maximised state."""
        was_closed = self._closed or not qt_get(self, 'isVisible', False)
        if qt_get(self, 'isMinimized', False):
            ws = qt_get(self, 'windowState', 0); ws = ws.to_i() if hasattr(ws, 'to_i') else int(ws)
            mx = pya.Qt.WindowMaximized; mx = mx.to_i() if hasattr(mx, 'to_i') else int(mx)
            self.showMaximized() if ws & mx else self.showNormal()
            self._sig = None                         # re-run the marker check: candidate outlines are drawn now
        elif was_closed and self._start_maximised:
            self.showMaximized()
        else:
            self.show()
        self._start_maximised = False
        self.raise_(); self.activateWindow()
        if self._closed:
            self.reopen()
        else:
            self.watch_layout()

    def shutdown(self):
        """KLayout exits: no orphan workers, no timers on destroyed views. Every step is independent."""
        done = []
        for name in ('_watch', '_job_timer'):
            try:
                getattr(self, name).stop(); done.append(f'{name} stopped')
            except Exception:
                pass
        for name in ('job', 'bn_job'):
            j = getattr(self, name, None)
            if j is not None:
                try:
                    j.cancel(); done.append(f'{name} worker stopped')
                except Exception as exc:
                    done.append(f'{name} stop failed: {type(exc).__name__}')
                setattr(self, name, None)
        o = getattr(self, 'optimiser', None)
        if o is not None:
            for name in ('_cmp_timer', 'timer'):
                try:
                    t = getattr(o, name, None)
                    if t is not None:
                        t.stop(); done.append(f'optimiser.{name} stopped')
                except Exception:
                    pass
            j = getattr(o, 'cmp_job', None)
            if j is not None:
                try:
                    j.cancel(); done.append('compare worker stopped')
                except Exception as exc:
                    done.append(f'compare stop failed: {type(exc).__name__}')
                o.cmp_job = None
            pr = getattr(o, 'proc', None)
            if pr is not None and pr.poll() is None:
                # rc6 G12: the cancel file is honoured only between solves (one solve may take up to its timeout): request it,
                # wait a bounded grace period, then end the run's own process tree. Never any other process.
                from .process_stop import stop_process
                try:
                    rep = stop_process(pr, request_cancel=o.cancel)
                except Exception as exc:
                    rep = dict(state=f'stop failed: {type(exc).__name__}: {exc}')
                self.optimisation_stop = rep
                done.append(f"optimisation run: {rep.get('state')} ({rep.get('waited_s')} s)")
                try:
                    o.log.close()
                except Exception:
                    pass
                try:
                    if o.cfg and rep.get('state') != 'cancelled_cooperatively':
                        Path(o.cfg['workdir'], 'KLAYOUT_EXIT_NOTE.txt').write_text(
                            f"KLayout exited while this optimisation was running: {rep}. The cancellation was requested; the run did "
                            "not finish its current solve within the grace period and its process tree was ended. archive.json and "
                            "progress.json keep the evaluations completed so far; result.json was not written by this run.\n",
                            encoding='utf8')
                except Exception:
                    pass
        try:
            self.fields._vp_timer.stop()
        except Exception:
            pass
        if getattr(self, 'explorer', None) is not None:
            try:
                done += self.explorer.shutdown()
            except Exception as exc:
                done.append(f'explorer shutdown failed: {type(exc).__name__}')
        if getattr(self, 'codesign', None) is not None:
            try:
                done += self.codesign.shutdown()
            except Exception as exc:
                done.append(f'codesign shutdown failed: {type(exc).__name__}')
        if getattr(self, 'mlcodesign', None) is not None:
            try:
                done += self.mlcodesign.shutdown()
            except Exception as exc:
                done.append(f'mlcodesign shutdown failed: {type(exc).__name__}')
        if not self._closed:
            self._release_on_close('KLayout exit')
        self._log('shutdown: ' + ', '.join(done))
        return done

    def show_help(self):
        """rc6 GUI-03: one non-modal Help / model scope window (same text as before); the extractor stays usable."""
        h = self._help
        try:
            alive = h is not None and not h._destroyed()
        except Exception:
            alive = False
        if not alive:
            h = self._help = pya.QDialog(self)
            h.setWindowTitle('Model scope and limitations')
            h.setWindowFlags(pya.Qt.Window | pya.Qt.WindowTitleHint | pya.Qt.WindowSystemMenuHint | pya.Qt.WindowMinimizeButtonHint
                             | pya.Qt.WindowMaximizeButtonHint | pya.Qt.WindowCloseButtonHint)
            h.setModal(False)
            lay = pya.QVBoxLayout(h)
            h._text = pya.QTextBrowser(h); h._text.setReadOnly(True); h._text.setOpenExternalLinks(False)
            lay.addWidget(h._text)
            b = pya.QPushButton('Close', h); b.clicked = lambda *_: h.close()
            row = pya.QHBoxLayout(); row.addStretch(1); row.addWidget(b); lay.addLayout(row)
            h.resize(620, 560)
        h._text.setPlainText(self.scope_text())
        h.show(); h.raise_(); h.activateWindow()
        return h

    def scope_text(self):
        from ..explorer.service import SCOPE_STATEMENT, TIE_BASIS
        return (pres.SCOPE_TEXT + ('\n\nSelected profile\n - ' + self.technology_summary(self._stack) if self._stack else '')
                + '\n\nResistance Explorer (Workflow selector)\n - ' + SCOPE_STATEMENT + '\n - Near ties: ' + TIE_BASIS
                + '\n - Backend M: one direct sparse solve per requested pair on one reusable common mesh; methods F and S are '
                  'research implementations and are not offered.')

    def fit_to_screen(self):
        """Initial size within the available area of the screen holding the KLayout window (Windows scaling aware)."""
        try:
            scr = pya.QApplication.desktop().availableGeometry(self.parentWidget() or self)
            W, H, X, Y = qt_get(scr, 'width'), qt_get(scr, 'height'), qt_get(scr, 'x'), qt_get(scr, 'y')
            w, h = int(min(900, max(620, 0.40 * W))), int(0.92 * H)     # leave most of the screen to the layout
            self.resize(w, h); self.move(int(X + W - w - 8), int(Y + 8))
            self.splitter.setSizes([int(0.62 * h), int(0.38 * h)])
            return (w, h, W, H)
        except Exception:
            return None

    # -------------------------------------------------------------- live layout watch
    def _current_layout_key(self):
        try:
            v = pya.LayoutView.current()
            if v is None:
                return None
            cv = v.active_cellview()
            if not cv.is_valid():
                return None
            mw = pya.Application.instance().main_window()
            return (qt_get(mw, 'current_view_index', None), cv.index(), cv.filename(), cv.cell.name if cv.cell else None)
        except Exception:
            return None

    def _marker_signature(self):
        try:
            cv = self.view.active_cellview(); ly = cv.layout(); cell = cv.cell
        except Exception:
            return None
        out = []
        for e in (self.marker_a, self.marker_b, self.gate_ref, self.body_ref):
            t = qt_str(e).strip()
            try:
                l, d = (int(x) for x in t.split('/')); li = ly.find_layer(l, d)
                out.append((t, None if li is None else str(cell.dbbox_per_layer(li))))
            except Exception:
                out.append((t, None))
        return (tuple(out), bool(cv.is_dirty()))

    def technology_summary(self, stack):
        """What the selected profile supports, derived from its data (SA-009 capability contract; never from GDS numbers)."""
        rep = capability_report(stack)
        state = dict(CANONICAL='verified (canonical)', CANONICAL_VERIFIED='verified (canonical)',
                     USER_DEFINED_UNVERIFIED='USER-DEFINED, unverified: the values are the profile author\'s responsibility',
                     ILLUSTRATIVE='ILLUSTRATIVE: workflow test only', SYNTHETIC='SYNTHETIC test values').get(stack.classification, stack.classification)
        return (f"Profile {stack.profile_id} ({state}; {stack.value_set} values; digest {str(rep['digest'])[:12]}). "
                f"Silicon validation: not established. The numerical solvers are technology independent; the parameters and models are not. "
                f"Supported: {capability_text(rep)}")

    def _refill_tech(self, select_key=None):
        """Selector entries from the registry; keeps the current selection when possible."""
        entries = self.registry.entries()
        old = self._tech_specs[qt_int(self.tech, 'currentIndex')]['key'] if self._tech_specs and qt_int(self.tech, 'currentIndex') >= 0 else None
        self._tech_specs = [spec for _, spec in entries]
        self.tech.blockSignals(True); self.tech.clear()
        for label, _ in entries:
            self.tech.addItem(label)
        keys = [s['key'] for s in self._tech_specs]
        want = select_key or old
        self.tech.setCurrentIndex(keys.index(want) if want in keys else 0)
        self.tech.blockSignals(False)

    def _tech_spec(self):
        i = qt_int(self.tech, 'currentIndex')
        return self._tech_specs[i if 0 <= i < len(self._tech_specs) else 0]

    # ------------------------------------------------------------------ saved analysis configuration (SA-009 WP4)
    CONFIG_SCHEMA = 'peoc.analysis_config/1'

    def config_dict(self):
        spec = self._tech_spec(); f = self.fields
        try:
            cv = self._cellview()
            src = dict(path=cv.filename() or None, sha256=self._gds_sha(), cell=cv.cell.name, unsaved_edits=bool(cv.is_dirty()),
                       geometry_snapshot=self._geometry_snapshot())
        except Exception:
            src = None
        layer_gds = f._layer_gds() if f.fs is not None else None
        if f.fs is not None and layer_gds is None and qt_str(f.layer, 'currentText').startswith('All layers'):
            layer_gds = 'ALL'
        return dict(schema=self.CONFIG_SCHEMA, release=__version__,
                    note='Saved analysis SETTINGS, not a numerical result: press Extract after loading.',
                    source=src,
                    profile=dict(key=spec['key'], digest=spec['digest'], path=spec['path'], value_set=spec['value_set'],
                                 profile_id=self._stack.profile_id if self._stack else None,
                                 validation_state=self._stack.classification if self._stack else None),
                    mode='mosfet' if self._mos() else 'passive',
                    markers=dict(a=qt_str(self.marker_a), b=qt_str(self.marker_b), gate=qt_str(self.gate_ref), body=qt_str(self.body_ref)),
                    conductors=dict(a=self._layer(self.layer_a), b=self._layer(self.layer_b)),
                    mesh_um=float(qt_get(self.mesh, 'value', 0.2)), solver=qt_int(self.solver, 'currentIndex'),
                    common_terminal=bool(qt_get(self.common, 'isChecked', False)), current_ma=float(qt_get(self.current, 'value', 0.0)),
                    mos=dict(gate_mode=qt_int(self.gate_mode, 'currentIndex'), body_mode=qt_int(self.body_mode, 'currentIndex'),
                             vds=float(qt_get(self.vds, 'value', 0)), vgs=float(qt_get(self.vgs, 'value', 0)), vbs=float(qt_get(self.vbs, 'value', 0)),
                             temperature_c=float(qt_get(self.temp, 'value', 27)), corner=qt_int(self.corner, 'currentIndex'),
                             segments=int(qt_get(self.segments, 'value', 0))),
                    fields=dict(mode=qt_int(f.mode, 'currentIndex'), layer_gds=layer_gds, auto=bool(qt_get(f.auto, 'isChecked', True)),
                                lock=bool(qt_get(f.lock, 'isChecked', False)), log=bool(qt_get(f.log, 'isChecked', False)),
                                vmin=float(qt_get(f.vmin, 'value', 0)), vmax=float(qt_get(f.vmax, 'value', 1)), nbins=qt_int(f.nbins, 'value', 12),
                                arrows=bool(qt_get(f.arrows, 'isChecked', True))))

    def save_config(self, path=None):
        path = path or pya.QFileDialog.getSaveFileName(self, 'Save analysis settings', 'analysis_settings.json', 'JSON (*.json)')
        if not path:
            return None
        Path(path).write_text(json.dumps(self.config_dict(), indent=1), encoding='utf8')
        return f'Analysis settings saved to {path} (settings only; no result).'

    def _config_problems(self, cfg):
        """SA-009-C1: complete structural, range and capability validation BEFORE anything is applied. Returns (problems, plan)."""
        from ..profiles.technology import layer_id, capability_report
        from . import settings_validation as SV
        P = []

        def obj(x, key):
            v = x.get(key) if isinstance(x, dict) else None
            if not isinstance(v, dict):
                P.append(f'{key}: must be an object'); return {}
            return v

        def num(x, key, widget, what):              # rc6: huge JSON integers (10**400) are refused, never OverflowError
            return SV.check_number(P, x.get(key), widget.minimum, widget.maximum, what)

        def idx(x, key, combo, what):
            return SV.check_index(P, x.get(key), combo.count, what)

        def flag(x, key, what):
            return SV.check_flag(P, x.get(key), what)
        if not isinstance(cfg, dict) or cfg.get('schema') != self.CONFIG_SCHEMA:
            return [f'not an analysis-settings file ({self.CONFIG_SCHEMA})'], None
        plan = {}
        pr = obj(cfg, 'profile')
        spec, staged = None, None
        if isinstance(cfg.get('profile'), dict):  # rc6: an unregistered profile is STAGED (no registry or selector change)
            spec, staged, sp = SV.stage_profile(self._tech_specs, pr, self.registry)
            P.extend(sp)
        stack = None
        if spec is not None:
            try:
                stack = make_stack(spec)
            except Exception as exc:
                P.append(f"profile {spec['key']} refused: {'; '.join(getattr(exc, 'errors', [str(exc)]))[:200]}")
        plan['spec'] = spec; plan['stack'] = stack; plan['staged_entry'] = staged
        mode = cfg.get('mode')
        if mode not in ('passive', 'mosfet'):
            P.append(f'mode: must be "passive" or "mosfet" (got {mode!r})')
        elif mode == 'mosfet' and stack is not None and capability_report(stack)['capabilities']['nonlinear_device']['status'] != 'AVAILABLE':
            P.append(f'mode mosfet is not available for profile {stack.profile_id}')
        plan['mode'] = mode
        mk = obj(cfg, 'markers')
        for k in ('a', 'b', 'gate', 'body'):
            if not (isinstance(mk.get(k), str) and layer_id(mk[k]) is not None):
                P.append(f'markers.{k}: must be a layer/datatype such as 9000/0 (got {mk.get(k)!r})')
        if stack is not None:
            from ..profiles.technology import process_roles
            roles = process_roles(stack)
            for k in ('a', 'b', 'gate', 'body'):
                pair = layer_id(mk.get(k)) if isinstance(mk.get(k), str) else None
                if pair in roles:
                    P.append(f'markers.{k}: {mk[k]} is {roles[pair]} of profile {stack.profile_id}')
        plan['markers'] = mk
        cd = obj(cfg, 'conductors')
        for k in ('a', 'b'):
            v = cd.get(k)
            if v is not None and not (isinstance(v, str) and stack is not None and v in stack.conductors):
                P.append(f'conductors.{k}: {v!r} is not a conductor of the selected profile')
        plan['conductors'] = cd
        plan['mesh_um'] = num(cfg, 'mesh_um', self.mesh, 'mesh_um')
        plan['solver'] = idx(cfg, 'solver', self.solver, 'solver')
        plan['common_terminal'] = flag(cfg, 'common_terminal', 'common_terminal')
        plan['current_ma'] = num(cfg, 'current_ma', self.current, 'current_ma')
        m = obj(cfg, 'mos')
        plan['mos'] = dict(gate_mode=idx(m, 'gate_mode', self.gate_mode, 'mos.gate_mode'), body_mode=idx(m, 'body_mode', self.body_mode, 'mos.body_mode'),
                           vds=num(m, 'vds', self.vds, 'mos.vds'), vgs=num(m, 'vgs', self.vgs, 'mos.vgs'), vbs=num(m, 'vbs', self.vbs, 'mos.vbs'),
                           temperature_c=num(m, 'temperature_c', self.temp, 'mos.temperature_c'), corner=idx(m, 'corner', self.corner, 'mos.corner'))
        plan['mos']['segments'] = SV.check_int_range(P, m.get('segments'), self.segments.minimum, self.segments.maximum, 'mos.segments')
        fc = obj(cfg, 'fields'); f = self.fields
        fp = dict(mode=idx(fc, 'mode', f.mode, 'fields.mode'), auto=flag(fc, 'auto', 'fields.auto'), lock=flag(fc, 'lock', 'fields.lock'),
                  log=flag(fc, 'log', 'fields.log'), arrows=flag(fc, 'arrows', 'fields.arrows'),
                  vmin=num(fc, 'vmin', f.vmin, 'fields.vmin'), vmax=num(fc, 'vmax', f.vmax, 'fields.vmax'))
        fp['nbins'] = SV.check_int_range(P, fc.get('nbins'), f.nbins.minimum, f.nbins.maximum, 'fields.nbins')
        lg = fc.get('layer_gds')
        if lg is not None and not (lg == 'ALL' or (isinstance(lg, str) and layer_id(lg) is not None)):
            P.append(f'fields.layer_gds: must be null, "ALL" or a layer/datatype (got {lg!r})')
        elif isinstance(lg, str) and lg != 'ALL' and stack is not None and lg not in {c.gds for c in stack.conductors.values()}:
            P.append(f'fields.layer_gds: {lg} is not a conductor layer of profile {stack.profile_id}')
        fp['layer_gds'] = lg
        if fp['mode'] is not None and stack is not None:
            from .field_panel import DISPLAY_MODES
            fm = DISPLAY_MODES[fp['mode']][1]
            caps = capability_report(stack)['capabilities']
            if fm == 'em_utilisation' and caps['em_screening']['status'] != 'AVAILABLE':
                P.append(f'fields.mode EM utilisation: EM screening is NOT_AVAILABLE for profile {stack.profile_id}')
            if fm == 'volume_current' and caps['volume_current']['status'] == 'NOT_AVAILABLE':
                P.append(f'fields.mode volume current: no thickness in profile {stack.profile_id}')
        plan['fields'] = fp
        src = cfg.get('source')
        P.extend(SV.source_problems(src))          # rc6: nested source types (path, digests, cell, unsaved_edits)
        plan['source'] = src if isinstance(src, dict) else None
        return P, plan

    def load_config(self, path=None):
        """Apply saved settings ATOMICALLY: the whole file is validated (structure, types, ranges, profile digest, capability
        compatibility) before any control changes; any problem refuses the file and nothing changes. A different source
        layout or geometry is applied with a visible warning. Settings, not a result: press Extract."""
        path = path or pya.QFileDialog.getOpenFileName(self, 'Load analysis settings', '', 'JSON (*.json)')
        if not path:
            return None
        if self._cellview_or_none() is None:
            self._set_head('[!] SETTINGS REFUSED: open the layout first (settings are applied to the layout in the view).'); return None
        try:
            cfg = json.loads(Path(path).read_text(encoding='utf8'))
        except Exception as exc:
            self._set_head(f'[!] SETTINGS REFUSED: {Path(str(path)).name} is not readable JSON ({type(exc).__name__}).'); return None
        probs, plan = self._config_problems(cfg)
        if probs:
            self._set_head(f'[!] SETTINGS REFUSED: {Path(str(path)).name} ({len(probs)} problem(s)); nothing was changed. Details below.')
            self.output.setPlainText('Analysis settings refused (no control was changed):\n' + '\n'.join(f' - {p}' for p in probs))
            return None
        # ---- apply (everything validated) ----
        if plan['staged_entry'] is not None:      # rc6: the staged profile is registered only now
            self.registry.commit(plan['staged_entry'])
            self._refill_tech(select_key=plan['spec']['key'])
        self.tech.setCurrentIndex([s['key'] for s in self._tech_specs].index(plan['spec']['key'])); self._fill_layers()
        self.mode.setCurrentIndex(1 if plan['mode'] == 'mosfet' else 0)
        mk = plan['markers']
        self.marker_a.setText(mk['a']); self.marker_b.setText(mk['b']); self.gate_ref.setText(mk['gate']); self.body_ref.setText(mk['body'])
        names = list(self._stack.conductors)
        for side, combo in (('a', self.layer_a), ('b', self.layer_b)):
            want = plan['conductors'].get(side)
            combo.setCurrentIndex(0 if want is None else names.index(want) + 1)
        self.mesh.setValue(plan['mesh_um']); self.solver.setCurrentIndex(plan['solver']); self.common.setChecked(plan['common_terminal'])
        self.current.setValue(plan['current_ma'])
        m = plan['mos']
        self.gate_mode.setCurrentIndex(m['gate_mode']); self.body_mode.setCurrentIndex(m['body_mode'])
        self.vds.setValue(m['vds']); self.vgs.setValue(m['vgs']); self.vbs.setValue(m['vbs']); self.temp.setValue(m['temperature_c'])
        self.corner.setCurrentIndex(m['corner']); self.segments.setValue(m['segments'])
        f, fc = self.fields, plan['fields']
        f.mode.setCurrentIndex(fc['mode']); f.auto.setChecked(fc['auto']); f.lock.setChecked(fc['lock']); f.log.setChecked(fc['log'])
        f.vmin.setValue(fc['vmin']); f.vmax.setValue(fc['vmax']); f.nbins.setValue(fc['nbins']); f.arrows.setChecked(fc['arrows'])
        f.pending_layer = fc['layer_gds']             # restored after the next compatible solve (or reported)
        notes = [f"field layer {fc['layer_gds']} will be selected after the next Extract"] if fc['layer_gds'] else []
        src = plan['source'] or {}
        cur = dict(sha256=self._gds_sha(), cell=self._cellview().cell.name, snap=self._geometry_snapshot())
        diffs = []
        if src.get('sha256') != cur['sha256'] or src.get('cell') != cur['cell']:
            diffs.append(f"file/cell differ (saved for {Path(src.get('path') or '?').name}, cell {src.get('cell')})")
        if src.get('geometry_snapshot') is not None and src.get('geometry_snapshot') != cur['snap']:
            diffs.append('the solve-relevant geometry (incl. unsaved edits) differs from the geometry it was saved with')
        elif src.get('geometry_snapshot') is None:
            diffs.append('the saved file records no geometry snapshot (older settings file): geometry identity not checked')
        if diffs:
            head = '[!] Settings applied, but ' + '; '.join(diffs) + ': check markers and conductors, then press Extract.'
        else:
            head = '[OK] Settings loaded for this layout and geometry (settings only; press Extract for a result).'
        if cfg.get('release') != __version__:
            notes.append(f"saved with release {cfg.get('release')}, this is {__version__}")
        self._set_head(head)
        self.output.setPlainText(f'Analysis settings loaded from {path}.' + ('\nNotes:\n' + '\n'.join(f' - {n}' for n in notes) if notes else ''))
        return head

    def _cellview_or_none(self):
        try:
            return self._cellview()
        except Exception:
            return None

    def import_profile(self, path=None):
        """Import a user-defined passive profile (data only; validated before it can be selected)."""
        path = path or pya.QFileDialog.getOpenFileName(self, 'Import technology profile (JSON, peoc.technology/2)', '', 'JSON (*.json)')
        if not path:
            return None
        try:
            entry, warnings = self.registry.import_file(path)
        except Exception as exc:                       # SA-009-C1: every failure is a refusal, never an unhandled error
            errs = getattr(exc, 'errors', None) or [f'{type(exc).__name__}: {exc}']
            self._set_head(f'[!] PROFILE REFUSED: {Path(str(path)).name} ({len(errs)} problem(s)); details below. Nothing was changed.')
            self.output.setPlainText('Profile refused (no solve was started; the previous selection is kept):\n'
                                     + '\n'.join(f' - {e}' for e in errs))
            return None
        self._refill_tech(select_key=f"user:{entry['digest'][:12]}:{entry['value_sets'][0]}")
        self._fill_layers()
        self._set_head(f"[OK] Profile imported: {entry['name']} (USER-DEFINED, unverified; value sets {', '.join(entry['value_sets'])}).")
        self.output.setPlainText('Imported profile ' + entry['path'] + '\nDigest ' + entry['digest'] + '\n'
                                 + self.technology_summary(self._stack) + ('\nWarnings:\n' + '\n'.join(f' - {w}' for w in warnings) if warnings else ''))
        return entry

    def register_analysis_path(self, path):
        """A layout opened by the tool itself (2.5D analysis layout, optimised candidate in Compare): showing it must
        never replace the user's source layout or clear its results."""
        if not hasattr(self, '_analysis_paths'):
            self._analysis_paths = set()
        self._analysis_paths.add(os.path.normcase(os.path.abspath(str(path))))

    def _is_analysis(self, key):
        return bool(key and key[2] and os.path.normcase(os.path.abspath(key[2])) in getattr(self, '_analysis_paths', set()))

    def sync_layout_watch(self):
        """Compatibility: re-read the current view only if it is a source layout (never an analysis view)."""
        key = self._current_layout_key()
        if self._is_analysis(key):
            return
        v = pya.LayoutView.current()
        if v is not None:
            self.view = v
        self._layout_key = key; self._sig = None
        self.source.setText(self._source_text())

    def _geometry_signature(self):
        """Cheap fingerprint of what an extraction depends on: unsaved edits, file time, bounding boxes of every
        conductor, cut and marker layer of the cell and their shape counts in that cell (changes when shapes are added or
        removed, or moved beyond the layer's bounding box; a move or resize inside it is not detected)."""
        try:
            cv = self.view.active_cellview(); ly = cv.layout(); cell = cv.cell
            path = cv.filename()
            layers = [c.gds for c in self._stack.conductors.values()] + [c.gds for c in self._stack.cuts.values()]
            layers += [qt_str(e).strip() for e in (self.marker_a, self.marker_b, self.gate_ref, self.body_ref)]
            boxes = []
            for t in layers:
                try:
                    l, d = (int(x) for x in t.split('/')); li = ly.find_layer(l, d)
                    boxes.append(None if li is None else (str(cell.dbbox_per_layer(li)), cell.shapes(li).size()))   # bbox + shape count
                except ValueError:
                    boxes.append(None)
            mt = os.path.getmtime(path) if path and os.path.isfile(path) else None
            return (bool(cv.is_dirty()), mt, tuple(boxes))
        except Exception:
            return None

    def _geometry_snapshot(self):
        """Full hash of the solve-relevant geometry (geometry_snapshot); None if unavailable."""
        from .geometry_snapshot import snapshot, relevant_layers
        try:
            cv = self.view.active_cellview()
            markers = [qt_str(e) for e in (self.marker_a, self.marker_b, self.gate_ref, self.body_ref)]
            return snapshot(cv.layout(), cv.cell, relevant_layers(self._stack, markers))
        except Exception:
            return None

    def _snapshot_changed(self, *, only_if_dirty=False):
        """SA-009-C1 (fail closed): True if a result exists and its geometry cannot be confirmed: no snapshot recorded at
        extraction, current snapshot unavailable, or different. only_if_dirty: cheap watcher path (skip the hash while the
        layout has no unsaved edits); every reuse/export/draw uses the full check."""
        if self.extraction is None:
            return False
        ref = getattr(self, '_extract_snap', None)
        if ref is None:
            return True
        if only_if_dirty:
            try:
                if not self._cellview().is_dirty():
                    return False
            except Exception:
                return True
        cur = self._geometry_snapshot()
        return cur is None or cur != ref

    def verify_current(self, action='This operation'):
        """Fresh validity check immediately before reuse or export of the current result, independent of watcher timing.
        Returns None if the result belongs to the current source, geometry (incl. hierarchy and unsaved edits), profile
        digest and analysis inputs; else a refusal text (and the result is cleared)."""
        if self.extraction is None:
            return f'{action} refused: no current result (press Extract).'
        why = []
        if self._current_layout_key() != getattr(self, '_extract_key', None):
            why.append('another layout or cell is selected')
        if self._snapshot_changed():
            why.append('the layout geometry changed or could not be verified since the extraction')
        rc = getattr(self, 'run_context', None) or {}
        if rc.get('inputs_key') != self.inputs_key():
            why.append('analysis settings or the technology profile changed since the extraction')
        if rc.get('gds_sha256') != self._gds_sha():
            why.append('the layout file on disk changed since the extraction')
        dg = ((self.extraction.get('technology') or {}).get('provenance') or {}).get('profile_digest')
        if dg is not None and dg != self._tech_spec().get('digest'):
            why.append('the selected profile digest differs from the profile of the result')
        if why:
            self._clear_results(f"[!] {action} refused: {'; '.join(why)}. Results and overlays were cleared; press Extract again.")
            return f"{action} refused: {'; '.join(why)}."
        return None

    def _clear_results(self, message):
        self.extraction = None; self._extract_geom = None; self._extract_snap = None
        self.fields.set_field(None); self.output.clear()
        self._set_head(message)

    def watch_layout(self):
        if not qt_get(self, 'isVisible', True) or getattr(self, '_closed', False):
            return
        drawable = self.may_draw()
        if drawable and not getattr(self, '_was_drawable', True):
            self._sig = None                         # restored from minimised: candidate outlines are drawn again
        self._was_drawable = drawable
        self.fields.refresh_if_dirty()
        try:
            t = self.operating_point_text()
            if t != getattr(self, '_op_text', None):
                self._op_text = t
                if getattr(self, '_workflow', 'manual') not in ('codesign', 'mlcodesign'):
                    self.op_line.setText(t)
        except Exception:
            pass
        key = self._current_layout_key()
        if self._is_analysis(key):                     # an analysis view is shown: the source layout and its results stay
            self.source.setText(self._source_text() + '   (an analysis view is shown; the source layout is unchanged)')
            return
        try:                                           # the same file reopened at the same view index between two ticks
            gone = self.view is not None and self.view._destroyed()     # gives the same key: the old view object is dead
        except Exception:
            gone = True
        if key != self._layout_key or gone:
            if self.job is not None:
                self.cancel_job('cancelled: another layout or cell was selected while it was running')
            self._layout_key = key
            self.view = pya.LayoutView.current()
            self.source.setText(self._source_text())
            self._clear_highlights()
            self._reset_incompatible_conductors()
            had = self.extraction is not None or self.fields.fs is not None
            if key is None:
                self._clear_results('No layout open: open a layout in KLayout (File > Open).'
                                    + (' Previous results were cleared.' if had else ''))
            else:
                name = Path(key[2]).name if key[2] else '(unsaved layout)'
                self._clear_results(f'Layout {name} - cell {key[3]} selected.'
                                    + (' Previous results belonged to another layout and were cleared.' if had else '')
                                    + ' Set the terminals and press Extract.')
            if getattr(self, 'optimiser', None) is not None:
                self.optimiser.struct = None; self.optimiser.refresh_source()
                self.optimiser.valid.setText('not validated (layout changed): press Validate layout')
                if self.optimiser.compare_data or getattr(self.optimiser, '_cmp_shown', None) is not None:
                    self.optimiser.compare_data = []; self.optimiser._cmp_shown = None
                    if getattr(self.optimiser, 'proc', None) is None:      # a running optimisation keeps its own status line
                        self.optimiser.status.setText('Comparison closed (layout changed). Press Compare baseline / optimised again.')
            self.recognise_example(key)
            self._sig = None
        elif self.extraction is not None and getattr(self, '_extract_geom', None) is not None:
            g = self._geometry_signature()
            if g is not None and g != self._extract_geom:
                self._clear_results('[!] The layout changed after the extraction (shapes, markers or unsaved edits): results and '
                                    'overlays were cleared. Press Extract again.')
            elif self._snapshot_changed(only_if_dirty=True):    # edits inside a bounding box (cheap tick; reuse/export re-check fully)
                self._clear_results('[!] The layout geometry changed after the extraction or could not be verified (full geometry '
                                    'snapshot): results and overlays were cleared. Press Extract again.')
        sig = self._marker_signature()
        if sig != self._sig:
            self._sig = sig
            self.update_marker_status()
        if getattr(self, 'explorer', None) is not None:      # SA-011 CP3: frozen Explorer inputs are checked in both modes
            try:
                self.explorer.tick()
            except Exception as exc:
                self._log(f'explorer tick: {type(exc).__name__}: {str(exc)[:120]}')

    def _reset_incompatible_conductors(self):
        """Keep compatible settings across layouts; a conductor choice that does not lie under the marker in the new layout
        goes back to 'auto' (and is reported), instead of silently carrying a wrong choice over."""
        if getattr(self, '_stack', None) is None:
            return None
        self._reset_notes = []
        for r in (self.marker_report() or []):
            c = r.get('combo')
            if c is not None and r.get('chosen') and r['shapes'] and r['chosen'] not in r['overlaps']:
                c.blockSignals(True); c.setCurrentIndex(0); c.blockSignals(False)
                self._reset_notes.append(f"[i] {r['label']}: {r['chosen']} is not under marker {r['marker']} in this layout; "
                                         f"conductor set back to auto")

    # ---- recognised examples: verified settings offered, never applied silently
    def _registry(self):
        if not hasattr(self, '_reg'):
            try:
                self._reg = {e['sha256']: e for e in json.loads(REGISTRY.read_text(encoding='utf8'))['examples']}
            except Exception:
                self._reg = {}
        return self._reg

    def recognise_example(self, key=None):
        key = key or self._current_layout_key()
        self._example = None
        self.example_label.setVisible(False); self.example_btn.setVisible(False)
        if not key or not key[2] or not os.path.isfile(key[2]):
            return None
        try:
            if self.view.active_cellview().is_dirty():
                return None
            h = hashlib.sha256(Path(key[2]).read_bytes()).hexdigest()
        except Exception:
            return None
        e = self._registry().get(h)
        if e:
            self._example = e
            st = e['settings']
            if st['mode'] == 'passive':
                desc = (f"passive; A {st['marker_a']} on {st['layer_a']}, B {st['marker_b']} on {st['layer_b']}; mesh {st['mesh_um']} \u00b5m; "
                        f"I_A {st['current_ma']} mA")
            else:
                desc = (f"MOSFET; drain {st['marker_a']}, source {st['marker_b']}, gate {st['gate']}, body {st['body']}; V_DS {st['vds']} V, "
                        f"V_GS {st['vgs']} V, {st['temperature']} \u00b0C, {st['corner']}; mesh {st['mesh_um']} \u00b5m")
            self.example_label.setText(f"<b>Recognised example:</b> {e['title']}<br>Verified settings: {desc}"
                                       + (f"<br>Expected: {e['expected']}" if e.get('expected') else ''))
            self.example_label.setVisible(True); self.example_btn.setVisible(True)
        return e

    def load_example(self):
        e = getattr(self, '_example', None)
        if not e:
            return None
        before = self.inputs_key()
        st = e['settings']
        if st['mode'] == 'passive':
            self.mode.setCurrentIndex(0); self._mode_changed()
            self.set_inputs(technology=0, marker_a=st['marker_a'], marker_b=st['marker_b'], layer_a=st['layer_a'], layer_b=st['layer_b'],
                            mesh_um=st['mesh_um'], current_ma=st['current_ma'])
        else:
            self.set_inputs(technology=0, marker_a=st['marker_a'], marker_b=st['marker_b'], mesh_um=st['mesh_um'])
            self.layer_a.setCurrentIndex(0); self.layer_b.setCurrentIndex(0)
            self.set_mos_inputs(gate=(0, st['gate']), body=(0, st['body']), vds=st['vds'], vgs=st['vgs'], vbs=st['vbs'],
                                temperature=st['temperature'], corner=st['corner'], segments=st['segments'])
            self.mesh.setValue(st['mesh_um'])
        rows = self.update_marker_status() or []
        bad = [r for r in rows if not r['shapes'] or (r.get('chosen') and r['chosen'] not in r['overlaps'])]
        if bad:
            self._set_head('[!] The verified settings do not match this layout: ' + '; '.join(f"{r['label']} {r['marker']}" for r in bad)
                           + '. Check the markers.')
        elif self.extraction is not None and self.inputs_key() == before:
            self._set_head(f"[OK] The verified settings of {e['title']} are already in use: the result below belongs to them.")
        else:
            if self.extraction is not None:
                self._clear_results('')             # the shown result used other settings: never leave it under new settings
            self._set_head(f"[OK] Verified settings loaded for {e['title']}. Press Extract."
                           + (f" Expected {e['expected']}." if e.get('expected') else ''))
        return not bad

    def marker_report(self):
        """Per terminal marker: shapes present and conductors under it (exact boolean, limited to the marker box)."""
        if getattr(self, '_stack', None) is None:
            return None
        try:
            cv = self.view.active_cellview(); ly = cv.layout(); cell = cv.cell
        except Exception:
            return None
        rows = [('A' if not self._mos() else 'Drain', self.marker_a, self.layer_a),
                ('B' if not self._mos() else 'Source', self.marker_b, self.layer_b)]
        if self._mos():
            if qt_int(self.gate_mode, 'currentIndex') == 0:
                rows.append(('Gate', self.gate_ref, None))
            if qt_int(self.body_mode, 'currentIndex') == 0:
                rows.append(('Body', self.body_ref, None))
        out = []
        for label, edit, combo in rows:
            t = qt_str(edit).strip(); r = dict(label=label, marker=t, shapes=0, overlaps=[], chosen=None, combo=combo)
            try:
                l, d = (int(x) for x in t.split('/'))
            except ValueError:
                r['error'] = 'not a layer/datatype pair'; out.append(r); continue
            li = ly.find_layer(l, d)
            if li is None or cell.begin_shapes_rec(li).at_end():
                out.append(r); continue
            mreg = pya.Region(cell.begin_shapes_rec(li)); r['shapes'] = mreg.count()
            if combo is not None:
                box = mreg.bbox()
                for name, c in self._stack.conductors.items():
                    cl, cd = (int(x) for x in c.gds.split('/')); lc = ly.find_layer(cl, cd)
                    if lc is None:
                        continue
                    creg = pya.Region(cell.begin_shapes_rec_touching(lc, box))
                    inter = creg & mreg
                    if not inter.is_empty():
                        r['overlaps'].append(name); r.setdefault('regions', {})[name] = (inter, ly.dbu)
                r['chosen'] = self._layer(combo)
            out.append(r)
        return out

    def update_marker_status(self):
        rows = self.marker_report()
        if rows is None:
            self.layout_status.setText('<span style="color:#c62828">[!] No layout open.</span>'); return rows
        ok_all = True; lines = []
        self._clear_highlights()
        for r in rows:
            combo = r.get('combo')
            if combo is not None:
                combo.setStyleSheet('')
                if r['shapes'] and r['chosen'] is None and len(r['overlaps']) == 1 and not r.get('error'):
                    # genuinely unambiguous: make the contact layer explicit in the conductor box
                    names = list(self._stack.conductors)
                    combo.blockSignals(True); combo.setCurrentIndex(names.index(r['overlaps'][0]) + 1); combo.blockSignals(False)
                    r['chosen'] = r['overlaps'][0]; r['auto_selected'] = True
            if r.get('error'):
                ok_all = False; lines.append(f"[!] {r['label']} marker {r['marker']}: {r['error']}"); continue
            if not r['shapes']:
                ok_all = False; lines.append(f"[!] {r['label']} marker {r['marker']}: no shapes in this cell - draw a box on {r['marker']}"); continue
            if combo is None:
                lines.append(f"[OK] {r['label']} marker {r['marker']}: {r['shapes']} shape(s)"); continue
            ov = r['overlaps']
            if not ov:
                ok_all = False; lines.append(f"[!] {r['label']} marker {r['marker']}: over no conductor - move it over the metal")
            elif r['chosen'] is None and len(ov) > 1:
                ok_all = False; combo.setStyleSheet('border: 2px solid #ef6c00')
                cols = self._highlight(r)
                lines.append(f"[!] {r['label']} marker {r['marker']}: lies over {', '.join(f'{n} ({c} outline)' for n, c in cols)}. "
                             f"Choose the layer the terminal contacts in the conductor box of {r['label']} "
                             f"(the tool never guesses: the result depends on it).")
            elif r['chosen'] is None:
                lines.append(f"[OK] {r['label']} marker {r['marker']}: on {ov[0]} (only conductor under it)")
            elif r['chosen'] not in ov:
                ok_all = False; combo.setStyleSheet('border: 2px solid #ef6c00')
                lines.append(f"[!] {r['label']} marker {r['marker']}: chosen {r['chosen']} is not under the marker (under: {', '.join(ov)})")
            elif r.get('auto_selected'):
                lines.append(f"[OK] {r['label']} marker {r['marker']}: on {r['chosen']} (only conductor under the marker, selected)")
            else:
                lines.append(f"[OK] {r['label']} marker {r['marker']}: on {r['chosen']}")
        lines += getattr(self, '_reset_notes', [])
        colour = '#2e7d32' if ok_all else '#ef6c00'
        self.layout_status.setText(f'<span style="color:{colour}"><b>Layout check:</b><br>' + '<br>'.join(lines) + '</span>')
        self._markers_ok = ok_all
        return rows

    def _highlight(self, r):
        """Outline, in the layout view, where the marker meets each candidate conductor (view markers; the GDS is untouched)."""
        out = []
        draw = self.may_draw()                       # rc6: minimised: the colours are named, the outlines drawn when shown again
        for k, name in enumerate(r['overlaps']):
            rgb, cname = CANDIDATE_COLOURS[k % len(CANDIDATE_COLOURS)]
            reg, dbu = r['regions'][name]
            for poly in (reg.each() if draw else ()):
                m = pya.Marker(self.view); m.set(poly.to_dtype(dbu))
                m.color = rgb; m.frame_color = rgb; m.line_width = 3; m.dither_pattern = 1
                self._cand_markers.append(m)
            out.append((name, cname))
        return out

    def _clear_highlights(self):
        for m in getattr(self, '_cand_markers', []):
            try:
                m._destroy()
            except Exception:
                pass
        self._cand_markers = []

    def _cellview(self):
        if self.view is None:
            raise RuntimeError('No layout view is open')
        cv = self.view.active_cellview()
        if not cv.is_valid():
            raise RuntimeError('No layout loaded in the current view')
        return cv

    def _source_text(self):
        try:
            cv = self._cellview()
            return f'{Path(cv.filename()).name or "(unsaved)"} - cell {cv.cell.name}'
        except Exception as exc:
            return str(exc)

    def _mos(self):
        return qt_int(self.mode, 'currentIndex') == 1

    def _mode_changed(self):
        mos = self._mos()
        self.mos_box.setVisible(mos)
        self.label_a.setText('Drain marker (external D)' if mos else 'Probe A marker (V = 1 V)')
        self.label_b.setText('Source marker (external S, 0 V)' if mos else 'Probe B marker (V = 0 V)')
        self.current.setEnabled(not mos); self.solver.setEnabled(not mos); self.common.setEnabled(not mos)
        if mos and qt_get(self.mesh, 'value', 0.2) == 0.2:
            self.mesh.setValue(0.3)
        if hasattr(self, '_sig'):
            self.update_marker_status()

    def _fill_layers(self):
        spec = self._tech_spec()
        try:
            stack = make_stack(spec)
        except Exception as exc:                      # SA-009-C1: never substitute another technology
            errs = getattr(exc, 'errors', None) or [f'{type(exc).__name__}: {exc}']
            msg = f"[!] PROFILE REFUSED ({spec['key']}): {'; '.join(errs)[:300]}."
            keys = [s['key'] for s in self._tech_specs]
            prev = getattr(self, '_good_key', None)
            if prev in keys and prev != spec['key'] and getattr(self, '_stack', None) is not None:
                self.tech.blockSignals(True); self.tech.setCurrentIndex(keys.index(prev)); self.tech.blockSignals(False)
                self._set_head(msg + ' The previous valid selection is kept; no other technology was substituted.')
                return
            self._stack = None
            for combo in (self.layer_a, self.layer_b):
                combo.clear(); combo.addItem('auto (only if unambiguous)')
            if hasattr(self, 'extraction'):
                self._clear_results(msg + ' No valid technology profile is selected: Extract is blocked until you select one.')
            if hasattr(self, 'tech_note'):
                self.tech_note.setText('No valid technology profile selected.')
            return
        self._good_key = spec['key']
        for combo in (self.layer_a, self.layer_b):
            combo.clear(); combo.addItem('auto (only if unambiguous)')
            for name, c in stack.conductors.items():
                combo.addItem(f'{name} ({c.gds})')
        self._stack = stack
        if hasattr(self, 'tech_note'):
            self.tech_note.setText(self.technology_summary(stack))
        if hasattr(self, '_sig'):
            self.update_marker_status()

    def _layer(self, combo):
        i = qt_int(combo, 'currentIndex')
        if i <= 0 or getattr(self, '_stack', None) is None:
            return None
        return list(self._stack.conductors)[i - 1]

    def set_inputs(self, *, technology=0, marker_a=None, marker_b=None, layer_a=None, layer_b=None, mesh_um=None,
                   current_ma=None, overlay=None, allow_common=None):
        """Programmatic set-up (used by the demonstration script)."""
        self.tech.setCurrentIndex(technology); self._fill_layers()
        if marker_a: self.marker_a.setText(marker_a)
        if marker_b: self.marker_b.setText(marker_b)
        names = list(self._stack.conductors)
        if layer_a: self.layer_a.setCurrentIndex(names.index(layer_a) + 1)
        if layer_b: self.layer_b.setCurrentIndex(names.index(layer_b) + 1)
        if mesh_um: self.mesh.setValue(mesh_um)
        if current_ma is not None: self.current.setValue(current_ma)
        if overlay is not None: self.overlay.setCurrentIndex(overlay)
        if allow_common is not None: self.common.setChecked(allow_common)

    def set_mos_inputs(self, *, gate=None, body=None, vds=None, vgs=None, vbs=None, temperature=None, corner=None, segments=None):
        """gate/body: (mode index, text). Programmatic set-up for the demonstration script."""
        self.mode.setCurrentIndex(1); self._mode_changed()
        if gate: self.gate_mode.setCurrentIndex(gate[0]); self.gate_ref.setText(gate[1])
        if body: self.body_mode.setCurrentIndex(body[0]); self.body_ref.setText(body[1])
        for w, v in ((self.vds, vds), (self.vgs, vgs), (self.vbs, vbs), (self.temp, temperature)):
            if v is not None: w.setValue(v)
        if corner: self.corner.setCurrentIndex(list(SUPPORTED_CORNERS).index(corner))
        if segments is not None: self.segments.setValue(0 if segments == 'contacts' else segments)

    def _binding(self, combo, edit):
        i = qt_int(combo, 'currentIndex'); text = qt_str(edit).strip()
        return [NetBinding('marker', marker=text), NetBinding('lvs_net', net=text), NetBinding('all_recognised')][i]

    def run_mos(self):
        import tempfile
        cv = self._cellview()
        path = cv.filename()
        if not path or not Path(path).is_file():
            raise RuntimeError('MOSFET mode runs the official LVS deck on the GDS file: save the layout first')
        if cv.is_dirty():
            raise RuntimeError('The view has unsaved edits; the official LVS reads the file on disk. Save first (the original GDS is never written by this tool).')
        corner = list(SUPPORTED_CORNERS)[qt_int(self.corner, 'currentIndex')]
        setup = MosSetup(drain=ProbeSpec(qt_str(self.marker_a).strip(), self._layer(self.layer_a)),
                         source=ProbeSpec(qt_str(self.marker_b).strip(), self._layer(self.layer_b)),
                         gate=self._binding(self.gate_mode, self.gate_ref), body=self._binding(self.body_mode, self.body_ref),
                         corner=corner, temperature_c=float(qt_get(self.temp, 'value', 27.0)),
                         mesh_size_um=float(qt_get(self.mesh, 'value', 0.3)), cell_name=cv.cell.name,
                         width_segments=int(qt_get(self.segments, 'value', 0)) or 'contacts')
        key = (path, hashlib.sha256(Path(path).read_bytes()).hexdigest(), repr(setup), self._stack.profile_id, self._stack.value_set)
        if self._mos_cache is None or self._mos_cache[0] != key:
            x = MosOnResistanceExtraction(path, self._stack, setup, workdir=tempfile.mkdtemp(prefix='peoc_mos_'))
            x.prepare()
            self._mos_cache = (key, x)
        x = self._mos_cache[1]
        point = x.solve(float(qt_get(self.vds, 'value', 0.05)), float(qt_get(self.vgs, 'value', 1.0)), float(qt_get(self.vbs, 'value', 0.0)),
                        keep_fields=True)
        self.extraction = dict(schema='peoc.mos_gui_result/1', mode='MOSFET_ON_RESISTANCE', status=point['status'],
                               prepare=x.prepared, point=point, fields=point.get('fields'),
                               layout=dict(path=path, sha256=key[1], note='GDS read only'))
        head, text = pres.mos_summary(x.prepared, point, names={c.gds: n for n, c in self._stack.conductors.items()})
        self._set_head(head)
        fs = point.get('_field')
        if fs is not None:
            from ..resistance.em_screening import screen
            from ..resistance.bottlenecks import bottleneck_report
            from ..resistance.mos_extraction import contact_groups
            em = screen(fs, contact_groups=contact_groups(x, point))
            bn = bottleneck_report(fs, em, reference_current_a=point['external']['currents_into_network_a']['D'])
            self.extraction.update(em_screening=em, bottlenecks=bn, field_id=fs.field_id)
            self.fields.set_field(fs, em, bn, self._snapshot_context())
            text += '\n' + self.field_summary(fs, em)
        else:
            self.fields.set_field(None)
        return text

    def mos_summary(self, prep, r):
        return pres.mos_summary(prep, r)[1]

    def _legacy_mos_summary(self, prep, r):
        lines = ['MODE: MOSFET on-resistance (bias-dependent; NOT a passive resistance)', f"Status: {r['status']}"]
        b = r.get('bias', {})
        lines.append(f"Bias: VDS = {b.get('VDS_v')} V, VGS = {b.get('VGS_v')} V, VBS = {b.get('VBS_v')} V (external, VS = 0)")
        if r.get('R_DS_on_ohm') is not None:
            e = r['external']['currents_into_network_a']
            lines += [f"R_DS(on) = {r['R_DS_on_ohm']:.6g} ohm   (= (VD - VS) / ID)",
                      f"I_D = {e['D'] * 1e3:.6g} mA, I_S = {e['S'] * 1e3:.6g} mA, I_G = {e['G']:.3e} A, I_B = {e['B']:.3e} A (into network)"]
            eq = r['energy_equivalent_resistance_ohm']['components']
            lines.append('Energy-equivalent R: ' + ', '.join(f'{k} {v:.4g}' for k, v in eq.items() if not k.startswith('metal_')) + ' ohm')
            lines.append('  per metal layer: ' + ', '.join(f'{k[6:]} {v:.4g}' for k, v in eq.items() if k.startswith('metal_')) + ' ohm')
            s = r['finger_current_statistics']
            lines.append(f"Finger I_D: min {s['min_a'] * 1e3:.5g}, max {s['max_a'] * 1e3:.5g}, mean {s['mean_a'] * 1e3:.5g} mA, "
                         f"std {s['std_a'] * 1e6:.4g} uA, spread {s['spread_relative'] * 100:.3g} %")
            lines.append('Finger          ID [mA]    VDS [mV]   VGS [V]    VBS [mV]')
            rows = r.get('finger_totals') or r['fingers']
            for f in rows:
                vds = f.get('vds_v_range', [f.get('vds_v')] * 2); vgs = f.get('vgs_v_range', [f.get('vgs_v')] * 2)
                vbs = f.get('vbs_v_range', [f.get('vbs_v')] * 2)
                lines.append(f"{f['device_id']:<14} {f['id_a'] * 1e3:9.5f}  {vds[0] * 1e3:8.4f}-{vds[1] * 1e3:.4f}  {vgs[0]:.5f}  {vbs[0] * 1e3:8.4f}")
            lines.append(f"KCL {r['kcl']['max_relative']:.1e}, power balance {r['power']['balance_relative']:.1e}, "
                         f"ngspice {r['simulator']['wall_s']:.2f} s, options {r['spice_options']}")
            oc = r.get('on_state_check', {})
            lines.append(f"On-state: {oc.get('criterion')}; min vgt {oc.get('min_vgt_v')}")
        if prep.get('status') == 'PREPARED':
            lines.append(f"Devices: {len(prep['fingers'])} LVS fingers, model {prep['fingers'][0]['model']}; gate -> {prep['gate']['net_name']} "
                         f"({prep['gate']['mode']}), body -> {prep['body']['net_name']} ({prep['body']['mode']})")
            n = prep['numerics']
            lines.append(f"Network: {n['network_nodes']} nodes, {n['triangles']} triangles, {n['vias']} vias -> {n['reduction']['retained_ports']} ports (Schur)")
            lines.append('Model boundary: ' + prep['model_boundary']['production'] + '. Excluded: ' + prep['model_boundary']['excluded'])
        lines += [f"Note: {d}" for d in (r.get('diagnostics') or prep.get('diagnostics') or [])] + [f"Warning: {w}" for w in prep.get('warnings', [])]
        return '\n'.join(lines)

    # -------------------------------------------------------------- actions
    # -------------------------------------------------------------- pre-run checks and help
    def check_inputs(self):
        """Problems found before a run (empty list = ready). Marker layers must hold shapes in the cell."""
        probs = []
        try:
            cv = self._cellview()
        except Exception as exc:
            return [str(exc)]
        ly = cv.layout()
        markers = [('A' if not self._mos() else 'drain', qt_str(self.marker_a).strip()),
                   ('B' if not self._mos() else 'source', qt_str(self.marker_b).strip())]
        if self._mos():
            for name, combo, edit in (('gate', self.gate_mode, self.gate_ref), ('body', self.body_mode, self.body_ref)):
                if qt_int(combo, 'currentIndex') == 0:
                    markers.append((name, qt_str(edit).strip()))
        for name, text in markers:
            try:
                l, d = (int(v) for v in text.split('/'))
            except ValueError:
                probs.append(f'{name} marker "{text}" is not a layer/datatype pair such as 9000/0'); continue
            li = ly.find_layer(l, d)
            if li is None or cv.cell.begin_shapes_rec(li).at_end():
                probs.append(f'{name} marker layer {text} has no shapes in cell {cv.cell.name}: draw a box on {text} over the '
                             'terminal metal (Layers panel: select the layer; toolbar: Box), or enter the right marker layer')
        for r in (self.marker_report() or []):
            if r.get('combo') is not None and r['shapes'] and r['chosen'] is None and len(r['overlaps']) > 1:
                probs.append(f"{r['label']} marker {r['marker']} lies over {', '.join(r['overlaps'])}: choose its conductor "
                             f"in the 'conductor' box below the marker")
        stack = getattr(self, '_stack', None)
        if stack is None:
            probs.insert(0, 'no valid technology profile is selected (the last selection was refused): select or import a valid profile')
        if stack is not None:                          # SA-009: markers must not be process layers of the selected profile
            from ..profiles.technology import process_roles, layer_id
            roles = process_roles(stack)               # SA-009-C1: compare integer (layer, datatype), all roles
            for name, text in markers:
                pair = layer_id(text)
                if pair is not None and pair in roles:
                    probs.append(f'{name} marker {text} is layer {pair[0]}/{pair[1]} = {roles[pair]} of profile {stack.profile_id}: '
                                 'use a separate marker layer for terminals')
            if self._mos():
                cap = capability_report(stack)['capabilities']['nonlinear_device']
                if cap['status'] != 'AVAILABLE':
                    probs.append(f"MOSFET mode is not available for profile {stack.profile_id}: {cap['reason']}. Use passive mode, "
                                 'or select IHP SG13G2 for sg13_lv_nmos')
        if self._mos():
            path = cv.filename()
            if not path or not Path(path).is_file():
                probs.append('MOSFET mode reads the GDS file on disk (official LVS): save the layout first')
            elif cv.is_dirty():
                probs.append('the view has unsaved edits; MOSFET mode reads the file on disk: save first (to a new name)')
        return probs

    def show_check(self):
        probs = self.check_inputs()
        if probs:
            self._set_head('[!] INPUT: ' + probs[0])
            self.output.setPlainText('Input check:\n' + '\n'.join(f' - {p}' for p in probs) + '\n\n' + MARKER_HELP)
        else:
            self._set_head('[OK] Inputs ready: marker layers found' + (' and layout saved' if self._mos() else ''))
        return probs

    def show_scope(self):                            # rc6: former modal box; now the non-modal Help window (same text)
        return self.show_help()

    def _busy(self, on, text=None):
        if on:
            self._set_head(text or 'Running ...')
            self.extract_btn.setEnabled(False)
            pya.QApplication.setOverrideCursor(pya.QCursor(pya.Qt.WaitCursor))
            pya.QApplication.processEvents()
        else:
            pya.QApplication.restoreOverrideCursor()
            self.extract_btn.setEnabled(True)

    # -------------------------------------------------------------- actions
    def run(self):
        self.watch_layout()                            # bind the current view first (a click can come before the next tick)
        probs = self.check_inputs()
        if probs:
            self._set_head('[!] INPUT: ' + probs[0])
            self.output.setPlainText('Not started. Input check:\n' + '\n'.join(f' - {p}' for p in probs) + '\n\n' + MARKER_HELP)
            self.extraction = None; self.fields.set_field(None)
            return
        if self.job is not None:
            self._set_head('[!] An extraction is already running: wait for it or press Cancel run.'); return
        if self.background:
            return self.start_job()
        self._busy(True, 'Running the MOSFET extraction (LVS + PSP; a few seconds for small layouts) ...' if self._mos()
                   else 'Running the passive extraction ...')
        try:
            self._run()
        finally:
            self._busy(False)
        self._extract_geom = self._geometry_signature() if self.extraction is not None else None
        self._extract_snap = self._geometry_snapshot() if self.extraction is not None else None
        self._extract_key = self._current_layout_key() if self.extraction is not None else None

    # -------------------------------------------------------------- background extraction (separate KLayout process)
    def _job_spec(self):
        import tempfile
        cv = self._cellview()
        path = cv.filename()
        from ..profiles.registry import freeze_spec
        spec = freeze_spec(self._tech_spec())         # SA-009-C1: exact profile bytes read once, digest verified; the worker uses them
        if self._stack is None or self._stack.provenance.get('profile_digest') != spec['digest']:
            raise ProfileError([f"the selected profile {spec['key']} no longer matches the stack shown in the dialog: select it again"])
        tech_key = spec['key']
        job = dict(mode='mosfet' if self._mos() else 'passive', cell=cv.cell.name, tech_key=tech_key, profile=spec,
                   probe_a=[qt_str(self.marker_a).strip(), self._layer(self.layer_a)],
                   probe_b=[qt_str(self.marker_b).strip(), self._layer(self.layer_b)],
                   mesh_um=float(qt_get(self.mesh, 'value', 0.2)), method='direct' if qt_int(self.solver, 'currentIndex') == 0 else 'pcg',
                   common=bool(qt_get(self.common, 'isChecked', False)), source_path=path or None,
                   source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).is_file() else None,
                   in_memory_edits=bool(cv.is_dirty()))
        if self._mos():
            job['gds'] = path                        # official LVS reads the saved file (check_inputs: saved, no unsaved edits)
            job['mos'] = dict(gate=[qt_int(self.gate_mode, 'currentIndex'), qt_str(self.gate_ref).strip()],
                              body=[qt_int(self.body_mode, 'currentIndex'), qt_str(self.body_ref).strip()],
                              corner=list(SUPPORTED_CORNERS)[qt_int(self.corner, 'currentIndex')],
                              temperature_c=float(qt_get(self.temp, 'value', 27.0)), segments=int(qt_get(self.segments, 'value', 0)),
                              vds=float(qt_get(self.vds, 'value', 0.05)), vgs=float(qt_get(self.vgs, 'value', 1.0)),
                              vbs=float(qt_get(self.vbs, 'value', 0.0)))
        else:
            current_ma = float(qt_get(self.current, 'value', 0.0))
            job['excitation'] = {'current_a': current_ma * 1e-3} if current_ma > 0 else None
            tmp = Path(tempfile.mkdtemp(prefix='peoc_src_')) / 'layout_copy.gds'
            cv.layout().write(str(tmp))              # a copy of the layout in the view (unsaved edits included); source untouched
            job['gds'] = str(tmp)
        return job

    def start_job(self):
        from .extraction_job import BackgroundExtraction
        self._stop_bn_job()                          # one background process at a time: a leftover bottleneck report is dropped
        snap = self._geometry_snapshot()                # SA-009-C1: a valid snapshot is required at launch
        if snap is None:
            self._set_head('[!] Extraction not started: the layout geometry could not be read for the result-validity snapshot.'); return
        try:
            spec = self._job_spec()
            self.job = BackgroundExtraction(spec)
        except Exception as exc:
            self.job = None
            msg = '; '.join(getattr(exc, 'errors', None) or [f'{type(exc).__name__}: {str(exc)[:200]}'])
            self._set_head(f'[!] The background extraction was not started: {msg}'); return
        self.job_context = dict(layout_key=self._current_layout_key(), geom=self._geometry_signature(), snap=snap,
                                inputs=self.inputs_key(),
                                snapshot=self._snapshot_context(), spec=spec)
        self.extraction = None; self.fields.set_field(None)
        self.output.setPlainText('')
        self.extract_btn.setEnabled(False); self.cancel_btn.setEnabled(True)
        self._job_timer.start(); self.poll_job()

    def _end_job(self):
        self._job_timer.stop()
        self.extract_btn.setEnabled(getattr(self, '_workflow', 'manual') == 'manual'); self.cancel_btn.setEnabled(False)
        try:
            src = self.job.job.get('gds') if self.job else None
            if src and self.job.job.get('mode') == 'passive' and Path(src).name == 'layout_copy.gds':
                import shutil
                shutil.rmtree(Path(src).parent, ignore_errors=True)
        except Exception:
            pass
        self.job = None

    def _stop_bn_job(self):
        j = getattr(self, 'bn_job', None)
        self.bn_job = None
        if j is not None:
            j.cancel()

    def poll_bn_job(self):
        """Phase 2 of a background run: the bottleneck report arrives after the result (only Export EM uses it)."""
        j = getattr(self, 'bn_job', None)
        if j is None:
            return
        res = j.poll_bottlenecks()
        if res is None:
            return
        self.bn_job = None
        status, out = res
        fs = self.fields.fs
        if status == 'done' and out.get('bottlenecks') is not None and fs is not None and out.get('field_id') == fs.field_id:
            self.fields.bottlenecks = out['bottlenecks']
            if self.extraction is not None:
                self.extraction['bottlenecks'] = out['bottlenecks']
            self.report(f"Bottleneck report ready ({out.get('wall_s', 0):.0f} s, background; used by Export EM).")
        elif status != 'done':
            self.report('Bottleneck report failed in the background (Export EM writes the EM screening without it):\n' + str(out)[-1500:])
        if self.job is None and getattr(self, 'bn_job', None) is None:
            self._job_timer.stop()

    def cancel_job(self, why):
        if self.job is None:
            return
        self.job.cancel(); self._end_job()
        self._set_head(f'[!] Extraction {why}. No result; press Extract to run again.')

    def poll_job(self):
        if self._in_poll:                            # rc6: re-entrant event processing inside apply_payload
            return
        self._in_poll = True
        try:
            return self._poll_job()
        finally:
            self._in_poll = False

    def _poll_job(self):
        if self.job is None:
            self.poll_bn_job()
            return
        import time as _t
        t0 = _t.time()
        res = self.job.poll()
        t_load = _t.time() - t0
        kind = 'MOSFET' if self.job.job['mode'] == 'mosfet' else 'passive'
        if res is None:
            self._set_head(f'Running the {kind} extraction in the background ({self.job.elapsed():.0f} s): {self.job.stage()}. '
                           'KLayout stays usable; Cancel run stops it.')
            return
        status, payload = res
        ctx = self.job_context
        job = self.job
        self._end_job()
        t0 = _t.time()
        if status != 'done':
            self._set_head('[!] ERROR: the extraction failed (details below).')
            self.output.setPlainText('ERROR in the background extraction:\n' + str(payload)); return
        if (self._current_layout_key() != ctx['layout_key'] or self._geometry_signature() != ctx['geom']
                or ctx.get('snap') is None or self._geometry_snapshot() != ctx['snap']):     # SA-009-C1: fail closed
            self._set_head('[!] The layout changed while the extraction was running: the result belongs to the old geometry and was '
                           'discarded. Press Extract again.'); return
        if self.inputs_key() != ctx['inputs']:
            self._set_head('[!] Settings were changed while the extraction was running: the result was discarded. Press Extract again.')
            return
        t_check = _t.time() - t0
        if payload.get('bottlenecks_pending'):
            self.bn_job = job; self._job_timer.start()      # the same worker continues with the bottleneck report
        self.apply_payload(payload, ctx)
        self.apply_timing.update(load_result=t_load, staleness_check=t_check)

    def apply_payload(self, payload, ctx):
        r = payload['extraction']; spec = ctx['spec']
        if spec['mode'] == 'passive':
            r['layout'].update(path=spec['source_path'], sha256=spec['source_sha256'], in_memory_edits=spec['in_memory_edits'],
                               note='Geometry read from the layout in the KLayout view (copied to a temporary file for the background '
                                    'process); file on disk not modified.')
            fs = r.get('_field')
        else:
            fs = r['point'].get('_field')
        import time as _t
        T = self.apply_timing = {}; t = _t.time()      # GUI-thread cost of applying a result (diagnostics, session evidence)
        self.extraction = r
        self._set_head(payload['head'])
        text = payload['text']
        if fs is not None:
            self.fields.set_field(fs, payload['em'], payload['bottlenecks'], ctx['snapshot']); T['set_field'] = _t.time() - t; t = _t.time()
            text += '\n' + self.field_summary(fs, payload['em']); T['field_summary'] = _t.time() - t; t = _t.time()
        else:
            self.fields.set_field(None)
        text += f"\nBackground process: {payload.get('wall_s', 0):.1f} s (separate KLayout batch process; same code and environment)."
        self.output.setPlainText(text)
        self._extract_geom = ctx['geom']; self._extract_snap = ctx.get('snap'); self._extract_key = ctx['layout_key']
        n_tri = sum(len(e['Kmag']) for e in fs.elements()) if fs is not None else 0
        if not self.may_draw() or getattr(self, '_workflow', 'manual') != 'manual':   # rc6 D1 (+ CP3: not in Explorer mode)
            self._set_head(payload['head'])
            self.report('Result computed while the extractor window was closed or minimised: nothing was drawn. After reopening, '
                        'the result is verified again; press Draw in Field analysis to show the overlay.')
            self._log('completion while hidden: result stored, nothing drawn'); T['draw_overlay'] = None
            return
        if n_tri > 30000:                                            # large field: say why the window pauses for a few seconds
            self._set_head(payload['head'] + f'   (drawing the field map: {n_tri} triangles, a few seconds ...)')
            pya.Application.instance().process_events()
            if self.extraction is not r or not self.may_draw():      # rc6: closed, cleared or replaced during the events
                self._log('draw skipped after event processing (window closed or result replaced)'); T['draw_overlay'] = None
                if self.extraction is r:
                    self._set_head(payload['head'])
                return
        self.draw_overlay(); T['draw_overlay'] = _t.time() - t
        self._set_head(payload['head'])

    def wait_for_job(self, timeout_s=1200):
        """Scripted use (tests, the GUI session): process events until the running job has finished."""
        import time as _t
        end = _t.time() + timeout_s
        while self.job is not None and _t.time() < end:
            pya.Application.instance().process_events(); _t.sleep(0.05)
            if self.job is not None and self.job.proc.poll() is not None:
                self.poll_job()
        return self.extraction

    def _run(self):
        if self._mos():
            try:
                self.output.setPlainText(self.run_mos())
                self.draw_overlay()
            except Exception as exc:
                self._set_head(f'[!] ERROR: {type(exc).__name__}: {str(exc)[:200]}')
                self.output.setPlainText(f'ERROR: {type(exc).__name__}: {exc}')
                self.extraction = None; self.fields.set_field(None)
            return
        try:
            cv = self._cellview()
            stack = self._stack
            current_ma = float(qt_get(self.current, 'value', 0.0))
            excitation = {'current_a': current_ma * 1e-3} if current_ma > 0 else None
            method = 'direct' if qt_int(self.solver, 'currentIndex') == 0 else 'pcg'
            self.extraction = extract_probe_resistance(cv.layout(), stack,
                                                   ProbeSpec(qt_str(self.marker_a).strip(), self._layer(self.layer_a)),
                                                   ProbeSpec(qt_str(self.marker_b).strip(), self._layer(self.layer_b)),
                                                   cell_name=cv.cell.name, mesh_size_um=float(qt_get(self.mesh, 'value', 0.2)), method=method,
                                                   allow_common_terminal=bool(qt_get(self.common, 'isChecked', False)), excitation=excitation,
                                                   keep_fields=True)
            path = cv.filename()
            self.extraction['layout'].update(path=path or None,
                                         sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).is_file() else None,
                                         in_memory_edits=bool(cv.is_dirty()),
                                         note='Geometry read from the layout in the KLayout view; file on disk not modified.')
            head, text = pres.passive_summary(self.extraction)
            self._set_head(head)
            fs = self.extraction.get('_field')
            if fs is not None:
                from ..resistance.em_screening import screen
                from ..resistance.bottlenecks import bottleneck_report
                em = screen(fs)
                bn = bottleneck_report(fs, em, reference_current_a=self.extraction['physical_excitation']['I_A_a']) if fs.physical else None
                self.extraction.update(em_screening=em, bottlenecks=bn, field_id=fs.field_id)
                self.fields.set_field(fs, em, bn, self._snapshot_context())
                text += '\n' + self.field_summary(fs, em)
            else:
                self.fields.set_field(None)
            self.output.setPlainText(text)
            self.draw_overlay()
        except Exception as exc:  # show, do not crash the GUI
            self._set_head(f'[!] ERROR: {type(exc).__name__}: {str(exc)[:200]}')
            self.output.setPlainText(f'ERROR: {type(exc).__name__}: {exc}')
            self.extraction = None; self.fields.set_field(None)

    def summary(self, r):
        return pres.passive_summary(r)[1]

    def _legacy_summary(self, r):
        lines = [f"Status: {r['status']}"]
        if 'resistance' in r:
            R = r['resistance']['R_eff_ohm']; I = r['resistance']['I_A_at_1V_A']
            lines += [f"R_eff = {R:.6g} ohm", f"I_A = {I * 1e3:.6g} mA at V_A - V_B = 1 V (normalisation)"]
            if r.get('physical_excitation'):
                pe = r['physical_excitation']
                lines.append(f"Physical excitation: I_A = {pe['I_A_a'] * 1e3:.4g} mA -> V_AB = {pe['V_AB_v'] * 1e3:.4g} mV, P = {pe['power_w'] * 1e3:.4g} mW")
                for name, f in r['fields']['per_layer'].items():
                    j = f.get('max_current_density_MA_per_cm2')
                    lines.append(f"  {name}: max |K| = {f['max_sheet_current_mA_per_um']:.3g} mA/um" + (f", max J = {j:.3g} MA/cm2" if j else ''))
                if r['fields'].get('max_via_current_mA') is not None:
                    lines.append(f"  max via current = {r['fields']['max_via_current_mA']:.3g} mA per cut")
        for k in ('A', 'B'):
            p = r.get('probes', {}).get(k)
            if p:
                lines.append(f"Probe {k}: marker {p['marker']} -> {p['layer']} ({p['binding']}), footprint {p['footprint_area_um2']:.4g} um2, islands {p['islands']}")
        if 'numerics' in r:
            n = r['numerics']; c = r['conservation']
            lines += [f"Mesh {r['configuration']['mesh_size_um']} um: {n['matrix_dim']} nodes, {n['triangles']} triangles, {n['vias']} vias, nnz {n['matrix_nnz']}",
                      f"Solver {n['method']}: residual {n['relative_residual']:.2e}" + (f", {n['iterations']} iterations" if n['iterations'] else ''),
                      f"KCL {c['kcl_free_node_normalised']:.1e}, terminal balance {c['terminal_imbalance_relative']:.1e}, power balance {c['power_balance_relative']:.1e}",
                      f"Power split: metal {c['p_metal_w']:.6g} W, vias {c['p_vias_w']:.6g} W (at 1 V)"]
        lines.append(f"Technology: {r['technology']['profile_id']} [{r['technology']['classification']}, {r['technology']['value_set']}]")
        lines += [f"Note: {d}" for d in r['diagnostics']] + [f"Warning: {w}" for w in r['warnings']]
        lines.append(f"Time {r['timings']['total_s']:.2f} s")
        return '\n'.join(lines)

    def clear_overlay(self):
        """rc6 GUI-01: removes the overlay and the candidate highlights and restores the layer display (results kept)."""
        self._clear_highlights()
        if getattr(self, 'explorer', None) is not None:
            self.explorer.clear_graphics(restore=True)
        return self.fields.clear(restore=True)

    def draw_overlay(self):
        return self.fields.draw()

    # -------------------------------------------------------------- SA-004 context / reporting
    def inputs_key(self):
        """Every extraction input visible in the dialog; an overlay drawn for other inputs is stale."""
        vals = [qt_int(self.mode, 'currentIndex'), self._tech_spec()['key'], self._tech_spec()['digest'], qt_str(self.marker_a), qt_str(self.marker_b),
                qt_int(self.layer_a, 'currentIndex'), qt_int(self.layer_b, 'currentIndex'), qt_get(self.mesh, 'value', 0),
                qt_get(self.current, 'value', 0), qt_int(self.solver, 'currentIndex'), bool(qt_get(self.common, 'isChecked', False))]
        if self._mos():
            vals += [qt_int(self.gate_mode, 'currentIndex'), qt_str(self.gate_ref), qt_int(self.body_mode, 'currentIndex'),
                     qt_str(self.body_ref), qt_get(self.vds, 'value', 0), qt_get(self.vgs, 'value', 0), qt_get(self.vbs, 'value', 0),
                     qt_get(self.temp, 'value', 0), qt_int(self.corner, 'currentIndex'), qt_get(self.segments, 'value', 0)]
        return repr(vals)

    def _gds_sha(self):
        try:
            p = self._cellview().filename()
            return hashlib.sha256(Path(p).read_bytes()).hexdigest() if p and Path(p).is_file() else None
        except Exception:
            return None

    def _snapshot_context(self):
        self.run_context = dict(gds_sha256=self._gds_sha(), inputs_key=self.inputs_key())
        return dict(self.run_context)

    def current_context(self):
        # SA-009-C1: the full geometry snapshot decides (fail closed); unsaved edits that leave the solve geometry identical
        # (e.g. edit + undo + Extract) are valid, any difference or an unverifiable snapshot is not.
        fs = self.fields.fs
        return dict(field_id=fs.field_id if fs else None, gds_sha256=self._gds_sha(), inputs_key=self.inputs_key(),
                    layout_dirty=False, geometry_changed=self._snapshot_changed())

    def report(self, text):
        if text:
            self.output.appendPlainText('\n' + str(text))

    def field_summary(self, fs, em):
        en = fs.energy_check()
        lines = ['FIELD ANALYSIS: fields on the original FEM mesh' + ('' if fs.physical else ' (1 V NORMALISATION, not physical)'),
                 f"  energy: field-integrated {en['P_field_integrated_w'] * 1e6:.6g} uW = original-matrix quadratic form to "
                 f"{en['field_vs_quadratic_relative']:.1e}; terminal power to {en['terminals_vs_quadratic_relative']:.1e}"]
        rec = fs.meta.get('recovery')
        if rec:
            lines.append(f"  field recovery: independent re-solve max |dV| {rec.get('independent_recovery_max_abs_v', 0):.1e} V, "
                         f"interior KCL {rec['interior_kcl_max_abs_a']:.1e} A")
        for gds, r in fs.raw_maxima().items():
            j = r['J_a_per_um2']
            lines.append(f"  {r['layer_name']}: raw max |K| {r['K_a_per_um'] * 1e3:.4g} mA/um" + (f" (|J| {j * 100:.4g} MA/cm2)" if j else '')
                         + f" at ({r['centroid_um'][0]:.3f}, {r['centroid_um'][1]:.3f}) {r['flags'] or ''}")
        ref = (em or {}).get('em_reference')        # SA-009-C1: conditions from the profile's own EM report, never borrowed
        if (em or {}).get('status') == 'NOT_AVAILABLE' or not ref:
            lines.append(f'EM SCREENING: NOT_AVAILABLE for profile {fs.stack.profile_id} (the profile defines no EM rules; no reference '
                         'conditions apply). Contact EM: NOT_MODELLED.')
            return '\n'.join(lines)
        lines.append(f"EM SCREENING (published limits of profile {fs.stack.profile_id} at its reference conditions "
                     f"{ref.get('temperature_c'):g} °C / {ref.get('lifetime_years'):g} years / {ref.get('current')}; a screening, not a lifetime prediction)")
        lines.append(f"  overall: {em['status']} {em.get('counts', '')}")
        if em.get('arrays'):
            worst = max(em['arrays'], key=lambda a: a['max_utilisation'] or 0)
            lines.append(f"  worst via array: {worst['cut_name']} x{worst['n_cuts']} max utilisation {worst['max_utilisation']:.3g}, "
                         f"{worst['n_exceeding']} cut(s) over the limit, max/mean |I| {worst['nonuniformity']['max_over_mean']:.3g}")
        secs = [x for x in em.get('sections', []) if x['utilisation'] is not None]
        if secs:
            w = max(secs, key=lambda x: x['utilisation'])
            lines.append(f"  worst cross-section: {w['layer_name']} width {w['conductor_width_um']:.3g} um, I {abs(w['I_consistent_a']) * 1e3:.4g} mA, "
                         f"{w['limit']['rule']} {w['limit']['limit_mA']:.3g} mA -> utilisation {w['utilisation']:.3g} ({w['status']})")
        if em.get('contacts'):
            lines.append(f"  contacts: {em['contacts']['status']} ({em['contacts']['reason'][:90]}...)")
        return '\n'.join(lines)

    def export(self, path=None):
        if not self.extraction:
            return None
        g = self.verify_current('Export JSON')        # SA-009-C1: fresh check right before every export
        if g:
            self.report(g); return None
        if not path:
            name = 'mos_on_resistance.json' if self._mos() else 'probe_resistance.json'
            ex0 = self.extraction
            path = pya.QFileDialog.getSaveFileName(self, 'Export result', name, 'JSON (*.json)')
            if path:                                  # rc6: the modal dialog runs an event loop; check again after it
                g = None if self.extraction is ex0 and self.extraction else                     'Export JSON refused: the result changed or was cleared while the file dialog was open. Nothing was written.'
                g = g or self.verify_current('Export JSON')
                if g:
                    self.report(g); return None
        if path:
            to_json({k: v for k, v in self.extraction.items() if k not in ('em_screening', 'bottlenecks')}, path)
            if self.fields.fs is not None:
                base = Path(path)
                self.fields.export_raw(str(base.with_name(base.stem + '_fields_raw.json')))
                self.fields.export_em(str(base.with_name(base.stem + '_em_bottlenecks.json')))
        return path

    def clear_mos_cache(self):
        self._mos_cache = None


_DIALOG = None


def show_dialog():
    """One extractor per KLayout session: the Tools entry brings the existing dialog back (settings, results and running jobs
    kept) instead of creating a new one with default settings."""
    global _DIALOG
    mw = pya.Application.instance().main_window()
    dialog = _DIALOG
    try:
        alive = dialog is not None and not dialog._destroyed()
    except Exception:
        alive = False
    if not alive:
        dialog = _DIALOG = ProbeResistanceDialog(mw, pya.LayoutView.current())
        if dialog.restore_geometry() is None:       # rc6 D4: stored geometry if valid and on a screen, else the default
            dialog.fit_to_screen()
        _hook_quit()
    dialog.show_window()
    return dialog


_QUIT_HOOKED = False


def _on_quit(*_):
    d = _DIALOG
    try:
        if d is not None and not d._destroyed():
            d.shutdown()
    except Exception:
        pass


def _hook_quit():
    """Once per KLayout session: stop workers and timers and save the geometry when KLayout exits."""
    global _QUIT_HOOKED
    if _QUIT_HOOKED:
        return
    try:
        pya.Application.instance().aboutToQuit += _on_quit
        _QUIT_HOOKED = True
    except Exception:
        pass
