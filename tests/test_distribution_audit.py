"""Reproducible offline smoke and regression tests for the v0.3.0 audit patch."""

from project_paths import source_file
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.geometry.tech_generator import (TechnologyLayerExtractor,
    XSectionGenerator, AutoStackGenerator, TechnologyStack, LayerDefinition)
from klayout_power_switch_extractor.ui.dialogs import TechnologyStackGeneratorDialog,PowerSwitchExtractionDialog


class DistributionTest(unittest.TestCase):
    def test_close_callback_handles_qt_clicked_bool(self):
        # Regression: proprietary KLayout signal callback receives checked(bool).
        for klass,method in ((PowerSwitchExtractionDialog,'_connect_clicked'),
                             (TechnologyStackGeneratorDialog,'_connect_btn')):
            widget=type('KLayoutFakeButton',(),{'clicked':None})()
            owner=klass.__new__(klass)
            done=[]
            getattr(owner,method)(widget,lambda:done.append('hidden'))
            widget.clicked(True)
            self.assertEqual(done,['hidden'])
            signal=type('PyQtSignal',(),{'connect':lambda self,cb:setattr(self,'handler',cb)})()
            widget.clicked=signal
            getattr(owner,method)(widget,lambda:done.append('hidden2'))
            signal.handler(False)
            self.assertEqual(done,['hidden','hidden2'])

    def test_close_does_not_delete_reusable_dialog(self):
        for klass in (PowerSwitchExtractionDialog,TechnologyStackGeneratorDialog):
            owner=klass.__new__(klass)
            calls=[]
            owner.is_headless=False
            owner.dialog=type('FakeDialog',(),{
                'hide':lambda self:calls.append('hide'),
                'close':lambda self:calls.append('close')})()
            owner.close()
            self.assertEqual(calls,['hide'])

    def test_xsection_recipes_all_bundled_profiles(self):
        for f in (ROOT/'klayout_power_switch_extractor/profiles/data').glob('*.json'):
            with self.subTest(f=f.name):
                stack=TechnologyLayerExtractor.extract_from_profile_file(f)
                script=XSectionGenerator.generate(stack)
                self.assertIn('NOT A FOUNDRY PROCESS RECIPE',script)
                self.assertNotIn('planarize(', script)
                self.assertNotIn('mask_ACTIV',script)
                if shutil.which('ruby'):
                    check=subprocess.run(['ruby','-c'],input=script,text=True,capture_output=True)
                    self.assertEqual(check.returncode,0,check.stderr)
                self.assertNotIn('output("302/0", imd0)',script)

    def test_2d_scripts_parse_xml(self):
        with tempfile.TemporaryDirectory() as td:
            for f in (ROOT/'klayout_power_switch_extractor/profiles/data').glob('*.json'):
                stack=TechnologyLayerExtractor.extract_from_profile_file(f)
                dest=Path(td)/(f.stem+'.lym')
                AutoStackGenerator.write_25d_script(stack,dest)
                ElementTree.parse(dest)

    def test_bad_xsection_empty_profile_rejected(self):
        with self.assertRaisesRegex(ValueError,'No physical'):
            XSectionGenerator.generate(TechnologyStack('Empty',layers=[LayerDefinition('info',1,role='marker')]))

    def test_headless_dialog_and_file_generation(self):
        with tempfile.TemporaryDirectory() as td:
            from klayout_power_switch_extractor.profiles.manager import ProfileStore
            store=ProfileStore(Path(td)/'profiles',ROOT/'klayout_power_switch_extractor/profiles/data')
            dlg=TechnologyStackGeneratorDialog(profile_store=store,default_output_dir=Path(td)/'out')
            self.assertTrue(dlg.is_headless)
            dlg.set_selected_technology('ihp_sg13g2_reference_v0204')
            dlg.set_options(emit_xs=True,emit_25d=True,emit_json=True)
            files=dlg.run_generation()
            self.assertEqual(len(files),3,dlg.status_message)
            for f in files:self.assertTrue(f.is_file())
            xs=next(f for f in files if f.suffix=='.xs').read_text()
            self.assertIn('ILLUSTRATIVE',xs)

    def test_no_numpy_gui_import(self):
        script='''import sys\nsys.modules["numpy"]=None\nsys.modules["scipy"]=None\nfrom klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog\nprint("OK")'''
        proc=subprocess.run([sys.executable,'-c',script],cwd=ROOT,text=True,capture_output=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn('OK',proc.stdout)

    def test_installer_preserves_other_macro_and_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'pymacros').mkdir()
            (root/'python/klayout_power_switch_extractor').mkdir(parents=True)
            (root/'pymacros/my_custom_power_switch.lym').write_text('third party')
            (root/'python/klayout_power_switch_extractor/user_note.txt').write_text('keep')
            (root/'python/peoc_profiles').mkdir()
            (root/'python/peoc_profiles/custom.json').write_text('user-custom')
            proc=subprocess.run([sys.executable,str(source_file(ROOT,'install.py')),'--dest',str(root)],cwd=ROOT,text=True,capture_output=True)
            self.assertEqual(proc.returncode,0,proc.stderr+' '+proc.stdout)
            self.assertEqual((root/'pymacros/my_custom_power_switch.lym').read_text(),'third party')
            self.assertEqual((root/'python/peoc_profiles/custom.json').read_text(),'user-custom')
            self.assertEqual((root/'python/klayout_power_switch_extractor/user_note.txt').read_text(),'keep')
            self.assertTrue((root/'peoc-install-manifest.json').is_file())

if __name__=='__main__':
    unittest.main()
