"""KLayout dialog for marker-probe extraction (SA-002 passive, SA-003 MOSFET).

Two explicit modes, never mixed:
  * Passive interconnect resistance (bias-independent, 1 V normalisation).
  * MOSFET on-resistance R_DS(on) (bias-dependent): official LVS fingers + PSP at the
    entered operating point, coupled to the extracted metal/via network.
Runs on the layout in the current view (read only), draws an optional potential /
sheet-current overlay with view markers (the layout is not changed) and exports the
machine-readable result.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import math

import pya

from ..profiles.canonical import load_canonical, illustrative_stack
from ..resistance.probe_extraction import extract_probe_resistance, ProbeSpec, to_json
from ..resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding, SUPPORTED_CORNERS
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
        self.setWindowTitle('Probe resistance extraction: passive (SA-002) / MOSFET R_DS(on) (SA-003)')
        self._mos_cache = None
        form = pya.QFormLayout()
        self.source = pya.QLabel(self._source_text())
        form.addRow('Layout', self.source)
        self.mode = pya.QComboBox()
        self.mode.addItem('Passive interconnect resistance (bias-independent)')
        self.mode.addItem('MOSFET on-resistance R_DS(on) (bias-dependent, PSP)')
        self.mode.currentIndexChanged = lambda *_: self._mode_changed()
        form.addRow('Mode', self.mode)
        self.tech = pya.QComboBox()
        for label, _ in TECHNOLOGIES:
            self.tech.addItem(label)
        self.tech.currentIndexChanged = lambda *_: self._fill_layers()
        form.addRow('Technology', self.tech)
        self.marker_a = pya.QLineEdit('9000/0'); self.marker_b = pya.QLineEdit('9001/0')
        self.layer_a = pya.QComboBox(); self.layer_b = pya.QComboBox()
        self.label_a = pya.QLabel('Probe A marker (V = 1 V)'); self.label_b = pya.QLabel('Probe B marker (V = 0 V)')
        form.addRow(self.label_a, self.marker_a); form.addRow('  conductor', self.layer_a)
        form.addRow(self.label_b, self.marker_b); form.addRow('  conductor', self.layer_b)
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
        # ---- MOSFET mode controls
        self.mos_box = pya.QGroupBox('MOSFET operating point (official LVS devices + PSP; G/B are ideal bias nodes)')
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
        self.temp = spin(-60.0, 200.0, 27.0, 1, ' C')
        mf.addRow('V_DS (external)', self.vds); mf.addRow('V_GS (external)', self.vgs); mf.addRow('V_BS (external)', self.vbs)
        mf.addRow('Temperature', self.temp)
        self.corner = pya.QComboBox()
        for c in SUPPORTED_CORNERS:
            self.corner.addItem(c)
        mf.addRow('Process corner', self.corner)
        self.segments = pya.QSpinBox(); self.segments.setRange(1, 16); self.segments.setValue(4)
        mf.addRow('Width segments per finger', self.segments)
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
        box.addLayout(form); box.addWidget(self.mos_box); box.addLayout(buttons); box.addWidget(self.output)
        self._fill_layers()
        self._mode_changed()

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

    def set_mos_inputs(self, *, gate=None, body=None, vds=None, vgs=None, vbs=None, temperature=None, corner=None, segments=None):
        """gate/body: (mode index, text). Programmatic set-up for the demonstration script."""
        self.mode.setCurrentIndex(1); self._mode_changed()
        if gate: self.gate_mode.setCurrentIndex(gate[0]); self.gate_ref.setText(gate[1])
        if body: self.body_mode.setCurrentIndex(body[0]); self.body_ref.setText(body[1])
        for w, v in ((self.vds, vds), (self.vgs, vgs), (self.vbs, vbs), (self.temp, temperature)):
            if v is not None: w.setValue(v)
        if corner: self.corner.setCurrentIndex(list(SUPPORTED_CORNERS).index(corner))
        if segments: self.segments.setValue(segments)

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
                         width_segments=int(qt_get(self.segments, 'value', 4)))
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
        return self.mos_summary(x.prepared, point)

    def mos_summary(self, prep, r):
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
    def run(self):
        if self._mos():
            try:
                self.output.setPlainText(self.run_mos())
                self.draw_overlay()
            except Exception as exc:
                self.output.setPlainText(f'ERROR: {type(exc).__name__}: {exc}')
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
            name = 'mos_on_resistance.json' if self._mos() else 'probe_resistance.json'
            path = pya.QFileDialog.getSaveFileName(self, 'Export result', name, 'JSON (*.json)')
        if path:
            to_json(self.extraction, path)
        return path

    def clear_mos_cache(self):
        self._mos_cache = None


def show_dialog():
    mw = pya.Application.instance().main_window()
    dialog = ProbeResistanceDialog(mw, pya.LayoutView.current())
    dialog.show()
    return dialog
