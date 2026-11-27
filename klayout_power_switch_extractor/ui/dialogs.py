"""Qt dialog and docking panel wrappers with headless fallbacks."""
from __future__ import annotations
import logging
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional, Union

from klayout_power_switch_extractor.core.models import ExtractionPipelineResult
from klayout_power_switch_extractor.ui.port_workflow import CapturedPortWorkflow
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.geometry.tech_generator import (
    AutoStackGenerator,
    TechnologyLayerExtractor,
    TechnologyStack,
    XSectionGenerator,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore
from klayout_power_switch_extractor.resistance.pipeline import PowerSwitchPipeline
from klayout_power_switch_extractor.ui.qtcompat import (
    qt_bool,
    qt_float,
    qt_get,
    qt_int,
    qt_item_text,
    qt_str,
)

logger = logging.getLogger(__name__)

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore


def is_gui_available() -> bool:
    """Check if KLayout GUI / Qt bindings are available in the current runtime environment."""
    if pya is None or not hasattr(pya, "QDialog") or not hasattr(pya, "Application"):
        return False
    try:
        app = pya.Application.instance()
        return app is not None and getattr(app, "main_window", None) is not None
    except Exception:
        return False


class PowerSwitchExtractionDialog(CapturedPortWorkflow):
    """Dockable or modal inspector dialog for parameter selection and RON extraction."""

    def __init__(
        self,
        parent: Optional[Any] = None,
        layout_input: Optional[Union[Path, str, LayoutLoader, Any]] = None,
        profile_store: Optional[ProfileStore] = None,
    ):
        self.parent = parent
        self.profile_store = profile_store or ProfileStore(
            directory=Path(__file__).resolve().parents[1] / "profiles" / "data"
        )
        self.pipeline = PowerSwitchPipeline(profile_store_dir=self.profile_store.directory)

        # Internal state
        self.layout_loader: Optional[LayoutLoader] = None
        self._cell_name: Optional[str] = None
        self._profile_key: str = "ihp_sg13g2_reference_v0204"
        self._vgs: float = 1.35
        self._vds: float = 0.10
        self._temp_c: float = 20.0
        self._benchmark_enabled: bool = True
        self._normalize_benchmark_by_width: bool = True
        self._relative_tolerance: float = 0.05
        self.last_result: Optional[ExtractionPipelineResult] = None
        self._terminal_ports: Dict[str, Any] = {}
        self._terminal_audits: Dict[str, Dict[str, Any]] = {}
        self._allow_legacy = False
        self._init_port_workflow()

        # Resolve default benchmark path
        default_mdm = (
            Path(__file__).resolve().parents[2]
            / "Testing"
            / "PEoC_IHP_S542_RON_Benchmark"
            / "sample_excerpt.mdm"
        )
        self._benchmark_path: Optional[Path] = default_mdm if default_mdm.is_file() else None
        self._benchmark_enabled = self._benchmark_path is not None

        # GUI handles
        self.is_headless = not is_gui_available()
        self.dialog: Optional[Any] = None
        self.cell_combo: Optional[Any] = None
        self.profile_combo: Optional[Any] = None
        self.vgs_input: Optional[Any] = None
        self.vgs_slider: Optional[Any] = None
        self.terminal_label: Optional[Any] = None
        self.chk_legacy: Optional[Any] = None
        self.vds_input: Optional[Any] = None
        self.temp_input: Optional[Any] = None
        self.chk_benchmark: Optional[Any] = None
        self.chk_norm_width: Optional[Any] = None
        self.mdm_path_input: Optional[Any] = None
        self.btn_solve: Optional[Any] = None
        self.btn_report: Optional[Any] = None
        self.btn_mesh_solve: Optional[Any] = None
        self.btn_em_analysis: Optional[Any] = None
        self.btn_thermal_solve: Optional[Any] = None
        self.lbl_status: Optional[Any] = None
        self.results_edit: Optional[Any] = None

        # Advanced physical analysis state
        self.mesh_result: Optional[Any] = None
        self.last_em_report: Optional[Any] = None
        self.last_thermal_result: Optional[Any] = None
        self._last_mesh: Optional[Any] = None
        self._last_src_nodes: Optional[List[int]] = None
        self._last_drn_nodes: Optional[List[int]] = None

        # Set layout if provided or detect from active view
        if layout_input is not None:
            self.set_layout(layout_input)
        else:
            active_loader = LayoutLoader.from_active_view()
            if active_loader:
                self.set_layout(active_loader)

        # Initialize GUI widgets if running in KLayout GUI
        if not self.is_headless:
            self._init_gui()

    def _init_gui(self) -> None:
        """Create Qt dialog controls and bind event handlers."""
        self.dialog = pya.QDialog(self.parent)
        self.dialog.setWindowTitle("Power Switch Extractor - RON & Parasitic Analysis")
        self.dialog.resize(1120, 680)
        # The left form scrolls independently. The previews on the right never
        # affect the minimum width of the dialog's controls.
        outer_layout = pya.QVBoxLayout(self.dialog)
        splitter = pya.QSplitter(pya.Qt.Horizontal, self.dialog)
        outer_layout.addWidget(splitter)
        form_scroll = pya.QScrollArea(splitter)
        form_scroll.setWidgetResizable(True)
        form_widget = pya.QWidget(form_scroll)
        main_layout = pya.QVBoxLayout(form_widget)
        form_scroll.setWidget(form_widget)
        splitter.addWidget(form_scroll)
        right_panel = pya.QWidget(splitter)
        right_layout = pya.QVBoxLayout(right_panel)
        right_layout.addWidget(pya.QLabel('Captured terminal footprints (layout XY, not current maps)', right_panel))
        for terminal, name in (('D', 'Drain (D)'), ('S', 'Source (S)')):
            group = pya.QGroupBox(name, right_panel)
            vbox = pya.QVBoxLayout(group)
            try:
                scene = pya.QGraphicsScene(group)
                view = pya.QGraphicsView(scene, group)
                view.setMinimumHeight(175)
                vbox.addWidget(view)
                self._port_views[terminal] = view
                self._port_scenes[terminal] = scene
                scene.addText('Capture %s polygon(s) from KLayout' % name)
            except (AttributeError, TypeError):
                vbox.addWidget(pya.QLabel('Qt graphics preview is unavailable on this build.', group))
            right_layout.addWidget(group)
        right_layout.addWidget(pya.QLabel('Shape snapshots only. No semiconductor conduction is inferred.', right_panel))
        splitter.addWidget(right_panel)
        try:
            splitter.setSizes([700, 440])
        except (AttributeError, TypeError):
            pass

        # 1. Target Cell Selection Group
        grp_cell = pya.QGroupBox("Target Layout & Switch Cell", self.dialog)
        grid_cell = pya.QGridLayout(grp_cell)
        grid_cell.setContentsMargins(12, 12, 12, 12)
        grid_cell.setHorizontalSpacing(10)
        grid_cell.setVerticalSpacing(8)

        lbl_cell = pya.QLabel("Switch Cell:", grp_cell)
        lbl_cell.setAlignment(pya.Qt.AlignLeft | pya.Qt.AlignVCenter)
        grid_cell.addWidget(lbl_cell, 0, 0)

        self.cell_combo = pya.QComboBox(grp_cell)
        self.cell_combo.setMinimumWidth(260)
        self._populate_cell_combo()
        grid_cell.addWidget(self.cell_combo, 0, 1)

        btn_refresh = pya.QPushButton("Refresh Cells", grp_cell)
        btn_refresh.setFixedWidth(110)
        self._connect_clicked(btn_refresh, self.refresh_cells)
        grid_cell.addWidget(btn_refresh, 0, 2)

        grid_cell.setColumnStretch(0, 0)
        grid_cell.setColumnStretch(1, 1)
        grid_cell.setColumnStretch(2, 0)
        main_layout.addWidget(grp_cell)

        # 2. Technology Profile Selection Group
        grp_tech = pya.QGroupBox("PDK Technology Profile", self.dialog)
        layout_tech = pya.QFormLayout(grp_tech)

        self.profile_combo = pya.QComboBox(grp_tech)
        self.profile_combo.setMinimumWidth(260)
        self._populate_profile_combo()
        layout_tech.addRow("PDK Profile:", self.profile_combo)

        self.btn_tech_gen = pya.QPushButton("Tech Stack Generator (XSection & 2.5D)...", grp_tech)
        self.btn_tech_gen.setToolTip("Open Universal Technology Stack Generator to emit XSection .xs recipes and 2.5D scripts")
        self._connect_clicked(self.btn_tech_gen, self.open_tech_generator)
        layout_tech.addRow("", self.btn_tech_gen)
        main_layout.addWidget(grp_tech)

        # Geometric port capture from KLayout's existing Shift-selection. This
        # describes a *port region*, not a scalar R for a metal polygon.
        grp_ports = pya.QGroupBox("External D/S electrodes — Select in KLayout", self.dialog)
        port_layout = pya.QVBoxLayout(grp_ports)
        self.terminal_label = pya.QLabel(
            "Capture selected D and S metal polygons separately. Port-to-port extraction "
            "requires a connected, validated network.", grp_ports)
        self.terminal_label.setWordWrap(True)
        port_layout.addWidget(self.terminal_label)
        port_actions = pya.QHBoxLayout()
        for terminal, title in (("D", "Capture Drain (D)"), ("S", "Capture Source (S)")):
            button = pya.QPushButton(title, grp_ports)
            self._connect_clicked(button, lambda t=terminal: self.capture_terminal(t))
            port_actions.addWidget(button)
        port_layout.addLayout(port_actions)
        btn_net = pya.QPushButton('Check selected D/S metal nets', grp_ports)
        self._connect_clicked(btn_net, self._on_check_metal_nets_clicked)
        port_layout.addWidget(btn_net)
        self.contact_mode_combo = pya.QComboBox(grp_ports)
        self.contact_mode_combo.addItems(['Full-Plane Electrode (ideal clamp of entire selection)', 'Local Contact Footprints (distributed metal)'])
        contact_handler = lambda *args: self.set_contact_mode('local' if int(qt_get(self.contact_mode_combo, 'currentIndex', 0))==1 else 'full_plane')
        try:
            self.contact_mode_combo.currentIndexChanged.connect(contact_handler)
        except (AttributeError, TypeError):
            self.contact_mode_combo.currentIndexChanged = contact_handler
        port_layout.addWidget(self.contact_mode_combo)
        port_layout.addWidget(pya.QLabel('Draw a ruler: opposite rectangle corners (both X and Y must differ), or 3+ polygon vertices. Choose its ID or select exactly one ruler. GDS unchanged.', grp_ports))
        self.contact_ruler_combo=pya.QComboBox(grp_ports)
        self.contact_ruler_combo.addItem('Exactly one selected ruler')
        self._ruler_choice_ids=[None]
        port_layout.addWidget(self.contact_ruler_combo)
        refresh=pya.QPushButton('Refresh ruler IDs from captured view',grp_ports)
        self._connect_clicked(refresh,self.refresh_contact_rulers)
        port_layout.addWidget(refresh)
        for terminal in ('D', 'S'):
            button=pya.QPushButton('Append '+terminal+' contact from chosen ruler',grp_ports)
            self._connect_clicked(button,lambda t=terminal:self._on_contact_annotation(t))
            port_layout.addWidget(button)
            clear=pya.QPushButton('Clear '+terminal+' contacts',grp_ports)
            self._connect_clicked(clear,lambda t=terminal:self.set_contact_footprints(t,()))
            port_layout.addWidget(clear)
        self.mesh_size_input = pya.QLineEdit(str(self._passive_mesh_size_um), grp_ports)
        port_layout.addWidget(pya.QLabel('Passive mesh target [um]; refine to resolve each contact footprint', grp_ports))
        port_layout.addWidget(self.mesh_size_input)
        port_layout.addWidget(pya.QLabel('Passive solve uses VDS and explicit sheet/cut parameters. VGS and temperature correction are not simulated.', grp_ports))
        self.chk_legacy = pya.QCheckBox(
            "Allow legacy finger estimate (NOT port-to-port R_ON)", grp_ports)
        self.chk_legacy.setChecked(False)
        port_layout.addWidget(self.chk_legacy)
        main_layout.addWidget(grp_ports)

        # 3. Bias & Operating Conditions Group
        grp_bias = pya.QGroupBox("Operating Bias & Temperature", self.dialog)
        layout_bias = pya.QFormLayout(grp_bias)

        self.vgs_input = pya.QLineEdit(str(self._vgs), grp_bias)
        self.vgs_input.setToolTip("Gate-Source bias in Volts (e.g. 1.35)")
        layout_bias.addRow("VGS [V]:", self.vgs_input)
        self.vgs_slider = pya.QSlider(pya.Qt.Horizontal, grp_bias)
        self.vgs_slider.setRange(-330, 330)  # signed -3.30 .. +3.30 V; PDK dependent
        self.vgs_slider.setValue(round(self._vgs * 100))
        try:
            self.vgs_input.editingFinished.connect(self._sync_slider_from_text)
        except (AttributeError, TypeError):
            pass
        self.vgs_slider.setToolTip(
            "Gate-to-Source bias (signed). Positive for NMOS; negative for PMOS. "
            "This changes the input bias, not the model fidelity. Use Solve to recompute.")
        try:
            self.vgs_slider.valueChanged.connect(self._on_gate_bias_changed)
        except (AttributeError, TypeError):
            self.vgs_slider.valueChanged = self._on_gate_bias_changed
        layout_bias.addRow("VGS slider (±3.3 V):", self.vgs_slider)

        self.vds_input = pya.QLineEdit(str(self._vds), grp_bias)
        self.vds_input.setToolTip("Drain-Source bias in Volts (e.g. 0.10)")
        layout_bias.addRow("VDS [V]:", self.vds_input)

        self.temp_input = pya.QLineEdit(str(self._temp_c), grp_bias)
        self.temp_input.setToolTip("Device operating temperature in °C (e.g. 20.0)")
        layout_bias.addRow("Temperature [°C]:", self.temp_input)
        main_layout.addWidget(grp_bias)

        # 4. IC-CAP Benchmark Comparison Group
        grp_bench = pya.QGroupBox("Benchmark Validation", self.dialog)
        layout_bench = pya.QFormLayout(grp_bench)

        self.chk_benchmark = pya.QCheckBox("Compare against measured benchmark (IC-CAP MDM)", grp_bench)
        self.chk_benchmark.setChecked(self._benchmark_enabled)
        layout_bench.addRow(self.chk_benchmark)

        self.chk_norm_width = pya.QCheckBox("Normalize benchmark by total width", grp_bench)
        self.chk_norm_width.setChecked(self._normalize_benchmark_by_width)
        layout_bench.addRow(self.chk_norm_width)

        self.mdm_path_input = pya.QLineEdit(str(self._benchmark_path or ""), grp_bench)
        layout_bench.addRow("MDM File:", self.mdm_path_input)
        main_layout.addWidget(grp_bench)

        # 5. Advanced Physical Analysis Group
        grp_adv = pya.QGroupBox("Advanced Physical Analysis", self.dialog)
        layout_adv = pya.QHBoxLayout(grp_adv)

        self.btn_mesh_solve = pya.QPushButton("2D Delaunay Mesh Solve", grp_adv)
        self.btn_mesh_solve.setToolTip("Solve unstructured 2D Delaunay mesh on drawn conductor geometry")
        self._connect_clicked(self.btn_mesh_solve, self._on_delaunay_mesh_clicked)
        layout_adv.addWidget(self.btn_mesh_solve)

        self.btn_em_analysis = pya.QPushButton("EM Hotspot Analysis", grp_adv)
        self.btn_em_analysis.setToolTip("Analyze current crowding, current density vectors, and EM limits")
        self._connect_clicked(self.btn_em_analysis, self._on_em_analysis_clicked)
        layout_adv.addWidget(self.btn_em_analysis)

        self.btn_thermal_solve = pya.QPushButton("Electro-Thermal Solve", grp_adv)
        self.btn_thermal_solve.setToolTip("Solve coupled electro-thermal self-heating and hot-state RON")
        self._connect_clicked(self.btn_thermal_solve, self._on_thermal_solve_clicked)
        layout_adv.addWidget(self.btn_thermal_solve)

        main_layout.addWidget(grp_adv)
        mos_box=pya.QGroupBox('Official PSP–PEX — explicitly bound LVS devices',self.dialog)
        mos_layout=pya.QHBoxLayout(mos_box)
        configure=pya.QPushButton('Configure PSP backend...',self.dialog)
        self._connect_clicked(configure,self._on_configure_mos);mos_layout.addWidget(configure)
        mos_layout.addWidget(pya.QLabel('VBS (V)',self.dialog))
        self.mos_vbs_input=pya.QLineEdit('0',self.dialog);mos_layout.addWidget(self.mos_vbs_input)
        self.mos_corner_combo=pya.QComboBox(self.dialog)
        for corner in ('mos_tt','mos_ff','mos_ss','mos_fs','mos_sf'):self.mos_corner_combo.addItem(corner)
        mos_layout.addWidget(self.mos_corner_combo)
        prepare=pya.QPushButton('Prepare MOS–PEX',self.dialog)
        self._connect_clicked(prepare,lambda:self._on_solve_mos(False));mos_layout.addWidget(prepare)
        solve_mos=pya.QPushButton('Solve MOS–PEX R_ON',self.dialog)
        self._connect_clicked(solve_mos,self._on_solve_mos);mos_layout.addWidget(solve_mos)
        verify_mos=pya.QPushButton('Verify MOS–PEX',self.dialog)
        self._connect_clicked(verify_mos,self._on_verify_mos);mos_layout.addWidget(verify_mos)
        export_mos=pya.QPushButton('Export MOS–PEX...',self.dialog)
        self._connect_clicked(export_mos,self._on_export_mos);mos_layout.addWidget(export_mos)
        main_layout.addWidget(mos_box)
        for widget,signal_name in ((self.mos_vbs_input,'textChanged'),(self.mos_corner_combo,'currentIndexChanged')):
            handler=lambda *args:self.invalidate_results()
            try:getattr(widget,signal_name).connect(handler)
            except (AttributeError,TypeError):setattr(widget,signal_name,handler)

        # 6. Action Buttons & Status Label
        h_action = pya.QHBoxLayout()
        self.btn_solve = pya.QPushButton("Solve passive D/S / Legacy estimate", self.dialog)
        self.btn_solve.setDefault(True)
        self._connect_clicked(self.btn_solve, self._on_solve_clicked)
        h_action.addWidget(self.btn_solve)

        self.btn_report = pya.QPushButton("Export experimental report...", self.dialog)
        self._connect_clicked(self.btn_report, self._on_export_report_clicked)
        h_action.addWidget(self.btn_report)

        btn_close = pya.QPushButton("Close", self.dialog)
        self._connect_clicked(btn_close, self.close)
        h_action.addWidget(btn_close)
        main_layout.addLayout(h_action)

        self.lbl_status = pya.QLabel("Ready.", form_widget)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setMaximumHeight(60)
        main_layout.addWidget(self.lbl_status)

        # 7. Results Text Area
        self.results_edit = pya.QPlainTextEdit(self.dialog)
        self.results_edit.setReadOnly(True)
        self.results_edit.setMinimumHeight(150)
        result_tabs=pya.QTabWidget(self.dialog);result_tabs.addTab(self.results_edit,'Results / provenance')
        self.finger_table=pya.QTableWidget(self.dialog);self.finger_table.setColumnCount(6)
        self.finger_table.setHorizontalHeaderLabels(['LVS device','ID [uA] signed','VGS [V]','VDS [V]','Power [uW]','Rsec [ohm]'])
        result_tabs.addTab(self.finger_table,'Finger currents')
        self.finger_scene=pya.QGraphicsScene(self.dialog);self.finger_view=pya.QGraphicsView(self.dialog);self.finger_view.setScene(self.finger_scene)
        result_tabs.addTab(self.finger_view,'Physical current map');main_layout.addWidget(result_tabs)
        for widget in (self.profile_combo, self.cell_combo):
            handler = lambda *args: self.reset_port_capture('Technology Profile or selected cell changed')
            try:
                widget.currentIndexChanged.connect(handler)
            except (AttributeError, TypeError):
                widget.currentIndexChanged = handler
        for widget in (self.vgs_input, self.vds_input, self.temp_input, self.mesh_size_input):
            handler = lambda *args: self.invalidate_results()
            try:
                widget.textChanged.connect(handler)
            except (AttributeError, TypeError):
                widget.textChanged = handler

    def _connect_clicked(self, btn: Any, callback: Callable) -> None:
        """Adapt both Qt signal API variants and discard clicked(bool)."""
        handler = lambda checked=False: callback()
        try:
            signal = btn.clicked
            connect = getattr(signal, "connect", None)
            if callable(connect):
                connect(handler)
            else:
                btn.clicked = handler
        except (AttributeError, TypeError):
            btn.clicked = handler

    def _sync_slider_from_text(self) -> None:
        """User-typed voltage remains the source of truth; slider display is bounded."""
        if self.vgs_slider is not None:
            x = self.get_vgs()
            if -3.3 <= x <= 3.3:
                self.vgs_slider.setValue(round(x * 100))

    def _on_gate_bias_changed(self, value: int) -> None:
        """Update gate bias without silently claiming an accurate PDK model."""
        self.invalidate_results()
        self._vgs = float(value) / 100.0
        if self.vgs_input is not None:
            self.vgs_input.setText(f"{self._vgs:.2f}")
        if self.lbl_status is not None:
            self.lbl_status.setText(
                f"VGS = {self._vgs:.2f} V; click Solve to update. "
                "Solve MOS–PEX uses this bias with the explicitly configured official PSP backend.")

    def _terminal_preflight(self) -> Optional[str]:
        """Never pass a port-selected layout to the synthetic finger estimator."""
        from klayout_power_switch_extractor.geometry.terminal_ports import classify_port_pair
        d = self._terminal_ports.get("D")
        s = self._terminal_ports.get("S")
        if (d is None) != (s is None):
            return "INCOMPLETE: select both Drain and Source port polygons in KLayout."
        if d is not None and s is not None:
            status = classify_port_pair(d, s, self._terminal_audits["D"], self._terminal_audits["S"])
            if status in ("SOURCE_HAS_NO_DIRECT_VIAS", "DRAIN_HAS_NO_DIRECT_VIAS"):
                return (f"PORT CONNECTIVITY WARNING ({status}): the selected electrode has "
                        "no directly overlapping adjacent-layer vias. This local observation "
                        "does not establish passive OPEN or MOS OFF. "
                        "No finite terminal R_ON is reported; use the passive solver and full topology checks.")
            return (f"PORTS CAPTURED ({status}): use Solve Passive D/S for metals or "
                    "the separate explicitly configured LVS-bound Solve MOS–PEX operation. "
                    "No synthetic finger estimate is inferred from selected ports.")
        if not self._legacy_opted_in():
            return ("Select the Drain and Source electrode polygons in KLayout and use "
                    "Capture Drain / Capture Source, or explicitly opt into the legacy "
                    "synthetic finger estimate (not terminal-to-terminal R_ON).")
        return None

    def _legacy_opted_in(self) -> bool:
        if self.chk_legacy is None:
            return self._allow_legacy
        return qt_bool(self.chk_legacy, "isChecked", False)

    def _on_solve_clicked(self):
        try:
            if self._terminal_ports:
                return self.run_passive_extraction()
            return self.run_extraction()  # Explicit opt-in educational path only.
        except Exception as exc:
            self._present_diagnostic('Analysis failed; no synthetic fallback used.', str(exc))

    def _on_export_report_clicked(self) -> None:
        """Slot invoked when clicking the 'Export Sign-Off Report...' button in GUI mode."""
        try:
            cell_name = self.get_selected_cell() or "switch"
            default_name = f"experimental_report_{cell_name}.html"
            out_file = None

            if not self.is_headless and hasattr(pya, "QFileDialog"):
                try:
                    res = pya.QFileDialog.getSaveFileName(
                        self.dialog,
                        "Save experimental report",
                        str(Path.cwd() / default_name),
                        "HTML Files (*.html);;All Files (*.*)",
                    )
                    if isinstance(res, tuple):
                        out_file = res[0]
                    elif res:
                        out_file = str(res)
                except Exception:
                    out_file = default_name
            else:
                out_file = default_name

            if out_file and str(out_file).strip():
                saved_path = self.export_signoff_report(output_path=out_file)
                if not self.is_headless and self.lbl_status is not None:
                    self.lbl_status.setText(f"Experimental report saved to: {saved_path.name}")
        except Exception as exc:
            logger.error(f"Error exporting sign-off report: {exc}")
            if not self.is_headless and self.lbl_status is not None:
                self.lbl_status.setText(f"Report export failed: {exc}")

    def _advanced_preflight(self):
        return True  # Each public analysis performs geometry/material checks itself.

    def _numeric_backend_ready(self) -> bool:
        """Advanced numerical solvers require NumPy in KLayout's embedded Python."""
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
            return True
        except ImportError:
            message = ("Advanced FEM/EM/thermal analysis unavailable: NumPy is not "
                       "installed together with SciPy in KLayout's embedded Python. Core Toolkit and "
                       "geometry inspection remain available.")
            if self.lbl_status is not None:
                self.lbl_status.setText(message)
            logger.warning(message)
            return False

    def _on_delaunay_mesh_clicked(self) -> None:
        """Slot invoked when clicking '2D Delaunay Mesh Solve'."""
        if not self._advanced_preflight() or not self._numeric_backend_ready():
            return
        try:
            self.run_delaunay_mesh_solve()
        except Exception as exc:
            logger.error(f"Error during Delaunay mesh solve: {exc}")
            if not self.is_headless and self.lbl_status is not None:
                self.lbl_status.setText(f"Mesh solve error: {exc}")

    def _on_em_analysis_clicked(self) -> None:
        """Slot invoked when clicking 'EM Hotspot Analysis'."""
        if not self._advanced_preflight() or not self._numeric_backend_ready():
            return
        try:
            self.run_em_analysis()
        except Exception as exc:
            logger.error(f"Error during EM analysis: {exc}")
            if not self.is_headless and self.lbl_status is not None:
                self.lbl_status.setText(f"EM analysis error: {exc}")

    def _on_thermal_solve_clicked(self) -> None:
        """Slot invoked when clicking 'Electro-Thermal Solve'."""
        if not self._advanced_preflight() or not self._numeric_backend_ready():
            return
        try:
            self.run_electro_thermal_solve()
        except Exception as exc:
            logger.error(f"Error during electro-thermal solve: {exc}")
            if not self.is_headless and self.lbl_status is not None:
                self.lbl_status.setText(f"Thermal solve error: {exc}")

    def _populate_cell_combo(self) -> None:
        """Fill cell selection combobox with detected cell names."""
        if self.cell_combo is None:
            return
        self.cell_combo.clear()
        cells = self.get_available_cells()
        for c in cells:
            self.cell_combo.addItem(c)
        if self._cell_name and self._cell_name in cells:
            idx = cells.index(self._cell_name)
            self.cell_combo.setCurrentIndex(idx)
        elif cells:
            self.cell_combo.setCurrentIndex(0)
            self._cell_name = cells[0]

    def _populate_profile_combo(self) -> None:
        """Fill technology profiles dropdown from dynamic ProfileStore."""
        if self.profile_combo is None:
            return
        self.profile_combo.clear()
        profiles = self.get_available_profiles()
        selected_idx = 0
        for idx, prof in enumerate(profiles):
            self.profile_combo.addItem(prof["display"])
            if prof["key"] == self._profile_key:
                selected_idx = idx
        if profiles:
            self.profile_combo.setCurrentIndex(selected_idx)

    def set_layout(self, layout_input: Union[Path, str, LayoutLoader, Any]) -> None:
        """Assign target layout and auto-discover switch cells."""
        self.invalidate_results()
        self.reset_port_capture()
        if isinstance(layout_input, LayoutLoader):
            self.layout_loader = layout_input
        else:
            self.layout_loader = LayoutLoader(layout_input)

        cells = self.get_available_cells()
        if cells:
            switch_candidates = [
                c for c in cells
                if any(k in c.lower() for k in ("switch", "nmos", "pmos", "finger", "fet"))
            ]
            if switch_candidates:
                self._cell_name = switch_candidates[0]
            else:
                top = self.layout_loader.layout.top_cell()
                self._cell_name = top.name if top else cells[0]

        if not self.is_headless and self.cell_combo is not None:
            self._populate_cell_combo()

    def refresh_cells(self) -> List[str]:
        """Refresh cell listing, polling active layout view if needed."""
        if self.layout_loader is None:
            active_loader = LayoutLoader.from_active_view()
            if active_loader:
                self.set_layout(active_loader)
        cells = self.get_available_cells()
        if not self.is_headless and self.cell_combo is not None:
            self._populate_cell_combo()
        return cells

    def get_available_cells(self) -> List[str]:
        """Query cell names in the current layout loader."""
        if self.layout_loader is None:
            return []
        try:
            return [c.name for c in self.layout_loader.layout.each_cell()]
        except Exception:
            return []

    def get_available_profiles(self) -> List[Dict[str, Any]]:
        """Return valid dynamic technology profiles from ProfileStore."""
        return [p for p in self.profile_store.list() if p.get("valid", False)]

    def get_selected_cell(self) -> Optional[str]:
        """Get the currently selected layout cell name."""
        if not self.is_headless and self.cell_combo is not None:
            txt = qt_str(self.cell_combo, "currentText").strip()
            if txt:
                return txt
        return self._cell_name

    def set_selected_cell(self, cell_name: Optional[str]) -> None:
        """Set the target cell name."""
        if cell_name != self._cell_name:
            self.reset_port_capture('Selected analysis cell changed')
        self.invalidate_results()
        self._cell_name = cell_name
        if not self.is_headless and self.cell_combo is not None and cell_name:
            cells = self.get_available_cells()
            if cell_name in cells:
                self.cell_combo.setCurrentIndex(cells.index(cell_name))

    def get_selected_profile_key(self) -> str:
        """Get the identifier of the selected PDK technology profile."""
        if not self.is_headless and self.profile_combo is not None:
            idx = qt_int(self.profile_combo, "currentIndex", -1)
            profiles = self.get_available_profiles()
            if 0 <= idx < len(profiles):
                return profiles[idx]["key"]
        return self._profile_key

    def set_selected_profile(self, profile_key: str) -> None:
        """Set active PDK technology profile by key."""
        if profile_key != self._profile_key:
            self.reset_port_capture('Technology Profile changed')
        self.invalidate_results()
        self._profile_key = profile_key
        if not self.is_headless and self.profile_combo is not None:
            profiles = self.get_available_profiles()
            for idx, p in enumerate(profiles):
                if p["key"] == profile_key:
                    self.profile_combo.setCurrentIndex(idx)
                    break

    def get_vgs(self) -> float:
        """Get gate-source operating bias in Volts."""
        if not self.is_headless and self.vgs_input is not None:
            return qt_float(self.vgs_input, "text", self._vgs)
        return self._vgs

    def set_vgs(self, vgs: float) -> None:
        """Set gate-source operating bias in Volts."""
        self.invalidate_results()
        self._vgs = float(vgs)
        if not self.is_headless and self.vgs_input is not None:
            self.vgs_input.setText(str(self._vgs))
        if self.vgs_slider is not None:
            self.vgs_slider.setValue(max(-330, min(330, round(self._vgs * 100))))

    def get_vds(self) -> float:
        """Get drain-source operating bias in Volts."""
        if not self.is_headless and self.vds_input is not None:
            return qt_float(self.vds_input, "text", self._vds)
        return self._vds

    def set_vds(self, vds: float) -> None:
        """Set drain-source operating bias in Volts."""
        self.invalidate_results()
        self._vds = float(vds)
        if not self.is_headless and self.vds_input is not None:
            self.vds_input.setText(str(self._vds))

    def get_temperature(self) -> float:
        """Get operating temperature in °C."""
        if not self.is_headless and self.temp_input is not None:
            return qt_float(self.temp_input, "text", self._temp_c)
        return self._temp_c

    def set_temperature(self, temp_c: float) -> None:
        """Set operating temperature in °C."""
        self.invalidate_results()
        self._temp_c = float(temp_c)
        if not self.is_headless and self.temp_input is not None:
            self.temp_input.setText(str(self._temp_c))

    def get_benchmark_enabled(self) -> bool:
        """Check if benchmark comparison against measured IC-CAP data is enabled."""
        if not self.is_headless and self.chk_benchmark is not None:
            return qt_bool(self.chk_benchmark, "isChecked", self._benchmark_enabled)
        return self._benchmark_enabled

    def set_benchmark_enabled(self, enabled: bool) -> None:
        """Enable or disable benchmark correlation."""
        self._benchmark_enabled = bool(enabled)
        if not self.is_headless and self.chk_benchmark is not None:
            self.chk_benchmark.setChecked(self._benchmark_enabled)

    def get_benchmark_path(self) -> Optional[Path]:
        """Get the path to the benchmark MDM file."""
        if not self.is_headless and self.mdm_path_input is not None:
            txt = qt_str(self.mdm_path_input, "text").strip()
            if txt:
                return Path(txt)
        return self._benchmark_path

    def set_benchmark_path(self, path: Optional[Union[Path, str]]) -> None:
        """Set the path to the benchmark MDM file."""
        self._benchmark_path = Path(path).resolve() if path else None
        if not self.is_headless and self.mdm_path_input is not None:
            self.mdm_path_input.setText(str(self._benchmark_path or ""))

    def get_normalize_benchmark_by_width(self) -> bool:
        """Check whether benchmark resistance is normalized by device gate width."""
        if not self.is_headless and self.chk_norm_width is not None:
            return qt_bool(self.chk_norm_width, "isChecked", self._normalize_benchmark_by_width)
        return self._normalize_benchmark_by_width

    def set_normalize_benchmark_by_width(self, normalize: bool) -> None:
        """Set whether benchmark resistance is normalized by device gate width."""
        self._normalize_benchmark_by_width = bool(normalize)
        if not self.is_headless and self.chk_norm_width is not None:
            self.chk_norm_width.setChecked(self._normalize_benchmark_by_width)

    def run_extraction(
        self,
        layout_input: Optional[Union[Path, str, LayoutLoader, Any]] = None,
    ) -> Optional[ExtractionPipelineResult]:
        """Execute the end-to-end extraction pipeline with current parameters."""
        if layout_input is not None:
            self.set_layout(layout_input)

        safety = self._terminal_preflight()
        if safety:
            self.last_result = None
            if self.lbl_status is not None:
                self.lbl_status.setText(safety)
            if self.results_edit is not None:
                self.results_edit.setPlainText(safety)
            return None

        if self.layout_loader is None:
            active_loader = LayoutLoader.from_active_view()
            if active_loader:
                self.set_layout(active_loader)
            else:
                msg = "No layout loaded. Please open a layout in KLayout or provide a layout file."
                logger.error(msg)
                if not self.is_headless and self.lbl_status is not None:
                    self.lbl_status.setText(msg)
                raise ValueError(msg)

        cell_name = self.get_selected_cell()
        profile_key = self.get_selected_profile_key()
        vgs = self.get_vgs()
        vds = self.get_vds()
        temp_c = self.get_temperature()
        bench_enabled = self.get_benchmark_enabled()
        bench_path = self.get_benchmark_path() if bench_enabled else None
        norm_width = self.get_normalize_benchmark_by_width()

        if not self.is_headless and self.lbl_status is not None:
            self.lbl_status.setText("Extracting layout geometry and solving RON network...")

        try:
            result = self.pipeline.legacy_educational_estimate(
                layout_input=self.layout_loader,
                technology_profile=profile_key,
                cell_name=cell_name,
                vgs=vgs,
                vds=vds,
                temp_c=temp_c,
                benchmark_mdm_path=bench_path,
                relative_tolerance=self._relative_tolerance,
                normalize_benchmark_by_width=norm_width,
            )
            self.last_result = result
            self._result_context = self._context_key()
            report_text = self.format_results_text(result)

            if not self.is_headless:
                if self.results_edit is not None:
                    self.results_edit.setPlainText(report_text)
                if self.lbl_status is not None:
                    self.lbl_status.setText(
                        f"Solved: RON={result.r_on_total_ohm:.4f} Ω, "
                        f"Id={result.current_id_A * 1e3:.2f} mA"
                    )

            logger.info(f"Extraction successful: RON={result.r_on_total_ohm:.4f} Ohm")
            return result

        except Exception as exc:
            logger.exception(f"Extraction failed: {exc}")
            err_msg = f"Extraction failed: {exc}"
            if not self.is_headless:
                if self.lbl_status is not None:
                    self.lbl_status.setText(err_msg)
                if self.results_edit is not None:
                    self.results_edit.setPlainText(f"ERROR: {exc}")
            raise

    def format_results_text(self, result: ExtractionPipelineResult) -> str:
        """Produce a structured plain-text breakdown of extracted resistance and benchmark correlation."""
        geom = result.geometry
        pct_channel = (result.r_channel_ohm / result.r_on_total_ohm * 100.0) if result.r_on_total_ohm > 0 else 0.0
        pct_parasitic = (result.r_parasitic_ohm / result.r_on_total_ohm * 100.0) if result.r_on_total_ohm > 0 else 0.0

        lines = [
            "=" * 60,
            "LEGACY FINGER MODEL — NOT PORT-TO-PORT R_ON / NOT SIGN-OFF",
            "Power Switch RON Extraction Report",
            "=" * 60,
            f"Cell Name        : {geom.cell_name}",
            f"Fingers          : {geom.finger_count}",
            f"Drawn Width      : {geom.drawn_width_um:.2f} µm",
            f"Drawn Length     : {geom.drawn_length_um:.3f} µm",
            f"Operating Bias   : Vgs = {result.vgs_applied_V:.3f} V, Vds = {result.voltage_vds_V:.3f} V",
            f"Temperature      : {result.temperature_c:.1f} °C",
            "-" * 60,
            "RESISTANCE DECOMPOSITION:",
            f"Total RON        : {result.r_on_total_ohm:.4f} Ω",
            f"  - Channel (Int): {result.r_channel_ohm:.4f} Ω ({pct_channel:.1f}%)",
            f"  - Parasitic    : {result.r_parasitic_ohm:.4f} Ω ({pct_parasitic:.1f}%)",
            f"    (Metal Interconnect + Contacts + Vias)",
            "-" * 60,
            "ELECTRICAL PERFORMANCE:",
            f"Drain Current Id : {result.current_id_A * 1e3:.4f} mA",
            f"Dissipated Power : {result.power_W * 1e3:.4f} mW",
        ]

        if result.benchmark_comparison:
            comp = result.benchmark_comparison
            status = "PASS (within tolerance)" if comp.is_within_tolerance else "FAIL (out of tolerance)"
            lines.extend([
                "-" * 60,
                "BENCHMARK CORRELATION (IC-CAP MDM):",
                f"Reference Source : {comp.reference_source}",
                f"Measured R_DC    : {comp.r_measured_ohm:.4f} Ω",
                f"Extracted RON    : {comp.r_extracted_ohm:.4f} Ω",
                f"Error Percentage : {comp.error_percent:+.2f}%",
                f"Tolerance Status : {status}",
            ])

        lines.append("=" * 60)
        return "\n".join(lines)

    def export_signoff_report(
        self,
        output_path: Optional[Union[str, Path]] = None,
        em_report: Optional[Any] = None,
        thermal_result: Optional[Any] = None,
    ) -> Path:
        """Export interactive, self-contained HTML sign-off report with SVG charts."""
        if getattr(self, 'last_passive_result', None) is not None:
            if em_report is not None or thermal_result is not None:
                raise ValueError('Cannot attach uncoupled EM/thermal fields to a passive terminal report')
            target = output_path or Path.cwd() / 'passive_extraction_report.html'
            return self.export_passive_report(target)

        if self.last_result is None:
            # Run extraction if not yet performed
            self.run_extraction()

        if self.last_result is None:
            raise RuntimeError("No extraction result available to generate sign-off report.")

        if em_report is None:
            em_report = getattr(self, "last_em_report", None)
        if thermal_result is None:
            thermal_result = getattr(self, "last_thermal_result", None)

        from klayout_power_switch_extractor.reporting.report_generator import (
            SignOffReportData,
            SignOffReportGenerator,
        )

        if getattr(self,"_result_context",None) != self._context_key():
            raise RuntimeError("Analysis inputs changed; rerun extraction before export")
        cell_name = self.get_selected_cell() or "switch"
        report_data = SignOffReportData.from_pipeline_result(
            pipeline_result=self.last_result,
            em_report=em_report,
            thermal_result=thermal_result,
            title=f"Experimental / NOT SIGN-OFF Power Switch Report: {cell_name}",
        )

        if output_path is None:
            output_path = Path.cwd() / f"signoff_report_{cell_name}.html"

        target_path = Path(output_path).resolve()
        saved = SignOffReportGenerator.save_html(report_data, target_path)
        logger.info(f"Sign-off report successfully saved to {saved}")
        return saved

    def set_analysis_mode(self, mode):
        if mode not in ("layout", "teaching_example"):
            raise ValueError("mode must be layout or teaching_example")
        self._analysis_mode=mode
        self.invalidate_results()

    def set_sheet_electrodes(self, source, drain):
        """Explicit local electrode patches, in um, for a single metal sheet."""
        self._sheet_electrodes=(source,drain)
        self.invalidate_results()

    def invalidate_results(self):
        self._update_finger_views()
        self.last_mos_result=None;self._mos_context=None;self.mos_state='INVALID'
        self.last_result=None;self.mesh_result=None
        self.last_em_report=None;self.last_thermal_result=None;self._last_mesh=None
        self._result_context=None
        self.last_passive_result=None
        self._passive_context=None
        self._metal_net_report=None

    def _context_key(self):
        import hashlib,json
        from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
        profile=self.profile_store.load(self.get_selected_profile_key())
        geometry=None
        if self.layout_loader is not None:
            geometry=extract_geometry(self.layout_loader,profile["layers"],cell_name=self.get_selected_cell()).provenance
        return hashlib.sha256(repr((geometry,json.dumps(profile,sort_keys=True),
            self.get_selected_cell(),self.get_vgs(),self.get_vds(),self.get_temperature(),
            getattr(self,"_analysis_mode","layout"),repr(getattr(self,"_sheet_electrodes",None)),
            self.port_signature(),self.live_selection_signature(),self._contact_mode,repr(self._contact_footprints),getattr(self,'_mesh_size_um',None),
            qt_str(self.mesh_size_input, 'text') if self.mesh_size_input is not None else self._passive_mesh_size_um)).encode()).hexdigest()

    def _get_or_create_analysis_mesh(self):
        """Real geometry only unless teaching_example was explicitly requested.

        A single sheet requires exactly one island and two explicit patches.
        Arbitrary multilayer layouts use resistance.physical_network instead.
        """
        from klayout_power_switch_extractor.geometry.mesh import MeshGenerator2D, extract_polygon_coordinates
        from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
        from klayout_power_switch_extractor.resistance.physical_network import Electrode
        profile=self.profile_store.load(self.get_selected_profile_key())
        phys=profile.get("physical_parameters",{})
        teaching=getattr(self,"_analysis_mode","layout")=="teaching_example"
        electrodes=getattr(self,"_sheet_electrodes",None)
        if not electrodes and not teaching:
            ports=getattr(self,"_terminal_ports",{})
            if not all(k in ports for k in ("D","S")):
                raise ValueError("Select source/drain electrode ports; no synthetic geometry fallback")
            self._assert_port_context()
            if any(len(ports[k].polygons)!=1 for k in ("D","S")):
                raise ValueError("Multi-polygon electrodes require the physical network API")
            if ports['D'].top_cell_index!=self.layout_loader.get_cell(self.get_selected_cell()).cell_index() or ports['S'].top_cell_index!=ports['D'].top_cell_index:
                raise ValueError("Port cell context does not match selected analysis cell")
            resolved=[]
            for k in ('S','D'):
                if self._contact_mode=='local':
                    contacts=self._contact_footprints[k]
                    if len(contacts)!=1:
                        raise ValueError('Advanced single-sheet analysis requires one local patch per terminal; use passive network solve for multiple patches')
                    contact=contacts[0].validate(ports[k],self.layout_loader.dbu)
                    outer,holes=contact.polygon,contact.holes
                else:
                    outer,holes=extract_polygon_coordinates(ports[k].polygons[0],self.layout_loader.dbu)
                resolved.append(Electrode(ports[k].layer_id,tuple(outer),k,tuple(tuple(h) for h in holes)))
            electrodes=tuple(resolved)
        if teaching:
            lid,layer=next((k,v) for k,v in profile["layers"].items() if v.get("kind")=="metal")
            outer=[(0,0),(30,0),(30,10),(0,10)];holes=[]
            provenance={"source":"teaching_example","warnings":["Explicit synthetic teaching rectangle, not GDS extraction"]}
        else:
            if self.layout_loader is None: raise ValueError("No real layout loaded")
            source,drain=electrodes
            if source.layer!=drain.layer: raise ValueError("Use physical_network for multilayer ports")
            lid=source.layer
            layer=profile["layers"].get(lid)
            if not layer or layer.get("kind")!="metal": raise ValueError("Electrode layer is not a configured metal")
            snap=extract_geometry(self.layout_loader,[lid],cell_name=self.get_selected_cell())
            if len(snap.domains)!=1: raise ValueError("Single-sheet analysis needs exactly one island; use physical_network")
            domain=snap.domains[0];outer=list(domain.outer);holes=[list(h) for h in domain.holes]
            provenance={**snap.provenance,"layer":lid,"polygon_id":domain.polygon_id,
                        "port_ids":[source.port_id,drain.port_id],
                        "electrode_boundary_mode":self._contact_mode}
        name=layer["name"].lower().replace(" ","")
        sheets=phys.get("sheet_resistances_ohm_per_sq",{})
        sheet=sheets.get(name)
        if sheet is None:
            if "metal_sheet_rho_ohm_sq" in phys: sheet=phys["metal_sheet_rho_ohm_sq"]
            else: raise ValueError(f"Missing sheet resistance for {lid}/{name}")
        thickness=float(layer.get("height_um",phys.get("metal_thickness_um",0)))
        if thickness<=0: raise ValueError("Explicit positive metal thickness is required")
        if "alpha_metal" not in phys: raise ValueError("Missing alpha_metal")
        alpha=float(phys["alpha_metal"])
        limit=phys.get("em_limits_ma_per_um",{}).get(name)
        j_max=float(limit)*0.1/thickness if limit is not None else phys.get("em_j_max_ma_cm2")
        step=getattr(self,"_mesh_size_um",None)
        if step is None:
            xs,ys=zip(*outer);step=min(max(xs)-min(xs),max(ys)-min(ys))/12
        mesh=MeshGenerator2D.create_polygon_mesh(outer,holes=holes,max_edge_length=step,
                 sheet_rho=float(sheet),provenance=provenance,
                 refinement_regions=() if teaching else ((source.polygon,source.holes),(drain.polygon,drain.holes)))
        if teaching:
            src=mesh.find_nodes_near_segment((0,0),(0,10))
            drn=mesh.find_nodes_near_segment((30,0),(30,10))
        else:
            from klayout_power_switch_extractor.geometry.mesh import point_in_polygon_with_holes
            src=[i for i,xy in enumerate(mesh.nodes) if point_in_polygon_with_holes(*xy,list(source.polygon),source.holes)]
            drn=[i for i,xy in enumerate(mesh.nodes) if point_in_polygon_with_holes(*xy,list(drain.polygon),drain.holes)]
        if not src or not drn: raise ValueError("Electrode patch unresolved; refine mesh")
        if set(src)&set(drn): raise ValueError("SHORT: overlapping equipotential electrode patches")
        return mesh,src,drn,float(sheet),thickness,j_max,alpha

    def run_delaunay_mesh_solve(self) -> Any:
        """Execute 2D Delaunay mesh solve on drawn metal conductor."""
        from klayout_power_switch_extractor.resistance.solvers import solve_unstructured_mesh_resistance
        mesh, src, drn, sheet_rho, thick, j_max, alpha = self._get_or_create_analysis_mesh()
        vds = self.get_vds()
        result = solve_unstructured_mesh_resistance(
            mesh_or_nodes=mesh,
            source_nodes=src,
            drain_nodes=drn,
            v_ds=vds,
        )
        self.mesh_result = result
        self._last_mesh = mesh
        self._last_src_nodes = src
        self._last_drn_nodes = drn

        summary = (
            f"PASSIVE SHEET SOLVE ({mesh.provenance['source']}) — NOT MOS R_ON\n"
            f"=== 2D Delaunay Mesh Resistance Solution ===\n"
            f"Mesh Elements    : {len(mesh.triangles)}\n"
            f"Mesh Nodes       : {mesh.node_count}\n"
            f"Applied Vds      : {result.v_applied_V:.3f} V\n"
            f"Mesh Current     : {result.current_A * 1e3:.3f} mA\n"
            f"Conductor R_eq   : {result.resistance_ohm:.4f} Ω\n"
            f"Current Balance  : {result.conservation_error * 100:.4f}% error ({result.iterations} CG iters)"
        )
        if not self.is_headless:
            if self.lbl_status is not None:
                self.lbl_status.setText(f"Mesh Solved: R={result.resistance_ohm:.4f} Ω ({len(mesh.triangles)} triangles)")
            if self.results_edit is not None:
                self.results_edit.setPlainText(summary)
        return result

    def run_em_analysis(self) -> Any:
        """Execute electromigration current-density and hotspot analysis."""
        self.run_delaunay_mesh_solve()
        mesh = self._last_mesh
        sol_voltages = self.mesh_result.voltages
        _, _, _, sheet_rho, metal_thick, j_max, _ = self._get_or_create_analysis_mesh()
        if j_max is None: raise ValueError("PDK EM limit required; no universal Jmax fallback")

        from klayout_power_switch_extractor.resistance.em_analyzer import ElectromigrationAnalyzer
        report = ElectromigrationAnalyzer.analyze_mesh(
            mesh=mesh,
            solution_voltages=sol_voltages,
            j_max_ma_cm2=j_max,
            metal_thickness_um=metal_thick,
            sheet_rho=sheet_rho,
        )
        self.last_em_report = report
        if not self.is_headless:
            if self.lbl_status is not None:
                status_str = "PASS" if report.passed_em else "VIOLATIONS DETECTED"
                self.lbl_status.setText(f"EM Analysis: {status_str} (Jpeak={report.j_peak_vol_ma_cm2:.2f} MA/cm²)")
            if self.results_edit is not None:
                self.results_edit.setPlainText("EXPLORATORY EM, NOT SIGN-OFF\n" + report.summary_text())
        return report

    def run_electro_thermal_solve(self) -> Any:
        """Execute electro-thermal coupled self-heating solve."""
        mesh, src, drn, sheet_rho, thick, j_max, alpha = self._get_or_create_analysis_mesh()
        vds = self.get_vds()
        temp_c = self.get_temperature()

        from klayout_power_switch_extractor.resistance.electro_thermal import solve_electro_thermal_mesh
        phys=self.profile_store.load(self.get_selected_profile_key()).get("physical_parameters",{})
        r_th=phys.get("r_th_area_k_um2_per_w")
        if r_th is None and getattr(self,"_analysis_mode","layout")!="teaching_example":
            raise ValueError("Physical thermal analysis requires r_th_area_k_um2_per_w")
        thermal_res = solve_electro_thermal_mesh(
            mesh=mesh,
            source_nodes=src,
            drain_nodes=drn,
            v_ds=vds,
            t_ambient_c=temp_c,
            alpha=alpha,
            r_th_area=r_th,
        )
        self.last_thermal_result = thermal_res
        if not self.is_headless:
            if self.lbl_status is not None:
                status_str = "CONVERGED" if thermal_res.converged else "FAILED"
                self.lbl_status.setText(
                    f"Thermal Solve: {status_str} (ΔR={thermal_res.delta_r_percent:+.2f}%, Tpeak={thermal_res.t_peak_c:.1f}°C)"
                )
            if self.results_edit is not None:
                self.results_edit.setPlainText("EXPLORATORY LUMPED THERMAL MODEL, NOT SIGN-OFF\n" + thermal_res.summary_text())
        return thermal_res

    def open_tech_generator(self) -> Optional[TechnologyStackGeneratorDialog]:
        """Open the Universal Technology Stack Generator dialog."""
        dlg = TechnologyStackGeneratorDialog(
            parent=self.dialog if not self.is_headless else None,
            profile_store=self.profile_store,
        )
        if not self.is_headless:
            dlg.show()
        self._tech_generator_dlg = dlg
        return dlg

    def show(self) -> None:
        """Display the extraction dialog window if running in GUI mode."""
        if not self.is_headless and self.dialog is not None:
            self.dialog.show()
        else:
            logger.info("Headless mode: PowerSwitchExtractionDialog.show() invoked.")

    def close(self) -> None:
        """Hide reusable Qt dialog without deleting the C++ widget."""
        if not self.is_headless and self.dialog is not None:
            self.dialog.hide()

    def exec_(self) -> int:
        """Execute modal dialog event loop."""
        if not self.is_headless and self.dialog is not None:
            return self.dialog.exec_()
        return 0


class TechnologyStackGeneratorDialog:
    """Dialog for selecting installed technologies/profiles and emitting XSection and 2.5D configs."""

    def __init__(
        self,
        parent: Optional[Any] = None,
        profile_store: Optional[ProfileStore] = None,
        default_output_dir: Optional[Union[Path, str]] = None,
    ):
        self.parent = parent
        self.profile_store = profile_store or ProfileStore(
            directory=Path(__file__).resolve().parents[1] / "profiles" / "data"
        )
        self.output_dir: Path = (
            Path(default_output_dir) if default_output_dir else Path.home() / "KLayout_Tech_Stacks"
        )

        # Internal state
        self._selected_tech: str = ""
        self._emit_xs: bool = False
        self._emit_25d: bool = True
        self._emit_json: bool = True
        self.generated_files: List[Path] = []
        self.status_message: str = "Ready"

        # Populate available technologies and select default
        self.available_technologies = self.query_technologies()
        if self.available_technologies:
            self._selected_tech = self.available_technologies[0]["id"]

        # GUI handles
        self.is_headless = not is_gui_available()
        self.dialog: Optional[Any] = None
        self.tech_combo: Optional[Any] = None
        self.chk_xs: Optional[Any] = None
        self.chk_25d: Optional[Any] = None
        self.chk_json: Optional[Any] = None
        self.out_dir_input: Optional[Any] = None
        self.btn_browse: Optional[Any] = None
        self.btn_generate: Optional[Any] = None
        self.lbl_status: Optional[Any] = None
        self.log_edit: Optional[Any] = None

        if not self.is_headless:
            self._init_gui()

    def query_technologies(self) -> List[Dict[str, str]]:
        """Query installed KLayout technologies and available PDK profiles."""
        tech_list: List[Dict[str, str]] = []

        # 1. PDK profiles
        for item in self.profile_store.list():
            if item.get("valid", True):
                tech_list.append({
                    "id": item["key"],
                    "display": item.get("display", item["key"]),
                    "source": "pdk_profile",
                })

        # 2. Installed pya.Technology
        for t in TechnologyLayerExtractor.get_installed_technologies():
            name = t["name"]
            if not any(item["id"] == name for item in tech_list):
                tech_list.append({
                    "id": name,
                    "display": f"{name} (KLayout Technology)",
                    "source": "pya_technology",
                })

        return tech_list

    def set_selected_technology(self, tech_id: str) -> None:
        self._selected_tech = str(tech_id).strip()
        if not self.is_headless and self.tech_combo is not None:
            count = qt_int(self.tech_combo, "count", 0)
            for idx in range(count):
                itxt = qt_item_text(self.tech_combo, idx)
                if f"[{self._selected_tech}]" in itxt or itxt == self._selected_tech:
                    self.tech_combo.setCurrentIndex(idx)
                    break

    def get_selected_technology(self) -> str:
        return self._selected_tech

    def set_output_directory(self, out_dir: Union[Path, str]) -> None:
        self.output_dir = Path(out_dir)
        if not self.is_headless and self.out_dir_input is not None:
            if hasattr(self.out_dir_input, "setText"):
                self.out_dir_input.setText(str(self.output_dir))
            else:
                self.out_dir_input.text = str(self.output_dir)

    def set_options(self, emit_xs: bool = True, emit_25d: bool = True, emit_json: bool = True) -> None:
        self._emit_xs = emit_xs
        self._emit_25d = emit_25d
        self._emit_json = emit_json

    def run_generation(self) -> List[Path]:
        """Execute technology inspection and file generation."""
        if not self.is_headless:
            if self.chk_xs is not None:
                self._emit_xs = qt_bool(self.chk_xs, "isChecked", self._emit_xs)
            if self.chk_25d is not None:
                self._emit_25d = qt_bool(self.chk_25d, "isChecked", self._emit_25d)
            if self.chk_json is not None:
                self._emit_json = qt_bool(self.chk_json, "isChecked", self._emit_json)
            if self.out_dir_input is not None:
                txt = qt_str(self.out_dir_input, "text").strip()
                if txt:
                    self.output_dir = Path(txt)

        if not self._selected_tech:
            self.status_message = "Error: No technology selected."
            self._update_log(self.status_message)
            return []

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.generated_files = []

        try:
            # 1. Extract TechnologyStack
            # Check profile store first
            candidate_profile = self.profile_store.path(self._selected_tech)
            if candidate_profile.is_file():
                stack = TechnologyLayerExtractor.extract_from_profile_file(candidate_profile)
            else:
                stack = TechnologyLayerExtractor.extract(self._selected_tech)

            slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", stack.name.lower()).strip("_")
            log_lines = [
                "=" * 60,
                f"TECHNOLOGY STACK GENERATION: {stack.name}",
                f"Target Directory: {self.output_dir}",
                f"Total Layers Mapped: {len(stack.layers)}",
                f"  - Active/Diff : {1 if stack.get_active() else 0}",
                f"  - Poly Gates  : {1 if stack.get_poly() else 0}",
                f"  - Contacts    : {1 if stack.get_contact() else 0}",
                f"  - Metals      : {len(stack.get_metal_stack())}",
                f"  - Vias        : {len(stack.get_via_stack())}",
                "-" * 60,
            ]

            # 2. XSection Recipe (.xs)
            if self._emit_xs:
                xs_path = self.output_dir / f"{slug}.xs"
                XSectionGenerator.write_file(stack, xs_path)
                self.generated_files.append(xs_path)
                log_lines.append(f"  [+] ILLUSTRATIVE XSection (.xs): {xs_path.name} (NOT calibrated)")

            # 3. KLayout 2.5D View Script (.lym)
            if self._emit_25d:
                lym_path = self.output_dir / f"{slug}_25d.lym"
                AutoStackGenerator.write_25d_script(stack, lym_path)
                self.generated_files.append(lym_path)
                log_lines.append(f"  [+] 2.5D View Script (.lym)  : {lym_path.name}")

            # 4. AutoStack JSON Layer Table (.json)
            if self._emit_json:
                json_path = self.output_dir / f"{slug}_autostack.json"
                AutoStackGenerator.write_json_config(stack, json_path)
                self.generated_files.append(json_path)
                log_lines.append(f"  [+] AutoStack Table (.json)  : {json_path.name}")

            log_lines.append("-" * 60)
            log_lines.append("Generation completed successfully!")
            log_lines.append("=" * 60)

            self.status_message = f"Success: {len(self.generated_files)} file(s) generated."
            self._update_log("\n".join(log_lines))
            return self.generated_files

        except Exception as exc:
            self.status_message = f"Generation Error: {exc}"
            self._update_log(f"ERROR: {exc}")
            logger.error("Tech stack generation failed", exc_info=True)
            return []

    def _connect_btn(self, btn: Any, callback: Callable) -> None:
        """Safely connect a button clicked event across KLayout Qt variations."""
        handler = lambda checked=False: callback()
        try:
            connect = getattr(btn.clicked, "connect", None)
            if callable(connect):
                connect(handler)
            else:
                btn.clicked = handler
        except (AttributeError, TypeError):
            btn.clicked = handler

    def _connect_chk(self, chk: Any, callback: Callable) -> None:
        """Safely connect checkbox toggle/click events across KLayout Qt variations."""
        if hasattr(chk, "toggled"):
            try:
                chk.toggled.connect(callback)
            except Exception:
                chk.toggled = callback
        elif hasattr(chk, "clicked"):
            try:
                chk.clicked.connect(callback)
            except Exception:
                chk.clicked = callback
        elif hasattr(chk, "onClicked"):
            chk.onClicked = callback

    def _update_log(self, text: str) -> None:
        if not self.is_headless:
            if self.lbl_status is not None:
                if hasattr(self.lbl_status, "setText"):
                    self.lbl_status.setText(self.status_message)
                else:
                    self.lbl_status.text = self.status_message
            if self.log_edit is not None:
                self.log_edit.setPlainText(text)

    def _init_gui(self) -> None:
        """Initialize GUI controls using KLayout Qt widgets."""
        self.dialog = pya.QDialog(self.parent)
        self.dialog.setWindowTitle("Universal Technology Stack Generator (XSection & 2.5D)")
        self.dialog.resize(650, 520)

        main_layout = pya.QVBoxLayout(self.dialog)

        # Title & instructions
        lbl_title = pya.QLabel("<b>Universal Technology Stack Generator</b>", self.dialog)
        lbl_desc = pya.QLabel(
            "Generate ILLUSTRATIVE .xs mask extrusions (NOT a fabrication process), "
            "native 2.5D scripts (.lym), and editable layer tables. "
            "For true process reconstruction, use a PDK-validated .xs recipe.",
            self.dialog
        )
        lbl_desc.setWordWrap(True)
        main_layout.addWidget(lbl_title)
        main_layout.addWidget(lbl_desc)

        # Group 1: Technology Selection
        grp_tech = pya.QGroupBox("Target Technology / Profile", self.dialog)
        layout_tech = pya.QVBoxLayout(grp_tech)
        self.tech_combo = pya.QComboBox(grp_tech)
        for t in self.available_technologies:
            self.tech_combo.addItem(f"{t['display']} [{t['id']}]")
        if hasattr(self.tech_combo, "currentIndexChanged"):
            try:
                self.tech_combo.currentIndexChanged.connect(self._on_tech_changed)
            except Exception:
                self.tech_combo.currentIndexChanged = self._on_tech_changed
        else:
            self.tech_combo.onCurrentIndexChanged = self._on_tech_changed
        layout_tech.addWidget(self.tech_combo)
        main_layout.addWidget(grp_tech)

        # Group 2: Output Formats & Options
        grp_opts = pya.QGroupBox("Generation Targets", self.dialog)
        layout_opts = pya.QVBoxLayout(grp_opts)
        self.chk_xs = pya.QCheckBox("Emit ILLUSTRATIVE XSection geometry (.xs) — not foundry-validated", grp_opts)
        self.chk_xs.setChecked(False)
        self._connect_chk(self.chk_xs, lambda checked: setattr(self, "_emit_xs", bool(checked)))
        layout_opts.addWidget(self.chk_xs)

        self.chk_25d = pya.QCheckBox("Emit KLayout 2.5D View Macro (.lym)", grp_opts)
        self.chk_25d.setChecked(True)
        self._connect_chk(self.chk_25d, lambda checked: setattr(self, "_emit_25d", bool(checked)))
        layout_opts.addWidget(self.chk_25d)

        self.chk_json = pya.QCheckBox("Emit AutoStack JSON Layer Table (.json)", grp_opts)
        self.chk_json.setChecked(True)
        self._connect_chk(self.chk_json, lambda checked: setattr(self, "_emit_json", bool(checked)))
        layout_opts.addWidget(self.chk_json)
        main_layout.addWidget(grp_opts)

        # Group 3: Output Destination
        grp_dest = pya.QGroupBox("Output Directory", self.dialog)
        layout_dest = pya.QHBoxLayout(grp_dest)
        self.out_dir_input = pya.QLineEdit(str(self.output_dir), grp_dest)
        try:
            signal = self.out_dir_input.textChanged
            handler = lambda value: setattr(self, "output_dir", Path(str(value)))
            if callable(getattr(signal, "connect", None)):
                signal.connect(handler)
            else:
                self.out_dir_input.textChanged = handler
        except (AttributeError, TypeError):
            pass
        layout_dest.addWidget(self.out_dir_input)
        self.btn_browse = pya.QPushButton("Browse...", grp_dest)
        self._connect_btn(self.btn_browse, self._on_browse_output)
        layout_dest.addWidget(self.btn_browse)
        main_layout.addWidget(grp_dest)

        # Action Buttons
        btn_row = pya.QHBoxLayout()
        self.btn_generate = pya.QPushButton("⚡ Generate Stack Files", self.dialog)
        self.btn_generate.setStyleSheet("font-weight: bold; background-color: #235d9b; color: white; padding: 6px;")
        self._connect_btn(self.btn_generate, self.run_generation)
        btn_row.addWidget(self.btn_generate)

        btn_close = pya.QPushButton("Close", self.dialog)
        self._connect_btn(btn_close, self.close)
        btn_row.addWidget(btn_close)
        main_layout.addLayout(btn_row)

        # Log & Status
        self.lbl_status = pya.QLabel("Status: Ready", self.dialog)
        main_layout.addWidget(self.lbl_status)
        self.log_edit = pya.QPlainTextEdit(self.dialog)
        self.log_edit.setReadOnly(True)
        main_layout.addWidget(self.log_edit)

    def _on_tech_changed(self, index: int = 0) -> None:
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = qt_int(self.tech_combo, "currentIndex", 0)
        if 0 <= index < len(self.available_technologies):
            self._selected_tech = self.available_technologies[index]["id"]

    def _on_browse_output(self) -> None:
        try:
            chosen = pya.QFileDialog.getExistingDirectory(
                self.dialog, "Select Output Directory", str(self.output_dir)
            )
            if chosen:
                self.set_output_directory(chosen)
        except Exception:
            pass

    def show(self) -> None:
        if not self.is_headless and self.dialog is not None:
            self.dialog.show()

    def close(self) -> None:
        if not self.is_headless and self.dialog is not None:
            self.dialog.hide()

    def exec_(self) -> int:
        if not self.is_headless and self.dialog is not None:
            return self.dialog.exec_()
        return 0

