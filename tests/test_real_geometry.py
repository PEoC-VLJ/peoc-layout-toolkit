"""Geometry and continuum limits, independent of empirical MOS calibration."""
import math
import numpy as np
import pytest
import klayout.db as db
from klayout_power_switch_extractor.geometry.mesh import MeshGenerator2D, extract_polygon_coordinates
from klayout_power_switch_extractor.resistance.solvers import solve_unstructured_mesh_resistance
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
from klayout_power_switch_extractor.resistance.physical_network import Electrode


def triangle_area(mesh):
    return sum(abs(np.linalg.det(np.array([mesh.nodes[t[1]]-mesh.nodes[t[0]],mesh.nodes[t[2]]-mesh.nodes[t[0]]])))/2 for t in mesh.triangles)


def make_layout():
    ly=db.Layout();ly.dbu=0.001;c=ly.create_cell('triangular')
    c.shapes(ly.layer(8,0)).insert(db.DPolygon([db.DPoint(0,0),db.DPoint(10,0),db.DPoint(0,10)]).to_itype(ly.dbu))
    return ly


def test_dialog_real_triangle_not_bounding_rectangle():
    dlg=PowerSwitchExtractionDialog(layout_input=make_layout())
    dlg.set_sheet_electrodes(Electrode('8/0',((0,0),(1,0),(1,10),(0,10)),'S'),
                             Electrode('8/0',((5,0),(10,0),(10,1),(5,1)),'D'))
    mesh,*_=dlg._get_or_create_analysis_mesh()
    assert triangle_area(mesh)==pytest.approx(50)
    assert mesh.provenance['source']=='KLayout_database'
    assert mesh.provenance['cell']=='triangular'
    assert mesh.provenance['layer']=='8/0'


def test_real_layout_missing_ports_never_becomes_example():
    dlg=PowerSwitchExtractionDialog(layout_input=make_layout())
    with pytest.raises(ValueError,match='electrode|port'):
        dlg._get_or_create_analysis_mesh()


@pytest.mark.parametrize('scale',[0.001,0.01])
def test_integer_and_double_polygon_units_and_holes(scale):
    p=db.Polygon(db.Box(0,0,1000,1000));p.insert_hole(db.Box(200,200,400,400))
    outer,holes=extract_polygon_coordinates(p,scale)
    assert max(x for x,y in outer)==pytest.approx(1000*scale)
    assert len(holes)==1
    dp=p.to_dtype(scale)
    assert extract_polygon_coordinates(dp,scale)==(outer,holes)
    mesh=MeshGenerator2D.create_polygon_mesh(p,dbu=scale,max_edge_length=100*scale)
    assert triangle_area(mesh)==pytest.approx(960000*scale**2)


def test_concavity_and_narrow_hole_covered_completely():
    outer=[(0,0),(10,0),(10,2),(2,2),(2,10),(0,10)]
    hole=[(.5,3),(1.5,3),(1.5,8),(.5,8)]
    mesh=MeshGenerator2D.create_polygon_mesh(outer,holes=[hole],max_edge_length=1.1)
    assert triangle_area(mesh)==pytest.approx(31)
    domain=db.Region(db.DPolygon([db.DPoint(*p) for p in outer]).to_itype(1e-6))
    domain-=db.Region(db.DPolygon([db.DPoint(*p) for p in hole]).to_itype(1e-6))
    triangles=db.Region()
    for t in mesh.triangles:
        tri=db.Region(db.DPolygon([db.DPoint(*mesh.nodes[i]) for i in t]).to_itype(1e-6))
        assert (tri-domain).is_empty()
        triangles+=tri
    assert (domain^triangles).area()<10000000  # quantization < 1e-5 um2


def test_rectangle_mesh_convergence_and_kcl():
    errors=[]
    for h in [2,1,.5]:
        mesh=MeshGenerator2D.create_polygon_mesh([(0,0),(20,0),(20,10),(0,10)],max_edge_length=h,sheet_rho=3)
        res=solve_unstructured_mesh_resistance(mesh,source_nodes=mesh.find_nodes_near_segment((0,0),(0,10)),
              drain_nodes=mesh.find_nodes_near_segment((20,0),(20,10)))
        errors.append(abs(res.resistance_ohm-6))
        assert res.conservation_error<1e-7
    assert max(errors)<1e-6


def test_nonuniform_field_mesh_convergence():
    # Concave conductor: unlike a rectangle this field is not linear and the
    # discretization error is measurable. This is convergence, not a silicon fit.
    values=[]
    for h in [2,1,.5]:
        mesh=MeshGenerator2D.create_polygon_mesh([(0,0),(20,0),(20,10),(10,10),(10,20),(0,20)],max_edge_length=h)
        result=solve_unstructured_mesh_resistance(mesh,
            source_nodes=mesh.find_nodes_near_segment((0,0),(20,0)),
            drain_nodes=mesh.find_nodes_near_segment((0,20),(10,20)))
        values.append(result.resistance_ohm)
        assert result.conservation_error<1e-7
    assert values[0]<values[1]<values[2]
    assert values[2]-values[1]<.5*(values[1]-values[0])


def test_multiple_islands_refused_and_scipy_required(monkeypatch):
    region=db.Region(db.Box(0,0,10,10))+db.Region(db.Box(20,0,30,10))
    with pytest.raises(ValueError,match='one island'):
        extract_polygon_coordinates(region)
    import klayout_power_switch_extractor.geometry.mesh as mm
    monkeypatch.setattr(mm,'HAS_SCIPY_DELAUNAY',False)
    with pytest.raises(RuntimeError,match='SciPy'):
        mm.MeshGenerator2D.create_polygon_mesh([(0,0),(1,0),(0,1)])
