"""Resistance Explorer tab of the KLayout extractor (SA-011 Checkpoint 3, WP4).

Workflow: Discover (candidates and validity preview; no mesh, no solve, no change of the layout) -> Preflight (candidate
count, requested pairs, estimated rows, memory and time, configured limits; nothing is assembled) -> Evaluate (common mesh
+ one direct pair solve M per VALID_DISTINCT pair, in a separate KLayout batch process, streamed, cancellable) -> table,
ranking and discrete map over the evaluated footprints -> Verify selected pair (field reconstruction on the common mesh
and the production manual extraction on a derived copy; shown separately; the field opens in the existing Field
analysis viewer with its singularity flags).

Every result is PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL (service.SCOPE_STATEMENT). The analysed geometry is a frozen copy of
the layout in the view (unsaved edits included; the source file is never written). Freshness is verified (fail closed)
at completion, reuse, Draw, Export and pair verification against the layout, the solve-relevant geometry snapshot, the
file on disk, the profile digest and the operator-relevant settings.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import pya

from ..explorer import service as sv
from . import explorer_logic as XL
from .qtcompat import qt_get, qt_int, qt_str

MODES = [('Exhaustive finite candidate pairs', 'exhaustive'), ('Role-restricted A x B (access sets)', 'role'),
         ('Reference-to-candidate resistance map', 'map')]
_PANEL = None
_FACTORY = None


# ================================================================================================ layout pick tool
def _register_pick_tool():
    """A KLayout tool mode 'Explorer pick': a click selects the candidate under the cursor (view only, no edit)."""
    global _FACTORY
    if _FACTORY is not None:
        return _FACTORY

    class _Pick(pya.Plugin):
        def mouse_click_event(self, p, buttons, prio):
            if prio and _PANEL is not None:
                try:
                    _PANEL.pick_at(p.x, p.y)
                except Exception:
                    pass
                return True
            return False

    class _Factory(pya.PluginFactory):
        def __init__(self):
            super().__init__()
            self.register(-1000, 'peoc_explorer_pick', 'Explorer pick')

        def create_plugin(self, manager, root, view):
            return _Pick()
    try:
        _FACTORY = _Factory()
    except Exception:
        _FACTORY = False
    return _FACTORY


class ExplorerPanel(pya.QWidget):
    POLL_MS = 300

    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        global _PANEL
        _PANEL = self
        self.dlg = dialog
        self.job = None; self.job_kind = None; self.job_ctx = None; self._cancel_t = None
        self.frozen = None; self.discovery = None; self.cands = None; self.preflight_rec = None; self._pf_key = None
        self.result = None; self.pair = None; self.pair_fields = None
        self.selected = []; self.markers = []; self.events = []
        self._session = None; self._stack = None; self._stack_key = None; self._block = False
        self._keep = []
        self._timer = pya.QTimer(self); self._timer.setInterval(self.POLL_MS); self._timer.timeout = lambda *_: self.poll()
        lay = pya.QVBoxLayout(self)
        # ---------------------------------------------------------------- scope
        g1 = pya.QGroupBox('Scope and technology (PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL)'); f1 = pya.QFormLayout(g1)
        self.source = pya.QLabel(''); self.source.setWordWrap(True); f1.addRow('Source cell (hierarchy flattened)', self.source)
        self.tech = pya.QComboBox(); f1.addRow('Technology profile / value set', self.tech)
        self.tech_note = pya.QLabel(''); self.tech_note.setWordWrap(True); self.tech_note.setStyleSheet('color: #52514e')
        f1.addRow('', self.tech_note)
        self.layers = pya.QListWidget(); self.layers.setMaximumHeight(110)
        f1.addRow('Conductor layers searched', self.layers)
        lay.addWidget(g1)
        # ---------------------------------------------------------------- candidates
        g2 = pya.QGroupBox('Finite contact footprints and candidate discovery'); f2 = pya.QFormLayout(g2)

        def spin(lo, hi, val, dec, suffix=' µm'):
            s = pya.QDoubleSpinBox(); s.setDecimals(dec); s.setRange(lo, hi); s.setValue(val); s.setSuffix(suffix); return s
        self.mesh = spin(0.005, 10.0, 0.2, 3); f2.addRow('Mesh size h', self.mesh)
        self.side = spin(0.01, 1000.0, 0.5, 3); f2.addRow('Footprint side (square, physical)', self.side)
        self.pitch = spin(0.01, 1e5, 2.0, 3); f2.addRow('Candidate pitch', self.pitch)
        self.sep = spin(0.0, 1e5, 0.0, 3); f2.addRow('Minimum separation', self.sep)
        self.roi = pya.QLineEdit(''); self.roi.setPlaceholderText('empty = whole cell; x0, y0, x1, y1 (µm)')
        roi_row = pya.QHBoxLayout(); roi_row.addWidget(self.roi, 1); self._keep.append(roi_row)
        rb = pya.QPushButton('From last ruler'); rb.clicked = lambda *_: self.roi_from_ruler(); roi_row.addWidget(rb)
        self._keep.append(rb)
        f2.addRow('Search ROI (positions only)', roi_row)
        self.excl = pya.QLineEdit(''); self.excl.setPlaceholderText('x0, y0, x1, y1; ... (µm)'); f2.addRow('Exclusion regions', self.excl)
        self.acc_a = pya.QLineEdit(''); self.acc_a.setPlaceholderText('access set A rectangles (µm)'); f2.addRow('Access set A', self.acc_a)
        self.acc_b = pya.QLineEdit(''); self.acc_b.setPlaceholderText('access set B rectangles (µm)'); f2.addRow('Access set B', self.acc_b)
        self.mk = pya.QLineEdit(''); self.mk.setPlaceholderText('9000/0:Metal3; 9001/0:Metal1 (existing marker layers, optional)')
        f2.addRow('Existing markers', self.mk)
        self.lb = pya.QLineEdit(''); self.lb.setPlaceholderText('63/25:Metal3:0.5 (text-label layer : conductor : side µm, optional)')
        f2.addRow('Labels', self.lb)
        self.man = pya.QLineEdit(''); self.man.setPlaceholderText('Metal3:10,5,0.5; ... (conductor : x, y, side µm, optional)')
        f2.addRow('Manual candidates', self.man)
        row = pya.QHBoxLayout(); self._keep.append(row)       # pya deletes an unreferenced layout (buttons fall to 640x480)
        self.discover_btn = pya.QPushButton('Discover candidates (preview)'); self.discover_btn.clicked = lambda *_: self.discover()
        self.pick_btn = pya.QPushButton('Pick in layout'); self.pick_btn.setCheckable(True)
        self.pick_btn.toggled = lambda on: self.set_pick_mode(on)
        self.pick_btn.setToolTip('Click a candidate footprint in the layout to select it (two clicks select a pair). View only.')
        for w in (self.discover_btn, self.pick_btn):
            row.addWidget(w)
        row.addStretch(1); f2.addRow(row)
        lay.addWidget(g2)
        self.cand_info = pya.QLabel('No candidates yet: press Discover.'); self.cand_info.setWordWrap(True)
        lay.addWidget(self.cand_info)
        self.ctable = pya.QTableWidget(0, 8)
        self.ctable.setHorizontalHeaderLabels(['ID', 'origin', 'layer', 'centre (µm)', 'area (µm²)', 'access', 'validity', 'reason / stable id'])
        self.ctable.setSelectionBehavior(pya.QAbstractItemView.SelectRows); self.ctable.setMinimumHeight(140)
        self.ctable.setEditTriggers(pya.QAbstractItemView.NoEditTriggers)
        self.ctable.itemSelectionChanged = lambda *_: self._candidate_rows_selected()
        lay.addWidget(self.ctable)
        # ---------------------------------------------------------------- evaluation
        g3 = pya.QGroupBox('Evaluation (backend M: one direct pair solve per pair on the common mesh)'); f3 = pya.QFormLayout(g3)
        self.mode = pya.QComboBox()
        for t, _ in MODES:
            self.mode.addItem(t)
        f3.addRow('Mode', self.mode)
        self.ref = pya.QComboBox(); f3.addRow('Reference candidate (map)', self.ref)
        self.subset = pya.QCheckBox('Only the candidate rows selected in the table')
        f3.addRow('', self.subset)
        self.tol = pya.QDoubleSpinBox(); self.tol.setDecimals(5); self.tol.setRange(0.0, 0.5); self.tol.setValue(1e-3)
        f3.addRow('Near-tie tolerance (relative, empirical)', self.tol)
        self.cur = pya.QDoubleSpinBox(); self.cur.setDecimals(3); self.cur.setRange(0.0, 1e4); self.cur.setValue(0.0)
        self.cur.setSuffix(' mA'); self.cur.setSpecialValueText('0 = normalised (1 V)')
        f3.addRow('Current for selected-pair fields', self.cur)
        self.pf_label = pya.QLabel('Preflight: not run. Press Preflight to see the workload and the limits before computing.')
        self.pf_label.setWordWrap(True); self.pf_label.setTextFormat(pya.Qt.RichText); f3.addRow(self.pf_label)
        row = pya.QHBoxLayout(); self._keep.append(row)       # pya deletes an unreferenced layout (buttons fall to 640x480)
        self.pf_btn = pya.QPushButton('1. Preflight'); self.pf_btn.clicked = lambda *_: self.run_preflight()
        self.ev_btn = pya.QPushButton('2. Evaluate'); self.ev_btn.clicked = lambda *_: self.evaluate(); self.ev_btn.setEnabled(False)
        self.resume_btn = pya.QPushButton('Evaluate remaining'); self.resume_btn.clicked = lambda *_: self.evaluate(resume=True)
        self.resume_btn.setEnabled(False)
        self.cancel_btn = pya.QPushButton('Cancel'); self.cancel_btn.clicked = lambda *_: self.cancel(); self.cancel_btn.setEnabled(False)
        for w in (self.pf_btn, self.ev_btn, self.resume_btn, self.cancel_btn):
            row.addWidget(w)
        row.addStretch(1); f3.addRow(row)
        self.progress = pya.QLabel(''); self.progress.setWordWrap(True); f3.addRow(self.progress)
        lay.addWidget(g3)
        self.ptable = pya.QTableWidget(0, 8)
        self.ptable.setHorizontalHeaderLabels(['rank', 'A', 'B', 'status', 'R (Ω)', 'tie group', 'residual', 'reason'])
        self.ptable.setSelectionBehavior(pya.QAbstractItemView.SelectRows); self.ptable.setMinimumHeight(160)
        self.ptable.setEditTriggers(pya.QAbstractItemView.NoEditTriggers)
        self.ptable.itemSelectionChanged = lambda *_: self._pair_row_selected()
        lay.addWidget(self.ptable)
        # ---------------------------------------------------------------- map and selection
        g4 = pya.QGroupBox('Display, selected pair and files'); f4 = pya.QFormLayout(g4)
        row = pya.QHBoxLayout(); self._keep.append(row)       # pya deletes an unreferenced layout (buttons fall to 640x480)
        self.map_layer = pya.QComboBox(); row.addWidget(self.map_layer, 1)
        self.log = pya.QCheckBox('log scale'); row.addWidget(self.log)
        self.draw_btn = pya.QPushButton('Draw'); self.draw_btn.clicked = lambda *_: self.draw()
        self.clear_btn = pya.QPushButton('Clear'); self.clear_btn.clicked = lambda *_: self.clear_graphics(restore=True)
        row.addWidget(self.draw_btn); row.addWidget(self.clear_btn)
        f4.addRow('Layer shown', row)
        self.legend = pya.QLabel(''); self.legend.setWordWrap(True); self.legend.setTextFormat(pya.Qt.RichText); f4.addRow(self.legend)
        self.sel_label = pya.QLabel('Selected: none'); self.sel_label.setWordWrap(True); f4.addRow(self.sel_label)
        row = pya.QHBoxLayout(); self._keep.append(row)       # pya deletes an unreferenced layout (buttons fall to 640x480)
        self.verify_btn = pya.QPushButton('Verify selected pair (field + production)'); self.verify_btn.clicked = lambda *_: self.verify_pair()
        self.field_src = pya.QComboBox(); self.field_src.addItem('common-mesh field (Explorer)'); self.field_src.addItem('production field (manual extraction)')
        self.show_field_btn = pya.QPushButton('Show field'); self.show_field_btn.clicked = lambda *_: self.show_field()
        for w in (self.verify_btn, self.field_src, self.show_field_btn):
            row.addWidget(w)
        f4.addRow(row)
        row = pya.QHBoxLayout(); self._keep.append(row)       # pya deletes an unreferenced layout (buttons fall to 640x480)
        self.save_btn = pya.QPushButton('Save settings...'); self.save_btn.clicked = lambda *_: self.dlg.report(self.save_config())
        self.load_btn = pya.QPushButton('Load settings...'); self.load_btn.clicked = lambda *_: self.load_config()
        self.export_btn = pya.QPushButton('Export results...'); self.export_btn.clicked = lambda *_: self.dlg.report(self.export())
        self.manual_btn = pya.QPushButton('Return to manual probes'); self.manual_btn.clicked = lambda *_: self.dlg.set_workflow('manual')
        for w in (self.save_btn, self.load_btn, self.export_btn, self.manual_btn):
            row.addWidget(w)
        f4.addRow(row)
        lay.addWidget(g4); lay.addStretch(1)
        self._keep += [lay, g1, g2, g3, g4, f1, f2, f3, f4]     # SA-011 closeout s.5: keep every layout object alive
        self.refresh_profiles()
        for w in (self.mesh, self.side, self.pitch, self.sep):
            w.valueChanged = lambda *_: self._settings_changed()
        for w in (self.roi, self.excl, self.acc_a, self.acc_b, self.mk, self.lb, self.man):
            w.textChanged = lambda *_: self._settings_changed()
        self.layers.itemChanged = lambda *_: self._settings_changed()
        self.tech.currentIndexChanged = lambda *_: self._profile_changed()
        for w in (self.mode, self.ref):
            w.currentIndexChanged = lambda *_: self._request_changed()
        self.subset.toggled = lambda *_: self._request_changed()
        self.tol.valueChanged = lambda *_: self._tol_changed()
        self.refresh_source()

    # ============================================================================================ helpers
    def log_event(self, text):
        self.events.append(f'{time.strftime("%H:%M:%S")} {text}')

    def _session_dir(self):
        if self._session is None or not Path(self._session).is_dir():
            self._session = tempfile.mkdtemp(prefix='peoc_explorer_session_')
        return Path(self._session)

    def refresh_source(self):
        try:
            cv = self.dlg._cellview()
            cell = cv.cell
            self.source.setText(f'{Path(cv.filename()).name or "(unsaved)"} - cell {cell.name} ({cell.child_cells()} child cells; '
                                'instances flattened with their transformations)' + ('  [unsaved edits]' if cv.is_dirty() else ''))
        except Exception as exc:
            self.source.setText(str(exc))

    def refresh_profiles(self, select_key=None):
        entries = self.dlg.registry.entries()
        old = self._spec()['key'] if getattr(self, '_specs', None) else None
        self._specs = [spec for _, spec in entries]
        self._block = True
        self.tech.clear()
        for label, _ in entries:
            self.tech.addItem(label)
        keys = [s['key'] for s in self._specs]
        want = select_key or old or self.dlg._tech_spec()['key']
        self.tech.setCurrentIndex(keys.index(want) if want in keys else 0)
        self._block = False
        self._profile_changed(initial=True)

    def _spec(self):
        i = qt_int(self.tech, 'currentIndex')
        return self._specs[i if 0 <= i < len(self._specs) else 0]

    def stack(self):
        from ..profiles.registry import make_stack
        spec = self._spec()
        if self._stack_key != (spec['key'], spec.get('digest')):
            self._stack = make_stack(spec); self._stack_key = (spec['key'], spec.get('digest'))
        return self._stack

    def _profile_changed(self, initial=False):
        if self._block:
            return
        try:
            st = self.stack()
        except Exception as exc:                        # fail closed: no other technology is substituted
            self._stack = None; self._stack_key = None
            errs = getattr(exc, 'errors', None) or [f'{type(exc).__name__}: {exc}']
            self.tech_note.setText(f"[!] PROFILE REFUSED: {'; '.join(errs)[:300]}. Discovery and evaluation are blocked.")
            self.layers.clear()
            self._invalidate('the technology profile was refused')
            return
        self.tech_note.setTextFormat(pya.Qt.RichText)
        self.tech_note.setText(XL.explorer_capability_text(st))   # Explorer capabilities apart from the profile's
        prev = set(self.selected_layers()) if self.layers.count else set()
        self._block = True
        self.layers.clear()
        for name, c in st.conductors.items():
            it = pya.QListWidgetItem(f'{name} ({c.gds})', self.layers)
            it.setFlags(it.flags | pya.Qt.ItemIsUserCheckable)
            it.setCheckState(pya.Qt.Checked if name in prev else pya.Qt.Unchecked)
            self._keep.append(it)
        self._block = False
        if not initial:
            self._settings_changed()

    def selected_layers(self):
        out = []
        st = self._stack
        if st is None:
            return out
        names = list(st.conductors)
        for i in range(qt_int(self.layers, 'count')):
            it = self.layers.item(i)
            cs = qt_get(it, 'checkState')
            if cs == pya.Qt.Checked or (hasattr(cs, 'to_i') and cs.to_i() == 2):
                out.append(names[i])
        return out

    def set_layers(self, names):
        self._block = True
        st = self._stack
        for i, n in enumerate(list(st.conductors) if st else []):
            self.layers.item(i).setCheckState(pya.Qt.Checked if n in names else pya.Qt.Unchecked)
        self._block = False
        self._settings_changed()

    def config(self):
        """Current settings as a validated Explorer configuration (raises ValueError with the problems)."""
        st = self._stack
        if st is None:
            raise ValueError('no valid technology profile is selected')
        names = list(st.conductors)
        roi = XL.parse_rects(qt_str(self.roi), 'ROI')
        if len(roi) > 1:
            raise ValueError('ROI: one rectangle (or empty for the whole cell)')
        spec = self._spec()
        try:
            cv = self.dlg._cellview(); src = dict(path=cv.filename() or None, cell=cv.cell.name)
        except Exception:
            src = None
        ev_mode = MODES[qt_int(self.mode, 'currentIndex')][1]
        ref = None
        if ev_mode == 'map' and self.cands:
            k = qt_int(self.ref, 'currentIndex')
            ref = self.cands[k].stable_id if 0 <= k < len(self.cands) else None
        subset = None
        if qt_get(self.subset, 'isChecked', False) and self.cands:
            rows = sorted({qt_int(i, 'row') for i in qt_get(self.ctable, 'selectedItems', [])})
            subset = [self.cands[r].stable_id for r in rows if r < len(self.cands)]
        cfg = sv.default_config()
        cfg.update(source=src, profile=dict(key=spec['key'], digest=spec.get('digest'), value_set=spec.get('value_set'),
                                            profile_id=st.profile_id, classification=st.classification),
                   mesh_um=float(qt_get(self.mesh, 'value', 0.2)),
                   footprint=dict(shape='square', side_um=float(qt_get(self.side, 'value', 0.5)), convention='IDEAL_EQUIPOTENTIAL_PATCH'),
                   layers=self.selected_layers(), roi_um=roi[0] if roi else None, pitch_um=float(qt_get(self.pitch, 'value', 2.0)),
                   min_separation_um=float(qt_get(self.sep, 'value', 0.0)), exclusions_um=XL.parse_rects(qt_str(self.excl), 'exclusions'),
                   access_um=dict(A=XL.parse_rects(qt_str(self.acc_a), 'access A'), B=XL.parse_rects(qt_str(self.acc_b), 'access B')),
                   markers=XL.parse_markers(qt_str(self.mk), names), labels=XL.parse_labels(qt_str(self.lb), names),
                   manual=XL.parse_manual(qt_str(self.man), names),
                   evaluation=dict(mode=ev_mode, reference=ref, subset=subset), current_ma=float(qt_get(self.cur, 'value', 0.0)),
                   tie_rel_tolerance=float(qt_get(self.tol, 'value', 1e-3)))
        probs = sv.validate_config(cfg, st)
        if probs:
            raise ValueError('; '.join(probs))
        return cfg

    # ============================================================================================ freshness
    def _relevant_layers(self, cfg=None):
        from .geometry_snapshot import relevant_layers
        cfg = cfg or {}
        extra = [m[0] for m in cfg.get('markers') or []] + [m[0] for m in cfg.get('labels') or []]
        return relevant_layers(self._stack, extra)

    def current_state(self, cfg=None):
        from .geometry_snapshot import snapshot
        try:
            cfg = cfg or self.config()
        except Exception:
            cfg = None
        st = dict(layout_key=self.dlg._current_layout_key(), snapshot=None, file_sha256=self.dlg._gds_sha(),
                  profile_digest=(self._stack.provenance.get('profile_digest') if self._stack else None), operator_digest=None)
        try:
            cv = self.dlg._cellview()
            st['snapshot'] = snapshot(cv.layout(), cv.cell, self._relevant_layers(cfg or {}))
        except Exception:
            pass
        if cfg is not None and self.frozen is not None:
            st['operator_digest'] = sv.operator_digest(cfg, self.frozen['copy_sha256'], st['profile_digest'])
        return st

    def verify(self, action='This operation', clear=True):
        """None if the frozen analysis still describes the current layout, geometry, file, profile and settings; else a
        refusal text (and, with clear=True, results and overlays are cleared)."""
        why = XL.stale_reasons(self.frozen, self.current_state())
        if why:
            msg = f"{action} refused: {'; '.join(why)}."
            if clear:
                self._invalidate('; '.join(why), action=action)
            return msg
        return None

    def _invalidate(self, why, action=None, quiet=False):
        had = (self.discovery is not None or self.result is not None or self.pair is not None) and not quiet
        if self.job is not None:
            self.cancel(f'cancelled: {why}')
        self.clear_graphics(restore=True)
        self._release_field()
        self.discovery = None; self.cands = None; self.preflight_rec = None; self._pf_key = None
        self.result = None; self.pair = None; self.pair_fields = None; self.frozen = None; self.selected = []
        self.ctable.setRowCount(0); self.ptable.setRowCount(0); self.ref.clear(); self.map_layer.clear()
        self.ev_btn.setEnabled(False); self.resume_btn.setEnabled(False)
        self.pf_label.setText('Preflight: not run.')
        self.cand_info.setText('No candidates (settings, layout or profile changed): press Discover.')
        self.sel_label.setText('Selected: none')
        if had:
            self.dlg._set_head(f"[!] Resistance Explorer: {action + ' refused: ' if action else ''}{why}. Candidates, results and "
                               'overlays were cleared; press Discover again.')
            self.log_event(f'invalidated: {why}')

    def _settings_changed(self):
        if self._block:
            return
        if self.frozen is None:
            return
        try:
            cfg = self.config()
            dg = sv.operator_digest(cfg, self.frozen['copy_sha256'], self.frozen['profile_digest'])
        except Exception:
            dg = None
        if dg != self.frozen['operator_digest']:
            self._invalidate('mesh, footprint, layer, ROI, marker, label or candidate settings changed')

    def _request_changed(self):
        if self._block:
            return
        self.ev_btn.setEnabled(False)
        if self.preflight_rec is not None:
            self.pf_label.setText('Preflight: the request changed (mode, reference or subset): press Preflight again.')
        self.preflight_rec = None; self._pf_key = None

    def _tol_changed(self):
        if self.result is not None and self.result.get('records'):
            self.result.update(sv.summarise(self.result['records'], float(qt_get(self.tol, 'value', 1e-3)),
                                            self.result['coverage']['requested_pairs']))
            self._fill_pairs(); self.dlg.output.setPlainText(XL.result_text(self.result, XL.short_of(self.discovery)))

    def tick(self):
        """Called by the dialog's layout watcher (800 ms): cheap checks; the full check runs at every reuse."""
        self.refresh_source()
        if self.frozen is None:
            return
        key = self.dlg._current_layout_key()
        if key != self.frozen['layout_key']:
            self._invalidate('another layout or cell was selected'); return
        try:
            dirty = self.dlg._cellview().is_dirty()
        except Exception:
            dirty = True
        if dirty:
            cur = self.current_state()
            if cur['snapshot'] is None or cur['snapshot'] != self.frozen['snapshot']:
                self._invalidate('the solve-relevant geometry changed (unsaved edit)')

    # ============================================================================================ jobs
    def _freeze(self, cfg):
        """Exact source snapshot: the layout in the view written once to a session copy (timestamps off), keyed by the
        geometry snapshot. The source file is not written."""
        import pya as _db
        from ..profiles.registry import freeze_spec
        cur = self.current_state(cfg)
        if cur['snapshot'] is None:
            raise RuntimeError('the layout geometry could not be read for the result-validity snapshot')
        spec = freeze_spec(self._spec())
        if self._stack is None or self._stack.provenance.get('profile_digest') != spec['digest']:
            raise RuntimeError(f"the selected profile {spec['key']} no longer matches the stack shown: select it again")
        cv = self.dlg._cellview()
        path = self._session_dir() / f"source_{cur['snapshot'][:16]}.gds"
        if not path.is_file():
            opt = _db.SaveLayoutOptions(); opt.write_context_info = False
            try:
                opt.gds2_write_timestamps = False
            except Exception:
                pass
            cv.layout().write(str(path), opt)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        fr = dict(layout_key=cur['layout_key'], snapshot=cur['snapshot'], file_sha256=cur['file_sha256'],
                  profile_digest=cur['profile_digest'], copy=str(path), copy_sha256=sha, cell=cv.cell.name, spec=spec,
                  source_path=cv.filename() or None, in_memory_edits=bool(cv.is_dirty()))
        fr['operator_digest'] = sv.operator_digest(cfg, sha, cur['profile_digest'])
        return fr

    def _start(self, kind, cfg, **extra):
        from .explorer_job import BackgroundExplorer
        if self.job is not None:
            self.dlg._set_head('[!] An Explorer job is already running: wait for it or press Cancel.'); return False
        fr = self.frozen
        job = dict(kind=kind, gds=fr['copy'], cell=fr['cell'], profile=fr['spec'], config=cfg,
                   cache_dir=str(self._session_dir() / 'cache'), **extra)
        if self.cands is not None and kind != 'discover':
            job['candidates'] = [sv.cand_to_dict(c) for c in self.cands]
        try:
            self.job = BackgroundExplorer(job, limits=sv.limits_of(cfg), **getattr(self, 'worker_options', {}))
        except Exception as exc:
            self.job = None
            self.dlg._set_head(f'[!] The Explorer worker was not started: {type(exc).__name__}: {str(exc)[:200]}'); return False
        self.job_kind = kind; self.job_ctx = dict(frozen=dict(fr), cfg=cfg, t0=time.time()); self._cancel_t = None
        self._seen = 0
        for w in (self.discover_btn, self.pf_btn, self.ev_btn, self.resume_btn, self.verify_btn):
            w.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.log_event(f'job {kind} started')
        self._timer.start(); self.poll()
        return True

    def discover(self):
        self.dlg.watch_layout()
        try:
            cfg = self.config()
        except Exception as exc:
            self.dlg._set_head(f'[!] Explorer settings: {exc}'); return None
        if self.job is not None:
            self.dlg._set_head('[!] An Explorer job is already running.'); return None
        self._invalidate('new discovery', quiet=True)
        try:
            self.frozen = self._freeze(cfg)
        except Exception as exc:
            self.frozen = None
            self.dlg._set_head(f'[!] Discovery not started: {exc}'); return None
        return self._start('discover', cfg)

    def _request_key(self, cfg):
        return json.dumps([cfg['evaluation'], self.frozen and self.frozen['operator_digest']], sort_keys=True)

    def run_preflight(self):
        g = self._ready('Preflight')
        if g:
            return None
        cfg = self.config()
        return self._start('preflight', cfg)

    def _ready(self, action):
        if self.discovery is None or self.cands is None:
            self.dlg._set_head(f'[!] {action}: no candidates (press Discover first).'); return 'no candidates'
        g = self.verify(action)
        if g:
            return g
        try:
            self.config()
        except Exception as exc:
            self.dlg._set_head(f'[!] {action}: {exc}'); return str(exc)
        return None

    def evaluate(self, resume=False):
        g = self._ready('Evaluate')
        if g:
            return None
        cfg = self.config()
        if self.preflight_rec is None or self._pf_key != self._request_key(cfg) or not self.preflight_rec['ok']:
            self.dlg._set_head('[!] Evaluate: run the preflight for the current request first (and check its limits).'); return None
        prev = None
        if resume:
            if self.result is None or self.result.get('mode') != cfg['evaluation']['mode']:
                self.dlg._set_head('[!] Evaluate remaining: no partial result of this request.'); return None
            prev = [r for r in self.result['records'] if r['status'] != 'CANCELLED']
        return self._start('evaluate', cfg, previous=prev)

    def cancel(self, why='cancelled by the user'):
        """Cooperative cancel; if the worker does not end within the grace period, poll() ends its own process tree."""
        if self.job is None:
            return None
        self.job.request_cancel()
        self._cancel_t = time.time(); self._cancel_why = why
        self.progress.setText(f'Cancel requested ({why}); waiting for the worker (at most {self.job.GRACE_S:.0f} s) ...')
        self.log_event(f'cancel requested: {why}')
        return why

    def poll(self):
        if self.job is None:
            self._timer.stop(); return None
        j = self.job
        if self._cancel_t is not None and time.time() - self._cancel_t > j.GRACE_S and j.proc.poll() is None:
            j.stop(grace_s=0.0)
            self.log_event(f"worker tree ended after the grace period: {j.stop_report}")
        res = j.poll()
        if self.job_kind == 'evaluate':
            recs = j.records()
            if len(recs) != self._seen:
                self._seen = len(recs)
                self._show_partial(recs)
        if res is None:
            self.progress.setText(f'{self.job_kind}: {j.stage()} ({j.elapsed():.0f} s). KLayout stays usable; Cancel stops it.')
            return None
        status, payload = res
        kind, ctx = self.job_kind, self.job_ctx
        recs = j.records() if kind == 'evaluate' else []
        self.job = None; self.job_kind = None; self._timer.stop()
        rss = j.peak_additional_rss; stop = j.stop_report; lim = j.limit_stop
        j.cleanup()
        for w in (self.discover_btn, self.pf_btn, self.verify_btn):
            w.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.log_event(f'job {kind} ended: {status}')
        # ---- freshness at completion (fail closed)
        why = XL.stale_reasons(ctx['frozen'], self.current_state())
        if why or self.frozen is None or self.frozen.get('copy_sha256') != ctx['frozen']['copy_sha256']:
            self._invalidate('; '.join(why) or 'the analysis input changed while the job was running', action=f'{kind} result')
            return 'stale'
        if status != 'done':
            if kind == 'evaluate' and recs:                    # partial result from the streamed records
                self._apply_evaluation(self._partial(recs, ctx['cfg'], payload, stop, lim))
            else:
                self.dlg._set_head(f'[!] Explorer {kind} failed (details below).')
                self.dlg.output.setPlainText(f'Explorer {kind} failed:\n{str(payload)[-3000:]}'
                                             + (f'\nStop report: {stop}' if stop else ''))
            return 'failed'
        apply = dict(discover=self._apply_discovery, preflight=self._apply_preflight, evaluate=self._apply_evaluation,
                     pair=self._apply_pair)[kind]
        apply(payload if kind != 'evaluate' else dict(payload['result'], worker_peak_additional_rss_bytes=rss))
        return 'done'

    def _partial(self, recs, cfg, why, stop, lim):
        by = {(r['a'], r['b']): r for r in recs}
        ev = cfg['evaluation']
        pairs = sv.requested_pairs({c.stable_id: c for c in self.cands}, ev['mode'], reference=ev.get('reference'), subset=ev.get('subset'))
        reason = 'cancelled by the user' if self._cancel_t else f'worker stopped: {lim or str(why)[:200]}'
        out = []
        for k, (a, b) in enumerate(pairs):
            out.append(by.get((a, b)) or dict(a=a, b=b, pair_class=None, status='CANCELLED', reason=reason, method=None, R=None, index=k))
        res = dict(schema=sv.RESULT_SCHEMA, labels=list(sv.LABELS), backend=sv.BACKEND, scope_statement=sv.SCOPE_STATEMENT,
                   mode=ev['mode'], reference=ev.get('reference'), configuration=cfg, records=out,
                   completion='CANCELLED' if self._cancel_t else 'LIMIT', cancel_reason=reason, stop_report=stop,
                   preflight=self.preflight_rec, operator_digest=self.frozen['operator_digest'])
        res.update(sv.summarise(out, float(cfg.get('tie_rel_tolerance') or 0.0), len(pairs)))
        return res

    # ============================================================================================ results
    def _apply_discovery(self, payload):
        d = payload['discovery']
        self.discovery = d
        self.cands = [sv.cand_from_dict(x) for x in d['candidate_transport']]
        self.ctable.setRowCount(len(d['candidates']))
        for r, c in enumerate(d['candidates']):
            vals = [c['short'], c['origin'], f"{c['layer']} ({c['gds']})", f"{c['centre_um'][0]:.3f}, {c['centre_um'][1]:.3f}",
                    f"{c['area_um2']:.4g}", c['access_set'] or '-', c['validity'], (c['reason'] or '') + f"  [{c['stable_id']}]"]
            for k, v in enumerate(vals):
                self.ctable.setItem(r, k, pya.QTableWidgetItem(str(v)))
        self._block = True
        self.ref.clear()
        for c in d['candidates']:
            self.ref.addItem(f"{c['short']} {c['origin']} {c['layer']} ({c['centre_um'][0]:.2f}, {c['centre_um'][1]:.2f})")
        self.map_layer.clear()
        for name in sorted({c['layer'] for c in d['candidates'] if c['layer']}):
            self.map_layer.addItem(name)
        self.map_layer.addItem('all layers')
        want = getattr(self, '_pending_reference', None)
        ids = [c.stable_id for c in self.cands]
        if want in ids:
            self.ref.setCurrentIndex(ids.index(want))
        self._pending_reference = None
        self._block = False
        cnt = d['counts']
        rej = ', '.join(f'{k} {v}' for k, v in sorted(cnt['rejected_by_reason'].items())) or 'none'
        n_valid = sum(1 for c in d['candidates'] if c['validity'] == 'VALID')
        self.cand_info.setText(f"{cnt['accepted']} candidates ({n_valid} valid before assembly; by origin "
                               f"{', '.join(f'{k} {v}' for k, v in sorted(cnt['by_origin'].items()))}); rejected positions: {rej}. "
                               f"Unsearched: {d['unsearched']}. Preview only: the layout is unchanged and no terminal is committed.")
        self.dlg._set_head(f"[OK] Explorer discovery: {cnt['accepted']} candidates ({n_valid} valid). Choose the mode, press Preflight.")
        self.dlg.output.setPlainText(json.dumps(dict(searched=d['searched'], counts=cnt, roi_um=d['roi_um'], hierarchy=d['hierarchy'],
                                                     source=d['source']), indent=1))
        self.preflight_rec = None; self._pf_key = None; self.ev_btn.setEnabled(False)
        if self.dlg.may_draw() and self.dlg.workflow() == 'explorer':
            self.draw_candidates()

    def _apply_preflight(self, payload):
        pf = payload['preflight']
        cfg = self.config()
        self.preflight_rec = pf; self._pf_key = self._request_key(cfg)
        e = pf['estimate']; lim = pf['limits']
        txt = (f"<b>Preflight</b> ({pf['mode']}): {pf['candidates']} candidates ({pf['valid_candidates']} valid), "
               f"{pf['candidates_in_request']} in the request, <b>{pf['requested_pairs']} requested pairs</b> (at most that many "
               f"electrical solves). Estimate: {e['rows']} mesh rows, {e['memory_bytes'] / 2 ** 30:.2f} GiB, "
               f"{e['seconds_total']:.0f} s ({e['note']}).<br>Limits: rows {lim['mesh_nodes_max']}, memory {lim['preflight_memory_bytes'] / 2 ** 30:.0f} GiB "
               f"(hard worker {lim['worker_rss_bytes'] / 2 ** 30:.0f} GiB), {lim['run_seconds']} s per run, exhaustive <= "
               f"{lim['exhaustive_candidates_max']} candidates / {lim['exhaustive_pairs_max']} pairs, map <= {lim['map_candidates_max']} "
               f"candidates / {lim['map_queries_max']} queries, role <= {lim['role_queries_max']} queries.")
        if pf['ok']:
            txt += '<br><span style="color:#2e7d32"><b>Within the limits: press Evaluate.</b></span>'
        else:
            txt += '<br><span style="color:#c62828"><b>REFUSED:</b> ' + '; '.join(pf['refusals']) + '</span>'
        self.pf_label.setText(txt)
        self.ev_btn.setEnabled(bool(pf['ok']))
        self.dlg._set_head('[OK] Preflight within the limits: press Evaluate.' if pf['ok'] else '[!] Preflight refused: ' + pf['refusals'][0])

    def _show_partial(self, recs):
        n = len(recs)
        tot = (self.preflight_rec or {}).get('requested_pairs') or '?'
        self.progress.setText(f'evaluate: {n} of {tot} pair records streamed ({sum(1 for r in recs if r["status"] == "OK")} OK). '
                              'Partial results are shown; Cancel keeps them.')
        tmp = dict(records=recs, rankings=[])
        self._fill_pairs(tmp)

    def _apply_evaluation(self, res):
        self.result = res
        short = XL.short_of(self.discovery)
        self._fill_pairs()
        self.dlg.output.setPlainText(XL.result_text(res, short))
        cov = res.get('coverage') or {}
        if res.get('completion') == 'COMPLETE':
            head = (f"[OK] Explorer ({' / '.join(sv.LABELS)}): {cov.get('ranked')} ranked of {cov.get('requested_pairs')} requested pairs; "
                    f"{cov.get('electrical_solves')} solves. Ranking applies to the declared candidates only.")
        elif res.get('completion') == 'REFUSED_PREFLIGHT':
            head = '[!] Explorer evaluation refused by the preflight: ' + '; '.join(res.get('refusals', []))
        else:
            head = (f"[!] PARTIAL Explorer result ({res.get('completion')}: {res.get('cancel_reason')}): {cov.get('ranked')} OK, "
                    f"{cov.get('cancelled')} CANCELLED (not evaluated, not OPEN). 'Evaluate remaining' completes it without re-solving.")
        self.dlg._set_head(head)
        self.resume_btn.setEnabled(res.get('completion') in ('CANCELLED', 'LIMIT'))
        self.ev_btn.setEnabled(self.preflight_rec is not None and self.preflight_rec.get('ok', False))
        self.progress.setText('')
        if res.get('mode') == 'map' and self.dlg.may_draw() and self.dlg.workflow() == 'explorer':
            self.draw()

    def _fill_pairs(self, res=None):
        res = res or self.result or {}
        short = XL.short_of(self.discovery)
        s = lambda i: short.get(i, i[:9])
        rank = {}
        for g in res.get('rankings') or []:
            for r in g['ranked']:
                rank[(r['a'], r['b'])] = r
        recs = sorted(res.get('records') or [], key=lambda r: (r['status'] != 'OK', (rank.get((r['a'], r['b'])) or {}).get('R', 0) or 0, r.get('index', 0)))
        self._pair_rows = recs
        self.ptable.setRowCount(len(recs))
        for k, r in enumerate(recs):
            rk = rank.get((r['a'], r['b']))
            vals = [rk['rank'] if rk else '-', s(r['a']), s(r['b']), r['status'], f"{r['R']:.6g}" if r.get('R') is not None and r['status'] == 'OK' else '-',
                    (rk['tie_group'] if rk and not rk['order_resolved'] else '') if rk else '', f"{r['residual']:.1e}" if r.get('residual') is not None else '',
                    (r.get('reason') or '')]
            for c, v in enumerate(vals):
                self.ptable.setItem(k, c, pya.QTableWidgetItem(str(v)))

    # ============================================================================================ selection
    def select_candidate_rows(self, rows):
        """Select candidate table rows (the same selection a user makes with Ctrl+click)."""
        self.ctable.clearSelection()
        sm = qt_get(self.ctable, 'selectionModel'); model = qt_get(self.ctable, 'model')
        for r in rows:
            sm.select(model.index(r, 0), pya.QItemSelectionModel.Select | pya.QItemSelectionModel.Rows)
        return sorted({qt_int(i, 'row') for i in qt_get(self.ctable, 'selectedItems', [])})

    def select_pair_row(self, row):
        self.ptable.selectRow(row)
        return self.selected

    def _candidate_rows_selected(self):
        rows = sorted({qt_int(i, 'row') for i in qt_get(self.ctable, 'selectedItems', [])})
        if self.cands and rows:
            self.select([self.cands[r].stable_id for r in rows[:2] if r < len(self.cands)])

    def _pair_row_selected(self):
        rows = sorted({qt_int(i, 'row') for i in qt_get(self.ptable, 'selectedItems', [])})
        if rows and getattr(self, '_pair_rows', None) and rows[0] < len(self._pair_rows):
            r = self._pair_rows[rows[0]]
            self.select([r['a'], r['b']])

    def select(self, ids):
        self.selected = list(ids)[:2]
        short = XL.short_of(self.discovery)
        txt = ' - '.join(short.get(i, i[:9]) for i in self.selected) or 'none'
        rec = None
        if self.result and len(self.selected) == 2:
            a, b = self.selected
            rec = next((r for r in self.result['records'] if {r['a'], r['b']} == {a, b}), None)
        self.sel_label.setText(f'Selected: {txt}' + (f"  ->  {rec['status']}" + (f", R = {rec['R']:.6g} Ω" if rec.get('R') is not None
                                                                                  and rec['status'] == 'OK' else '') if rec else ''))
        if self.dlg.may_draw() and self.dlg.workflow() == 'explorer':
            self._draw_selection()
        return self.selected

    def pick_at(self, x, y):
        """Layout interaction: select the candidate whose footprint contains (x, y) (um); in map mode the pair is
        (reference, candidate); otherwise two consecutive picks form the pair."""
        from ..explorer.discovery import point_in_ring
        if not self.cands:
            return None
        hit = [c for c in self.cands if point_in_ring(x, y, list(c.footprint))]
        if not hit:
            self.log_event(f'pick at ({x:.3f}, {y:.3f}): no candidate'); return None
        c = min(hit, key=lambda c: c.area_um2)
        ref = (self.result or {}).get('reference') if (self.result or {}).get('mode') == 'map' else None
        if ref and c.stable_id != ref:
            ids = [ref, c.stable_id]
        elif len(self.selected) == 1 and self.selected[0] != c.stable_id:
            ids = [self.selected[0], c.stable_id]
        else:
            ids = [c.stable_id]
        self.log_event(f'pick at ({x:.3f}, {y:.3f}): {c.stable_id}')
        return self.select(ids)

    def set_pick_mode(self, on):
        f = _register_pick_tool()
        try:
            v = self.dlg.view
            if f and v is not None:
                v.switch_mode('peoc_explorer_pick' if on else 'select')
        except Exception as exc:
            self.log_event(f'pick mode: {type(exc).__name__}')
        return bool(f)

    # ============================================================================================ graphics
    def clear_graphics(self, restore=False):
        for m in self.markers:
            try:
                m._destroy()
            except Exception:
                pass
        self.markers = []
        self.legend.setText('')
        return None

    def release(self):
        """Close / mode switch / layout switch: graphics removed; frozen inputs and results kept (verified at reuse)."""
        self.clear_graphics(restore=True)
        if qt_get(self.pick_btn, 'isChecked', False):
            self.pick_btn.setChecked(False)

    def _marker(self, poly, frame, fill=None, width=1, dither=None, line_style=None):
        m = pya.Marker(self.dlg.view)
        m.set(pya.DPolygon([pya.DPoint(x, y) for x, y in poly]))
        m.frame_color = frame; m.color = fill if fill is not None else frame; m.line_width = width
        if dither is not None:
            m.dither_pattern = dither
        if line_style is not None:
            m.line_style = line_style
        self.markers.append(m)
        return m

    def draw_candidates(self):
        if not self.dlg.may_draw():
            return 'not drawn (window closed or minimised)'
        g = self.verify('Draw candidates')
        if g:
            return g
        self.clear_graphics()
        show = qt_str(self.map_layer, 'currentText')
        for c in self.discovery['candidates']:
            if show and show != 'all layers' and c['layer'] != show:
                continue
            ok = c['validity'] == 'VALID'
            self._marker(c['footprint_um'], 0x2e7d32 if ok else 0xc62828, 0x2e7d32 if ok else 0xc62828, 2, 1 if ok else 0)
        self.legend.setText(f'Candidate preview ({show or "all layers"}): green = valid before assembly, red frame = invalid. '
                            'View markers only; the layout is unchanged.')
        self._draw_selection(clear=False)
        return None

    def _draw_selection(self, clear=False):
        if not self.discovery:
            return
        rows = {c['stable_id']: c for c in self.discovery['candidates']}
        for m in getattr(self, '_sel_markers', []):
            try:
                m._destroy()
            except Exception:
                pass
        self._sel_markers = []
        for i in self.selected:
            if i in rows:
                m = self._marker(rows[i]['footprint_um'], 0xffd400, 0xffd400, 4, 0)
                self.markers.remove(m); self._sel_markers.append(m)

    def draw(self):
        """Discrete resistance map (map mode) or candidate preview; never interpolated."""
        if not self.dlg.may_draw():
            self.legend.setText('Not drawn: the extractor window is closed or minimised.'); return None
        if self.result is None or self.result.get('mode') != 'map':
            return self.draw_candidates()
        g = self.verify('Draw map')
        if g:
            return g
        self.clear_graphics()
        show = qt_str(self.map_layer, 'currentText') or 'all layers'
        mp = sv.resistance_map(self.result, self.discovery)
        rows = {c['stable_id']: c for c in self.discovery['candidates']}
        ents = [e for e in mp['entries'] if show == 'all layers' or e['layer'] == show]
        sc = XL.map_scale([e['R_ohm'] for e in ents], nbins=8, log=bool(qt_get(self.log, 'isChecked', False)))
        for e in ents:
            if e['footprint_um'] is None:
                continue
            if e['status'] == 'OK':
                col = XL.colour_of(sc, e['R_ohm']); self._marker(e['footprint_um'], col, col, 1, 0)
            elif e['status'].startswith('OPEN'):
                col = XL.STATE_COLOURS[e['status']]; self._marker(e['footprint_um'], col, col, 2, 9)
            elif e['status'] == 'CANCELLED':
                self._marker(e['footprint_um'], XL.STATE_COLOURS['CANCELLED'], None, 1, 1, line_style=2)
            else:
                col = XL.STATE_COLOURS.get(e['status'], 0xd03b3b); self._marker(e['footprint_um'], col, col, 2, 1)
        ref = rows.get(mp['reference'])
        if ref:
            self._marker(ref['footprint_um'], 0x000000, 0xffffff, 4, 0)
        self.legend.setText(XL.legend_html(sc, show, mp.get('reference_short')))
        self._draw_selection()
        self.log_event(f'map drawn: {len(ents)} entries on {show}')
        return None

    # ============================================================================================ selected pair
    def verify_pair(self):
        if len(self.selected) != 2:
            self.dlg._set_head('[!] Select a pair first (pair table, two candidate rows or two picks in the layout).'); return None
        g = self._ready('Verify selected pair')
        if g:
            return None
        cfg = self.config()
        return self._start('pair', cfg, a=self.selected[0], b=self.selected[1], production=True)

    def _apply_pair(self, payload):
        rec = payload['record']
        self.pair = rec; self.pair_fields = (payload.get('field'), payload.get('production_field'))
        short = XL.short_of(self.discovery)
        self.dlg.output.setPlainText(XL.pair_text(rec, short))
        p = rec.get('production') or {}
        if rec.get('common_mesh'):
            self.dlg._set_head(f"[OK] Selected pair: common mesh {rec['common_mesh']['R_ohm']:.6g} Ω; production "
                               + (f"{p['R_ohm']:.6g} Ω (measured difference {p['measured_relative_difference']:+.2e})" if p.get('status') == 'OK'
                                  else str(p.get('status'))) + '. Press Show field.')
        else:
            self.dlg._set_head(f"[!] Selected pair not evaluated: {rec['status']} ({rec.get('reason')})")

    def show_field(self):
        if not self.pair_fields:
            self.dlg._set_head('[!] No selected-pair field: press Verify selected pair first.'); return None
        g = self.verify('Show field')
        if g:
            return g
        fs = self.pair_fields[qt_int(self.field_src, 'currentIndex')] if qt_int(self.field_src, 'currentIndex') < 2 else None
        if fs is None:
            self.dlg._set_head('[!] This field source is not available for the selected pair.'); return None
        f = self.dlg.fields
        f.set_field(fs, None, None, dict(gds_sha256=None, inputs_key=None))
        f.explorer_owned = True; f.explorer_field_source = qt_str(self.field_src, 'currentText')
        self.dlg.tabs.setCurrentWidget(self.dlg._field_scroll)
        if self.dlg.may_draw():
            f.draw()
        self.log_event(f'field shown: {f.explorer_field_source}')
        return None

    def _release_field(self):
        f = self.dlg.fields
        if getattr(f, 'explorer_owned', False):
            f.set_field(None); f.explorer_owned = False

    def verify_field(self, action, discard=True):
        """Field panel hook for an Explorer-owned field: valid only while the frozen analysis is fresh."""
        if not self.pair_fields or (self.dlg.fields.fs not in self.pair_fields):
            return f'{action} refused: the Explorer field was discarded.'
        return self.verify(action, clear=discard)

    # ============================================================================================ settings files
    def config_for_file(self):
        cfg = self.config()
        cfg['evaluation'] = dict(cfg['evaluation'], subset=None)      # row selections are not settings
        try:
            cv = self.dlg._cellview()
            cfg['source'] = dict(path=cv.filename() or None, sha256=self.dlg._gds_sha(), cell=cv.cell.name, unsaved_edits=bool(cv.is_dirty()),
                                 geometry_snapshot=self.current_state(cfg)['snapshot'])
        except Exception:
            pass
        from .. import __version__
        cfg['release'] = __version__
        return cfg

    def save_config(self, path=None):
        try:
            cfg = self.config_for_file()
        except Exception as exc:
            return f'Explorer settings not saved: {exc}'
        path = path or pya.QFileDialog.getSaveFileName(self, 'Save Resistance Explorer settings', 'explorer_settings.json', 'JSON (*.json)')
        if not path:
            return None
        Path(path).write_text(json.dumps(cfg, indent=1), encoding='utf8')
        return f'Resistance Explorer settings saved to {path} (settings only; no result).'

    def load_config(self, path=None):
        """Atomic: the whole file is validated against the selected registry profile before any control changes."""
        path = path or pya.QFileDialog.getOpenFileName(self, 'Load Resistance Explorer settings', '', 'JSON (*.json)')
        if not path:
            return None
        try:
            cfg = json.loads(Path(path).read_text(encoding='utf8'))
        except Exception as exc:
            self.dlg._set_head(f'[!] EXPLORER SETTINGS REFUSED: not readable JSON ({type(exc).__name__}).'); return None
        probs = []
        pr = cfg.get('profile') if isinstance(cfg, dict) else None
        keys = [s['key'] for s in self._specs]
        spec = None
        if not isinstance(pr, dict) or pr.get('key') not in keys:
            probs.append(f"profile {pr.get('key') if isinstance(pr, dict) else pr!r} is not registered (import it first)")
        else:
            spec = self._specs[keys.index(pr['key'])]
            if pr.get('digest') and spec.get('digest') and pr['digest'] != spec['digest']:
                probs.append(f"profile {pr['key']}: digest {str(pr['digest'])[:12]} differs from the registered {str(spec['digest'])[:12]}")
        stack = None
        if spec is not None and not probs:
            try:
                from ..profiles.registry import make_stack
                stack = make_stack(spec)
            except Exception as exc:
                probs.append(f'profile refused: {exc}')
        probs += sv.validate_config(cfg, stack) if isinstance(cfg, dict) else ['not an object']
        if probs:
            self.dlg._set_head(f'[!] EXPLORER SETTINGS REFUSED: {Path(str(path)).name} ({len(probs)} problem(s)); nothing was changed.')
            self.dlg.output.setPlainText('Explorer settings refused (no control was changed):\n' + '\n'.join(f' - {p}' for p in probs))
            return None
        self._block = True
        self.tech.setCurrentIndex(keys.index(pr['key']))
        self._block = False
        self._profile_changed(initial=True)
        self._block = True
        self.mesh.setValue(cfg['mesh_um']); self.side.setValue(cfg['footprint']['side_um']); self.pitch.setValue(cfg['pitch_um'])
        self.sep.setValue(cfg['min_separation_um'])
        self.roi.setText(XL.format_rects([cfg['roi_um']] if cfg.get('roi_um') else []))
        self.excl.setText(XL.format_rects(cfg['exclusions_um']))
        self.acc_a.setText(XL.format_rects(cfg['access_um'].get('A', []))); self.acc_b.setText(XL.format_rects(cfg['access_um'].get('B', [])))
        self.mk.setText(XL.format_markers(cfg['markers'])); self.lb.setText(XL.format_markers(cfg['labels'])); self.man.setText(XL.format_manual(cfg['manual']))
        self.mode.setCurrentIndex([m for _, m in MODES].index(cfg['evaluation']['mode']))
        self.tol.setValue(cfg['tie_rel_tolerance']); self.cur.setValue(cfg['current_ma'])
        self._block = False
        self.set_layers(cfg['layers'])
        self._invalidate('settings loaded')
        self._pending_reference = cfg['evaluation'].get('reference')
        src = cfg.get('source') or {}
        cur = self.current_state()
        diffs = []
        if src.get('sha256') != self.dlg._gds_sha() or src.get('cell') != (cur['layout_key'] or [None] * 4)[3]:
            diffs.append(f"saved for {Path(src.get('path') or '?').name}, cell {src.get('cell')}")
        if src.get('geometry_snapshot') and src.get('geometry_snapshot') != cur['snapshot']:
            diffs.append('the solve-relevant geometry differs from the geometry it was saved with')
        head = ('[!] Explorer settings applied, but ' + '; '.join(diffs) + '. Press Discover.') if diffs else \
            '[OK] Explorer settings loaded (settings only; press Discover).'
        self.dlg._set_head(head)
        return head

    # ============================================================================================ export
    def provenance(self):
        from .. import __version__
        fr = self.frozen or {}
        st = self._stack
        return dict(release=__version__, klayout=pya.Application.instance().version(), source_path=fr.get('source_path'),
                    source_file_sha256=fr.get('file_sha256'), analysed_copy_sha256=fr.get('copy_sha256'), cell=fr.get('cell'),
                    in_memory_edits=fr.get('in_memory_edits'), geometry_snapshot=fr.get('snapshot'),
                    profile=dict(key=(fr.get('spec') or {}).get('key'), digest=fr.get('profile_digest'),
                                 profile_id=st.profile_id if st else None, value_set=st.value_set if st else None,
                                 classification=st.classification if st else None),
                    operator_digest=fr.get('operator_digest'), backend=sv.BACKEND,
                    note='the analysed geometry is a frozen copy of the layout in the view; the source GDS was not written')

    def export(self, directory=None):
        if self.discovery is None:
            return 'Export refused: no Explorer candidates or results.'
        g = self.verify('Export')
        if g:
            return g
        before = (self.discovery, self.result, self.pair)
        if not directory:
            directory = pya.QFileDialog.getExistingDirectory(self, 'Export Resistance Explorer results to folder')
            if not directory:
                return None
            if (self.discovery, self.result, self.pair) != before or before[0] is None:       # rc6: re-check after the dialog
                return 'Export refused: the results changed or were cleared while the folder dialog was open. Nothing was written.'
            g = self.verify('Export')
            if g:
                return g
        files = XL.write_bundle(directory, config=self.config_for_file(), discovery=self.discovery, result=self.result, pair=self.pair,
                                provenance=self.provenance())
        self.log_event(f'exported {len(files)} files')
        return f"Explorer export written to {directory}: {', '.join(sorted(files))}"

    # ============================================================================================ lifecycle
    def shutdown(self):
        done = []
        try:
            self._timer.stop()
        except Exception:
            pass
        if self.job is not None:
            try:
                self.job.stop(grace_s=2.0); self.job.cleanup(); done.append('explorer worker stopped')
            except Exception as exc:
                done.append(f'explorer stop failed: {type(exc).__name__}')
            self.job = None
        try:
            self.release()
        except Exception:
            pass
        if self._session:
            import shutil
            shutil.rmtree(self._session, ignore_errors=True)
        return done
