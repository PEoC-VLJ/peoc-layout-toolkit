"""KLayout dialog for marker-probe passive resistance extraction (SA-002).

Runs on the layout in the current view (read only), shows R_eff and the terminal
current, draws an optional potential / sheet-current overlay with view markers
(the layout is not changed) and exports the machine-readable result.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import math

import pya

from ..profiles.canonical import load_canonical, illustrative_stack
from ..resistance.probe_extraction import extract_probe_resistance, ProbeSpec, to_json
from .qtcompat import qt_get, qt_int, qt_str

TECHNOLOGIES = [
    ('IHP SG13G2 - spec Rev. 1.2, target (nominal)', 'sg13g2:target'),
    ('IHP SG13G2 - spec Rev. 1.2, min bound', 'sg13g2:min'),
    ('IHP SG13G2 - spec Rev. 1.2, max bound', 'sg13g2:max'),
    ('GF180MCU - ILLUSTRATIVE values (workflow test only)', 'gf180:illustrative'),
]


def gf180_illustrative():
    """No verified GF180 specification table is available in this project. The
    Metal1 sheet value is derived from the unverified legacy profile
    (3.5e-8 ohm m / 0.57 um) and is illustrative only."""
    return illustrative_stack('gf180mcu_illustrative', {'Metal1': ('34/0', 3.5e-8 / 0.57e-6)}, {},
                              semiconductor={'COMP': '22/0', 'Poly2': '30/0'}, semiconductor_cuts={'Contact': '33/0'},
                              note='GF180 Metal1 only; value from the unverified legacy profile, no spec table')


def make_stack(key):
    family, value_set = key.split(':')
    return load_canonical(value_set=value_set) if family == 'sg13g2' else gf180_illustrative()


def _colour(t):
    """t in [0,1] -> blue..red (int RGB)."""
    t = min(max(t, 0.0), 1.0)
    r = int(255 * min(1.0, 2 * t)); b = int(255 * min(1.0, 2 * (1 - t))); g = int(255 * (1 - abs(2 * t - 1)) * 0.85)
    return (r << 16) | (g << 8) | b


class ProbeResistanceDialog(pya.QDialog):
    def __init__(self, parent=None, view=None):
        super().__init__(parent)
        self.view = view or pya.LayoutView.current()
        self.extraction = None
        self.markers = []
        self.setWindowTitle('Probe-to-probe resistance (SA-002)')
        form = pya.QFormLayout()
        self.source = pya.QLabel(self._source_text())
        form.addRow('Layout', self.source)
        self.tech = pya.QComboBox()
        for label, _ in TECHNOLOGIES:
            self.tech.addItem(label)
        self.tech.currentIndexChanged = lambda *_: self._fill_layers()
        form.addRow('Technology', self.tech)
        self.marker_a = pya.QLineEdit('9000/0'); self.marker_b = pya.QLineEdit('9001/0')
        self.layer_a = pya.QComboBox(); self.layer_b = pya.QComboBox()
        form.addRow('Probe A marker (V = 1 V)', self.marker_a); form.addRow('Probe A conductor', self.layer_a)
        form.addRow('Probe B marker (V = 0 V)', self.marker_b); form.addRow('Probe B conductor', self.layer_b)
        self.mesh = pya.QDoubleSpinBox(); self.mesh.setDecimals(3); self.mesh.setRange(0.005, 10.0); self.mesh.setValue(0.2)
        self.mesh.setSuffix(' um'); form.addRow('Mesh size', self.mesh)
        self.solver = pya.QComboBox(); self.solver.addItem('direct (sparse LU)'); self.solver.addItem('pcg (Jacobi CG)')
        form.addRow('Solver', self.solver)
        self.common = pya.QCheckBox('Allow one probe to join several islands (intentional common terminal)')
        form.addRow('', self.common)
        self.current = pya.QDoubleSpinBox(); self.current.setDecimals(3); self.current.setRange(0.0, 1e4); self.current.setValue(0.0)
        self.current.setSuffix(' mA'); form.addRow('Physical excitation I_A (0 = none)', self.current)
        self.overlay = pya.QComboBox()
        for item in ('none', 'potential', 'sheet current |K|'):
            self.overlay.addItem(item)
        self.overlay.setCurrentIndex(1)
        form.addRow('Overlay', self.overlay)
        self.output = pya.QPlainTextEdit(); self.output.setReadOnly(True); self.output.setMinimumHeight(260)
        self.output.setMinimumWidth(560)
        run = pya.QPushButton('Extract'); run.clicked = self.run
        export = pya.QPushButton('Export JSON...'); export.clicked = self.export
        clear = pya.QPushButton('Clear overlay'); clear.clicked = self.clear_overlay
        close = pya.QPushButton('Close'); close.clicked = self.close
        buttons = pya.QHBoxLayout()
        for b in (run, export, clear, close):
            buttons.addWidget(b)
        box = pya.QVBoxLayout(self)
        box.addLayout(form); box.addLayout(buttons); box.addWidget(self.output)
        self._fill_layers()

    # -------------------------------------------------------------- helpers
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

    def _fill_layers(self):
        stack = make_stack(TECHNOLOGIES[qt_int(self.tech, 'currentIndex')][1])
        for combo in (self.layer_a, self.layer_b):
            combo.clear(); combo.addItem('auto (only if unambiguous)')
            for name, c in stack.conductors.items():
                combo.addItem(f'{name} ({c.gds})')
        self._stack = stack

    def _layer(self, combo):
        i = qt_int(combo, 'currentIndex')
        return None if i == 0 else list(self._stack.conductors)[i - 1]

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

    # -------------------------------------------------------------- actions
    def run(self):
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
            self.output.setPlainText(self.summary(self.extraction))
            self.draw_overlay()
        except Exception as exc:  # show, do not crash the GUI
            self.output.setPlainText(f'ERROR: {type(exc).__name__}: {exc}')

    def summary(self, r):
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
        for m in self.markers:
            m._destroy()
        self.markers = []

    def draw_overlay(self):
        self.clear_overlay()
        mode = qt_int(self.overlay, 'currentIndex')
        if mode == 0 or not self.extraction or 'fields' not in self.extraction:
            return
        blocks = self.extraction['fields'].get('blocks', [])
        if mode == 2:
            kmax = max((float((b['sheet_current_a_per_um'] ** 2).sum(axis=1).max()) ** 0.5 for b in blocks), default=0.0) or 1.0
        vmax = max((float(b['potential_v'].max()) for b in blocks), default=1.0) or 1.0
        for b in blocks:
            xy, tri = b['nodes_um'], b['triangles']
            if mode == 1:
                value = b['potential_v'][tri].mean(axis=1) / vmax
            else:
                k = b['sheet_current_a_per_um']; value = (k[:, 0] ** 2 + k[:, 1] ** 2) ** 0.5 / kmax
            for t, v in zip(tri, value):
                m = pya.Marker(self.view)
                m.set(pya.DPolygon([pya.DPoint(*xy[i]) for i in t]))
                c = _colour(float(v))
                m.color = c; m.frame_color = c; m.dither_pattern = 0; m.line_width = 0
                self.markers.append(m)

    def export(self, path=None):
        if not self.extraction:
            return None
        if not path:
            path = pya.QFileDialog.getSaveFileName(self, 'Export result', 'probe_resistance.json', 'JSON (*.json)')
        if path:
            to_json(self.extraction, path)
        return path


def show_dialog():
    mw = pya.Application.instance().main_window()
    dialog = ProbeResistanceDialog(mw, pya.LayoutView.current())
    dialog.show()
    return dialog
