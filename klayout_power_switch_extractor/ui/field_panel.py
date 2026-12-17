"""KLayout field-analysis panel (SA-004): quantitative maps, colour bar, inspection, vias, 2.5D.

The panel only draws view markers (layout never modified) and reads a FieldSolution.
Every overlay is bound to (field id, GDS hash, extraction inputs); inspection or redraw of a
stale overlay is refused. Display range: automatic, or user-fixed and lockable so several
simulations are compared on ONE scale (independent automatic scales are never used for
before/after comparisons). Values outside the range are drawn in the end colour with a
magenta frame and counted; model-constrained / unknown regions are grey and hatched.
"""
from __future__ import annotations
import json
import math
import tempfile
from pathlib import Path

import pya

from ..resistance import field_display as fd
from ..resistance.field_analysis import flag_names
from ..resistance.presentation import format_cross_section
from .layer_state import LayerState, report_text
from .qtcompat import qt_get, qt_int, qt_str

# index order keeps the SA-002/SA-003 meaning of 0..2 (none, potential, sheet current)
DISPLAY_MODES = [('none', None), ('Electric potential [V]', 'potential'), ('Sheet current density |K| [mA/\u00b5m]', 'sheet_current'),
                 ('Voltage drop relative to a terminal [mV]', 'voltage_drop'),
                 ('Volume current density |J| [MA/cm\u00b2] (thickness-averaged)', 'volume_current'),
                 ('Joule power density [\u00b5W/\u00b5m\u00b2]', 'power_density'), ('EM utilisation (screening) [-]', 'em_utilisation')]
ALL_LAYERS = 'All layers (stacked: upper metal covers lower)'
UNIT_TEXT = {'mA/um': 'mA/\u00b5m', 'MA/cm2': 'MA/cm\u00b2', 'uW/um2': '\u00b5W/\u00b5m\u00b2', 'V': 'V', 'mV': 'mV', '-': '-'}


class FieldPanel(pya.QWidget):
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dlg = dialog
        self.fs = None; self.em = None; self.bottlenecks = None; self.context = None
        self.markers = []; self.arrow_markers = []; self.state = None; self.last_display = None; self.locked_scale = None
        self.locked_kref = None; self._vp_view = None; self._legend_head = ''; self._legend_tail = ''; self._arrows_txt = ''
        self._vp_timer = pya.QTimer(self); self._vp_timer.setSingleShot(True); self._vp_timer.setInterval(400)
        self._vp_timer.timeout = lambda *_: self._refresh_arrows()
        grid = pya.QGridLayout(self)
        r = 0
        self.mode = pya.QComboBox()
        for label, _ in DISPLAY_MODES:
            self.mode.addItem(label)
        self.mode.setCurrentIndex(2)                 # sheet current density by default (the quantity of interest)
        grid.addWidget(pya.QLabel('Quantity'), r, 0); grid.addWidget(self.mode, r, 1, 1, 3); r += 1
        self.layer = pya.QComboBox()
        grid.addWidget(pya.QLabel('Layer'), r, 0); grid.addWidget(self.layer, r, 1, 1, 3); r += 1
        self.reference = pya.QComboBox()
        grid.addWidget(pya.QLabel('Reference terminal'), r, 0); grid.addWidget(self.reference, r, 1)
        self.nbins = pya.QSpinBox(); self.nbins.setRange(4, 64); self.nbins.setValue(12)
        grid.addWidget(pya.QLabel('Colour bins'), r, 2); grid.addWidget(self.nbins, r, 3); r += 1
        self.auto = pya.QCheckBox('Automatic range'); self.auto.setChecked(True)
        self.lock = pya.QCheckBox('Lock range (same scale for comparisons)')
        self.lock.toggled = lambda on: None if on else self._unlock()
        self.log = pya.QCheckBox('Logarithmic')
        grid.addWidget(self.auto, r, 0); grid.addWidget(self.log, r, 1); grid.addWidget(self.lock, r, 2, 1, 2); r += 1
        self.vmin = pya.QDoubleSpinBox(); self.vmax = pya.QDoubleSpinBox()
        for s in (self.vmin, self.vmax):
            s.setDecimals(6); s.setRange(-1e9, 1e9)
        self.vmax.setValue(1.0)
        grid.addWidget(pya.QLabel('Min'), r, 0); grid.addWidget(self.vmin, r, 1); grid.addWidget(pya.QLabel('Max'), r, 2); grid.addWidget(self.vmax, r, 3); r += 1
        self.arrows = pya.QCheckBox('Current direction arrows (follow the zoom)'); self.arrows.setChecked(True)
        self.pitch = pya.QDoubleSpinBox()
        self.pitch.setDecimals(3); self.pitch.setRange(0.02, 50.0); self.pitch.setValue(0.5); self.pitch.setSuffix(' \u00b5m')
        self.pitch_auto = pya.QCheckBox('auto spacing'); self.pitch_auto.setChecked(True)
        self.show_vias = pya.QCheckBox('Vias by utilisation'); self.show_vias.setChecked(True)
        grid.addWidget(self.arrows, r, 0); grid.addWidget(self.pitch, r, 1); grid.addWidget(self.pitch_auto, r, 2); grid.addWidget(self.show_vias, r, 3); r += 1
        self.analysis_view = pya.QCheckBox('Analysis view: hide the layout fill (only outlines of the shown layer and the markers)')
        self.analysis_view.setChecked(True); self.analysis_view.toggled = lambda *_: self._layout_layers()
        grid.addWidget(self.analysis_view, r, 0, 1, 4); r += 1
        self._layer_states = []                     # rc6 GUI-01: one LayerState per (originating view, layer list)
        self.last_restore = []; self._arrows_dirty = False
        self.bar = pya.QLabel(); self.bar.setMinimumHeight(56)
        self.legend = pya.QLabel('No field yet: run Extract (passive: set a physical current I_A > 0 for absolute fields and EM screening).'); self.legend.setWordWrap(True)
        grid.addWidget(self.bar, r, 0, 1, 4); r += 1
        grid.addWidget(self.legend, r, 0, 1, 4); r += 1
        draw = self.draw_btn = pya.QPushButton('Draw'); draw.clicked = lambda *_: self.draw()
        clear = pya.QPushButton('Clear (restore layout)'); clear.clicked = lambda *_: self.clear(restore=True)
        exp = pya.QPushButton('Export image with legend...'); exp.clicked = lambda *_: self.dlg.report(self.export_image())
        d25 = pya.QPushButton('Open native 2.5D view'); d25.clicked = lambda *_: self.dlg.report(self.open_d25())
        d25.setToolTip('Thin-sheet 2-D field of each metal extruded through its thickness, vias as lumped resistors; '
                       'a display of the same solution, not a volumetric electromagnetic or device simulation.')
        for k, w in enumerate((draw, clear, exp, d25)):
            grid.addWidget(w, r, k)
        r += 1
        # inspection
        self.region = pya.QLineEdit(''); self.region.setPlaceholderText('x0, y0, x1, y1 in \u00b5m (or use Region from last ruler)')
        grid.addWidget(pya.QLabel('Region'), r, 0); grid.addWidget(self.region, r, 1, 1, 3); r += 1
        self.only_layer = pya.QCheckBox('Draw only the selected layer'); self.only_layer.setChecked(True); self.only_layer.setVisible(False)
        self.d25_view_box = pya.QCheckBox('2.5D: only the visible view area'); self.d25_view_box.setChecked(True)
        grid.addWidget(self.d25_view_box, r, 0, 1, 4); r += 1
        b1 = pya.QPushButton('Region average'); b1.clicked = lambda *_: self.dlg.report(self.inspect_region())
        b2 = pya.QPushButton('Region from last ruler'); b2.clicked = lambda *_: self.dlg.report(self.inspect_region(from_ruler=True))
        b3 = pya.QPushButton('Cross-section along last ruler'); b3.clicked = lambda *_: self.dlg.report(self.section_from_ruler())
        b3.setToolTip('Current through the last ruler. A ruler across the whole conductor (both ends outside the metal) is a complete '
                      'cross-section: KCL-consistent current and an EM check. A ruler ending inside the metal is a partial cut: '
                      'line integral of K over the segment only, no EM check.')
        b4 = pya.QPushButton('Point (x0, y0)'); b4.clicked = lambda *_: self.dlg.report(self.inspect_point())
        for k, b in enumerate((b1, b2, b3, b4)):
            grid.addWidget(b, r, k)
        r += 1
        self.vias = pya.QListWidget(); self.vias.setMinimumHeight(110)
        self.vias.currentRowChanged = lambda row: self.dlg.report(self.inspect_via(row))
        grid.addWidget(pya.QLabel('Vias (sorted by utilisation; select to inspect)'), r, 0, 1, 4); r += 1
        grid.addWidget(self.vias, r, 0, 1, 4); r += 1
        e1 = pya.QPushButton('Export raw fields + vias (JSON)'); e1.clicked = lambda *_: self.dlg.report(self.export_raw())
        e2 = pya.QPushButton('Export EM screening + bottlenecks (JSON)'); e2.clicked = lambda *_: self.dlg.report(self.export_em())
        grid.addWidget(e1, r, 0, 1, 2); grid.addWidget(e2, r, 2, 1, 2)

    # ------------------------------------------------------------------ data
    def set_field(self, fs, em_report=None, bottlenecks=None, context=None):
        self.clear(restore=True)
        self.compare_owned = False                   # set by the optimiser's Compare for its own fields (rc6 G6)
        self.explorer_owned = False                  # SA-011 CP3: set by the Resistance Explorer for its selected-pair field
        self.codesign_owned = False                  # SA-012 WP5: set by the co-design tab for a candidate's field
        self.mlcodesign_owned = False                # SA-013 WP6: set by the Multilayer & Via co-design tab
        self.fs, self.em, self.bottlenecks, self.context = fs, em_report, bottlenecks, context or {}
        self.reference.clear()
        for t in (fs.terminals if fs else {}):
            self.reference.addItem(t)
        self.layer.clear()
        if fs:
            summ = fd.layer_summary(fs)
            order = sorted(summ)
            for gds in order:
                c = fs.stack.conductor_by_gds(gds)
                self.layer.addItem(f"{c.name if c else gds} ({gds})  -  {100 * summ[gds]['power_share']:.0f} % of the Joule power")
            self.layer.addItem(ALL_LAYERS)
            best = max(order, key=lambda g: summ[g]['power_w'])
            self.layer.setCurrentIndex(order.index(best))
            want = getattr(self, 'pending_layer', None)            # SA-009-C1: stable layer identity from saved settings
            if want is not None:
                self.pending_layer = None
                if want == 'ALL':
                    self.layer.setCurrentIndex(len(order))
                elif want in order:
                    self.layer.setCurrentIndex(order.index(want))
                elif hasattr(self.dlg, 'report'):
                    self.dlg.report(f'Saved field layer {want} is not present in this result (no current in that layer); '
                                    'the layer with the most Joule power is shown instead.')
        self.vias.clear()
        self._via_rows = []
        if fs:
            rows = (em_report or {}).get('vias') or fs.vias()
            order = sorted(range(len(rows)), key=lambda k: (-(rows[k].get('utilisation') or 0.0), -abs(rows[k]['current_a'])))
            for k in order:
                v = rows[k]
                u = v.get('utilisation')
                self.vias.addItem(f"{v.get('cut_name') or v['cut_layer']}  ({v['center_um'][0]:.3f}, {v['center_um'][1]:.3f})  "
                                  f"I = {v['current_a'] * 1e3:+.4f} mA  util = {'n/a' if u is None else f'{u:.3f}'}  {v.get('status', '')}  net {v['net']}")
                self._via_rows.append(v)

    def _layer_gds(self):
        t = qt_str(self.layer, 'currentText')
        if not t or t == ALL_LAYERS or '(' not in t:
            return None
        return t[t.find('(') + 1:t.find(')')]

    def _layer_name(self):
        g = self._layer_gds()
        if g is None:
            return 'all layers (stacked)'
        c = self.fs.stack.conductor_by_gds(g) if self.fs else None
        return c.name if c else g

    def _mode(self):
        return DISPLAY_MODES[qt_int(self.mode, 'currentIndex')][1]

    def _valid(self):
        if self.fs is None or self.state is None:
            return 'NO_FIELD', ['no field drawn']
        if getattr(self, 'explorer_owned', False):   # SA-011 CP3: valid only while the Explorer's frozen inputs are fresh
            ex = getattr(self.dlg, 'explorer', None)
            g = 'the Resistance Explorer is not available' if ex is None else ex.verify_field('Explorer field', discard=False)
            return ('STALE', [g]) if g else ('VALID', [])
        if getattr(self, 'codesign_owned', False):   # SA-012 WP5: valid only while the co-design design/result is fresh
            cd = getattr(self.dlg, 'codesign', None)
            g = 'the co-design tab is not available' if cd is None else cd.verify_field('Co-design field', discard=False)
            return ('STALE', [g]) if g else ('VALID', [])
        if getattr(self, 'mlcodesign_owned', False):  # SA-013 WP6: valid only while the multilayer candidate/result is fresh
            mc = getattr(self.dlg, 'mlcodesign', None)
            g = 'the multilayer co-design tab is not available' if mc is None else mc.verify_field('Multilayer co-design field', discard=False)
            return ('STALE', [g]) if g else ('VALID', [])
        if getattr(self, 'compare_owned', False):    # rc6 G6: a Compare field is valid only while its comparison is fresh
            opt = getattr(self.dlg, 'optimiser', None)
            if opt is None or not any(d.get('fs') is self.fs for d in (opt.compare_data or [])):
                return 'STALE', ['the comparison this field belongs to was discarded']
            g = opt.verify_compare('Comparison field', discard=False)
            if g:
                return 'STALE', [g]
        return self.state.check(**self.dlg.current_context())

    # ------------------------------------------------------------------ drawing
    def clear(self, restore=False):
        """Remove the overlay markers (the field result stays). restore=True also restores the layer display; returns a
        note on entries that could not be restored (None if all were restored)."""
        for m in self.markers + self.arrow_markers:
            try:
                m._destroy()
            except Exception:
                pass
        self.markers = []; self.arrow_markers = []
        if restore:
            return self._restore_layers()
        return None

    def release(self):
        """rc6 Close / X / KLayout exit: overlay, arrows, layer display and the viewport hook are released; the field result
        and its validity context are kept (a reopened window verifies them; the user presses Draw to show the map again)."""
        self._vp_timer.stop()
        note = self.clear(restore=True)
        self._unhook_viewport()
        self._arrows_dirty = False
        return note

    def _unlock(self):
        self.locked_scale = None; self.locked_kref = None

    def _activate_source(self):
        """Bring the SOURCE layout's tab to the front (an analysis view, e.g. the 2.5D layout, may be the current tab).
        The overlay is always drawn on the source view, so the user must see that view."""
        v = self.dlg.view
        if v is None or getattr(self, '_explicit_view', False):    # Compare draws on its own (optimised) view on purpose
            return v
        mw = pya.Application.instance().main_window()
        key = getattr(self.dlg, '_layout_key', None)
        try:
            cur = pya.LayoutView.current()
            ck = self.dlg._current_layout_key()
            if key is None or ck == key:
                return v
            cand = []
            for i in range(mw.views()):
                cv = mw.view(i).active_cellview()
                if cv.is_valid() and cv.filename() == key[2] and (cv.cell.name if cv.cell else None) == key[3]:
                    cand.append(i)
            if cand:
                i = key[0] if key[0] in cand else cand[0]
                mw.select_view(i)
                self.dlg.view = mw.view(i)
                self.dlg._layout_key = self.dlg._current_layout_key()
                return self.dlg.view
        except Exception:
            pass
        return v

    # ---- analysis view: hide the layout fill, keep outlines of the shown layer and the terminal markers; restorable.
    # rc6 GUI-01: the state is kept per originating view and layer list, entries are matched by their layer-properties node
    # id (not by position or layer/datatype), and only entries this panel changed are restored (layer_state.py).
    @property
    def _saved_layers(self):                         # compatibility: truthy while some view holds an analysis view
        return self._layer_states or None

    @staticmethod
    def _view_alive(view):
        try:
            return view is not None and not view._destroyed()
        except Exception:
            return False

    @staticmethod
    def _node_key(lp):
        try:
            return ('id', int(lp.id()))
        except Exception:                            # no node id: source + name (duplicates are then ambiguous, never guessed)
            return ('src', str(lp.source), str(lp.name))

    def _nodes(self, view, list_index):
        out = []
        it = view.begin_layers(list_index)
        while not it.at_end():
            lp = it.current()
            out.append((self._node_key(lp), dict(visible=bool(lp.visible), dither_pattern=lp.dither_pattern, width=lp.width,
                                                 transparent=bool(lp.transparent)), f'{lp.source_layer}/{lp.source_datatype}'))
            it.next()
        return out

    def _set_nodes(self, view, list_index, changes):
        want = dict(changes); done, failed = [], []
        it = view.begin_layers(list_index)
        while not it.at_end():
            lp = it.current(); k = self._node_key(lp)
            if k in want:
                p = want.pop(k)
                try:
                    lp.visible = p['visible']; lp.dither_pattern = p['dither_pattern']; lp.width = p['width']
                    lp.transparent = p['transparent']
                    view.set_layer_properties(it, lp); done.append(k)
                except Exception:
                    failed.append(k)
            it.next()
        return done, failed + list(want)

    def _state_for(self, view, list_index):
        for st in self._layer_states:
            try:
                if (st.view_token is view or st.view_token == view) and st.list_index == list_index:
                    return st
            except Exception:
                pass
        return None

    def _layout_layers(self, shown=None):
        view = self.dlg.view
        if view is None:
            return
        if not qt_get(self.analysis_view, 'isChecked', True) or shown is None and not self._layer_states:
            self._restore_layers(); return
        li = view.current_layer_list
        nodes = self._nodes(view, li)
        st = self._state_for(view, li)
        if st is None:
            st = LayerState(view, li, [(k, p) for k, p, _ in nodes]); self._layer_states.append(st)
        keep = {shown} if shown else set()
        markers = set()                              # the terminal marker layers entered in the dialog (not fixed numbers)
        for w in ('marker_a', 'marker_b', 'gate_ref', 'body_ref'):
            t = qt_str(getattr(self.dlg, w, None)).strip() if getattr(self.dlg, w, None) is not None else ''
            if '/' in t:
                markers.add(t)
        desired = {}
        for k, p, ld in nodes:
            desired[k] = (dict(p, visible=True, dither_pattern=1, width=1) if ld in keep or ld in markers   # hollow outline
                          else dict(p, visible=False))
        changes, skipped = st.plan_apply([(k, p) for k, p, _ in nodes], desired)
        done, failed = self._set_nodes(view, li, changes)
        applied = dict(changes)
        for k in done:
            st.note_applied(k, applied[k])
        if (skipped or failed) and hasattr(self.dlg, 'report'):
            self.dlg.report(f'Analysis view: {len(skipped)} layer entries left unchanged (added after the first draw or '
                            f'ambiguous duplicates){f", {len(failed)} could not be changed" if failed else ""}.')

    def _restore_layers(self):
        """Restore every view this panel changed. Returns a note (None if everything was restored cleanly)."""
        states, self._layer_states = self._layer_states, []
        notes, reports = [], []
        for st in states:
            touched = list(st.applied)
            if not self._view_alive(st.view_token):
                rep = st.finish(dict(restored=[], unmatched=touched, ambiguous=list(st.ambiguous), modified=[], failed=[]), [], [])
                reports.append(dict(rep, view='closed'))
                if touched:
                    notes.append(f'Layer display: the view that held the analysis view was closed ({len(touched)} entries; nothing to restore).')
                continue
            try:
                changes, rep = st.plan_restore([(k, p) for k, p, _ in self._nodes(st.view_token, st.list_index)])
                done, failed = self._set_nodes(st.view_token, st.list_index, changes)
            except Exception as exc:
                rep = dict(restored=[], unmatched=[], ambiguous=[], modified=[], failed=touched); done, failed = [], []
                notes.append(f'Layer display could not be restored ({type(exc).__name__}: {str(exc)[:120]}).')
            st.finish(rep, done, failed)
            reports.append(dict(rep, view='alive'))
            t = report_text(rep, 'layout view')
            if t:
                notes.append(t)
        self.last_restore = reports
        note = '\n'.join(notes) or None
        if note and hasattr(self.dlg, 'report'):
            self.dlg.report(note)
        return note

    def _unhook_viewport(self):
        v, self._vp_view = self._vp_view, None
        if v is not None and self._view_alive(v):
            try:
                v.on_viewport_changed -= self._viewport_changed
            except Exception:
                pass

    def _may_draw(self):
        f = getattr(self.dlg, 'may_draw', None)
        try:
            return True if f is None else bool(f())
        except Exception:
            return False

    def draw(self):
        if not self._may_draw():                     # rc6: never draw into a closed or minimised extractor window's views
            self.legend.setText('Overlay not drawn: the extractor window is closed or minimised. Reopen it and press Draw.')
            return None
        self._activate_source()
        self.clear()
        mode = self._mode()
        if mode is None or self.fs is None:
            self.legend.setText('No field yet: run Extract (passive: set a physical current I_A > 0 for absolute fields and EM screening).' if self.fs is None else 'Display off'); return None
        run = self.context or {}
        self.state = fd.OverlayState(self.fs.field_id, run.get('gds_sha256'), run.get('inputs_key'), mode)
        st, why = self._valid()
        if st != 'VALID':
            self.clear(restore=True)                 # rc6: nothing drawn, layer display back to normal
            if getattr(self, 'compare_owned', False) and getattr(self.dlg, 'optimiser', None) is not None:
                self.dlg.optimiser.verify_compare('Comparison field')        # discard the stale comparison (fail closed)
            self.legend.setText(f'STALE overlay refused: {"; ".join(why)}. Run the extraction again.'); return None
        if mode == 'em_utilisation' and (not self.em or not self.em.get('sections')):
            self.legend.setText(f"EM utilisation not applicable: {(self.em or {}).get('status', 'no EM report')} "
                                + '; '.join((self.em or {}).get('diagnostics', [])))
            return None
        ref = qt_str(self.reference, 'currentText') or None
        scale = None
        nb = qt_int(self.nbins, 'value', 12)
        use_log = bool(qt_get(self.log, 'isChecked', False))
        if use_log and (fd.MODES[mode]['signed'] or mode == 'em_utilisation'):
            use_log = False; self.log.setChecked(False)
        if qt_get(self.lock, 'isChecked', False) and self.locked_scale is not None and self.locked_scale.unit == fd.MODES[mode]['unit']:
            scale = self.locked_scale
        elif use_log and qt_get(self.auto, 'isChecked', True):
            only_ = self._layer_gds()
            vals = [x for x in fd.element_values(self.fs, mode, reference=ref, em_report=self.em) if only_ is None or x[0]['layer'] == only_]
            scale = fd.auto_scale_log(vals, mode, nbins=nb)
        elif not qt_get(self.auto, 'isChecked', True):
            lo, hi = float(qt_get(self.vmin, 'value', 0.0)), float(qt_get(self.vmax, 'value', 1.0))
            scale = fd.ColourScale(lo, hi, fd.MODES[mode]['signed'] and lo < 0 < hi, nb, fd.MODES[mode]['unit'], fixed=True,
                                   log=use_log and lo > 0)
        elif self._layer_gds() is not None:          # automatic range of the SHOWN layer only (not hidden layers)
            vals = [x for x in fd.element_values(self.fs, mode, reference=ref, em_report=self.em) if x[0]['layer'] == self._layer_gds()]
            scale = fd.auto_scale(vals, mode, nbins=nb)
        try:
            rec = fd.display_records(self.fs, mode, scale, reference=ref, em_report=self.em, nbins=nb)
        except ValueError as exc:
            self.legend.setText(f'Display refused: {exc}'); return None
        sc = rec['scale']
        if qt_get(self.lock, 'isChecked', False):
            self.locked_scale = fd.ColourScale(sc.vmin, sc.vmax, sc.signed, sc.nbins, sc.unit, fixed=True, log=sc.log)
        self.vmin.setValue(sc.vmin); self.vmax.setValue(sc.vmax)
        view = self.dlg.view
        self._draw_view = view                       # the view that holds this overlay (export / arrows use it)
        self._hook_viewport(view)
        only = self._layer_gds()
        self._layout_layers(shown=only or '__none__')
        for x in rec['records']:
            if only and x['layer'] != only:
                continue
            m = pya.Marker(view)
            m.set(pya.DPolygon([pya.DPoint(float(p[0]), float(p[1])) for p in x['xy']]))
            m.color = x['rgb']; m.line_width = 0; m.vertex_size = 0
            if x['status'] != 'ok':
                m.dither_pattern = 5; m.frame_color = x['rgb']
            elif x['clipped']:
                m.dither_pattern = 0; m.frame_color = fd.CLIP_FRAME_RGB; m.line_width = 1
            else:
                m.dither_pattern = 0; m.frame_color = x['rgb']
            self.markers.append(m)
        if qt_get(self.show_vias, 'isChecked', True):
            self._draw_vias()
        arrows_txt = ''
        if qt_get(self.arrows, 'isChecked', False) and mode in ('sheet_current', 'volume_current', 'power_density', 'potential', 'voltage_drop'):
            if only is None:
                arrows_txt = 'Arrows: choose one layer to show current direction (not drawn for stacked layers).'
            else:
                arrows_txt = self._draw_arrows(only)
        self._arrows_txt = arrows_txt
        c = rec['counts'] if not only else rec['counts_by_layer'].get(only, {k: 0 for k in rec['counts']})   # shown layer only
        self._bar(sc, f"{fd.MODES[mode]['label']} [{UNIT_TEXT.get(sc.unit, sc.unit)}] - {self._layer_name()}")
        exc = self.fs.excitation
        from ..resistance.presentation import eng
        op = (f"MOSFET at V_DS {eng(exc.get('VDS_v'), 'V')}, V_GS {eng(exc.get('VGS_v'), 'V')}, V_BS {eng(exc.get('VBS_v'), 'V')}, {exc.get('corner')}, "
              f"{exc.get('temperature_c')} \u00b0C" if exc.get('kind') == 'operating_point' else
              (f"passive, {'fixed current' if exc.get('kind') == 'current' else exc.get('kind')}: "
               f"V_AB = {eng(exc.get('V_AB_v'), 'V')}" + (f", I_A = {eng(exc.get('I_A_a'), 'A')}" if exc.get('I_A_a') else '')))
        u = UNIT_TEXT.get(sc.unit, sc.unit)
        rng = 'locked' if sc.fixed and qt_get(self.lock, 'isChecked', False) else ('user range' if sc.fixed else 'automatic')
        self._legend_head = (
            ('NORMALISED FIELD (1 V between the terminals, not a physical operating point; EM not applicable). For physical '
             'values set a current I_A > 0 (passive) and Extract again.\n' if not self.fs.physical else '')
            + f"Quantity: {fd.MODES[mode]['label']} [{u}]   Layer: {self._layer_name()}\n"
            f"Display range: {sc.vmin:.4g} to {sc.vmax:.4g} {u} ({rng}, {'logarithmic' if sc.log else 'linear'}, {sc.nbins} colour bins)\n"
            f"Operating point: {op}\n"
            + (f"Above the published limit (utilisation > 1, magenta): {c['clipped_high']} elements. " if mode == 'em_utilisation' else
               f"Above range (magenta frame): {c['clipped_high']} elements; below range: {c['clipped_low']}. ")
            + (f"Exactly zero (light grey): {c['zero']}. " if sc.log else 'Zero = darkest colour. ')
            + f"Model-constrained or unavailable (grey hatched: ideal terminal / via patches): {c['unresolved'] + c['unknown']}; "
              f"floating: {c['floating']}.\n")
        self._legend_tail = f"Values: {fd.MODES[mode]['raw']}; same solution as the extracted resistance (field {self.fs.field_id})."
        self._compose_legend()
        self.last_display = rec
        return rec

    def _compose_legend(self):
        self.legend.setText(self._legend_head + (self._arrows_txt + '\n' if self._arrows_txt else '') + self._legend_tail)

    def _hook_viewport(self, view):
        """Re-sample the arrows (not the solution) after zoom / pan, debounced."""
        if self._vp_view is view:
            return
        try:
            if self._vp_view is not None:
                self._vp_view.on_viewport_changed -= self._viewport_changed
        except Exception:
            pass
        try:
            view.on_viewport_changed += self._viewport_changed
            self._vp_view = view
        except Exception:
            self._vp_view = None

    def _viewport_changed(self, *_):
        if self.arrow_markers or (self.markers and qt_get(self.arrows, 'isChecked', False)):
            if not self._may_draw():                 # rc6: minimised: refresh once the window is shown again
                self._arrows_dirty = True; return
            self._vp_timer.start()

    def refresh_if_dirty(self):
        if self._arrows_dirty and self._may_draw():
            self._arrows_dirty = False
            self._refresh_arrows()

    def _refresh_arrows(self):
        if not self._may_draw():
            self._arrows_dirty = True; return
        only = self._layer_gds()
        if (not self.markers or only is None or not qt_get(self.arrows, 'isChecked', False) or self.fs is None
                or self._mode() not in ('sheet_current', 'volume_current', 'power_density', 'potential', 'voltage_drop')):
            return
        st, _ = self._valid()
        if st != 'VALID':
            return
        self._arrows_txt = self._draw_arrows(only)
        self._compose_legend()

    def _bar(self, sc, title=''):
        """Numerical colour bar: bins, labelled edges (every few bins), unit and quantity."""
        w, h, x0, bh = 560, 56, 10, 16
        img = pya.QImage(w, h, pya.QImage.Format_RGB32); img.fill(0xffffffff)
        cols = sc.bin_colours(); bw = (w - 2 * x0) / sc.nbins
        pa = pya.QPainter(img)
        f = pa.font; f.setPointSize(8); pa.setFont(f)
        pa.drawText(x0, 12, title)
        for k, c in enumerate(cols):
            pa.fillRect(int(x0 + k * bw), 16, int(bw) + 1, bh, pya.QColor(c | 0xff000000))
        pa.setPen(pya.QPen(pya.QColor(60, 60, 60)))
        pa.drawRect(x0, 16, int(sc.nbins * bw), bh)
        edges = sc.edges; step = max(1, sc.nbins // 6)
        for k in range(0, sc.nbins + 1, step):
            x = int(x0 + k * bw); pa.drawLine(x, 16 + bh, x, 16 + bh + 4)
            pa.drawText(max(0, x - 22), 16 + bh + 16, f'{edges[k]:.3g}')
        pa.end()
        self.bar.setPixmap(pya.QPixmap.fromImage(img)); self._bar_image = img

    def _draw_vias(self):
        rows = self._via_rows
        for v in rows:
            if not v.get('outer_um'):
                continue
            u = v.get('utilisation')
            m = pya.Marker(self.dlg.view)
            m.set(pya.DPolygon([pya.DPoint(float(x), float(y)) for x, y in v['outer_um']]))
            if u is None:
                c = fd.UNRESOLVED_RGB
            elif u > 1.0:
                c = fd.CLIP_FRAME_RGB
            else:
                c = fd.colour('viridis', u)
            m.color = c; m.frame_color = 0x000000; m.line_width = 2; m.dither_pattern = 0
            self.markers.append(m)

    def _draw_arrows(self, layer):
        """Current-direction arrows of ONE layer from the computed element K vectors (field_display.current_vectors)."""
        b = self._draw_view.box(); box = (b.left, b.bottom, b.right, b.top)
        if qt_get(self.pitch_auto, 'isChecked', True):
            pitch = max((b.right - b.left), (b.top - b.bottom)) / 40.0
            self.pitch.setValue(pitch)
        else:
            pitch = float(qt_get(self.pitch, 'value', 0.5))
        for m in self.arrow_markers:
            try:
                m._destroy()
            except Exception:
                pass
        self.arrow_markers = []
        locked = bool(qt_get(self.lock, 'isChecked', False))
        ref = self.locked_kref if (locked and self.locked_kref) else 'p95'
        vec = fd.current_vectors(self.fs, layer, pitch_um=pitch, box=box, length_ref=ref, sampling='cells', keep_inside=True)
        if locked and not self.locked_kref and vec['kref_a_per_um'] > 0:
            self.locked_kref = vec['kref_a_per_um']          # the arrow scale is locked together with the colour range
        if len(vec['arrows']) > 4000:
            return f"Arrows: {len(vec['arrows'])} samples at {pitch:.3g} \u00b5m spacing are too dense; zoom in or increase the spacing."
        for a in vec['arrows']:
            x, y, dx, dy = a['x'], a['y'], a['dx'], a['dy']
            L = math.hypot(dx, dy)
            if L <= 0:
                continue
            ux, uy = dx / L, dy / L; nx, ny = -uy, ux                 # unit direction and normal
            hl = 0.38 * L; hw = 0.22 * L; sw = 0.07 * L                  # head length / half width, shaft half width
            tx, ty = x - dx / 2, y - dy / 2; px, py = x + dx / 2, y + dy / 2; bx, by = px - hl * ux, py - hl * uy
            pts = [(tx + sw * nx, ty + sw * ny), (bx + sw * nx, by + sw * ny), (bx + hw * nx, by + hw * ny), (px, py),
                   (bx - hw * nx, by - hw * ny), (bx - sw * nx, by - sw * ny), (tx - sw * nx, ty - sw * ny)]
            m = pya.Marker(self._draw_view); m.set(pya.DPolygon([pya.DPoint(*q) for q in pts]))
            m.color = 0xffffff; m.frame_color = 0x000000; m.dither_pattern = 0; m.line_width = 1; m.vertex_size = 0
            self.arrow_markers.append(m)
        self.last_vectors = vec
        self._vec_ref = (0.85 * pitch, vec['kref_a_per_um'])                  # full arrow length [um] <-> |K| [A/um]
        scale_kind = ('SHARED (locked with the colour range)' if locked else 'independent (95th percentile of this view)')
        return (f"Arrows ({len(vec['arrows'])}, follow the zoom): conventional current on {self._layer_name()} (electrons flow the opposite way). "
                f"One arrow per {pitch:.3g} \u00b5m cell = area-weighted mean K of the resolved elements in that cell, placed on an "
                f"element inside the metal. Scale {scale_kind}: an arrow 0.85 x {pitch:.3g} \u00b5m long = "
                f"{vec['kref_a_per_um'] * 1e3:.3g} mA/\u00b5m, linear below; {vec['n_capped']} stronger arrows capped, "
                f"{vec['n_shortened']} shortened to stay inside the metal (layer maximum {vec['kmax_a_per_um'] * 1e3:.3g} mA/\u00b5m). "
                f"No arrow where |K| < {100 * fd.VECTOR_THRESHOLD_REL:.0f} % of the layer maximum or in ideal patches.")

    # ------------------------------------------------------------------ inspection
    def _ruler(self):
        last = None
        for a in self.dlg.view.each_annotation():
            last = a
        return last

    def _box(self):
        try:
            parts = [float(x) for x in qt_str(self.region).replace(';', ',').split(',') if x.strip()]
        except ValueError:
            parts = []
        if len(parts) != 4:
            raise ValueError('Region must be four numbers "x0, y0, x1, y1" in µm (or use "Region from last ruler")')
        return parts

    def _guard(self):
        st, why = self._valid()
        if st != 'VALID':
            self.clear()
            return f'Refused: overlay {st} ({"; ".join(why)}). Run the extraction again.'
        return None

    def inspect_region(self, from_ruler=False):
        g = self._guard()
        if g:
            return g
        if from_ruler:
            a = self._ruler()
            if a is None:
                return 'No ruler in the view: draw one (ruler tool) across the region diagonal.'
            x0, y0, x1, y1 = a.p1.x, a.p1.y, a.p2.x, a.p2.y
            self.region.setText(f'{x0:.4f}, {y0:.4f}, {x1:.4f}, {y1:.4f}')
        else:
            try:
                x0, y0, x1, y1 = self._box()
            except ValueError as exc:
                return f'Region average not computed: {exc}.'
        lay = self._layer_gds()
        if lay is None:
            return 'Choose one layer (Layer box) for a region average.'
        r = self.fs.region_average(lay, [(min(x0, x1), min(y0, y1)), (max(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1)), (min(x0, x1), max(y0, y1))])
        m = pya.Marker(self.dlg.view); m.set(pya.DBox(x0, y0, x1, y1)); m.color = 0xffffff; m.frame_color = 0xff0000; m.line_width = 2
        m.dither_pattern = 1; self.markers.append(m)
        lines = [f"Region [{x0:.4g}, {y0:.4g}] - [{x1:.4g}, {y1:.4g}] um on {lay}: metal area {r['metal_area_um2']:.5g} um2 ({r['triangles']} elements)"]
        if r.get('mean_of_magnitude_K_a_per_um') is not None:
            lines += [f"  mean |K| = {r['mean_of_magnitude_K_a_per_um'] * 1e3:.6g} mA/um, |mean K| = {r['magnitude_of_mean_K_a_per_um'] * 1e3:.6g} mA/um, "
                      f"raw max |K| = {r['raw_max_K_in_region_a_per_um'] * 1e3:.6g} mA/um",
                      f"  mean |J| = {r['mean_of_magnitude_J_a_per_um2'] * 100:.6g} MA/cm2" if r.get('mean_of_magnitude_J_a_per_um2') else '  |J|: thickness unknown',
                      f"  power in region = {r['power_w'] * 1e6:.6g} uW", f"  flagged area: {r['flagged_area_um2']}"]
        lines.append('  ' + r['definition'])
        return '\n'.join(lines)

    def section_from_ruler(self):
        g = self._guard()
        if g:
            return g
        a = self._ruler()
        if a is None:
            return 'No ruler in the view: draw one (ruler tool) across the conductor; both ends outside the metal for a complete cross-section.'
        lay = self._layer_gds()
        if lay is None:
            return 'Choose one layer (Layer box) for a cross-section.'
        try:
            cs = self.fs.cross_section(lay, (a.p1.x, a.p1.y), (a.p2.x, a.p2.y))
        except ValueError as exc:
            return f'Cross-section refused: {exc}'
        return format_cross_section(cs, self.fs)

    def inspect_point(self):
        g = self._guard()
        if g:
            return g
        try:
            x0, y0 = self._box()[:2]
        except ValueError as exc:
            return f'Point not inspected: {exc}; the first two numbers are the point.'
        if self._layer_gds() is None:
            return 'Choose one layer (Layer box) to inspect a point.'
        r = fd.inspect_point(self.fs, self._layer_gds(), x0, y0)
        return json.dumps(r, indent=1) if r else f'({x0}, {y0}) is not on a meshed {self._layer_gds()} element'

    def inspect_via(self, row):
        if row is None or row < 0 or row >= len(getattr(self, '_via_rows', [])):
            return None
        g = self._guard()
        if g:
            return g
        v = self._via_rows[row]
        m = pya.Marker(self.dlg.view); m.set(pya.DPolygon([pya.DPoint(float(x), float(y)) for x, y in v['outer_um']]))
        m.color = 0xff0000; m.frame_color = 0xff0000; m.line_width = 3; m.dither_pattern = 1; self.markers.append(m)
        keys = ('cut_id', 'cut_name', 'net', 'center_um', 'resistance_ohm', 'v_lower_v', 'v_upper_v', 'delta_v_v', 'current_a', 'power_w',
                'utilisation', 'status', 'model')
        return 'Via: ' + json.dumps({k: v.get(k) for k in keys}, indent=1, default=str)

    # ------------------------------------------------------------------ export / 2.5D
    def _recheck_after_dialog(self, action, fs_before):
        """rc6: the modal file dialog runs an event loop (watcher ticks, edits, a finished job, Compare). Check again after it
        returns: the field must be the same object, and the same guard (Compare scope included) must still pass."""
        if self.fs is not fs_before:
            return f'{action} refused: the displayed field changed while the file dialog was open. Nothing was written.'
        return self._export_guard(action) if self.fs is not None else None

    def _export_guard(self, action):
        """SA-009-C1: fresh validity check immediately before an export (independent of the watcher). A field shown by the
        optimiser's Compare is a separate, labelled analysis of files on disk and is not the current extraction."""
        opt = getattr(self.dlg, 'optimiser', None)
        if getattr(self, 'explorer_owned', False):    # SA-011 CP3: Explorer fields are checked against the Explorer's frozen inputs
            ex = getattr(self.dlg, 'explorer', None)
            g = f'{action} refused: the Resistance Explorer is not available.' if ex is None else ex.verify_field(action)
            if g:
                self.clear(restore=True); return g
            return None
        if getattr(self, 'codesign_owned', False):    # SA-012 WP5: co-design fields follow the co-design freshness checks
            cd = getattr(self.dlg, 'codesign', None)
            g = f'{action} refused: the co-design tab is not available.' if cd is None else cd.verify_field(action)
            if g:
                self.clear(restore=True); return g
            return None
        if getattr(self, 'mlcodesign_owned', False):  # SA-013 WP6: multilayer co-design fields follow its freshness checks
            mc = getattr(self.dlg, 'mlcodesign', None)
            g = f'{action} refused: the multilayer co-design tab is not available.' if mc is None else mc.verify_field(action)
            if g:
                self.clear(restore=True); return g
            return None
        if getattr(self, 'compare_owned', False):     # rc6 G6: Compare fields are checked against their own comparison context
            if opt is None or not any(d.get('fs') is self.fs for d in (getattr(opt, 'compare_data', None) or [])):
                self.clear(restore=True)
                return f'{action} refused: the comparison this field belongs to was discarded.'
            g = opt.verify_compare(action)
            if g:
                self.clear(restore=True); return g
            return None
        g = self.dlg.verify_current(action) if hasattr(self.dlg, 'verify_current') else None
        if g:
            self.clear(); return g
        if self.markers:
            st, why = self._valid()
            if st != 'VALID':
                self.clear(); return f'{action} refused: overlay {st} ({"; ".join(why)}). Run the extraction again.'
        return None

    def export_raw(self, path=None):
        if self.fs is None:
            return 'No field'
        g = self._export_guard('Export raw fields')
        if g:
            return g
        if not path:
            fs0 = self.fs
            path = pya.QFileDialog.getSaveFileName(self, 'Export raw fields', 'fields_raw.json', 'JSON (*.json)')
            g = self._recheck_after_dialog('Export raw fields', fs0) if path else None
            if g:
                return g
        if path:
            self.fs.export_raw(path)
            return f'Raw element fields and vias written to {path}'
        return None

    def export_em(self, path=None):
        if self.fs is None:
            return 'No field'
        g = self._export_guard('Export EM screening')
        if g:
            return g
        if not path:
            fs0 = self.fs
            path = pya.QFileDialog.getSaveFileName(self, 'Export EM screening', 'em_screening.json', 'JSON (*.json)')
            g = self._recheck_after_dialog('Export EM screening', fs0) if path else None
            if g:
                return g
        if path:
            from ..resistance.field_analysis import _clean
            pending = getattr(self.dlg, 'bn_job', None) is not None and self.bottlenecks is None
            bn = self.bottlenecks if not pending else dict(status='PENDING', reason='still being computed in the background; export again '
                                                                                    'when the details say "Bottleneck report ready"')
            Path(path).write_text(json.dumps(_clean(dict(em_screening=self.em, bottlenecks=bn, field_id=self.fs.field_id,
                                                         layers=self.fs.layer_summary())), indent=1, default=str), encoding='utf8')
            if pending:
                return (f'EM screening written to {path}. The bottleneck report is still being computed in the background (minutes for '
                        f'large layouts); export again when the details say "Bottleneck report ready".')
            return f'EM screening and bottleneck report written to {path}'
        return None

    def export_image(self, path=None, width=1600, height=1000):
        """The layout view with the drawn overlay plus the colour bar and legend text, as one PNG (for reports)."""
        if self.fs is not None:
            g = self._export_guard('Export image')
            if g:
                return g
        if not self.markers:
            if self.fs is None:
                return 'No field to export: run Extract first.'
            if self.draw() is None:
                return 'Nothing to export: the field could not be drawn (see the legend).'
        if not path:
            fs0 = self.fs
            path = pya.QFileDialog.getSaveFileName(self, 'Export image with legend', 'field_map.png', 'PNG (*.png)')
            if not path:
                return None
            g = self._recheck_after_dialog('Export image', fs0) if (fs0 is not None or self.fs is not None) else None
            if g:
                return g
        tmp = Path(tempfile.mkdtemp(prefix='peoc_img_')) / 'view.png'
        (getattr(self, '_draw_view', None) or self.dlg.view).save_image(str(tmp), width, height)
        view_img = pya.QImage(str(tmp))
        import textwrap
        legend = qt_str(self.legend, 'text')
        lh = 18; chars = max(60, int((width - 20) / 7.2))                   # 9 pt text: about 7 px per character
        lines = [w for para in legend.split('\n') for w in (textwrap.wrap(para, chars) or [''])]
        out = pya.QImage(width, height + 70 + lh * len(lines) + 10, pya.QImage.Format_RGB32); out.fill(0xffffffff)
        pa = pya.QPainter(out)
        try:                                    # an active painter left behind by an exception crashes Qt: always end it
            pa.drawImage(0, 0, view_img)
            bar = getattr(self, '_bar_image', None)
            if bar is not None:
                pa.drawImage(10, height + 6, bar)
            ref = getattr(self, '_vec_ref', None)
            if self.arrow_markers and ref:                                      # reference arrow at the image scale
                b = self._draw_view.box(); px_um = min(width / max(b.width(), 1e-9), height / max(b.height(), 1e-9))
                L = max(8, int(ref[0] * px_um)); x0, y0 = 600, height + 30
                pa.setPen(pya.QPen(pya.QBrush(pya.QColor(0, 0, 0)), 2)); pa.drawLine(x0, y0, x0 + L, y0)
                pa.drawLine(x0 + L, y0, x0 + L - 6, y0 - 4); pa.drawLine(x0 + L, y0, x0 + L - 6, y0 + 4)
                f0 = pa.font; f0.setPointSize(9); pa.setFont(f0)
                pa.drawText(x0 + L + 8, y0 + 5, f'= {ref[1] * 1e3:.3g} mA/\u00b5m (arrow scale)')
            f = pa.font; f.setPointSize(9); pa.setFont(f)
            for k, line in enumerate(lines):
                pa.drawText(10, height + 70 + lh * (k + 1), line)
        finally:
            pa.end()
        out.save(str(path))
        return f'Image with colour bar and legend written to {path}'

    def open_d25(self, outdir=None, *, camera_button=None):
        """Analysis layout (temporary, separate file) + official z() script, run in a new view."""
        g = self._guard()
        if g:
            return g
        from ..profiles.technology import capability_report
        cap = capability_report(self.fs.stack)['capabilities']['native_2p5d']
        if cap['status'] == 'NOT_AVAILABLE':          # SA-009: no elevations in the profile -> no 2.5D view (never invented)
            return (f"Native 2.5D view NOT_AVAILABLE for profile {self.fs.stack.profile_id}: {cap['reason']}. The 2-D field maps are "
                    'unaffected.')
        from ..resistance.field_layout_export import write_analysis_layout
        mode = self._mode() or 'sheet_current'
        out = Path(outdir or tempfile.mkdtemp(prefix='peoc_d25_'))
        out.mkdir(parents=True, exist_ok=True)
        scale = None if qt_get(self.auto, 'isChecked', True) and not qt_get(self.lock, 'isChecked', False) else (
            self.locked_scale or fd.ColourScale(float(qt_get(self.vmin, 'value', 0.0)), float(qt_get(self.vmax, 'value', 1.0)),
                                                False, qt_int(self.nbins, 'value', 12), fd.MODES[mode]['unit'], fixed=True))
        ref = qt_str(self.reference, 'currentText') or None
        box = None
        if qt_get(self.d25_view_box, 'isChecked', True):
            b = self.dlg.view.box(); box = (b.left, b.bottom, b.right, b.top)
        mapping = write_analysis_layout(self.fs, mode, out / 'field_analysis.gds', scale=scale, nbins=qt_int(self.nbins, 'value', 12), clip_box=box,
                                        reference=ref, em_report=self.em if self.em and self.em.get('vias') else None,
                                        lyd25_path=out / 'field_analysis.lyd25', mapping_path=out / 'field_analysis_mapping.json',
                                        title=f"{fd.MODES[mode]['label']} (field {self.fs.field_id})")
        mw = pya.Application.instance().main_window()
        if hasattr(self.dlg, 'register_analysis_path'):
            self.dlg.register_analysis_path(out / 'field_analysis.gds')     # an analysis view never replaces the source layout
        mw.load_layout(str(out / 'field_analysis.gds'), 1)
        try:
            pya.Macro(str(out / 'field_analysis.lyd25')).run()
            d25 = pya.LayoutView.current().open_d25_view()
        except Exception as exc:  # no OpenGL / no d25 plugin: explicit diagnostic, nothing claimed
            return (f'Native 2.5D view could not be opened ({type(exc).__name__}: {exc}). The analysis layout and the z() script are '
                    f'in {out} for manual use (Tools > 2.5d View).')
        self.d25 = d25
        self.d25_mapping = mapping
        self._activate_source()                     # the 2.5D window stays open; the layout window shows the source again
        return (f"Native 2.5D view opened ({len(mapping['layers'])} layers in its list). How to read it: each metal is the thin-sheet 2-D "
                f"field of the solution extruded through its thickness, one colour per |value| bin (same bins as the colour bar); grey = "
                f"ideal terminal or via landing patch (equipotential by model, no field); 'ViaN' entries = lumped vias coloured by "
                f"{mapping['via_quantity']}. Elevations: DERIVED planar stack of the profile (unresolved: "
                f"{mapping['unresolved_elevation'] or 'none'}). A display of the same solution, not a volumetric electromagnetic or "
                f"device simulation. Files: {out}.")
