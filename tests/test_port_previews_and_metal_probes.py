"""Port-preview geometry and safe probe generation without KLayout desktop Qt."""
import sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from klayout_power_switch_extractor.geometry.port_net_probes import probe_for_port
from klayout_power_switch_extractor.geometry.terminal_ports import TerminalPort
from klayout_power_switch_extractor.ui.port_previews import combined_extent, polygon_contours_um, draw_port_previews
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog

class Point:
    def __init__(self,x,y):self.x=x;self.y=y
class Poly:
    def __init__(self, points, hole=False):self.points=points;self.hole=hole
    def bbox(self):
        x=[p[0] for p in self.points];y=[p[1] for p in self.points]
        return SimpleNamespace(left=min(x),right=max(x),bottom=min(y),top=max(y))
    def each_point_hull(self):return iter(Point(*xy) for xy in self.points)
    holes=0
    def inside(self,pt):
        # A concave L-shaped shape where bbox centre is in empty space.
        x,y=pt.x,pt.y
        return 0<=x<=100 and 0<=y<=100 and (x<25 or y<25)
class FakePya:Point=Point
class Layout:
    dbu=0.01
    def layer_infos(self):return [SimpleNamespace(layer=8,datatype=0),SimpleNamespace(layer=10,datatype=0)]
    def cell(self,index):return SimpleNamespace(name='TOP')

def port(name,poly,box):
    return TerminalPort(name,'10/0',0,3,(poly,),(box,))

class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.poly=Poly([(0,0),(100,0),(100,25),(25,25),(25,100),(0,100)])
        self.d=port('D',self.poly,(0.,0.,1.,1.))
        self.s=port('S',self.poly,(2.,0.,3.,1.))
    def test_probe_point_is_in_polygon_not_centre_of_bbox(self):
        probe=probe_for_port(self.d,Layout(),FakePya)
        x,y=probe['x_um'],probe['y_um']
        self.assertEqual(probe['layer'],'10/0')
        self.assertTrue(self.poly.inside(Point(round(x/0.01),round(y/0.01))))
        self.assertNotEqual((x,y),(0.5,0.5))
    def test_combined_preview_extent_gives_equal_context(self):
        l,b,r,t=combined_extent({'D':self.d,'S':self.s})
        self.assertLess(l,0)
        self.assertGreater(r,3)
        self.assertLess(b,0)
        self.assertGreater(t,1)
    def test_exact_polygon_outline(self):
        self.assertEqual(len(polygon_contours_um(self.poly,0.01)[0]),6)
    def test_previews_share_xy_extent_and_render_polygons(self):
        class QColor:
            def __init__(self, value):self.value=value
        class QPen:
            def __init__(self,value):pass
        class QBrush:
            def __init__(self,value):pass
        class QPolygonF(list):
            def append(self,point):super().append(point)
        class QPointF:
            def __init__(self,x,y):self.x=x;self.y=y
        class QRectF:
            def __init__(self,*args):self.args=args
        class Scene:
            def __init__(self):self.shapes=[];self.rect=None
            def clear(self):self.shapes=[]
            def addPolygon(self, polygon,pen,brush):self.shapes.append(polygon)
            def setSceneRect(self,rect):self.rect=rect.args
            def addText(self, text):self.shapes.append(text)
        class View:
            def __init__(self):self.fit=None
            def fitInView(self,rect,aspect):self.fit=rect.args
        mockpya=SimpleNamespace(QColor=QColor,QPen=QPen,QBrush=QBrush,
                       QPolygonF=QPolygonF,QPointF=QPointF,QRectF=QRectF,
                       Qt=SimpleNamespace(KeepAspectRatio=1))
        scenes={'D':Scene(),'S':Scene()}
        views={'D':View(),'S':View()}
        draw_port_previews(mockpya,views,scenes,{'D':self.d,'S':self.s},.01)
        self.assertEqual(views['D'].fit,views['S'].fit)
        self.assertEqual(len(scenes['D'].shapes),2)
        self.assertEqual(len(scenes['S'].shapes),2)
        self.assertEqual(len(scenes['D'].shapes[-1]),6)

    def test_metal_topology_reports_distinct_nets_without_ron(self):
        obj=PowerSwitchExtractionDialog.__new__(PowerSwitchExtractionDialog)
        obj._terminal_ports={'D':self.d,'S':self.s};obj._port_layout=Layout()
        obj._metal_net_report=None
        obj._assert_port_context=lambda:None
        obj._connectivity_rules=lambda:{'schema':1,'name':'test','technology':'IHP SG13G2','conductors':['10/0'],'bridges':[]}
        obj.get_selected_profile_key=lambda:'ihp_sg13g2_reference_v0204'
        obj._present_diagnostic=lambda brief,detail:setattr(obj,'diagnostic',(brief,detail))
        result={'probes':[{'name':'D_0','terminal':'D','status':'resolved','net':'N0','layer':'10/0','x_um':.1,'y_um':.1},
                          {'name':'S_0','terminal':'S','status':'resolved','net':'N1','layer':'10/0','x_um':.2,'y_um':.2}],
                'pairs':[{'a':'D','b':'S','same_metal_net':False}],
                'coverage':{'conductors':['10/0'],'incomplete_bridges':[],'ignored':[]},
                'applied_bridges':[], 'technology':'IHP SG13G2','cell':'TOP'}
        with patch('klayout_power_switch_extractor.ui.dialogs.pya',FakePya), \
             patch('klayout_power_switch_extractor.geometry.connectivity.extract_connectivity',return_value=result):
            got=obj.check_selected_metal_nets()
        self.assertIn('DIFFERENT metal nets',got['interpretation'])
        self.assertIn('MOS channel not assessed',obj.diagnostic[0])
        self.assertNotIn('infinite',obj.diagnostic[0].lower())

if __name__=='__main__':unittest.main()


def graphics_backend():
    class Value:
        def __init__(self,*args):self.args=args
    class Polygon(list):
        def push_back(self,value):self.append(value)
    class Path:
        def __init__(self):self.polygons=[];self.closed=0;self.rule=None
        def addPolygon(self,p):self.polygons.append(p)
        def closeSubpath(self):self.closed+=1
        def setFillRule(self,rule):self.rule=rule
    class Scene:
        def __init__(self):self.paths=[];self.text=[]
        def clear(self):self.paths=[];self.text=[]
        def addPath(self,path,*args):self.paths.append(path)
        def addText(self,text):self.text.append(text)
        def setSceneRect(self,rect):self.rect=rect.args
        def addRect(self,*args):raise AssertionError('Bounding-box substitution is forbidden')
    backend=SimpleNamespace(QColor=Value,QPen=Value,QBrush=Value,QPolygonF=Polygon,QPointF=Value,
                            QPainterPath=Path,QRectF=Value,Qt=SimpleNamespace(KeepAspectRatio=1,OddEvenFill=2))
    scenes={k:Scene() for k in ('D','S')}
    views={k:SimpleNamespace(fitInView=lambda *args:None) for k in ('D','S')}
    return backend,scenes,views


def test_compound_qt_path_preserves_hole_contours():
    import klayout.db as db
    poly=db.Polygon(db.Box(0,0,1000,1000));poly.insert_hole(db.Box(300,300,700,700))
    d=TerminalPort('D','10/0',0,0,(poly,),((0,0,1,1),))
    backend,scenes,views=graphics_backend()
    warnings=draw_port_previews(backend,views,scenes,{'D':d},.001)
    assert not warnings
    path=scenes['D'].paths[0]
    assert len(path.polygons)==2 and path.closed==2
    assert path.rule==backend.Qt.OddEvenFill


def test_unsupported_qt_preview_never_substitutes_a_box():
    import klayout.db as db
    poly=db.Polygon(db.Box(0,0,1000,1000))
    d=TerminalPort('D','10/0',0,0,(poly,),((0,0,1,1),))
    backend,scenes,views=graphics_backend()
    del backend.QPolygonF
    warnings=draw_port_previews(backend,views,scenes,{'D':d},.001)
    assert any('unavailable' in text for text in warnings)
    assert any('Exact polygon preview unavailable' in text for text in scenes['D'].text)
