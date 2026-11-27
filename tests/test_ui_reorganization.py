"""UI structural regressions independent of native Windows/KLayout Qt."""
import ast
import sys
import unittest
from pathlib import Path

from project_paths import source_file
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from peoc_toolkit_navigation import MAIN_NAV, MORE_TOOLS, DEVICE_MODES, validate_navigation

class NavigationTest(unittest.TestCase):
    def test_visible_sidebar_is_unique_four_step_workflow(self):
        self.assertTrue(validate_navigation())
        self.assertEqual([name for name,_ in MAIN_NAV[:4]],
                         ['nav_guide','nav_profiles','nav_stack','nav_device'])
        self.assertEqual(len(MAIN_NAV),7)
        self.assertIn('power_switch',DEVICE_MODES)
        self.assertIn('single_mosfet_legacy',DEVICE_MODES)

    def test_all_specialists_remain_reachable(self):
        self.assertEqual(MORE_TOOLS['xsection'],9)
        self.assertEqual(MORE_TOOLS['connectivity'],3)
        self.assertEqual(MORE_TOOLS['metal_sheet'],7)
        self.assertIsNone(MORE_TOOLS['tech_stack_generator'])

    def test_ui_implementation_without_duplicate_actions(self):
        app=source_file(ROOT,'peoc_toolkit_app.py').read_text(encoding='utf-8')
        dev=source_file(ROOT,'peoc_toolkit_device_ui.py').read_text(encoding='utf-8')
        tools=source_file(ROOT,'peoc_toolkit_tools_ui.py').read_text(encoding='utf-8')
        ast.parse(app);ast.parse(dev);ast.parse(tools)
        self.assertIn('self.nav_specs = list(MAIN_NAV)',app)
        self.assertIn('self.analysis_tabs.insertTab(0, tab',app)
        self.assertIn('self.analysis_tabs.addTab(self.device_ui.tab',app)
        self.assertNotIn('self.tabs.addTab(tab, \'\')\n\n    def _run_tab_mesh_solve',app)
        self.assertEqual(app.count('self.btn_launch_ps = QPushButton'),1)
        self.assertNotIn('btn_precision',dev)
        self.assertNotIn('self.btn_launch_tech_gen = ',app)
        self.assertNotIn('self.generate_stack=QPushButton', source_file(ROOT,'peoc_toolkit_xsection_ui.py').read_text())
        self.assertIn('self.host.navigate(MORE_TOOLS[\'xsection\'])',tools)
        self.assertNotIn('self.power_switch = QPushButton',tools)
        self.assertNotIn('self.device = QPushButton',tools)

    def test_dialog_analysis_actions_preserved(self):
        dialogs=(ROOT/'klayout_power_switch_extractor/ui/dialogs.py').read_text()
        for action in ('run_delaunay_mesh_solve','run_em_analysis','run_electro_thermal_solve','export_signoff_report'):
            self.assertIn('def '+action+'(', dialogs)

if __name__=='__main__':unittest.main()
