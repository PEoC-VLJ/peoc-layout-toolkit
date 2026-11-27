"""PEoC Layout Toolkit: floating multilingual KLayout research workspace.

Runs on KLayout's embedded Qt5/Python interpreter. In particular, KLayout
uses assignable signal callbacks rather than PyQt's .connect() syntax.
"""
import json
import os
import shutil
import traceback
from pathlib import Path

import klayout.QtCore
import klayout.QtGui
import klayout.QtWidgets
import klayout.lay as kly
from klayout.QtCore import QTimer
from klayout.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel, QPushButton, QComboBox,
    QTabWidget, QWidget, QPlainTextEdit, QCheckBox, QDockWidget, QScrollArea, QSplitter
)

try:
    from klayout.QtWidgets import QApplication
except ImportError:
    QApplication = None  # Keep mock bindings / minimal Qt builds working.

from peoc_toolkit_core import (
    VERSION, generic_profile, build_d25, load_profile, save_profile
)
from peoc_toolkit_guide import layout_snapshot, compare_snapshots, next_step
from peoc_toolkit_i18n import translate
from peoc_toolkit_profiles import ProfileStore
from peoc_toolkit_profile_ui import ProfileManagerUI
from peoc_toolkit_connectivity_ui import ConnectivityUI
from peoc_toolkit_tools_ui import ToolsUI
from peoc_toolkit_resistance_ui import ResistanceUI
from peoc_toolkit_device_ui import DeviceUI
from peoc_toolkit_qtcompat import qt_get, qt_str, qt_int, qt_float, qt_bool
from peoc_toolkit_navigation import MAIN_NAV

_resources = Path(__file__).resolve().parent
if _resources.name == "src" and not (_resources / "pyproject.toml").is_file() and (_resources.parent / "pyproject.toml").is_file():
    _resources = _resources.parent

if (_resources / "resources" / "peoc_gf180_default.json").is_file():
    _resources = _resources / "resources"

HOME = Path(os.environ.get("KLAYOUT_HOME") or (Path.home() / ("KLayout" if os.name == "nt" else ".klayout")))
STATE_DIR = HOME / "peoc_toolkit"
PROFILE_FILE = STATE_DIR / "profiles" / "gf180mcu_educational_profile.json"
SETTINGS_FILE = STATE_DIR / "preferences.json"
D25_OUTPUT = HOME / "d25" / "PEoC_Generated_2p5D.lyd25"
_CONTROLLER = None  # Keeps the dialog, timer and signal callbacks alive across macro runs.


def _profile():
    if not PROFILE_FILE.is_file():
        template = _resources / "peoc_gf180_default.json"
        if not template.is_file():
            raise FileNotFoundError("GF180MCU technology profile not found: " + str(template))
        PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(str(template), str(PROFILE_FILE))
    return load_profile(PROFILE_FILE)


def _load_settings():
    try:
        val = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {
            "language": val.get("language") if val.get("language") in ("en", "es", "nl") else "en",
            "auto_watch": bool(val.get("auto_watch", True)),
            "active_profile": str(val.get("active_profile") or "gf180mcu_educational_profile"),
            "window_width": int(val.get("window_width", 1100)),
            "window_height": int(val.get("window_height", 780)),
        }
    except (OSError, ValueError, TypeError):
        return {"language": "en", "auto_watch": True, "active_profile": "gf180mcu_educational_profile",
                "window_width":1100,"window_height":780}


def _save_settings(values):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    tmp.replace(SETTINGS_FILE)


def _active_context():
    application = kly.Application.instance()
    main_window = application.main_window() if application else None
    view = main_window.current_view() if main_window else None
    if not view:
        return None
    cell_view = view.active_cellview()
    if not cell_view or cell_view.layout() is None or cell_view.cell is None:
        return None
    return cell_view.layout(), cell_view.cell


def _xsection_search():
    # Detect package files if present. This does not prove successful installation.
    hits = []
    for root in (HOME / 'salt', HOME / 'macros', HOME / 'pymacros'):
        if not root.is_dir():
            continue
        try:
            for path in root.rglob('*xsection*'):
                if path.is_dir() or path.suffix.lower() in ('.lym', '.xs', '.rb'):
                    hits.append(str(path))
                    if len(hits) >= 3:
                        return hits
        except OSError:
            continue
    return hits


# Focused workflow strings; keep all three product languages available.
FLOW_TEXT = {
 'en': {
  'nav_header':'WORKSPACE', 'nav_guide':'1 · Workflow', 'nav_profiles':'2 · Technology',
  'nav_stack':'3 · 2.5D geometry', 'nav_xsection':'XSection · Cross-section', 'nav_device':'4 · Device analysis',
  'nav_tools':'More tools', 'nav_connectivity':'Advanced · Nets',
  'nav_analyzer':'Advanced · Metal sheet', 'nav_dependencies':'Setup checks', 'nav_about':'About',
  'floating_tip':'Independent floating window: you can resize or move it while editing KLayout.',
  'workflow_title':'WHAT TO DO NEXT · choose an action below',
  'open_profile':'2 · View / edit layer heights and materials',
  'open_stack':'3 · Generate and open 2.5D geometry (optional)',
  'confirm_stack':'Looks correct → continue', 'skip_stack':'Skip 2.5D → continue',
  'inspect_mos':'4 · Inspect layout geometry', 'solve_mos':'4 · Single-MOS DC solve (legacy)',
  'status_open':'Open a cell', 'status_layout':'Layout found',
  'status_view_ok':'Visual check passed / skipped', 'status_view_optional':'2.5D review optional',
  'status_inspected':'Layout inspected', 'status_not_inspected':'Layout not inspected',
  'status_solved':'DC solved', 'step_view_waiting':'2.5D script saved. Rotate the 2.5D view if desired; to change layer heights, open Technology → edit Z start/height → Validate & Save → regenerate. If it looks right, click “Looks correct → continue”. You may also skip the 2.5D preview.',
  'step_ready_inspect':'Next: inspect layer geometry and mask roles. Electrical analysis is available only for supported device models; 2.5D is not an electrical simulation.',
  'step_inspected':'Next: use 4 · Device analysis for the power-switch inspector. The educational single-MOSFET mode is available in the second tab.',
  'step_solved':'Analysis ready: inspect effective R_ON, current-density map and limitations; change S/D or parameters and solve again.',
  'step_generate_optional':'Choose Technology to edit layer heights, or generate a 2.5D view for visual inspection (optional). Continue with transistor inspection whenever ready.',
  'step_geometry_only':'Geometry inspected. Use 4 · Device analysis for supported models, or More tools → Connectivity for metal-only checks. Mask detection does not establish Source/Drain.',
  'stack_help':'To EDIT the layer stack: Technology → choose the profile → change Z start/height or material → Validate & Save → Generate & Run again. A 2.5D picture is not an electrical connection check.',
 },
 'es': {
  'nav_header':'ESPACIO DE TRABAJO', 'nav_guide':'1 · Flujo guiado', 'nav_profiles':'2 · Tecnología',
  'nav_stack':'3 · Geometría 2.5D', 'nav_xsection':'XSection · Sección', 'nav_device':'4 · Análisis de dispositivos',
  'nav_tools':'Más herramientas', 'nav_connectivity':'Avanzado · Redes',
  'nav_analyzer':'Avanzado · Lámina metálica', 'nav_dependencies':'Dependencias', 'nav_about':'Acerca de',
  'floating_tip':'Ventana flotante independiente: puedes moverla y redimensionarla mientras editas KLayout.',
  'workflow_title':'SIGUIENTE ACCIÓN · elige una de las opciones',
  'open_profile':'2 · Ver/editar alturas y materiales',
  'open_stack':'3 · Generar y abrir geometría 2.5D (opcional)',
  'confirm_stack':'La geometría está bien → continuar', 'skip_stack':'Omitir 2.5D → continuar',
  'inspect_mos':'4 · Inspeccionar geometría', 'solve_mos':'4 · Solver DC de un MOS (educativo)',
  'status_open':'Abre una celda', 'status_layout':'Layout detectado',
  'status_view_ok':'Revisión visual completada/omitida', 'status_view_optional':'Revisión 2.5D opcional',
  'status_inspected':'Layout inspeccionado', 'status_not_inspected':'Layout sin inspeccionar',
  'status_solved':'DC resuelto',
  'step_view_waiting':'Script 2.5D guardado. Puedes rotar el visor. Para cambiar alturas: Tecnología → edita Z start/height → Validate & Save → regenera. Si parece correcto, pulsa “La geometría está bien → continuar” o puedes omitir la vista.',
  'step_ready_inspect':'Siguiente: inspecciona geometrías y funciones de máscaras. El análisis eléctrico solo está disponible para dispositivos compatibles; 2.5D no es una simulación.',
  'step_inspected':'Siguiente: usa 4 · Análisis de dispositivos para abrir el inspector del power switch. El MOSFET individual educativo está en la segunda subpestaña.',
  'step_solved':'Análisis disponible: revisa R_ON equivalente, mapa de densidad de corriente y limitaciones. Puedes modificar parámetros y recalcular.',
  'step_generate_optional':'Puedes editar alturas en Tecnología y generar una vista 2.5D opcional. También puedes pasar directamente a inspeccionar el transistor.',
  'step_geometry_only':'Geometría inspeccionada. Usa 4 · Análisis de dispositivos para modelos compatibles o Más herramientas → Conectividad. Detectar máscaras no identifica Source/Drain.',
  'stack_help':'Para EDITAR el stack: Tecnología → selecciona perfil → modifica Z start/height o material → Validate & Save → genera 2.5D otra vez. La vista no valida la conexión eléctrica.',
 },
 'nl': {
  'nav_header':'WERKRUIMTE', 'nav_guide':'1 · Werkstroom', 'nav_profiles':'2 · Technologie',
  'nav_stack':'3 · 2.5D-geometrie', 'nav_xsection':'XSection · Doorsnede', 'nav_device':'4 · Apparaatanalyse',
  'nav_tools':'Extra hulpmiddelen', 'nav_connectivity':'Geavanceerd · Netten',
  'nav_analyzer':'Geavanceerd · Metaallaag', 'nav_dependencies':'Afhankelijkheden', 'nav_about':'Over',
  'floating_tip':'Onafhankelijk zwevend venster: je kunt het verplaatsen terwijl je in KLayout werkt.',
  'workflow_title':'VOLGENDE ACTIE · kies hieronder',
  'open_profile':'2 · Laaghoogtes/materialen aanpassen',
  'open_stack':'3 · 2.5D-geometrie maken/openen (optioneel)',
  'confirm_stack':'Geometrie klopt → verder', 'skip_stack':'2.5D overslaan → verder',
  'inspect_mos':'4 · Layoutgeometrie controleren', 'solve_mos':'4 · DC-berekening enkele MOS (educatief)',
  'status_open':'Open een cel', 'status_layout':'Layout gevonden',
  'status_view_ok':'Visuele controle afgerond/overgeslagen', 'status_view_optional':'2.5D-controle optioneel',
  'status_inspected':'Layout gecontroleerd', 'status_not_inspected':'Layout niet gecontroleerd',
  'status_solved':'DC berekend',
  'step_view_waiting':'2.5D-script opgeslagen. Draai de weergave indien gewenst. Laaghoogtes wijzigen: Technologie → Z start/height aanpassen → Validate & Save → opnieuw genereren. Klik daarna “Geometrie klopt → verder” of sla 2.5D over.',
  'step_ready_inspect':'Volgende stap: inspecteer geometrie en maskerfuncties. Elektrische analyse bestaat alleen voor ondersteunde modellen; 2.5D is geen elektrische simulatie.',
  'step_inspected':'Volgende stap: open 4 · Apparaatanalyse voor de power-switch-inspector. De educatieve enkele MOSFET staat op het tweede tabblad.',
  'step_solved':'Analyse beschikbaar: controleer effectieve R_ON, stroomdichtheid en beperkingen; pas parameters aan en herbereken.',
  'step_generate_optional':'Bewerk laaghoogtes via Technologie of genereer optioneel 2.5D. Je kunt ook meteen de transistor analyseren.',
  'step_geometry_only':'Geometrie gecontroleerd. Gebruik 4 · Apparaatanalyse voor ondersteunde modellen, of Extra hulpmiddelen → Connectiviteit. Maskers bepalen geen Source/Drain.',
  'stack_help':'Laagstack BEWERKEN: Technologie → profiel kiezen → Z start/height of materiaal wijzigen → Validate & Save → 2.5D opnieuw uitvoeren. Het beeld valideert geen elektrische verbinding.',
 }
}


class ToolkitController:
    def __init__(self, parent):
        self.STATE_DIR = STATE_DIR
        self.settings = _load_settings()
        self.lang = self.settings['language']
        self.store = ProfileStore(STATE_DIR / 'profiles',
                                  _resources / 'peoc_gf180_default.json')
        self.dialog = QWidget()
        self.host = None
        self.last_view_signature = None
        self.docked = False
        self.dock_warning = ''
        self.view_review_signature = None
        self.mos_inspection_signature = None
        self.geometry_inspection_signature = None
        self.mos_solution_signature = None
        self.snapshot = None
        self.generated_signature = None
        self.profile_dirty = False
        self.history = []
        self._profile_updating = False
        self.output_message = ''
        self.last_warning = ''

        main = QVBoxLayout(self.dialog)
        try:main.setContentsMargins(7, 5, 7, 5)
        except Exception:pass
        head = QHBoxLayout()
        self.header = QLabel()
        head.addWidget(self.header)
        head.addStretch(1)
        self.language = QComboBox(self.dialog)
        try:self.language.setMaximumWidth(132)
        except Exception:pass
        self.language.addItem("English")
        self.language.addItem("Español")
        self.language.addItem("Nederlands")
        self.language.setCurrentIndex({'en': 0, 'es': 1, 'nl': 2}.get(self.lang, 0))
        head.addWidget(self.language)
        main.addLayout(head)

        self.caution = QLabel()
        self.caution.setWordWrap(True)
        main.addWidget(self.caution)

        # Reuse stable page indices while moving navigation into a persistent
        # sidebar: Tools is now the landing page, never a hidden far-right tab.
        workspace = QHBoxLayout()
        self.workspace_split = QSplitter(self.dialog)
        self.sidebar = QWidget(self.dialog)
        sidebar_layout = QVBoxLayout(self.sidebar)
        self.nav_heading = QLabel(self.sidebar)
        self.nav_heading.setWordWrap(True)
        sidebar_layout.addWidget(self.nav_heading)
        self.nav_buttons = {}
        # The workflow is the home screen. Specialist tools remain accessible
        # but are not presented as prerequisites for transistor analysis.
        self.nav_specs = list(MAIN_NAV)
        for name, idx in self.nav_specs:
            button = QPushButton(self.sidebar)
            button.setCheckable(True)
            button.clicked = (lambda checked, index=idx: self.navigate(index))
            sidebar_layout.addWidget(button)
            self.nav_buttons[name] = button
        sidebar_layout.addStretch(1)
        self.sidebar.setMinimumWidth(218)
        self.sidebar.setStyleSheet('QPushButton { text-align: left; padding: 9px; border: 1px solid #aab3bf; border-radius: 5px; } QPushButton:checked { background-color: #235d9b; color: white; font-weight: bold; border-color: #235d9b; } QPushButton:hover:!checked { background-color: #e3ebf6; }')
        self.sidebar.setMaximumWidth(258)
        self.workspace_split.addWidget(self.sidebar)
        self.tabs = QTabWidget(self.dialog)
        self.workspace_split.addWidget(self.tabs)
        # A scrollable workspace keeps controls reachable on laptop screens
        # even if Windows has an always-visible taskbar or 125% DPI scaling.
        try:self.workspace_split.setMinimumHeight(550)
        except Exception:pass
        self.workspace_scroll = QScrollArea(self.dialog)
        self.workspace_scroll.setWidgetResizable(True)
        self.workspace_scroll.setWidget(self.workspace_split)
        workspace.addWidget(self.workspace_scroll)
        main.addLayout(workspace)
        self._create_guide_tab()       # 0
        self._create_stack_tab()       # 1
        self._create_profile_tab()     # 2
        self._create_connectivity_tab()# 3
        self._create_tools_tab()       # 4
        self._create_dependency_tab()  # 5
        self._create_about_tab()       # 6
        self._create_resistance_tab()   # 7
        self._create_device_tab()       # 8
        self._create_xsection_tab()     # 9
        self._create_power_switch_tab()  # device subview, not a sidebar page
        try:
            self.tabs.tabBar().hide()
        except Exception:
            pass  # Version-specific fallback retains normal tab navigation.
        self.navigate(0)

        foot = QHBoxLayout()
        self.auto = QCheckBox(self.dialog)
        self.auto.setChecked(self.settings['auto_watch'])
        foot.addWidget(self.auto)
        self.reset_window = QPushButton('Reset window size / layout',self.dialog)
        self.reset_window.clicked=lambda checked:self.reset_window_layout()
        foot.addWidget(self.reset_window)
        self.close_button = QPushButton(self.dialog)
        foot.addWidget(self.close_button)
        main.addLayout(foot)

        self.timer = QTimer(self.dialog)
        self.timer.timeout = lambda: self.poll(silent=True)

        # KLayout binding signals are writable callback properties.
        self.language.currentIndexChanged = lambda index: self.change_language(index)
        self.auto.toggled = lambda checked: self.toggle_watch(checked)
        self.close_button.clicked = lambda checked: self.hide_and_save()
        self.scan_guide.clicked = lambda checked: self.poll(silent=False)
        self.workflow_profile.clicked = lambda checked: self.navigate(2)
        self.workflow_stack.clicked = lambda checked: self.navigate(1)
        self.workflow_precision.clicked = lambda checked: self.select_device_mode('power_switch')
        self.workflow_confirm.clicked = lambda checked: self.confirm_stack()
        self.workflow_skip.clicked = lambda checked: self.skip_stack()
        self.scan_stack.clicked = lambda checked: self.poll(silent=False)
        self.mode.currentIndexChanged = lambda index: self.refresh_guide()
        self.generate.clicked = lambda checked: self.generate_script(run=False)
        self.generate_run.clicked = lambda checked: self.generate_script(run=True)
        self.dep_refresh.clicked = lambda checked: self.refresh_dependencies()

        self._attach_host(parent)
        self.connectivity_ui.reload_rules()
        self.retranslate()
        self.poll(silent=False)
        self.refresh_dependencies()

    def _attach_host(self, parent):
        """Always use a separate top-level modeless window, per user preference.

        No QDockWidget or main-window right sidebar. The controller owns the
        dialog so reopening Tools -> Toolkit focuses the same window.
        """
        frame = QDialog()  # deliberately NOT parented to KLayout's dock host
        frame.setModal(False)
        layout = QVBoxLayout(frame)
        layout.addWidget(self.dialog)
        w,h=self._screen_safe_size(self.settings.get('window_width',960),
                                    self.settings.get('window_height',650))
        frame.resize(w,h)
        self.host = frame
        self.docked = False
        try:
            self.workspace_split.setSizes([236,885])
        except Exception:
            pass

    def hide_and_save(self):
        try:
            w=self.host.width
            h=self.host.height
            self.settings['window_width']=int(w() if callable(w) else w)
            self.settings['window_height']=int(h() if callable(h) else h)
            _save_settings(self.settings)
        except Exception:
            pass
        self.host.hide()

    def reset_window_layout(self):
        w,h=self._screen_safe_size(960,650)
        self.host.resize(w,h)
        try:self.workspace_split.setSizes([236,max(400,w-256)])
        except Exception:pass

    @staticmethod
    def _screen_safe_size(width,height):
        """Honor available screen geometry rather than full desktop size."""
        def number(value):return int(value() if callable(value) else value)
        try:
            if QApplication is None:raise RuntimeError('No QApplication desktop binding.')
            desktop=QApplication.desktop()
            geometry=desktop.availableGeometry()
            cap_w=max(580,number(geometry.width)-60)
            cap_h=max(400,number(geometry.height)-80)
        except Exception:
            cap_w,cap_h=1120,660
        return (min(max(600,int(width)),cap_w),
                min(max(420,int(height)),cap_h))

    def profile_selection_changed(self, key):
        self.settings['active_profile'] = key
        try:
            _save_settings(self.settings)
        except OSError as exc:
            self.last_warning = str(exc)
        self.generated_signature = None
        self.view_review_signature = None
        self.mos_inspection_signature = None
        self.geometry_inspection_signature = None
        self.mos_solution_signature = None
        if hasattr(self, 'connectivity_ui'):
            self.connectivity_ui.reload_rules()
        if hasattr(self, 'resistance_ui'):
            self.resistance_ui.result = None
            self.resistance_ui.scene.clear()
            self.resistance_ui.summary.setPlainText(self.t('r_stale'))
            self.resistance_ui.refresh_layers()
        if hasattr(self, 'device_ui'):
            self.device_ui.grid = None
            self.device_ui.topology = None
            self.device_ui.result = None
            self.device_ui.scene.clear()
        if hasattr(self, 'profile_manager'):
            self.refresh_guide()

    def selected_profile(self):
        return self.store.load(self.profile_manager.key)

    def t(self, message_id, **format_values):
        """Translate a message, including templates with a {key} field.

        Using `key` for the message identifier clashed with formatting
        `t("layer_status", key="34/0", ...)` from Guided workflow.
        """
        return translate(message_id, self.lang, **format_values)

    def _create_guide_tab(self):
        tab = QWidget(self.tabs)
        box = QVBoxLayout(tab)
        self.state_title = QLabel(tab)
        box.addWidget(self.state_title)
        self.state = QPlainTextEdit(tab)
        self.state.setReadOnly(True)
        self.state.setMaximumHeight(155)
        box.addWidget(self.state)
        self.next_title = QLabel(tab)
        box.addWidget(self.next_title)
        self.next_action = QLabel(tab)
        self.next_action.setWordWrap(True)
        box.addWidget(self.next_action)
        # A visible action path; generating a view is OPTIONAL rather than
        # a dead-end state. The steps work even when the native viewer is closed.
        self.workflow_title = QLabel(tab)
        box.addWidget(self.workflow_title)
        self.workflow_state = QLabel(tab)
        self.workflow_state.setWordWrap(True)
        box.addWidget(self.workflow_state)
        self.workflow_profile = QPushButton(tab)
        self.workflow_stack = QPushButton(tab)
        self.workflow_confirm = QPushButton(tab)
        self.workflow_skip = QPushButton(tab)
        self.workflow_precision = QPushButton(tab)
        for button in (self.workflow_profile,self.workflow_stack,
                       self.workflow_confirm,self.workflow_skip,
                       self.workflow_precision):
            button.setMinimumHeight(31)
            box.addWidget(button)
        self.history_title = QLabel(tab)
        box.addWidget(self.history_title)
        self.changelog = QPlainTextEdit(tab)
        self.changelog.setReadOnly(True)
        self.changelog.setMaximumHeight(110)
        box.addWidget(self.changelog)
        self.monitor_limit = QLabel(tab)
        self.monitor_limit.setWordWrap(True)
        box.addWidget(self.monitor_limit)
        self.scan_guide = QPushButton(tab)
        box.addWidget(self.scan_guide)
        self.tabs.addTab(tab, "")

    def _create_stack_tab(self):
        tab = QWidget(self.tabs)
        box = QVBoxLayout(tab)
        chooser = QHBoxLayout()
        self.mode_label = QLabel(tab)
        chooser.addWidget(self.mode_label)
        self.mode = QComboBox(tab)
        self.mode.addItem("Technology profile")
        self.mode.addItem("Universal")
        chooser.addWidget(self.mode)
        box.addLayout(chooser)
        self.stack_info = QPlainTextEdit(tab)
        self.stack_info.setReadOnly(True)
        box.addWidget(self.stack_info)
        buttons = QHBoxLayout()
        self.scan_stack = QPushButton(tab)
        self.generate = QPushButton(tab)
        self.generate_run = QPushButton(tab)
        for btn in (self.scan_stack, self.generate, self.generate_run):
            buttons.addWidget(btn)
        box.addLayout(buttons)
        self.path_label = QLabel(tab)
        self.path_label.setWordWrap(True)
        box.addWidget(self.path_label)
        self.tabs.addTab(tab, "")

    def _create_profile_tab(self):
        tab = QWidget(self.tabs)
        box = QVBoxLayout(tab)
        self.profile_manager = ProfileManagerUI(tab, self.store, self.settings,
                                                self.profile_selection_changed)
        box.addWidget(self.profile_manager.widget)
        self.tabs.addTab(tab, '')

    def _create_connectivity_tab(self):
        self.connectivity_ui = ConnectivityUI(self.tabs, self)
        self.tabs.addTab(self.connectivity_ui.tab, '')

    def _create_tools_tab(self):
        self.tools_ui = ToolsUI(self.tabs, self)
        self.tabs.addTab(self.tools_ui.tab, '')

    def _create_resistance_tab(self):
        self.resistance_ui = ResistanceUI(self.tabs, self)
        self.tabs.addTab(self.resistance_ui.tab, '')

    def _create_device_tab(self):
        """One Device Analysis page with two models and no duplicated launcher."""
        self.analysis_tabs = QTabWidget(self.tabs)
        self.device_ui = DeviceUI(self.analysis_tabs, self)
        self.analysis_tabs.addTab(self.device_ui.tab, '')  # educational, later index 1
        self.tabs.addTab(self.analysis_tabs, '')            # stable internal page 8

    def select_device_mode(self, mode='power_switch'):
        self.navigate(8)
        self.analysis_tabs.setCurrentIndex(0 if mode == 'power_switch' else 1)

    def _create_xsection_tab(self):
        from peoc_toolkit_xsection_ui import XSectionUI
        self.xsection_ui = XSectionUI(self.tabs)
        self.tabs.addTab(self.xsection_ui.widget, '')

    def _create_power_switch_tab(self):
        """Primary device view: one entry to the full extractor and its analyses.

        Mesh, EM, thermal and report actions remain inside the extractor dialog,
        not duplicated on its launch page or in More tools.
        """
        tab = QWidget(self.analysis_tabs)
        box = QVBoxLayout(tab)
        self.power_title = QLabel(tab)
        box.addWidget(self.power_title)
        self.power_intro = QLabel(tab)
        self.power_intro.setWordWrap(True)
        box.addWidget(self.power_intro)
        self.power_steps = QLabel(tab)
        self.power_steps.setWordWrap(True)
        box.addWidget(self.power_steps)
        self.btn_launch_ps = QPushButton(tab)
        self.btn_launch_ps.setMinimumHeight(43)
        self.btn_launch_ps.setStyleSheet(
            'font-weight: bold; background-color: #235d9b; color: white;'
            ' border-radius: 4px; padding: 8px;'
        )
        self.btn_launch_ps.clicked = lambda checked: self.open_power_switch_extractor()
        box.addWidget(self.btn_launch_ps)
        self.power_note = QLabel(tab)
        self.power_note.setWordWrap(True)
        box.addWidget(self.power_note)
        self.ps_status = QPlainTextEdit(tab)
        self.ps_status.setReadOnly(True)
        self.ps_status.setMaximumHeight(165)
        box.addWidget(self.ps_status)
        box.addStretch(1)
        self.analysis_tabs.insertTab(0, tab, '')
        self.analysis_tabs.setCurrentIndex(0)

    def _run_tab_mesh_solve(self):
        try:
            dlg = self.open_power_switch_extractor()
            if dlg:
                res = dlg.run_delaunay_mesh_solve()
                if hasattr(self, 'ps_status') and res:
                    self.ps_status.setPlainText(
                        f"2D Delaunay Mesh Solved:\n"
                        f"  Resistance: {res.resistance_ohm:.4f} Ohm\n"
                        f"  Current: {res.current_A * 1e3:.3f} mA at Vds={res.v_applied_V:.3f} V\n"
                        f"  Conservation Error: {res.conservation_error * 100:.4f}% ({res.iterations} CG iters)"
                    )
        except Exception as exc:
            if hasattr(self, 'ps_status'):
                self.ps_status.setPlainText(f"Mesh solve error: {exc}")

    def _run_tab_em_analysis(self):
        try:
            dlg = self.open_power_switch_extractor()
            if dlg:
                rep = dlg.run_em_analysis()
                if hasattr(self, 'ps_status') and rep:
                    status_str = "PASS" if rep.passed_em else "VIOLATIONS DETECTED"
                    self.ps_status.setPlainText(
                        f"Electromigration (EM) Analysis: {status_str}\n"
                        f"  Peak Current Density Jpeak: {rep.j_peak_vol_ma_cm2:.3f} MA/cm2 (Limit: {rep.j_max_limit_ma_cm2:.2f})\n"
                        f"  Current Crowding Factor: {rep.current_crowding_factor:.2f}x\n"
                        f"  Hotspots Detected: {len(rep.hotspots)}"
                    )
        except Exception as exc:
            if hasattr(self, 'ps_status'):
                self.ps_status.setPlainText(f"EM analysis error: {exc}")

    def _run_tab_thermal_solve(self):
        try:
            dlg = self.open_power_switch_extractor()
            if dlg:
                th = dlg.run_electro_thermal_solve()
                if hasattr(self, 'ps_status') and th:
                    status_str = "CONVERGED" if th.converged else "FAILED"
                    self.ps_status.setPlainText(
                        f"Electro-Thermal Coupled Solve: {status_str}\n"
                        f"  Cold R: {th.r_cold_ohm:.4f} Ohm -> Hot R: {th.r_hot_ohm:.4f} Ohm\n"
                        f"  Self-Heating Penalty: {th.delta_r_percent:+.2f}%\n"
                        f"  Peak Temperature: {th.t_peak_c:.1f} °C (Ambient: {th.t_ambient_c:.1f} °C)"
                    )
        except Exception as exc:
            if hasattr(self, 'ps_status'):
                self.ps_status.setPlainText(f"Thermal solve error: {exc}")

    def _run_tab_export_report(self):
        try:
            dlg = self.open_power_switch_extractor()
            if dlg:
                saved = dlg.export_signoff_report()
                if hasattr(self, 'ps_status') and saved:
                    self.ps_status.setPlainText(f"Sign-off report exported:\n  {saved}")
        except Exception as exc:
            if hasattr(self, 'ps_status'):
                self.ps_status.setPlainText(f"Export report error: {exc}")

    def open_power_switch_extractor(self):
        """Launch or focus the PowerSwitchExtractionDialog with active layout context."""
        try:
            from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
            from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader

            context = _active_context()
            loader = LayoutLoader(layout=context[0]) if context else None
            parent_win = getattr(self, 'dialog', None)

            if not hasattr(self, '_power_switch_dialog') or self._power_switch_dialog is None:
                self._power_switch_dialog = PowerSwitchExtractionDialog(parent=parent_win, layout_input=loader)
            else:
                if loader:
                    self._power_switch_dialog.set_layout(loader)

            self._power_switch_dialog.show()
            if hasattr(self, 'ps_status') and loader:
                cells = loader.metadata().cell_names
                self.ps_status.setPlainText(
                    f"Active Layout: {loader.file_path or 'In-Memory Layout'}\n"
                    f"DBU: {loader.dbu} um\n"
                    f"Top Cell: {loader.metadata().top_cell_name}\n"
                    f"Cell Count: {len(cells)}\n"
                    f"Transistor Candidate: {self._power_switch_dialog.get_selected_cell() or 'None'}\n"
                    f"Selected PDK Profile: {self._power_switch_dialog.get_selected_profile_key()}"
                )
            return self._power_switch_dialog
        except Exception as exc:
            print(f"Failed to open Power Switch Extractor dialog: {exc}")
            import traceback
            traceback.print_exc()
            return None

    def open_tech_generator(self):
        """Open or focus the Universal Technology Stack Generator dialog."""
        try:
            from klayout_power_switch_extractor.ui.dialogs import TechnologyStackGeneratorDialog
            parent_win = getattr(self, 'dialog', None)
            if not hasattr(self, '_tech_generator_dialog') or self._tech_generator_dialog is None:
                self._tech_generator_dialog = TechnologyStackGeneratorDialog(parent=parent_win)
            if hasattr(self, 'profile_manager') and hasattr(self.profile_manager, 'key'):
                self._tech_generator_dialog.set_selected_technology(self.profile_manager.key)
            self._tech_generator_dialog.show()
            return self._tech_generator_dialog
        except Exception as exc:
            print(f"Failed to open Tech Stack Generator dialog: {exc}")
            import traceback
            traceback.print_exc()
            return None

    def navigate(self, idx):
        self.tabs.setCurrentIndex(idx)
        for label, target in self.nav_specs:
            checked = target == idx or (label == 'nav_tools' and idx in (3, 7, 9))
            self.nav_buttons[label].setChecked(checked)
        if idx == 7 and hasattr(self, 'resistance_ui'):
            self.resistance_ui.refresh_layers()

    def active_context(self):
        return _active_context()

    def _create_dependency_tab(self):
        tab = QWidget(self.tabs)
        box = QVBoxLayout(tab)
        self.dep_text = QPlainTextEdit(tab)
        self.dep_text.setReadOnly(True)
        box.addWidget(self.dep_text)
        self.dep_refresh = QPushButton(tab)
        box.addWidget(self.dep_refresh)
        self.tabs.addTab(tab, "")

    def _create_about_tab(self):
        tab = QWidget(self.tabs)
        box = QVBoxLayout(tab)
        self.about = QPlainTextEdit(tab)
        self.about.setReadOnly(True)
        box.addWidget(self.about)
        self.tabs.addTab(tab, "")

    def _device_text(self, key):
        text = {
            'en': {
                'power_tab': 'Power switch analysis',
                'legacy_tab': 'Single MOSFET · educational',
                'power_title': '<h3>Power switch analysis</h3>',
                'power_intro': 'Use the geometry-aware extractor for switch layouts and multi-finger devices. Select the technology and switch cell within the inspector.',
                'power_steps': '1. Open a GDS/cell in KLayout.\n2. Open the extractor and verify its PDK and terminal assignment.\n3. Run R_ON, Mesh, EM or Electro-Thermal from that same window.\n4. Inspect and export the results.',
                'power_launch': 'Open Power Switch Extractor…',
                'workflow_launch': '4 · Analyze device / power switch',
                'power_note': 'Mesh, EM, Electro-Thermal and report export live inside the inspector. No duplicate analysis buttons here. Physical sign-off requires validated PDK models and DRC/LVS.',
            },
            'es': {
                'power_tab': 'Análisis de power switch',
                'legacy_tab': 'MOSFET individual · educativo',
                'power_title': '<h3>Análisis de power switch</h3>',
                'power_intro': 'Usa el extractor geométrico para power switches y dispositivos multifinger. Selecciona la tecnología y la celda dentro del inspector.',
                'power_steps': '1. Abre un GDS/celda en KLayout.\n2. Abre el extractor y verifica PDK y terminales.\n3. Ejecuta R_ON, Mesh, EM o Electro-Thermal en esa ventana.\n4. Examina y exporta los resultados.',
                'power_launch': 'Abrir Power Switch Extractor…',
                'workflow_launch': '4 · Analizar dispositivo / power switch',
                'power_note': 'Mesh, EM, Electro-Thermal e informes están dentro del inspector. La validación física necesita modelos PDK y DRC/LVS contrastados.',
            },
            'nl': {
                'power_tab': 'Power switch-analyse',
                'legacy_tab': 'Enkele MOSFET · educatief',
                'power_title': '<h3>Power switch-analyse</h3>',
                'workflow_launch': '4 · Apparaat / power switch analyseren',
                'power_intro': 'Gebruik de geometrische extractor voor power switches en multifinger-componenten. Kies technologie en cel in het inspectievenster.',
                'power_steps': '1. Open een GDS/cel in KLayout.\n2. Open de extractor; controleer PDK en aansluitingen.\n3. Voer R_ON, Mesh, EM of Electro-Thermal uit in hetzelfde venster.\n4. Bekijk en exporteer resultaten.',
                'power_launch': 'Open Power Switch Extractor…',
                'power_note': 'Mesh, EM, Electro-Thermal en rapportexport staan in het inspectievenster. Fysieke sign-off vereist gevalideerde PDK-modellen en DRC/LVS.',
            },
        }
        return text.get(self.lang, text['en'])[key]

    def retranslate(self):
        self.host.setWindowTitle(self.t('window') + ' | v' + VERSION)
        self.header.setText(self.t('title'))
        self.caution.setText(self.t('caution'))
        self.tabs.setTabText(0, self.t('tab_guide'))
        self.tabs.setTabText(1, self.t('tab_stack'))
        self.tabs.setTabText(2, self.t('tab_profile'))
        self.tabs.setTabText(3, self.t('tab_conn'))
        self.tabs.setTabText(4, self.t('tab_tools'))
        self.tabs.setTabText(5, self.t('tab_dep'))
        self.tabs.setTabText(6, self.t('tab_about'))
        self.tabs.setTabText(7, self.t('nav_analyzer'))
        self.tabs.setTabText(8, self.t('nav_device'))
        self.tabs.setTabText(9, self._flow_text('nav_xsection'))
        self.analysis_tabs.setTabText(0, self._device_text('power_tab'))
        self.analysis_tabs.setTabText(1, self._device_text('legacy_tab'))
        self.power_title.setText(self._device_text('power_title'))
        self.power_intro.setText(self._device_text('power_intro'))
        self.power_steps.setText(self._device_text('power_steps'))
        self.btn_launch_ps.setText(self._device_text('power_launch'))
        self.power_note.setText(self._device_text('power_note'))
        self.xsection_ui.retranslate(self.lang)
        self.device_ui.retranslate()
        self.nav_heading.setText(self._flow_text('nav_header'))
        for label, idx in self.nav_specs:
            self.nav_buttons[label].setText(self._flow_text(label))
        self.workflow_title.setText(self._flow_text('workflow_title'))
        self.workflow_precision.setText(self._device_text('workflow_launch'))
        for button,key in ((self.workflow_profile,'open_profile'),
                           (self.workflow_stack,'open_stack'),
                           (self.workflow_confirm,'confirm_stack'),
                           (self.workflow_skip,'skip_stack')):
            button.setText(self._flow_text(key))
        self.resistance_ui.retranslate()
        self.state_title.setText(self.t('cell_state'))
        self.next_title.setText(self.t('next'))
        self.history_title.setText(self.t('changes'))
        self.monitor_limit.setText(self.t('monitor_limit'))
        self.scan_guide.setText(self.t('scan'))
        self.scan_stack.setText(self.t('scan'))
        self.mode_label.setText(self.t('mode'))
        self.mode.setItemText(0, self.t('mode_profile'))
        self.mode.setItemText(1, self.t('generic'))
        self.generate.setText(self.t('generate'))
        self.generate_run.setText(self.t('generate_run'))
        self.path_label.setText(self._flow_text('stack_help') + '\n' + self.t('output') + ' ' + str(D25_OUTPUT))
        self.profile_manager.retranslate(self.lang)
        self.connectivity_ui.retranslate()
        self.tools_ui.retranslate()
        self.generate.setToolTip(self.t('generate_tooltip'))
        self.generate_run.setToolTip(self.t('generate_run_tooltip'))
        self.dep_refresh.setText(self.t('diag_refresh'))
        from pathlib import Path
        try:
            sources=(Path(__file__).resolve().parent/'PEoC_REFERENCES.md').read_text(encoding='utf-8')
        except OSError:
            sources='References file not installed; see project README.'
        self.about.setPlainText(self.t('about')+'\n\n--- SCIENTIFIC SOURCES / MODEL PROVENANCE ---\n'+sources)
        self.close_button.setText(self.t('close'))
        self.auto.setText(self.t('auto'))
        self.refresh_guide()
        self.refresh_dependencies()

    def change_language(self, index):
        language = ('en', 'es', 'nl')[index] if index in (0, 1, 2) else 'en'
        if language != self.lang:
            self.lang = language
            self.settings['language'] = language
            try:
                _save_settings(self.settings)
            except OSError as exc:
                self.last_warning = str(exc)
            self.retranslate()

    def toggle_watch(self, enabled):
        self.settings['auto_watch'] = bool(enabled)
        try:
            _save_settings(self.settings)
        except OSError as exc:
            self.last_warning = str(exc)
        if enabled and self.host.isVisible():
            self.timer.start(2500)
        else:
            self.timer.stop()

    def show(self):
        # Crucial: NO dialog.exec_() -- no nested/modal event loop.
        self.host.show()
        try:
            self.host.raise_()
            self.host.activateWindow()
        except Exception:
            pass
        if self.settings['auto_watch']:
            self.timer.start(2500)
        self.poll(silent=True)

    def log_event(self, event_code):
        if event_code:
            self.history.append(event_code)
            self.history = self.history[-16:]
            self.changelog.setPlainText('\n'.join('• ' + self.t('event_' + code) for code in self.history))

    def poll(self, silent=True):
        if silent and not self.host.isVisible():
            self.timer.stop()
            return
        try:
            context = _active_context()
            now = layout_snapshot(*context) if context else None
            changed = compare_snapshots(self.snapshot, now)
            self.snapshot = now
            if changed:
                self.view_review_signature = None
                self.mos_inspection_signature = None
                self.geometry_inspection_signature = None
                self.mos_solution_signature = None
            if changed and self.output_message:
                self.output_message = ''  # Do not leave a stale 'generated' result on screen.
            if changed and hasattr(self, 'connectivity_ui') and self.connectivity_ui.report is not None:
                self.connectivity_ui.report = None
                self.connectivity_ui.result.setPlainText(self.t('conn_stale'))
            if changed and hasattr(self, 'resistance_ui') and self.resistance_ui.result is not None:
                self.resistance_ui.result = None
                self.resistance_ui.scene.clear()
                self.resistance_ui.summary.setPlainText(self.t('r_stale'))
            if changed and hasattr(self,'device_ui') and self.device_ui.grid is not None:
                self.device_ui.grid = None
                self.device_ui.topology = None
                self.device_ui.result = None
                self.device_ui.scene.clear()
                self.device_ui.output.setPlainText('Layout geometry may have changed. Inspect again before solving.')
            self.log_event(changed)
            if changed or not silent:
                self.refresh_guide()
        except Exception as exc:
            # A cell can disappear while the user edits or switches tabs.
            # Never pop up repetitive modal dialogs from the watcher.
            self.last_warning = str(exc)
            if not silent:
                self.state.setPlainText(self.t('error', error=exc))

    def refresh_guide(self):
        snap = self.snapshot
        if snap is None:
            text = self.t('no_cell')
        else:
            try:
                profile = self.selected_profile()
                display_lines = [self.t('layer_status', key=key, name=name,
                    mapped=self.t('mapped', name=profile['layers'][key]['name'])
                    if key in profile['layers'] else self.t('unmapped'))
                    for key, name in snap['found'].items()]
                text = self.t('cell_info', cell=snap['cell'], count=len(snap['found']),
                              layers='\n'.join(display_lines))
                from peoc_toolkit_technology_guard import technology_mismatch
                mismatch = technology_mismatch(snap['found'], profile)
                if mismatch:
                    text += '\n\n' + mismatch
                if '112/1' in snap['found'] or ('55/0' in snap['found'] and '22/0' in snap['found']):
                    text += '\n' + self.t('suggest_gf')
                elif '1/0' in snap['found'] and '5/0' in snap['found'] and '8/0' in snap['found']:
                    text += '\n' + self.t('suggest_ihp')
                elif '68/20' in snap['found'] and '66/20' in snap['found']:
                    text += '\n' + self.t('suggest_sky')
            except Exception as exc:
                text = self.t('error', error=exc)
        self.state.setPlainText(text)
        self.stack_info.setPlainText(self.output_message or text)
        self.profile_manager.set_found(snap['found'] if snap else {})
        try:
            chosen_profile = self.selected_profile()
            mode_idx = qt_int(self.mode, 'currentIndex', 0)
            code, total, mapped = next_step(snap, chosen_profile,
                self.generated_signature, universal=(mode_idx == 1))
            if self.mos_solution_signature == snap['signature'] if snap else False:
                message = self._flow_text('step_solved')
            elif self.mos_inspection_signature == snap['signature'] if snap else False:
                message = self._flow_text('step_inspected')
            elif self.geometry_inspection_signature == snap['signature'] if snap else False:
                message = self._flow_text('step_geometry_only')
            elif self.view_review_signature == snap['signature'] if snap else False:
                message = self._flow_text('step_ready_inspect')
            elif code == 'view_25d':
                message = self._flow_text('step_view_waiting')
            elif code == 'generate':
                message = self._flow_text('step_generate_optional')
            else:
                message = self.t('step_' + code, count=total, mapped=mapped)
            self.next_action.setText(message)
        except Exception as exc:
            self.next_action.setText(self.t('error', error=exc))
        self.changelog.setPlainText('\n'.join('• ' + self.t('event_' + ev) for ev in self.history))
        self.refresh_workflow_buttons()

    def _flow_text(self, code):
        return FLOW_TEXT.get(self.lang, FLOW_TEXT['en']).get(code, FLOW_TEXT['en'].get(code, code))

    def refresh_workflow_buttons(self):
        snap = self.snapshot
        found = bool(snap and snap['found'])
        signature = snap['signature'] if snap else None
        self.workflow_profile.setEnabled(found)
        self.workflow_stack.setEnabled(found)
        self.workflow_confirm.setEnabled(found and self.generated_signature == signature)
        self.workflow_skip.setEnabled(found)
        self.workflow_precision.setEnabled(found)
        status = self._flow_text('status_layout') if found else self._flow_text('status_open')
        if found:
            status += '  ·  ' + (self._flow_text('status_view_ok') if self.view_review_signature == signature
                                else self._flow_text('status_view_optional'))
            status += '  ·  ' + (self._flow_text('status_inspected') if (self.mos_inspection_signature == signature or self.geometry_inspection_signature == signature)
                                else self._flow_text('status_not_inspected'))
            if self.mos_solution_signature == signature:
                status += '  ·  ' + self._flow_text('status_solved')
        self.workflow_state.setText(status)

    def confirm_stack(self):
        if not self.snapshot or self.generated_signature != self.snapshot['signature']:
            return
        self.view_review_signature = self.snapshot['signature']
        self.refresh_guide()

    def skip_stack(self):
        if not self.snapshot or not self.snapshot['found']:
            return
        self.view_review_signature = self.snapshot['signature']
        self.refresh_guide()

    def inspect_from_workflow(self):
        self.select_device_mode('single_mosfet_legacy')
        self.device_ui.load_layout()

    def solve_from_workflow(self):
        self.select_device_mode('single_mosfet_legacy')
        self.device_ui.run()

    def on_geometry_inspected(self):
        """Geometry-only audit completed, without claiming an electrical solution."""
        if self.snapshot:
            self.geometry_inspection_signature = self.snapshot['signature']
            self.mos_inspection_signature = None
            self.mos_solution_signature = None
            self.refresh_guide()

    def on_mos_inspected(self):
        if self.snapshot:
            self.mos_inspection_signature = self.snapshot['signature']
            self.geometry_inspection_signature = self.snapshot['signature']
            self.mos_solution_signature = None
            self.refresh_guide()

    def on_mos_solved(self):
        if self.snapshot:
            self.mos_solution_signature = self.snapshot['signature']
            self.refresh_guide()

    def on_mos_assignment_changed(self):
        self.mos_solution_signature = None
        self.refresh_guide()

    def generate_script(self, run=False):
        try:
            # Re-scan immediately to avoid using a stale timer state.
            self.poll(silent=False)
            if self.snapshot is None or not self.snapshot['found']:
                raise ValueError(self.t('no_cell'))
            mode_idx = qt_int(self.mode, 'currentIndex', 0)
            if mode_idx == 0 and self.profile_manager.dirty:
                raise ValueError(self.t('profile_dirty'))
            profile = (generic_profile(self.snapshot['found']) if mode_idx == 1
                       else self.selected_profile())
            if mode_idx == 0:
                from peoc_toolkit_technology_guard import assert_technology_match
                assert_technology_match(self.snapshot['found'], profile)
            xml, known, skipped = build_d25(profile, self.snapshot['found'])
            D25_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            D25_OUTPUT.write_text(xml, encoding='utf-8')
            self.generated_signature = self.snapshot['signature']
            self.log_event('generated')
            self.output_message = self.t('generated', path=D25_OUTPUT,
                known=', '.join(known), skipped=', '.join(skipped) or '-')
            self.refresh_guide()
            if run:
                self.host.hide()   # Do not block the editor when starting 2.5D.
                self.timer.stop()
                try:
                    kly.Macro(str(D25_OUTPUT)).run()
                    self.output_message += '\n' + self.t('generated_run')
                except Exception as exc:
                    self.output_message += '\n' + self.t('generated_manual') + '\n' + str(exc)
                finally:
                    self.host.show()
                    if self.settings['auto_watch']:
                        self.timer.start(2500)
                self.refresh_guide()
        except Exception as exc:
            self.output_message = self.t('error', error=exc)
            self.stack_info.setPlainText(self.output_message)
            print('PEoC Toolkit: ' + traceback.format_exc())

    def refresh_dependencies(self):
        lines = [self.t('diag_head')]
        try:
            context = _active_context()
            if context:
                snap = layout_snapshot(*context)
                lines.append(self.t('diag_cell_yes', cell=snap['cell'], count=len(snap['found'])))
            else:
                lines.append(self.t('diag_cell_no', error=self.t('no_cell')))
        except Exception as exc:
            lines.append(self.t('diag_cell_no', error=exc))
        lines += [self.t('diag_py'), self.t('diag_d25')]
        try:
            import klayout.db as db
            lines.append(self.t('diag_conn_yes' if hasattr(db, 'LayoutToNetlist') else 'diag_conn_no'))
        except Exception:
            lines.append(self.t('diag_conn_no'))
        try:
            active = self.store.path(self.profile_manager.key)
            self.selected_profile()
            lines.append(self.t('diag_profile_ok', path=active))
        except Exception as exc:
            lines.append(self.t('diag_profile_bad', error=exc))
        xs = _xsection_search()
        lines.append(self.t('diag_xs_yes', path=xs[0]) if xs else self.t('diag_xs_no'))
        try:
            import klayout.pex as pex
            pex_ok = hasattr(pex, 'RNetExtractor')
        except Exception:
            pex_ok = False
        lines.append(self.t('diag_pex_yes' if pex_ok else 'diag_pex_no'))
        if self.dock_warning:
            lines.append('Dock fallback: ' + self.dock_warning)
        lines.append(self.t('diag_note'))
        self.dep_text.setPlainText('\n'.join(lines))


def launch():
    """Open or focus a single modeless toolkit panel; safe for repeated menu clicks."""
    global _CONTROLLER
    if _CONTROLLER is not None:
        try:
            _CONTROLLER.show()
            return
        except RuntimeError:  # User's Qt wrapper may have been destroyed.
            _CONTROLLER = None
    app = kly.Application.instance()
    parent = app.main_window() if app else None
    _CONTROLLER = ToolkitController(parent)
    _CONTROLLER.show()
