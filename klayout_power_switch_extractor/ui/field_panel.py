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
from .qtcompat import qt_get, qt_int, qt_str

# index order keeps the SA-002/SA-003 meaning of 0..2 (none, potential, sheet current)
DISPLAY_MODES = [('none', None), ('Potential [V]', 'potential'), ('Sheet current |K| [mA/um]', 'sheet_current'),
                 ('Voltage relative to reference terminal [mV]', 'voltage_drop'),
                 ('Thickness-averaged current density |J| [MA/cm2]', 'volume_current'),
                 ('Joule power density q [uW/um2]', 'power_density'), ('EM utilisation (screening) [-]', 'em_utilisation')]


class FieldPanel(pya.QWidget):
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dlg = dialog
        self.fs = None; self.em = None; self.bottlenecks = None; self.context = None
        self.markers = []; self.state = None; self.last_display = None; self.locked_scale = None
        grid = pya.QGridLayout(self)
        r = 0
        self.mode = pya.QComboBox()
        for label, _ in DISPLAY_MODES:
            self.mode.addItem(label)
        self.mode.setCurrentIndex(1)
        grid.addWidget(pya.QLabel('Display'), r, 0); grid.addWidget(self.mode, r, 1, 1, 3); r += 1
        self.reference = pya.QComboBox()
        grid.addWidget(pya.QLabel('Reference terminal'), r, 0); grid.addWidget(self.reference, r, 1)
        self.nbins = pya.QSpinBox(); self.nbins.setRange(4, 64); self.nbins.setValue(12)
        grid.addWidget(pya.QLabel('Colour bins'), r, 2); grid.addWidget(self.nbins, r, 3); r += 1
        self.auto = pya.QCheckBox('Automatic range'); self.auto.setChecked(True)
        self.lock = pya.QCheckBox('Lock range (fixed scale for comparing simulations)')
        grid.addWidget(self.auto, r, 0, 1, 2); grid.addWidget(self.lock, r, 2, 1, 2); r += 1
        self.vmin = pya.QDoubleSpinBox(); self.vmax = pya.QDoubleSpinBox()
        for s in (self.vmin, self.vmax):
            s.setDecimals(6); s.setRange(-1e9, 1e9)
        self.vmax.setValue(1.0)
        grid.addWidget(pya.QLabel('Min'), r, 0); grid.addWidget(self.vmin, r, 1); grid.addWidget(pya.QLabel('Max'), r, 2); grid.addWidget(self.vmax, r, 3); r += 1
        self.arrows = pya.QCheckBox('Sheet-current arrows, pitch'); self.pitch = pya.QDoubleSpinBox()
        self.pitch.setDecimals(3); self.pitch.setRange(0.02, 50.0); self.pitch.setValue(0.5); self.pitch.setSuffix(' µm')
        self.show_vias = pya.QCheckBox('Via cuts coloured by utilisation'); self.show_vias.setChecked(True)
        grid.addWidget(self.arrows, r, 0); grid.addWidget(self.pitch, r, 1); grid.addWidget(self.show_vias, r, 2, 1, 2); r += 1
        self.bar = pya.QLabel(); self.bar.setMinimumHeight(22)
        self.legend = pya.QLabel('No field yet: run Extract (passive: set a physical current I_A > 0 for absolute fields and EM screening).'); self.legend.setWordWrap(True)
        grid.addWidget(self.bar, r, 0, 1, 4); r += 1
        grid.addWidget(self.legend, r, 0, 1, 4); r += 1
        draw = pya.QPushButton('Draw'); draw.clicked = lambda *_: self.draw()
        clear = pya.QPushButton('Clear'); clear.clicked = lambda *_: self.clear()
        grid.addWidget(draw, r, 0); grid.addWidget(clear, r, 1)
        d25 = pya.QPushButton('Open native 2.5D view'); d25.clicked = lambda *_: self.dlg.report(self.open_d25())
        grid.addWidget(d25, r, 2, 1, 2); r += 1
        # inspection
        self.layer = pya.QComboBox()
        self.region = pya.QLineEdit(''); self.region.setPlaceholderText('x0, y0, x1, y1 in µm (or use Region from last ruler)')
        grid.addWidget(pya.QLabel('Inspect layer'), r, 0); grid.addWidget(self.layer, r, 1); grid.addWidget(self.region, r, 2, 1, 2); r += 1
        self.only_layer = pya.QCheckBox('Draw only the inspect layer (otherwise upper metals cover lower ones)')
        self.d25_view_box = pya.QCheckBox('2.5D: only the visible view area'); self.d25_view_box.setChecked(True)
        grid.addWidget(self.only_layer, r, 0, 1, 2); grid.addWidget(self.d25_view_box, r, 2, 1, 2); r += 1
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
        self.clear()
        self.fs, self.em, self.bottlenecks, self.context = fs, em_report, bottlenecks, context or {}
        self.reference.clear()
        for t in (fs.terminals if fs else {}):
            self.reference.addItem(t)
        self.layer.clear()
        if fs:
            for gds in sorted({e['layer'] for e in fs.elements()}):
                c = fs.stack.conductor_by_gds(gds)
                self.layer.addItem(f'{c.name if c else gds} ({gds})')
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
        return t[t.rfind('(') + 1:-1] if '(' in t else None

    def _mode(self):
        return DISPLAY_MODES[qt_int(self.mode, 'currentIndex')][1]

    def _valid(self):
        if self.fs is None or self.state is None:
            return 'NO_FIELD', ['no field drawn']
        return self.state.check(**self.dlg.current_context())

    # ------------------------------------------------------------------ drawing
    def clear(self):
        for m in self.markers:
            m._destroy()
        self.markers = []

    def draw(self):
        self.clear()
        mode = self._mode()
        if mode is None or self.fs is None:
            self.legend.setText('No field yet: run Extract (passive: set a physical current I_A > 0 for absolute fields and EM screening).' if self.fs is None else 'Display off'); return None
        run = self.context or {}
        self.state = fd.OverlayState(self.fs.field_id, run.get('gds_sha256'), run.get('inputs_key'), mode)
        st, why = self._valid()
        if st != 'VALID':
            self.legend.setText(f'STALE overlay refused: {"; ".join(why)}. Run the extraction again.'); return None
        if mode == 'em_utilisation' and (not self.em or not self.em.get('sections')):
            self.legend.setText(f"EM utilisation not applicable: {(self.em or {}).get('status', 'no EM report')} "
                                + '; '.join((self.em or {}).get('diagnostics', [])))
            return None
        ref = qt_str(self.reference, 'currentText') or None
        scale = None
        nb = qt_int(self.nbins, 'value', 12)
        if qt_get(self.lock, 'isChecked', False) and self.locked_scale is not None and self.locked_scale.unit == fd.MODES[mode]['unit']:
            scale = self.locked_scale
        elif not qt_get(self.auto, 'isChecked', True):
            lo, hi = float(qt_get(self.vmin, 'value', 0.0)), float(qt_get(self.vmax, 'value', 1.0))
            scale = fd.ColourScale(lo, hi, fd.MODES[mode]['signed'] and lo < 0 < hi, nb, fd.MODES[mode]['unit'], fixed=True)
        try:
            rec = fd.display_records(self.fs, mode, scale, reference=ref, em_report=self.em, nbins=nb)
        except ValueError as exc:
            self.legend.setText(f'Display refused: {exc}'); return None
        sc = rec['scale']
        if qt_get(self.lock, 'isChecked', False):
            self.locked_scale = fd.ColourScale(sc.vmin, sc.vmax, sc.signed, sc.nbins, sc.unit, fixed=True)
        self.vmin.setValue(sc.vmin); self.vmax.setValue(sc.vmax)
        view = self.dlg.view
        only = self._layer_gds() if qt_get(self.only_layer, 'isChecked', False) else None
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
        if qt_get(self.arrows, 'isChecked', False):
            self._draw_arrows(float(qt_get(self.pitch, 'value', 0.5)))
        self._bar(sc)
        c = rec['counts']
        exc = self.fs.excitation
        op = (f"VDS {exc.get('VDS_v')} V, VGS {exc.get('VGS_v')} V, VBS {exc.get('VBS_v')} V, {exc.get('corner')}, {exc.get('temperature_c')} C"
              if exc.get('kind') == 'operating_point' else
              (f"{exc.get('kind')}: V_AB = {exc.get('V_AB_v')} V" + (f", I_A = {exc.get('I_A_a')} A" if exc.get('I_A_a') else '')))
        self.legend.setText(f"{fd.MODES[mode]['label']}: {sc.vmin:.4g} .. {sc.vmax:.4g} {sc.unit} ({sc.cmap}, {sc.nbins} bins"
                            f"{', FIXED' if sc.fixed else ', automatic'})\n"
                            f"Operating point: {op}   field {self.fs.field_id}\n"
                            + (f"OVER THE PUBLISHED LIMIT (utilisation > 1, magenta fill): {c['clipped_high']} elements; " if mode == 'em_utilisation' else '')
                            + f"Clipped above max: {c['clipped_high']} elements (magenta frame); below min: {c['clipped_low']}; "
                            f"model-constrained/unknown (grey hatched): {c['unresolved'] + c['unknown']}; floating: {c['floating']}\n"
                            f"Representation: {fd.MODES[mode]['raw']}"
                            + ('' if self.fs.physical else '\nNOT A PHYSICAL EXCITATION: 1 V normalisation (absolute currents / EM need V or I).'))
        self.last_display = rec
        return rec

    def _bar(self, sc):
        w, h = 360, 18
        img = pya.QImage(w, h, pya.QImage.Format_RGB32)
        cols = sc.bin_colours()
        for x in range(w):
            c = cols[min(int(x / w * sc.nbins), sc.nbins - 1)] | 0xff000000
            for y in range(h):
                img.setPixel(x, y, c)
        self.bar.setPixmap(pya.QPixmap.fromImage(img))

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

    def _draw_arrows(self, pitch):
        for a in fd.sample_arrows(self.fs, pitch_um=pitch):
            x, y, dx, dy = a['x'], a['y'], a['dx'], a['dy']
            m = pya.Marker(self.dlg.view); m.set(pya.DEdge(x - dx / 2, y - dy / 2, x + dx / 2, y + dy / 2))
            m.color = 0xffffff; m.frame_color = 0x000000; m.line_width = 2
            self.markers.append(m)
            L = math.hypot(dx, dy); ux, uy = dx / L, dy / L; s = 0.3 * L
            tip = (x + dx / 2, y + dy / 2)
            head = pya.DPolygon([pya.DPoint(*tip), pya.DPoint(tip[0] - s * ux + 0.5 * s * uy, tip[1] - s * uy - 0.5 * s * ux),
                                 pya.DPoint(tip[0] - s * ux - 0.5 * s * uy, tip[1] - s * uy + 0.5 * s * ux)])
            h = pya.Marker(self.dlg.view); h.set(head); h.color = 0xffffff; h.frame_color = 0x000000; h.dither_pattern = 0
            self.markers.append(h)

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
    def export_raw(self, path=None):
        if self.fs is None:
            return 'No field'
        path = path or pya.QFileDialog.getSaveFileName(self, 'Export raw fields', 'fields_raw.json', 'JSON (*.json)')
        if path:
            self.fs.export_raw(path)
            return f'Raw element fields and vias written to {path}'
        return None

    def export_em(self, path=None):
        if self.fs is None:
            return 'No field'
        path = path or pya.QFileDialog.getSaveFileName(self, 'Export EM screening', 'em_screening.json', 'JSON (*.json)')
        if path:
            from ..resistance.field_analysis import _clean
            Path(path).write_text(json.dumps(_clean(dict(em_screening=self.em, bottlenecks=self.bottlenecks, field_id=self.fs.field_id,
                                                         layers=self.fs.layer_summary())), indent=1, default=str), encoding='utf8')
            return f'EM screening and bottleneck report written to {path}'
        return None

    def open_d25(self, outdir=None, *, camera_button=None):
        """Analysis layout (temporary, separate file) + official z() script, run in a new view."""
        g = self._guard()
        if g:
            return g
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
                                        title=f"PEoC SA-004 {fd.MODES[mode]['label']} (field {self.fs.field_id})")
        mw = pya.Application.instance().main_window()
        mw.load_layout(str(out / 'field_analysis.gds'), 1)
        try:
            pya.Macro(str(out / 'field_analysis.lyd25')).run()
            d25 = pya.LayoutView.current().open_d25_view()
        except Exception as exc:  # no OpenGL / no d25 plugin: explicit diagnostic, nothing claimed
            return (f'Native 2.5D view could not be opened ({type(exc).__name__}: {exc}). The analysis layout and the z() script are '
                    f'in {out} for manual use (Tools > 2.5d View).')
        self.d25 = d25
        self.d25_mapping = mapping
        return (f"Native 2.5D view opened from {out / 'field_analysis.lyd25'} ({len(mapping['layers'])} binned layers; elevations "
                f"DERIVED planar stack; unresolved elevations: {mapping['unresolved_elevation'] or 'none'}). Display only: not a volumetric solution.")
