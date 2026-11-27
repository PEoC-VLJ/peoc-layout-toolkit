"""Real KLayout DB/L2N + headless UI orchestration; native desktop Qt is separate."""
from pathlib import Path
from types import SimpleNamespace
import json
import math
import pytest
import klayout.db as db
from klayout_power_switch_extractor.geometry.terminal_ports import TerminalPort, from_object_selection
from klayout_power_switch_extractor.geometry.port_net_probes import probes_for_port
from klayout_power_switch_extractor.profiles.manager import ProfileStore
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog

ROOT = Path(__file__).resolve().parents[1]


def captured(layout, terminal, layer, boxes):
    polygons = tuple(db.Polygon(db.DBox(*box).to_itype(layout.dbu)) for box in boxes)
    return TerminalPort(terminal, layer, 0, layout.top_cell().cell_index(), polygons, tuple(boxes))


@pytest.fixture
def workflow(tmp_path):
    ly = db.Layout();ly.dbu = .001;c = ly.create_cell('TOP')
    for lid, box in [('8/0',(0,0,4,2)),('8/0',(0,4,4,6)),('10/0',(0,0,4,6)),
                     ('19/0',(0,0,2,2)),('19/0',(0,4,2,6))]:
        no,dt = map(int,lid.split('/'))
        c.shapes(ly.layer(no,dt)).insert(db.DBox(*box).to_itype(ly.dbu))
    store = ProfileStore(tmp_path/'profiles', ROOT/'klayout_power_switch_extractor/profiles/data')
    dialog = PowerSwitchExtractionDialog(profile_store=store)
    s = captured(ly,'S','8/0',[(0,0,4,2),(0,4,4,6)])
    d = captured(ly,'D','10/0',[(0,0,4,6)])
    dialog.set_captured_ports(ly, {'S':s,'D':d})
    return dialog,ly,s,d


def test_ui_button_uses_real_passive_api_for_all_selected_patches(workflow, monkeypatch, tmp_path):
    dialog,ly,s,d = workflow
    monkeypatch.setattr(dialog.pipeline, 'legacy_educational_estimate', lambda *a,**k: pytest.fail('obsolete pipeline used'))
    result = dialog._on_solve_clicked()
    assert result.status == 'CONNECTED_PASSIVE'
    assert result.passive_resistance_ohm == pytest.approx(1.75)
    assert len(result.provenance['electrodes']['S']['patches']) == 2
    assert result.kcl_relative_error < 1e-7 and result.power_relative_error < 1e-7
    assert result.terminal_ron_ohm is None and dialog.last_result is None
    path = dialog.export_signoff_report(tmp_path/'passive.html')
    assert 'NOT MOS R_ON' in path.read_text(encoding='utf8')


def test_native_layout_to_netlist_metal1_via1_metal2_checks_each_patch(workflow):
    dialog,*_ = workflow
    report = dialog.check_selected_metal_nets()
    assert len(report['probes']) == 3
    assert all(p['status']=='resolved' for p in report['probes'])
    assert 'METAL PATH' in report['interpretation']
    assert 'zero-ohm' in report['interpretation']
    assert dialog.last_passive_result is None


@pytest.mark.parametrize('overlap',[False,True])
def test_real_gds_open_and_ideal_electrode_short(tmp_path,overlap):
    ly=db.Layout();ly.dbu=.001;c=ly.create_cell('TOP')
    for box in [(0,0,4,2),(8,0,12,2)]:
        c.shapes(ly.layer(10,0)).insert(db.DBox(*box).to_itype(ly.dbu))
    file=tmp_path/'passive.gds';ly.write(str(file))
    dialog=PowerSwitchExtractionDialog(layout_input=file)
    s=captured(ly,'S','10/0',[(0,0,4,2)])
    d=captured(ly,'D','10/0',[(0,0,4,2)] if overlap else [(8,0,12,2)])
    dialog.set_captured_ports(file,{'S':s,'D':d})
    result=dialog.run_passive_extraction(mesh_size_um=1)
    assert result.status == ('SHORT' if overlap else 'OPEN')
    assert result.terminal_ron_ohm is None
    assert result.provenance['gds_sha256']
    assert result.passive_resistance_ohm == 0 if overlap else math.isinf(result.passive_resistance_ohm)
    report=dialog.export_passive_report(tmp_path/'report.json')
    assert json.loads(report.read_text())['status']==result.status


def test_every_group_patch_must_resolve_in_the_mesh(workflow):
    dialog,ly,s,d=workflow
    outside=captured(ly,'S','8/0',[(0,0,4,2),(100,100,101,101)])
    dialog.set_captured_ports(ly,{'S':outside,'D':d})
    with pytest.raises(ValueError,match='patch 1'):
        dialog.run_passive_extraction()
    assert dialog.last_passive_result is None


@pytest.mark.parametrize('change',['geometry','profile_file','profile_selection','terminals','voltage'])
def test_result_invalidation_for_all_physical_inputs(workflow,tmp_path,change):
    dialog,ly,s,d=workflow
    dialog.run_passive_extraction()
    if change=='geometry':
        ly.top_cell().shapes(ly.layer(8,0)).insert(db.Box(5000,0,6000,1000))
    elif change=='profile_file':
        key=dialog.get_selected_profile_key();p=dialog.profile_store.load(key)
        p['physical_parameters']['via_resistances_ohm']['via1']=7
        dialog.profile_store.save(key,p)
    elif change=='profile_selection':
        dialog.set_selected_profile('ihp_sg13g2_educational_profile')
    elif change=='terminals':
        dialog._terminal_ports['S']=captured(ly,'S','8/0',[(0,0,1,2)])
    else:
        dialog.set_vds(.2)
    with pytest.raises((ValueError,RuntimeError),match='context|changed|solution'):
        dialog.export_passive_report(tmp_path/'stale.html')
    assert dialog.last_passive_result is None
    assert not (tmp_path/'stale.html').exists()


def test_disk_gds_changed_without_reloading_database(workflow,tmp_path):
    dialog,ly,s,d=workflow
    file=tmp_path/'loaded.gds';ly.write(str(file));dialog.set_captured_ports(file,{'S':s,'D':d})
    dialog.run_passive_extraction()
    other=db.Layout();other.read(str(file));other.top_cell().shapes(other.layer(8,0)).insert(db.Box(8000,0,9000,1000));other.write(str(file))
    with pytest.raises(ValueError,match='Stale port context'):
        dialog.export_passive_report(tmp_path/'stale.json')


@pytest.mark.parametrize('mirror',[False,True])
def test_real_hierarchy_transform_and_multi_polygon_capture(mirror):
    ly=db.Layout();ly.dbu=.001;child=ly.create_cell('CHILD');top=ly.create_cell('TOP')
    layer=ly.layer(8,0)
    a=child.shapes(layer).insert(db.Box(0,0,1000,2000))
    b=child.shapes(layer).insert(db.Box(3000,0,4000,2000))
    trans=db.ICplxTrans(2,90,mirror,10000,20000)
    top.insert(db.CellInstArray(child.cell_index(),trans))
    selections=[SimpleNamespace(shape=shape,layout=ly,layer=layer,cv_index=0,top=top.cell_index(),
                                source_trans=trans,is_cell_inst=False) for shape in (a,b)]
    port=from_object_selection('S',selections,db,['8/0'])
    assert len(port.polygons)==2
    assert port.boxes_um[0]==pytest.approx((10,20,14,22) if mirror else (6,20,10,22))
    assert port.boxes_um[1]==pytest.approx((10,26,14,28) if mirror else (6,26,10,28))
    probes=probes_for_port(port,ly,db)
    assert len(probes)==2 and probes[1]['y_um']>26


def test_native_capture_adapter_invalidates_equal_index_different_view(workflow,monkeypatch):
    dialog,ly,s,d=workflow
    layer=ly.find_layer(10,0)
    shape=next(ly.top_cell().shapes(layer).each())
    selection=SimpleNamespace(shape=shape,layout=ly,layer=layer,cv_index=0,top=ly.top_cell().cell_index(),
                              source_trans=db.Trans(),is_cell_inst=False)
    cv=SimpleNamespace(layout=ly,cell=ly.top_cell(),filename='')
    view=SimpleNamespace(object_selection=[selection],active_cellview=cv,active_cellview_index=0)
    win=SimpleNamespace(current_view=view)
    class Backend:
        Application=SimpleNamespace(instance=lambda:SimpleNamespace(main_window=win))
        def __getattr__(self,name):return getattr(db,name)
    monkeypatch.setattr('klayout_power_switch_extractor.ui.dialogs.pya',Backend())
    dialog.capture_terminal('D')
    assert dialog._terminal_ports['D'].top_cell_index==ly.top_cell().cell_index()
    win.current_view=SimpleNamespace(object_selection=[],active_cellview=cv,active_cellview_index=0)
    with pytest.raises(ValueError,match='Stale port context'):
        dialog.check_selected_metal_nets()
    assert not dialog._terminal_ports


def test_invalid_gui_voltage_does_not_use_old_numeric_default(workflow):
    dialog,*_=workflow
    dialog.vds_input=SimpleNamespace(text='not-a-voltage')
    with pytest.raises(ValueError):dialog.run_passive_extraction()
    assert dialog.last_passive_result is None


def test_interior_probe_avoids_actual_hole_and_boundary():
    ly=db.Layout();ly.dbu=.001;c=ly.create_cell('TOP')
    poly=db.Polygon(db.Box(0,0,1000,1000));poly.insert_hole(db.Box(300,300,700,700))
    port=TerminalPort('D','10/0',0,c.cell_index(),(poly,),((0,0,1,1),))
    probe=probes_for_port(port,ly,db)[0]
    x,y=probe['x_um']/.001,probe['y_um']/.001
    assert 0<x<1000 and 0<y<1000
    assert not (300<=x<=700 and 300<=y<=700)


def test_two_native_capture_actions_preserve_first_group(workflow,monkeypatch):
    dialog,ly,*_=workflow
    top=ly.top_cell();layer_d=ly.find_layer(10,0);layer_s=ly.find_layer(8,0)
    def selections(layer):
        return [SimpleNamespace(shape=shape,layout=ly,layer=layer,cv_index=0,top=top.cell_index(),
                source_trans=db.Trans(),is_cell_inst=False) for shape in top.shapes(layer).each()]
    cv=SimpleNamespace(layout=ly,cell=top,filename='')
    view=SimpleNamespace(object_selection=selections(layer_d),active_cellview=cv,active_cellview_index=0)
    class Backend:
        Application=SimpleNamespace(instance=lambda:SimpleNamespace(main_window=SimpleNamespace(current_view=view)))
        def __getattr__(self,name):return getattr(db,name)
    monkeypatch.setattr('klayout_power_switch_extractor.ui.dialogs.pya',Backend())
    dialog.capture_terminal('D')
    view.object_selection=selections(layer_s)
    dialog.capture_terminal('S')
    assert set(dialog._terminal_ports)=={'D','S'}
    assert len(dialog._terminal_ports['S'].polygons)==2
    assert dialog.run_passive_extraction().passive_resistance_ohm==pytest.approx(1.75)


def test_same_profile_and_cell_indices_do_not_retain_advanced_fields(workflow):
    dialog,ly,*_=workflow
    ly.top_cell().shapes(ly.layer(8,0)).insert(db.Box(8000,0,9000,1000))
    with pytest.raises(ValueError,match='Stale port context'):
        dialog.run_delaunay_mesh_solve()
    assert dialog.mesh_result is None


@pytest.mark.parametrize('source_vias',[False,True])
def test_serialized_gds_absent_and_present_source_vias(workflow,tmp_path,source_vias):
    dialog,ly,s,d=workflow
    if not source_vias:
        ly.top_cell().shapes(ly.find_layer(19,0)).clear()
    file=tmp_path/'source_vias.gds'
    ly.write(str(file))
    dialog.set_captured_ports(file,{'S':s,'D':d})
    topology=dialog.check_selected_metal_nets()
    result=dialog.run_passive_extraction()
    assert result.provenance['gds_sha256']
    assert result.terminal_ron_ohm is None
    if source_vias:
        assert 'METAL PATH' in topology['interpretation']
        assert result.status=='CONNECTED_PASSIVE'
        assert result.passive_resistance_ohm==pytest.approx(1.75)
        assert result.kcl_relative_error<1e-7 and result.power_relative_error<1e-7
    else:
        assert 'DIFFERENT metal nets' in topology['interpretation']
        assert result.status=='OPEN' and math.isinf(result.passive_resistance_ohm)


def test_legacy_mode_does_not_validate_unused_passive_mesh_input():
    dialog=PowerSwitchExtractionDialog(layout_input=ROOT/'Examples/1.gds')
    dialog._allow_legacy=True
    dialog.mesh_size_input=SimpleNamespace(text='unused invalid passive target')
    result=dialog.run_extraction()
    assert result.classification=='calibrated_legacy_educational_estimate'
    assert result.terminal_ron_ohm is None


def test_partial_qt_graphics_capability_preserves_electrode_geometry(workflow):
    dialog,*_=workflow
    before=dialog.port_signature()
    dialog._port_views={'D':object()};dialog._port_scenes={'D':object()}
    dialog._refresh_port_views()
    assert dialog.port_signature()==before
    assert dialog.run_passive_extraction().passive_resistance_ohm==pytest.approx(1.75)
