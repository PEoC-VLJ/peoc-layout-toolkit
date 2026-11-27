"""Interactive single-sheet resistive DC tool (manual run; not on auto-watcher)."""
from pathlib import Path
import math

from klayout.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QPlainTextEdit, QLineEdit, QSpinBox,
    QGraphicsScene, QGraphicsView, QFormLayout, QGroupBox, QCheckBox, QScrollArea)
from klayout.QtGui import QColor, QPen, QBrush

from peoc_toolkit_resistance import rasterize_klayout, solve_sheet, save_results
from peoc_toolkit_physics import GF180_M1,equivalent_bulk_rho,calibration_metadata
from peoc_toolkit_qtcompat import qt_get, qt_str, qt_int, qt_float, qt_bool


def _qt_val(widget, attr_name, default=''):
    if widget is None or not hasattr(widget, attr_name):
        return default
    val = getattr(widget, attr_name)
    if callable(val):
        try:
            return val()
        except TypeError:
            return val
    return val


def _gradient_color(frac):
    """Perceptually ordered but simple blue-cyan-yellow current map."""
    f = max(0., min(1., frac))
    stops = [(17, 57, 112), (40, 140, 191), (78, 205, 148), (251, 203, 80), (215, 75, 65)]
    k = min(3, int(f*4))
    a = f*4 - k
    return QColor(*[int(stops[k][i]*(1-a) + stops[k+1][i]*a) for i in range(3)])


class ResistanceUI:
    def __init__(self, parent, controller):
        self.host = controller
        self.tab = QScrollArea(parent)
        self.tab.setWidgetResizable(True)
        self.content = QWidget(self.tab)
        self.tab.setWidget(self.content)
        self.result = None
        self.report_path = None
        box = QVBoxLayout(self.content)
        self.intro = QLabel(self.tab)
        self.intro.setWordWrap(True)
        box.addWidget(self.intro)

        config = QGroupBox(self.tab)
        self.config = config
        form = QFormLayout(config)
        self.layer_label = QLabel(config)
        self.layer = QComboBox(config)
        self.layer.setMinimumWidth(170)
        form.addRow(self.layer_label, self.layer)
        self.use_pdk_sheet = QCheckBox('GF180 nominal Metal1 Rsq = 90 mΩ/sq (PDK)', config)
        form.addRow(self.use_pdk_sheet)
        self.rho_label = QLabel(config)
        self.rho = QLineEdit('2.65e-8', config)
        self.rho.setToolTip('Input in ohm meters. Example aluminum bulk ~2.65e-8 Ω·m (approximate at room temperature).')
        form.addRow(self.rho_label, self.rho)
        self.thickness_label = QLabel(config)
        self.thickness = QLineEdit('0.54', config)
        form.addRow(self.thickness_label, self.thickness)
        self.mesh_label = QLabel(config)
        self.resolution = QSpinBox(config)
        self.resolution.setRange(16, 64)
        self.resolution.setValue(36)
        form.addRow(self.mesh_label, self.resolution)
        # Use two independent form rows: a combined layout could pop over the
        # top-left corner in narrow KLayout dock widgets (reported in v0.1.6).
        self.anode_label = QLabel(config)
        self.anode = QComboBox(config)
        self.cathode_label = QLabel(config)
        self.cathode = QComboBox(config)
        for combo in (self.anode,self.cathode):
            for term in ('left','right','bottom','top'):
                combo.addItem(term)
        self.cathode.setCurrentIndex(1)
        form.addRow(self.anode_label, self.anode)
        form.addRow(self.cathode_label, self.cathode)
        box.addWidget(config)
        actions = QHBoxLayout()
        self.refresh_button = QPushButton(self.tab)
        self.solve_button = QPushButton(self.tab)
        self.export_button = QPushButton(self.tab)
        actions.addWidget(self.refresh_button)
        actions.addWidget(self.solve_button)
        actions.addWidget(self.export_button)
        box.addLayout(actions)
        self.note = QLabel(self.tab)
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        self.summary = QPlainTextEdit(self.tab)
        self.summary.setReadOnly(True)
        self.summary.setMaximumHeight(120)
        box.addWidget(self.summary)
        self.preview_label = QLabel(self.tab)
        box.addWidget(self.preview_label)
        self.scene = QGraphicsScene(self.tab)
        self.preview = QGraphicsView(self.scene, self.tab)
        self.preview.setMinimumHeight(195)
        box.addWidget(self.preview)
        self.legend = QLabel(self.tab)
        self.legend.setWordWrap(True)
        box.addWidget(self.legend)

        self.refresh_button.clicked = lambda checked: self.refresh_layers()
        self.solve_button.clicked = lambda checked: self.run()
        self.export_button.clicked = lambda checked: self.export()
        self.layer.currentIndexChanged = lambda idx: self.prefill_from_profile()
        self.refresh_layers()

    def t(self, key, **kwargs):
        return self.host.t(key, **kwargs)

    def retranslate(self):
        t = self.t
        self.intro.setText(t('r_intro'))
        self.config.setTitle(t('r_parameters'))
        self.layer_label.setText(t('r_layer'))
        self.rho_label.setText(t('r_rho'))
        lbl={
         'en':'Use GF180 Metal1 nominal Rsq = 90 mΩ/sq (published PDK)',
         'es':'Usar GF180 Metal1 Rsq nominal = 90 mΩ/sq (PDK público)',
         'nl':'Gebruik GF180 Metal1 nominale Rsq = 90 mΩ/sq (PDK)'}
        self.use_pdk_sheet.setText(lbl.get(self.host.lang,lbl['en']))
        self.thickness_label.setText(t('r_thickness'))
        self.mesh_label.setText(t('r_mesh'))
        self.anode_label.setText(t('r_source'))
        self.cathode_label.setText(t('r_sink'))
        self.refresh_button.setText(t('r_refresh'))
        self.solve_button.setText(t('r_run'))
        self.export_button.setText(t('r_export'))
        self.note.setText(t('r_limit'))
        self.preview_label.setText(t('r_preview'))
        self.legend.setText(t('r_legend'))
        if self.result is None:
            self.summary.setPlainText(t('r_waiting'))

    def refresh_layers(self):
        current = str(_qt_val(self.layer, 'currentText', '') or '')
        self.layer.clear()
        ctx = self.host.active_context()
        if ctx:
            from peoc_toolkit_core import discover_layers
            found = discover_layers(*ctx)
            try:
                profile = self.host.selected_profile()
                valid = [k for k in found if profile['layers'].get(k,{}).get('kind') == 'metal']
            except Exception:
                valid = []
            # Deliberately allow other layers if user intentionally overrides the metal selection.
            for key in valid:
                self.layer.addItem(key + ' · ' + found[key])
            if current:
                count = int(_qt_val(self.layer, 'count', 0) or 0)
                for i in range(count):
                    item_txt = self.layer.itemText(i) if callable(getattr(self.layer, 'itemText', None)) else getattr(self.layer, 'itemText', '')
                    if str(item_txt) == current:
                        self.layer.setCurrentIndex(i)
                        break
        self.prefill_from_profile()

    def prefill_from_profile(self):
        text = str(_qt_val(self.layer, 'currentText', '') or '')
        if not text:
            self.use_pdk_sheet.setEnabled(False)
            self.use_pdk_sheet.setChecked(False)
            return
        key = text.split(' · ')[0].strip()
        try:
            profile=self.host.selected_profile()
            cfg = profile['layers'][key]
            can_calibrate = 'gf180' in str(profile.get('technology','')).lower() and key == '34/0'
            self.use_pdk_sheet.setEnabled(can_calibrate)
            self.use_pdk_sheet.setChecked(can_calibrate)
        except Exception:
            return
        thick = cfg.get('height_um')
        if thick and float(thick) > 0:
            self.thickness.setText(str(thick))
        rho = cfg.get('resistivity_ohm_m')
        if rho:
            self.rho.setText(str(rho))
        else:
            # Explicit, editable bulk Al assumption (not PDK-calibrated).
            self.rho.setText('2.65e-8')

    def run(self):
        try:
            ctx = self.host.active_context()
            if ctx is None:
                raise ValueError(self.t('no_cell'))
            layer_txt = qt_str(self.layer, 'currentText')
            layer = layer_txt.split(' · ')[0].strip()
            if not layer:
                raise ValueError(self.t('r_no_layer'))
            import klayout.db as db
            target_c = qt_int(self.resolution, 'value', 50)
            grid = rasterize_klayout(db, *ctx, layer_id=layer,
                                    target_cells=target_c)
            thickness = qt_float(self.thickness, 'text', 0.5)
            pdk_mode = qt_bool(self.use_pdk_sheet, 'checked')
            rho = equivalent_bulk_rho(.09, thickness) if pdk_mode else qt_float(self.rho, 'text', 1.68e-8)
            anode_txt = qt_str(self.anode, 'currentText')
            cathode_txt = qt_str(self.cathode, 'currentText')
            self.result = solve_sheet(grid, rho,
                thickness,
                anode_txt, cathode_txt)
            self.result['layer_id'] = layer
            self.result['technology_profile'] = self.host.profile_manager.key
            self.result['calibration'] = calibration_metadata(
                'GF180MCU' if pdk_mode else 'unverified',
                'GF180_spec' if pdk_mode else 'user', thickness)
            self.result['calibration']['sheet_solver_temperature_assumption'] = '20 C; no thermal coupling' 
            self.report_path = None
            self.update_summary()
            self.draw_map()
        except Exception as exc:
            self.result = None
            self.scene.clear()
            message=self.t('r_error', error=exc)
            if 'Open circuit' in str(exc):
                tips={'en':'Separate Source/Drain metal pads cannot be connected through semiconductor by the sheet-only solver. For a GF180 MOS PCell, open MOSFET R_ON + J.',
                      'es':'El solver de una sola lámina no conecta Source y Drain a través del semiconductor. Abre MOSFET R_ON + J para un PCell GF180.',
                      'nl':'De enkelvoudige plaatoplosser verbindt Source en Drain niet via het halfgeleidermateriaal. Open MOSFET R_ON + J voor GF180.'}
                message+='\n\n'+tips.get(self.host.lang,tips['en'])
            self.summary.setPlainText(message)

    def update_summary(self):
        if self.result is None:
            self.summary.setPlainText(self.t('r_waiting'))
            return
        r=self.result
        self.summary.setPlainText(self.t('r_result', ohms=r['resistance_ohm'],
            rs=r['sheet_resistance_ohm_per_square'],
            current=r['total_current_A'], power=r['power_W'],
            nodes=r['nodes'], iterations=r['iterations']))

    def draw_map(self):
        self.scene.clear()
        if self.result is None:
            return
        data = self.result['current_density_A_per_m2']
        mask = self.result['mask']
        if not data:
            return
        top = max(data.values()) or 1.
        ny = len(mask)
        s = 8.0
        for (x,y), val in data.items():
            col = _gradient_color(val / top)
            self.scene.addRect(x*s, (ny-y-1)*s, s, s, QPen(col), QBrush(col))
        self.scene.setSceneRect(0, 0, len(mask[0])*s, ny*s)
        try:
            self.preview.fitInView(self.scene.sceneRect(), 1)
        except Exception:
            pass
        self.legend.setText(self.t('r_legend') + '    Jmax = {:.3e} A/m²'.format(top))

    def export(self):
        if self.result is None:
            self.summary.setPlainText(self.t('r_waiting'))
            return
        try:
            paths = save_results(self.result, self.host.STATE_DIR / 'reports')
            self.report_path = paths
            self.update_summary()
            self.summary.appendPlainText(self.t('r_exported', path=str(paths[0])))
        except Exception as exc:
            message=self.t('r_error', error=exc)
            if 'Open circuit' in str(exc):
                tips={'en':'Separate Source/Drain metal pads cannot be connected through semiconductor by the sheet-only solver. For a GF180 MOS PCell, open MOSFET R_ON + J.',
                      'es':'El solver de una sola lámina no conecta Source y Drain a través del semiconductor. Abre MOSFET R_ON + J para un PCell GF180.',
                      'nl':'De enkelvoudige plaatoplosser verbindt Source en Drain niet via het halfgeleidermateriaal. Open MOSFET R_ON + J voor GF180.'}
                message+='\n\n'+tips.get(self.host.lang,tips['en'])
            self.summary.setPlainText(message)
