"""Headless regression tests: KLayout terminal selection and synthetic-model guard."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.geometry.terminal_ports import (
    TerminalPort, from_object_selection, classify_port_pair,
)
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog

class PropBox:
    def __init__(self, l, b, r, t):
        self.left, self.bottom, self.right, self.top = l, b, r, t
class Polygon:
    def __init__(self, l, b, r, t):self.bounds=(l,b,r,t)
    def bbox(self):return PropBox(*self.bounds)
    def __str__(self):return str(self.bounds)
class BoxToPolygon(Polygon):
    def __init__(self, box):self.bounds=box.bounds
class Pya:
    Polygon = BoxToPolygon
class Identity:
    def __mul__(self,other):return other
class Shape:
    def __init__(self,polygon):self.polygon=polygon
    is_text=False
    is_box=False
    is_polygon=True
    is_path=False
class Layout:
    dbu=0.001
    def get_info(self,idx):
        return SimpleNamespace(layer=10 if idx==1 else 8,datatype=0)
class Sel:
    def __init__(self,idx=1,rect=(0,0,1000,1000),cv_index=0,top=1):
        self.is_cell_inst=False
        self.layout=Layout()
        self.layer=idx
        self.cv_index=cv_index
        self.top=top
        self.source_trans=Identity()
        self.shape=Shape(Polygon(*rect))

class TerminalSelectionTests(unittest.TestCase):
    def test_shift_selection_multiple_shapes_one_port(self):
        selection=[Sel(rect=(0,0,1000,1000)), Sel(rect=(2000,0,3000,1000))]
        port=from_object_selection('D',selection,Pya,['10/0'])
        self.assertEqual(port.layer_id,'10/0')
        self.assertEqual(len(port.polygons),2)
        self.assertEqual(port.boxes_um[0],(0.0,0.0,1.0,1.0))
    def test_rejects_mixed_layers(self):
        with self.assertRaisesRegex(ValueError,'one layer'):
            from_object_selection('S',[Sel(idx=1),Sel(idx=2)],Pya,['10/0','8/0'])
    def test_rejects_instance(self):
        s=Sel();s.is_cell_inst=True
        with self.assertRaisesRegex(ValueError,'instance'):
            from_object_selection('D',[s],Pya,['10/0'])
    def test_rejects_source_and_drain_same_geometry(self):
        d=from_object_selection('D',[Sel()],Pya,['10/0'])
        s=from_object_selection('S',[Sel()],Pya,['10/0'])
        status=classify_port_pair(d,s,{}, {})
        self.assertEqual(status,'SAME_GEOMETRY_SELECTED_FOR_D_AND_S')
    def test_direct_via_absent_no_finite_resistance(self):
        d=from_object_selection('D',[Sel(rect=(0,0,1000,1000))],Pya,['10/0'])
        s=from_object_selection('S',[Sel(rect=(2000,0,3000,1000))],Pya,['10/0'])
        obj=PowerSwitchExtractionDialog.__new__(PowerSwitchExtractionDialog)
        obj._terminal_ports={'D':d,'S':s}
        obj._terminal_audits={
           'D':{'proven_no_direct_adjacent_via':False},
           'S':{'proven_no_direct_adjacent_via':True},
        }
        obj.chk_legacy=None;obj._allow_legacy=True
        self.assertIn('No finite terminal R_ON',obj._terminal_preflight())
        self.assertIn('SOURCE_HAS_NO_DIRECT_VIAS',obj._terminal_preflight())
    def test_legacy_mode_requires_opt_in(self):
        obj=PowerSwitchExtractionDialog.__new__(PowerSwitchExtractionDialog)
        obj._terminal_ports={};obj._terminal_audits={}
        obj.chk_legacy=None;obj._allow_legacy=False
        self.assertIn('explicitly opt',obj._terminal_preflight())
        obj._allow_legacy=True
        self.assertIsNone(obj._terminal_preflight())
    def test_bias_slider_only_sets_bias(self):
        obj=PowerSwitchExtractionDialog.__new__(PowerSwitchExtractionDialog)
        obj.vgs_input=SimpleNamespace(setText=lambda x:setattr(obj,'_input',x))
        obj.lbl_status=SimpleNamespace(setText=lambda x:setattr(obj,'_status',x))
        obj.run_mos_extraction=lambda **kwargs:self.fail('Slider must invalidate, not launch an implicit solve')
        obj._on_gate_bias_changed(135)
        self.assertEqual(obj._vgs,1.35)
        self.assertEqual(obj._input,'1.35')
        self.assertIn('click Solve',obj._status)
        self.assertEqual(obj.mos_state,'INVALID')
        self.assertIsNone(obj.last_mos_result)

if __name__=='__main__':unittest.main()
