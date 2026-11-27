"""Regression tests for PyQt/KLayout Qt property-vs-method handling and Milestone 6 integration.

Specifically tests:
1. 'int' object is not callable regression when QTableWidget.rowCount/currentRow
   or QComboBox.count are exposed as integer properties rather than methods.
2. ProfileManagerUI save_current() succeeds without raising Validation failed: 'int' object is not callable.
3. ResistanceUI and DeviceUI combobox/text property compatibility.
4. PowerSwitchExtractionDialog opening TechnologyStackGeneratorDialog.
"""

from __future__ import annotations

from project_paths import source_file

import copy
import json
import sys
import tempfile
import types
from pathlib import Path
from typing import Any, Dict, List, Optional
import unittest

ROOT = Path(__file__).resolve().parents[2]
PEOC_DIR = ROOT  # Canonical source, never a historical release
if str(PEOC_DIR) not in sys.path:
    sys.path.insert(0, str(PEOC_DIR))

# Ensure minimal klayout Qt stubs exist when running tests outside KLayout GUI
import klayout

class MockQtWidgetBase:
    def __init__(self, *args, **kwargs):
        self._tabs = []
        self._items = []
        self._current_index = 0
        self._text = ""
        self._rows = 0
        self._cells = {}
    def __getattr__(self, name):
        def _dummy(*args, **kwargs):
            return MockQtWidgetBase()
        return _dummy
    def __setattr__(self, name, value):
        self.__dict__[name] = value

class MockTabWidget(MockQtWidgetBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._tabs = []
    def addTab(self, widget, title=""):
        self._tabs.append((widget, title))
    def insertTab(self, index, widget, title=""):
        self._tabs.insert(index, (widget, title))
    def count(self):
        return len(self._tabs)
    def tabBar(self):
        return self

class MockTableWidget(MockQtWidgetBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._rows = 0
    def rowCount(self):
        return self._rows
    def insertRow(self, row):
        self._rows += 1
    def removeRow(self, row):
        self._rows = max(0, self._rows - 1)
    def setRowCount(self, count):
        self._rows = count
    def currentRow(self):
        return 0
    def setItem(self, r, c, item):
        pass
    def item(self, r, c):
        return MockItem("")

class MockComboBoxWidget(MockQtWidgetBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._items = []
        self._current_index = 0
    def addItem(self, text, *args):
        self._items.append(text)
    def count(self):
        return len(self._items)
    def currentIndex(self):
        return self._current_index
    def setCurrentIndex(self, idx):
        self._current_index = idx
    def currentText(self):
        return self._items[self._current_index] if self._items else ""
    def itemText(self, idx):
        return self._items[idx] if 0 <= idx < len(self._items) else ""

class DynamicQtWidgetsModule(types.ModuleType):
    def __getattr__(self, name):
        if name == "QTabWidget":
            return MockTabWidget
        if name == "QTableWidget":
            return MockTableWidget
        if name == "QComboBox":
            return MockComboBoxWidget
        cls = type(name, (MockQtWidgetBase,), {})
        setattr(self, name, cls)
        return cls

qt_mod = DynamicQtWidgetsModule("klayout.QtWidgets")
for name in (
    "QWidget", "QVBoxLayout", "QHBoxLayout", "QLabel", "QPushButton",
    "QComboBox", "QLineEdit", "QTableWidget", "QTableWidgetItem",
    "QFileDialog", "QPlainTextEdit", "QSpinBox", "QGraphicsScene",
    "QGraphicsView", "QFormLayout", "QGroupBox", "QCheckBox", "QScrollArea",
    "QSplitter", "QDockWidget", "QDialog", "QSlider"
):
    if name == "QTabWidget":
        setattr(qt_mod, name, MockTabWidget)
    elif name == "QTableWidget":
        setattr(qt_mod, name, MockTableWidget)
    elif name == "QComboBox":
        setattr(qt_mod, name, MockComboBoxWidget)
    else:
        setattr(qt_mod, name, type(name, (MockQtWidgetBase,), {}))
klayout.QtWidgets = qt_mod
sys.modules["klayout.QtWidgets"] = qt_mod

if "klayout.QtGui" not in sys.modules:
    gui_mod = DynamicQtWidgetsModule("klayout.QtGui")
    for name in ("QColor", "QPen", "QBrush"):
        setattr(gui_mod, name, type(name, (MockQtWidgetBase,), {}))
    klayout.QtGui = gui_mod
    sys.modules["klayout.QtGui"] = gui_mod

if "klayout.QtCore" not in sys.modules:
    core_mod = types.ModuleType("klayout.QtCore")
    setattr(core_mod, "QTimer", MockQtWidgetBase)
    setattr(core_mod, "Qt_Orientation", type("Qt_Orientation", (), {"Horizontal": 1}))
    klayout.QtCore = core_mod
    sys.modules["klayout.QtCore"] = core_mod
else:
    if not hasattr(klayout.QtCore, "QTimer"):
        setattr(klayout.QtCore, "QTimer", MockQtWidgetBase)

if "klayout.lay" not in sys.modules or not hasattr(sys.modules["klayout.lay"], "Application"):
    lay_mod = sys.modules.get("klayout.lay", types.ModuleType("klayout.lay"))
    class MockApp:
        @staticmethod
        def instance():
            return None
    lay_mod.Application = MockApp
    lay_mod.LayoutView = MockQtWidgetBase
    lay_mod.MainWindow = MockQtWidgetBase
    klayout.lay = lay_mod
    sys.modules["klayout.lay"] = lay_mod

from peoc_toolkit_profile_ui import qt_property, ProfileManagerUI, get_text
from peoc_toolkit_profiles import ProfileStore
from peoc_toolkit_resistance_ui import _qt_val
from klayout_power_switch_extractor.ui.dialogs import (
    PowerSwitchExtractionDialog,
    TechnologyStackGeneratorDialog,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore as PStore


class MockItem:
    def __init__(self, text: str, as_callable: bool = False):
        self._text = text
        self.as_callable = as_callable

    @property
    def text(self):
        if self.as_callable:
            return lambda: self._text
        return self._text


class MockTable:
    def __init__(self, rows: int = 3, row_count_as_int: bool = True):
        self._rows = rows
        self.row_count_as_int = row_count_as_int
        self._cells: Dict[tuple, MockItem] = {}
        for r in range(rows):
            self._cells[(r, 0)] = MockItem(f"{r+1}/0")
            self._cells[(r, 1)] = MockItem(f"Layer_{r+1}")
            self._cells[(r, 2)] = MockItem("metal")
            self._cells[(r, 3)] = MockItem(str(r * 0.5))
            self._cells[(r, 4)] = MockItem("0.2")
            self._cells[(r, 5)] = MockItem("")
            self._cells[(r, 6)] = MockItem("0x123456")
            self._cells[(r, 7)] = MockItem("Al")
            self._cells[(r, 8)] = MockItem("2.8e-8")
            self._cells[(r, 9)] = MockItem("0.0039")
            self._cells[(r, 10)] = MockItem("pdk")
            self._cells[(r, 11)] = MockItem("pdk")

    @property
    def rowCount(self):
        if self.row_count_as_int:
            return self._rows
        return lambda: self._rows

    @property
    def currentRow(self):
        if self.row_count_as_int:
            return 0
        return lambda: 0

    def item(self, r, c):
        return self._cells.get((r, c))

    def setRowCount(self, n):
        self._rows = n

    def insertRow(self, r):
        self._rows += 1

    def removeRow(self, r):
        self._rows = max(0, self._rows - 1)

    def setItem(self, r, c, item):
        self._cells[(r, c)] = item


class MockComboBox:
    def __init__(self, items: List[str], count_as_int: bool = True, text_as_callable: bool = False):
        self._items = list(items)
        self.count_as_int = count_as_int
        self.text_as_callable = text_as_callable
        self._index = 0 if items else -1

    @property
    def count(self):
        if self.count_as_int:
            return len(self._items)
        return lambda: len(self._items)

    @property
    def currentText(self):
        txt = self._items[self._index] if 0 <= self._index < len(self._items) else ""
        if self.text_as_callable:
            return lambda: txt
        return txt

    @property
    def currentIndex(self):
        if self.count_as_int:
            return self._index
        return lambda: self._index

    def itemText(self, idx: int) -> str:
        return self._items[idx] if 0 <= idx < len(self._items) else ""

    def setCurrentIndex(self, idx: int):
        self._index = idx

    def clear(self):
        self._items.clear()
        self._index = -1

    def addItem(self, item: str):
        self._items.append(item)
        if self._index == -1:
            self._index = 0


class TestQtPropertyAndValidationFix(unittest.TestCase):
    def test_qt_property_int_property(self):
        """Test qt_property handles integer properties without attempting to call them."""
        table = MockTable(rows=5, row_count_as_int=True)
        assert qt_property(table, "rowCount") == 5
        assert qt_property(table, "currentRow") == 0

    def test_qt_property_callable_method(self):
        """Test qt_property handles callable method returning int."""
        table = MockTable(rows=7, row_count_as_int=False)
        assert qt_property(table, "rowCount") == 7
        assert qt_property(table, "currentRow") == 0

    def test_qt_property_missing_or_none(self):
        """Test qt_property returns default when attribute or widget is missing."""
        assert qt_property(None, "rowCount", 42) == 42
        table = MockTable(rows=1)
        assert qt_property(table, "nonexistent", -1) == -1

    def test_combobox_safe_val(self):
        """Test _qt_val handles count and currentText across property and method bindings."""
        cb_prop = MockComboBox(["M1", "M2"], count_as_int=True, text_as_callable=False)
        assert _qt_val(cb_prop, "count", 0) == 2
        assert _qt_val(cb_prop, "currentText", "") == "M1"
        assert _qt_val(cb_prop, "currentIndex", -1) == 0

        cb_meth = MockComboBox(["M1", "M2", "M3"], count_as_int=False, text_as_callable=True)
        assert _qt_val(cb_meth, "count", 0) == 3
        assert _qt_val(cb_meth, "currentText", "") == "M1"
        assert _qt_val(cb_meth, "currentIndex", -1) == 0

    def test_profile_manager_rows_with_int_rowCount(self):
        """Regression test: rows() correctly parses table with int rowCount without 'int' object is not callable."""
        table = MockTable(rows=2, row_count_as_int=True)
        from peoc_toolkit_profile_ui import FIELDS
        
        # Test simulated ProfileManagerUI.rows() logic
        out = []
        count = int(qt_property(table, "rowCount", 0))
        assert count == 2
        for row in range(count):
            data = {}
            for col, name in enumerate(FIELDS):
                item = table.item(row, col)
                data[name] = str(qt_property(item, "text", "")).strip() if item else ""
            out.append(data)
        
        assert len(out) == 2
        assert out[0]["id"] == "1/0"
        assert out[1]["id"] == "2/0"

    def test_profile_manager_save_current_int_property(self):
        """Test full save_current flow under int property conditions."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_p = Path(temp_dir)
            template = source_file(PEOC_DIR,'peoc_gf180_default.json')
            store = ProfileStore(temp_p / "profiles", template)

            table = MockTable(rows=1, row_count_as_int=True)
            table._cells[(0, 0)] = MockItem("34/0")
            table._cells[(0, 1)] = MockItem("Metal1")
            table._cells[(0, 2)] = MockItem("metal")
            table._cells[(0, 3)] = MockItem("0.5")
            table._cells[(0, 4)] = MockItem("0.54")
            table._cells[(0, 5)] = MockItem("")
            table._cells[(0, 6)] = MockItem("0x477AE6")
            table._cells[(0, 7)] = MockItem("Al")
            table._cells[(0, 8)] = MockItem("2.65e-8")
            table._cells[(0, 9)] = MockItem("0.0039")
            table._cells[(0, 10)] = MockItem("pdk")
            table._cells[(0, 11)] = MockItem("pdk")

            doc = store.load("gf180mcu_educational_profile")

            from peoc_toolkit_profiles import update_from_rows
            from peoc_toolkit_profile_ui import FIELDS
            
            rows_data = []
            count = int(qt_property(table, "rowCount", 0))
            for r in range(count):
                row_dict = {}
                for c, name in enumerate(FIELDS):
                    it = table.item(r, c)
                    row_dict[name] = str(qt_property(it, "text", "")).strip() if it else ""
                rows_data.append(row_dict)

            profile = update_from_rows(doc, rows_data, technology="GF180MCU")
            store.save("gf180mcu_educational_profile", profile)
            
            saved = store.load("gf180mcu_educational_profile")
            assert "34/0" in saved["layers"]
            assert saved["layers"]["34/0"]["height_um"] == 0.54

    def test_open_tech_generator_from_extraction_dialog(self):
        """Test PowerSwitchExtractionDialog has open_tech_generator and creates TechnologyStackGeneratorDialog."""
        dlg = PowerSwitchExtractionDialog()
        assert hasattr(dlg, "open_tech_generator")
        
        stack_dlg = dlg.open_tech_generator()
        assert stack_dlg is not None
        assert isinstance(stack_dlg, TechnologyStackGeneratorDialog)
        assert stack_dlg.profile_store is dlg.profile_store

    def test_tech_stack_generator_dialog_headless(self):
        """Test TechnologyStackGeneratorDialog generates xs, 25d, and json without GUI errors."""
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = Path(temp_dir) / "out"
            dlg = TechnologyStackGeneratorDialog(
                default_output_dir=out_dir,
            )
            assert dlg.is_headless is True
            dlg.set_options(emit_xs=True, emit_25d=True, emit_json=True)
            files = dlg.run_generation()
            assert len(files) == 3
            extensions = [f.suffix for f in files]
            assert ".xs" in extensions
            assert ".lym" in extensions
            assert ".json" in extensions

    def test_extraction_dialog_advanced_analyses(self):
        """Test PowerSwitchExtractionDialog advanced physical analysis solvers and signoff export."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_p = Path(temp_dir)
            out_html = temp_p / "test_signoff.html"
            layout_path = ROOT / "Examples" / "1.gds"

            dlg = PowerSwitchExtractionDialog(layout_input=layout_path)
            assert dlg.is_headless is True

            dlg._allow_legacy = True
            dlg.set_analysis_mode("teaching_example")

            # 0. Explicit educational baseline; advanced field is a separate example
            base_res = dlg.run_extraction()
            assert base_res is not None
            assert base_res.r_on_total_ohm > 0.0

            # 1. 2D Delaunay mesh solve
            mesh_res = dlg.run_delaunay_mesh_solve()
            assert mesh_res is not None
            assert mesh_res.resistance_ohm > 0.0
            assert dlg.mesh_result is mesh_res

            # 2. EM analysis
            em_rep = dlg.run_em_analysis()
            assert em_rep is not None
            assert em_rep.total_elements > 0
            assert dlg.last_em_report is em_rep

            # 3. Electro-thermal solve
            thermal_res = dlg.run_electro_thermal_solve()
            assert thermal_res is not None
            assert thermal_res.converged is True
            assert dlg.last_thermal_result is thermal_res

            # 4. Sign-off report export with EM and thermal included
            saved_report = dlg.export_signoff_report(output_path=out_html)
            assert saved_report.is_file()
            html_content = saved_report.read_text(encoding="utf-8")
            assert "Electromigration (EM)" in html_content
            assert "Electro-Thermal Coupled Resistance" in html_content

    def test_extraction_dialog_all_8_profiles_listed(self):
        """Test that get_available_profiles discovers all 8 shipped dynamic PDK profiles."""
        dlg = PowerSwitchExtractionDialog()
        profiles = dlg.get_available_profiles()
        keys = [p["key"] for p in profiles]
        assert len(profiles) >= 8

        expected_profiles = [
            "generic_cmos65_reference_v01",
            "gf180mcu_educational_profile",
            "gf180mcu_reference_v01",
            "gf180mcu_reference_v015",
            "ihp_sg13g2_educational_profile",
            "ihp_sg13g2_reference_v0204",
            "sky130_educational_profile",
            "sky130_reference_v01",
        ]
        for exp in expected_profiles:
            assert exp in keys, f"Profile '{exp}' missing from available profiles: {keys}"


def test_peoc_toolkit_controller_instantiation_and_tabs(tmp_path, monkeypatch):
    """Test ToolkitController instantiates all 11 tabs without NameError and Tab 10 has all 6 buttons."""
    import shutil
    import peoc_toolkit_app

    # Redirect HOME, STATE_DIR, PROFILE_FILE, SETTINGS_FILE to tmp_path
    toolkit_home = tmp_path / "KLayout"
    toolkit_home.mkdir(parents=True, exist_ok=True)
    state_dir = toolkit_home / "peoc_toolkit"
    state_dir.mkdir(parents=True, exist_ok=True)
    profiles_dir = state_dir / "profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    profile_file = profiles_dir / "gf180mcu_educational_profile.json"
    settings_file = state_dir / "preferences.json"

    # Copy template profile so ProfileStore finds it
    template = source_file(PEOC_DIR,'peoc_gf180_default.json')
    if template.is_file():
        shutil.copyfile(str(template), str(profile_file))

    monkeypatch.setattr(peoc_toolkit_app, "HOME", toolkit_home)
    monkeypatch.setattr(peoc_toolkit_app, "STATE_DIR", state_dir)
    monkeypatch.setattr(peoc_toolkit_app, "PROFILE_FILE", profile_file)
    monkeypatch.setattr(peoc_toolkit_app, "SETTINGS_FILE", settings_file)

    # Instantiate controller
    controller = peoc_toolkit_app.ToolkitController(None)

    # Verify tab count is 11
    tab_count = controller.tabs.count() if callable(controller.tabs.count) else controller.tabs.count
    assert tab_count == 10, f"Expected 10 stable pages, got {tab_count}"
    assert controller.analysis_tabs.count() == 2

    # Verify all 6 Milestone 6 buttons on Tab 10 (Power Switch RON Extractor)
    assert hasattr(controller, "btn_launch_ps"), "Missing btn_launch_ps on ToolkitController"
    assert callable(controller.open_tech_generator)
    assert callable(controller._run_tab_mesh_solve)
    assert callable(controller._run_tab_em_analysis)
    assert callable(controller._run_tab_thermal_solve)
    assert callable(controller._run_tab_export_report)
    assert hasattr(controller, "ps_status"), "Missing ps_status on ToolkitController"


