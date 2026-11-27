"""Real DB/P1 FEM checks. These do not claim native GUI validation."""
import hashlib
from pathlib import Path
import pytest
import klayout.db as db
from klayout_power_switch_extractor.geometry.contact_footprints import ContactFootprint
from klayout_power_switch_extractor.resistance.physical_network import extract_passive_resistance, build_network
from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
from test_physical_network import layout, port
from test_captured_passive_workflow import captured, workflow


def test_same_layout_contact_position_converges_to_analytic_solution():
    ly=layout([('1/0',(0,0,10,2))]);source=port('1/0',(0,0,.2,2),'S')
    before=extract_geometry(ly,['1/0']).provenance['geometry_sha256']
    for h in [.5,.25,.125]:
        values=[]
        for x in [4.8,9.8]:
            result=extract_passive_resistance(ly,{'layers':{'1/0':1}},source,port('1/0',(x,0,x+.2,2),'D'),mesh_size_um=h)
            values.append(result.passive_resistance_ohm)
            assert result.passive_resistance_ohm==pytest.approx((x-.2)/2,rel=1e-7)
            assert max(result.kcl_relative_error,result.power_relative_error)<1e-7
        assert values[1]>values[0]
    assert extract_geometry(ly,['1/0']).provenance['geometry_sha256']==before


def tiny_via():
    ly=layout([('1/0',(0,0,10,2)),('2/0',(0,0,10,2)),('3/0',(4.923,.913,5.083,1.073))])
    config={'layers':{'1/0':.1,'2/0':.1},'bridges':[dict(cut='3/0',lower='1/0',upper='2/0',resistance_ohm_per_cut=1)]}
    return ly,config,port('1/0',(0,0,.2,2),'S'),port('2/0',(9.8,0,10,2),'D')


def test_subgrid_via_resolves_locally_and_converges():
    ly,e,s,d=tiny_via();values=[]
    for h in [.5,.25,.125,.0625]:
        net=build_network(extract_geometry(ly,e['layers'],['3/0']),e,s,d,h)
        from klayout_power_switch_extractor.resistance.physical_network import solve_network
        r=solve_network(net);values.append(r.passive_resistance_ohm)
        assert r.status=='CONNECTED_PASSIVE' and len(r.provenance['connected_cuts'])==1
        assert max(r.kcl_relative_error,r.power_relative_error)<1e-7
        if h==.5:
            # Global 0.04 um spacing over both sheets would exceed 25,000 nodes.
            assert sum(m.node_count for m in net.meshes.values())<2000
            assert all(m.provenance['local_refinement_regions'] for m in net.meshes.values())
    assert abs(values[-1]-values[-2])/values[-1]<.01


def test_missing_landing_is_geometric_not_resolution_error():
    ly,e,s,d=tiny_via()
    ly.top_cell().shapes(ly.find_layer(2,0)).clear()
    ly.top_cell().shapes(ly.layer(2,0)).insert(db.Box(9800,0,10000,2000))
    with pytest.raises(ValueError,match='Missing physical landing.*not a mesh-resolution'):
        extract_passive_resistance(ly,e,s,d,mesh_size_um=.5)


def test_contacts_validate_holes_and_multiple_patches_without_gds_edits(workflow,tmp_path):
    dialog,ly,s,d=workflow
    before=extract_geometry(ly,['8/0','10/0']).provenance['geometry_sha256']
    dialog.set_contact_footprints('S',[ContactFootprint.rectangle('S',3,0,1,1),ContactFootprint.rectangle('S',3,5,1,1)])
    dialog.set_contact_footprints('D',[ContactFootprint.rectangle('D',3,2,1,1)])
    dialog.set_contact_mode('local')
    result=dialog.run_passive_extraction()
    assert result.passive_resistance_ohm>1.75
    assert result.provenance['electrode_boundary_mode']=='local'
    assert len(result.provenance['electrodes']['S']['patches'])==2
    dialog.set_contact_footprints('D',[ContactFootprint.rectangle('D',0,2,1,1)])
    assert dialog.last_passive_result is None
    with pytest.raises(RuntimeError):dialog.export_passive_report(tmp_path/'stale.json')
    with pytest.raises(ValueError,match='entirely within'):
        dialog.set_contact_footprints('S',[ContactFootprint.rectangle('S',3,2,1,1)])
    assert extract_geometry(ly,['8/0','10/0']).provenance['geometry_sha256']==before


def test_contact_rejects_hole_and_local_mode_has_no_plane_fallback():
    ly=layout([('1/0',(0,0,10,10))]);poly=db.Polygon(db.Box(0,0,10000,10000));poly.insert_hole(db.Box(4000,4000,6000,6000))
    from dataclasses import replace
    p=replace(captured(ly,'S','1/0',[(0,0,10,10)]),polygons=(poly,))
    with pytest.raises(ValueError,match='outside holes'):
        ContactFootprint.rectangle('S',4.5,4.5,1,1).validate(p,.001)


def test_local_mode_missing_contact_refuses_full_plane_substitution(workflow):
    dialog,*_=workflow;dialog.set_contact_mode('local')
    with pytest.raises(ValueError,match='requires at least one'):dialog.run_passive_extraction()
    assert dialog.last_passive_result is None


def test_experimental_fixture_is_identified_not_rewritten():
    p=Path(__file__).resolve().parents[1]/'Examples/1.gds'
    assert hashlib.sha256(p.read_bytes()).hexdigest()=='a197f9c56a6cebf88330558b30dd421f1a4d9aa9ca55025d8e4703cb92f16e33'


def test_coordinates_are_copied_before_transient_native_iterator_advances():
    from types import SimpleNamespace
    from klayout_power_switch_extractor.geometry.mesh import extract_polygon_coordinates
    class TransientPolygon:
        holes=0
        def each_point_hull(self):
            point=SimpleNamespace(x=0,y=0)
            for x,y in [(0,0),(1000,0),(1000,1000),(0,1000)]:
                point.x=x;point.y=y;yield point
        def each_point_hole(self,index):return iter(())
    outer,holes=extract_polygon_coordinates(TransientPolygon(),.001)
    assert outer==[(0,0),(1,0),(1,1),(0,1)] and not holes


def test_ruler_adapter_preserves_micrometres_and_appends_patches(workflow,monkeypatch):
    from types import SimpleNamespace
    dialog,*_=workflow
    annotation=SimpleNamespace(points=[SimpleNamespace(x=0.,y=0.),SimpleNamespace(x=.2,y=2.)])
    dialog._capture_view=SimpleNamespace(each_annotation=lambda:iter([annotation]))
    monkeypatch.setattr(dialog,'_assert_port_context',lambda:None)
    patch=dialog.capture_contact_annotation('S')
    assert patch.polygon==((0,0),(.2,0),(.2,2),(0,2))
    annotation.points=[SimpleNamespace(x=0.,y=4.),SimpleNamespace(x=.2,y=6.)]
    dialog.capture_contact_annotation('S')
    assert len(dialog._contact_footprints['S'])==2
    assert dialog._contact_mode=='local'


def test_changed_native_selection_invalidates_report_signature(workflow,tmp_path,monkeypatch):
    from types import SimpleNamespace
    dialog,*_=workflow
    view=SimpleNamespace(object_selection=[])
    dialog._capture_view=view
    monkeypatch.setattr(dialog,'_assert_port_context',lambda:None)
    dialog.run_passive_extraction()
    view.object_selection=[SimpleNamespace(cv_index=0,top=0,layer=1,source_trans='new transform',shape='new shape')]
    with pytest.raises(RuntimeError,match='changed'):dialog.export_passive_report(tmp_path/'stale.json')
    assert dialog.last_passive_result is None


def test_advanced_sheet_path_uses_local_contacts_and_preserves_plane(tmp_path):
    from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
    from klayout_power_switch_extractor.profiles.manager import ProfileStore
    root=Path(__file__).resolve().parents[1]
    ly=layout([('10/0',(0,0,10,2))])
    dialog=PowerSwitchExtractionDialog(profile_store=ProfileStore(tmp_path/'profiles',root/'klayout_power_switch_extractor/profiles/data'))
    dialog.set_captured_ports(ly,{k:captured(ly,k,'10/0',[(0,0,10,2)]) for k in ('S','D')})
    dialog.set_contact_footprints('S',[ContactFootprint.rectangle('S',0,0,.2,2)])
    dialog.set_contact_footprints('D',[ContactFootprint.rectangle('D',9.8,0,.2,2)])
    dialog.set_contact_mode('local')
    mesh,source,drain,*_=dialog._get_or_create_analysis_mesh()
    assert not set(source)&set(drain)
    assert mesh.provenance['area_um2']==pytest.approx(20)
    assert mesh.provenance['electrode_boundary_mode']=='local'
    result=dialog.run_delaunay_mesh_solve()
    assert result.resistance_ohm>0
