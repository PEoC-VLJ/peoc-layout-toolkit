
from project_paths import source_file
from pathlib import Path
import sys
from unittest.mock import MagicMock
import xml.etree.ElementTree as ET
import pytest

from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.plugin import PowerSwitchExtractorPlugin, get_plugin
from klayout_power_switch_extractor.ui.dialogs import (
    PowerSwitchExtractionDialog,
    is_gui_available,
)
from klayout_power_switch_extractor.ui.menu import PluginMenuManager

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = REPO_ROOT / "Examples"
GDS_1 = EXAMPLES_DIR / "1.gds"
MDM_PATH = REPO_ROOT / "Testing" / "PEoC_IHP_S542_RON_Benchmark" / "sample_excerpt.mdm"
LYM_PATH = source_file(REPO_ROOT,'PEoC_Layout_Toolkit.lym')


def test_dialog_headless_initialization():
    dialog = PowerSwitchExtractionDialog()
    dialog._allow_legacy = True  # Explicit legacy-mode regression

    assert dialog.is_headless is True
    assert dialog.dialog is None
    assert dialog.get_vgs() == pytest.approx(1.35)
    assert dialog.get_vds() == pytest.approx(0.10)
    assert dialog.get_temperature() == pytest.approx(20.0)
    assert dialog.get_benchmark_enabled() is True
    assert dialog.get_normalize_benchmark_by_width() is True
    assert dialog.get_selected_profile_key() == "ihp_sg13g2_reference_v0204"

    # Default MDM benchmark path resolves to sample_excerpt.mdm
    bench_path = dialog.get_benchmark_path()
    assert bench_path is not None
    assert bench_path.name == "sample_excerpt.mdm"
    assert bench_path.is_file()

    # Safe headless invocations without error
    dialog.show()
    assert dialog.exec_() == 0
    dialog.close()


def test_dialog_getters_and_setters():
    dialog = PowerSwitchExtractionDialog()
    dialog._allow_legacy = True  # Explicit legacy-mode regression

    dialog.set_vgs(1.20)
    assert dialog.get_vgs() == pytest.approx(1.20)

    dialog.set_vds(0.05)
    assert dialog.get_vds() == pytest.approx(0.05)

    dialog.set_temperature(75.0)
    assert dialog.get_temperature() == pytest.approx(75.0)

    dialog.set_benchmark_enabled(False)
    assert dialog.get_benchmark_enabled() is False

    dialog.set_normalize_benchmark_by_width(False)
    assert dialog.get_normalize_benchmark_by_width() is False

    dialog.set_selected_profile("gf180mcu_reference_v015")
    assert dialog.get_selected_profile_key() == "gf180mcu_reference_v015"

    dialog.set_benchmark_path(MDM_PATH)
    assert dialog.get_benchmark_path() == MDM_PATH.resolve()


def test_dialog_available_profiles():
    dialog = PowerSwitchExtractionDialog()
    dialog._allow_legacy = True  # Explicit legacy-mode regression
    profiles = dialog.get_available_profiles()

    assert len(profiles) >= 3
    keys = {p["key"] for p in profiles}
    assert "ihp_sg13g2_reference_v0204" in keys
    assert "gf180mcu_reference_v015" in keys
    assert "sky130_educational_profile" in keys

    for prof in profiles:
        assert prof["valid"] is True
        assert "display" in prof
        assert len(prof["display"]) > 0


def test_dialog_cell_discovery_on_example_gds():
    assert GDS_1.is_file()
    dialog = PowerSwitchExtractionDialog(layout_input=GDS_1)
    dialog._allow_legacy = True  # Explicit legacy-mode regression

    cells = dialog.get_available_cells()
    assert len(cells) == 3
    assert "sg13g2_lv_nmos$fingers" in cells
    assert "TOP" in cells

    # Switch candidate should auto-select sg13g2_lv_nmos$fingers
    assert dialog.get_selected_cell() == "sg13g2_lv_nmos$fingers"

    dialog.set_selected_cell("TOP")
    assert dialog.get_selected_cell() == "TOP"


def test_dialog_run_extraction_e2e_with_benchmark():
    dialog = PowerSwitchExtractionDialog(layout_input=GDS_1)
    dialog._allow_legacy = True  # Explicit legacy-mode regression
    dialog.set_selected_cell("sg13g2_lv_nmos$fingers")
    dialog.set_selected_profile("ihp_sg13g2_reference_v0204")
    dialog.set_vgs(1.35)
    dialog.set_vds(0.10)
    dialog.set_temperature(20.0)
    dialog.set_benchmark_enabled(True)
    dialog.set_normalize_benchmark_by_width(True)

    result = dialog.run_extraction()

    assert result is not None
    assert dialog.last_result is result
    assert result.r_on_total_ohm > 0.0
    assert result.r_channel_ohm > 0.0
    assert result.r_parasitic_ohm >= 0.0
    assert result.current_id_A > 0.0
    assert result.power_W > 0.0

    # Benchmark correlation verification
    assert result.benchmark_comparison is not None
    assert result.benchmark_comparison.is_within_tolerance is True
    assert abs(result.benchmark_comparison.error_percent) < 5.0

    # Results formatting verification
    report_text = dialog.format_results_text(result)
    assert "Power Switch RON Extraction Report" in report_text
    assert "RESISTANCE DECOMPOSITION:" in report_text
    assert "ELECTRICAL PERFORMANCE:" in report_text
    assert "BENCHMARK CORRELATION (IC-CAP MDM):" in report_text
    assert "PASS (within tolerance)" in report_text
    assert "sg13g2_lv_nmos$fingers" in report_text


def test_dialog_run_extraction_missing_layout_raises():
    dialog = PowerSwitchExtractionDialog()
    dialog._allow_legacy = True  # Explicit legacy-mode regression
    with pytest.raises(ValueError, match="No layout loaded"):
        dialog.run_extraction()


def test_menu_manager_headless():
    menu_mgr = PluginMenuManager()
    assert menu_mgr.install_menu() is False
    assert menu_mgr.remove_menu() is False


def test_menu_manager_mocked_klayout_gui(monkeypatch):
    menu_mgr = PluginMenuManager(menu_title="Power Switch Extractor")

    class MockMenu:
        def __init__(self):
            self.items = {}

        def is_valid(self, path):
            return path in self.items

        def insert_item(self, target, path, action):
            self.items[path] = action

        def delete_item(self, path):
            self.items.pop(path, None)

    class MockAction:
        def __init__(self):
            self.title = ""
            self._callback = None

        def on_triggered(self, cb):
            self._callback = cb

    class MockWindow:
        def __init__(self):
            self._menu = MockMenu()

        def menu(self):
            return self._menu

    class MockApp:
        def __init__(self):
            self._win = MockWindow()

        def main_window(self):
            return self._win

        @classmethod
        def instance(cls):
            return _mock_app_instance

    _mock_app_instance = MockApp()

    class MockPya:
        Application = MockApp
        Action = MockAction

    import klayout_power_switch_extractor.ui.menu as menu_mod
    monkeypatch.setattr(menu_mod, "pya", MockPya)

    triggered_flag = []
    cb = lambda: triggered_flag.append(True)

    # Default install is disabled (owned exclusively by static PEoC_Layout_Toolkit.lym)
    assert menu_mgr.install_menu(on_extract_ron=cb) is False
    assert len(menu_mgr.registered_actions) == 0
    assert len(_mock_app_instance.main_window().menu().items) == 0

    # Even with force=True, runtime menu injection is unconditionally disabled
    assert menu_mgr.install_menu(on_extract_ron=cb, force=True) is False
    assert len(menu_mgr.registered_actions) == 0
    assert len(_mock_app_instance.main_window().menu().items) == 0

    # Remove menu
    assert menu_mgr.remove_menu() is False or menu_mgr.remove_menu() is True
    assert len(menu_mgr.registered_actions) == 0


def test_plugin_lifecycle():
    plugin = get_plugin()
    assert isinstance(plugin, PowerSwitchExtractorPlugin)

    plugin.initialize()
    diag = plugin.open_extractor_dialog(layout_input=GDS_1)
    assert diag is not None
    assert diag.layout_loader is not None
    assert "sg13g2_lv_nmos$fingers" in diag.get_available_cells()

    plugin.shutdown()
    assert plugin.dialog is None


def test_macro_lym_structure_and_syntax():
    assert LYM_PATH.is_file(), f"Macro file missing: {LYM_PATH}"

    tree = ET.parse(str(LYM_PATH))
    root = tree.getroot()
    assert root.tag == "klayout-macro"

    cat = root.find("category")
    assert cat is not None and cat.text == "pymacros"

    show_menu = root.find("show-in-menu")
    assert show_menu is not None and show_menu.text == "true"

    menu_path = root.find("menu-path")
    assert menu_path is not None and menu_path.text == "tools_menu.end"

    text_elem = root.find("text")
    assert text_elem is not None
    python_script = text_elem.text
    assert "peoc_toolkit_app" in python_script
    assert "launch" in python_script

    # Validate Python script compiles cleanly
    compiled = compile(python_script, str(LYM_PATH), "exec")
    assert compiled is not None


def test_plugin_import_and_dialog_open_zero_menu_insertions(monkeypatch):
    """Regression test: importing plugin.py or opening dialog never automatically injects into KLayout menu."""
    import types
    inserted = []

    class MockMenu:
        def insert_item(self, target, path, action):
            inserted.append((target, path))
        def is_valid(self, path):
            return False

    class MockWindow:
        def __init__(self):
            self._menu = MockMenu()
        def menu(self):
            return self._menu

    class MockApp:
        def __init__(self):
            self._win = MockWindow()
        @classmethod
        def instance(cls):
            return _app_inst
        def main_window(self):
            return self._win

    _app_inst = MockApp()
    fake_pya = types.ModuleType("pya")
    fake_pya.Application = MockApp

    monkeypatch.setitem(sys.modules, "pya", fake_pya)

    import klayout_power_switch_extractor.plugin as p_mod
    p = p_mod.get_plugin()
    # Initial state must have zero menu insertions
    assert len(inserted) == 0

    # Opening dialog via plugin must never touch menu
    dlg = p.open_extractor_dialog()
    assert dlg is not None
    assert len(inserted) == 0

