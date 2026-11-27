"""Native GUI regression macro. Requires an explicitly isolated KLAYOUT_HOME.

Run through run_native_validation.py with a fresh isolated profile.
Creates disposable in-memory shapes/rulers, never opens or edits user GDS.
Programmatic multiselection is tested; physical Shift-key gestures are manual.
"""
import os
import sys
import json
import traceback
from pathlib import Path

home=Path(os.environ['KLAYOUT_HOME']).resolve()
output=Path(os.environ['PEOC_TEST_OUTPUT']).resolve()
if home==Path.home()/'KLayout' or not home.is_dir():
    raise RuntimeError('An existing isolated KLAYOUT_HOME is required')
source=Path(os.environ.get('PEOC_NATIVE_SOURCE',str(Path(__file__).resolve().parent)))
sys.path.insert(0,str(source))
import time
started=time.monotonic()
from klayout_power_switch_extractor import __version__
report={'plugin_version':__version__,'checks':{},'shift_keyboard_gesture':'manual_not_executed'}
def stage(name):
    report['stage']=name
    report['elapsed_seconds']=time.monotonic()-started
    output.write_text(json.dumps(report,indent=2),encoding='utf8')
stage('script_entered')
try:
    import pya
    import numpy
    import scipy
    from scipy.spatial import Delaunay
    from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
    from klayout_power_switch_extractor.profiles.manager import ProfileStore
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    app=pya.Application.instance()
    report.update(klayout=app.version(),python=sys.version,numpy=numpy.__version__,scipy=scipy.__version__)
    Delaunay(numpy.array([[0.,0.],[1.,0.],[0.,1.],[1.,1.]]))
    report['checks']['embedded_numpy_scipy_abi']=True
    stage('abi_loaded')
    # Build outside the viewer DB, then reload and obtain fresh shape handles.
    # Inserting into a non-editable view can invalidate earlier Shape references.
    import hashlib
    fixture=pya.Layout(True);fixture.dbu=.001;cell=fixture.create_cell('PEOC_DISPOSABLE_TEST')
    fixture_layer=fixture.layer(10,0)
    cell.shapes(fixture_layer).insert(pya.Box(0,0,10000,2000))
    cell.shapes(fixture_layer).insert(pya.Box(0,4000,10000,6000))
    file=home/'native_fixture.gds'
    save_options=pya.SaveLayoutOptions();save_options.gds2_write_timestamps=False;fixture.write(str(file),save_options)
    file_sha=hashlib.sha256(file.read_bytes()).hexdigest()
    cv=app.main_window().load_layout(str(file),1)
    ly=cv.layout();top=ly.top_cell();layer=ly.find_layer(10,0)
    shapes=[s.dup() for s in top.shapes(layer).each()]
    view=cv.view();view.select_cell(top.cell_index(),cv.index());view.add_missing_layers()
    stage('disposable_view_created')
    before=extract_geometry(ly,['10/0']).provenance['geometry_sha256']
    store=ProfileStore(home/'test_profiles',source/'klayout_power_switch_extractor/profiles/data')
    dialog=PowerSwitchExtractionDialog(profile_store=store)
    dialog.dialog.show();app.process_events()
    stage('dialog_created')
    def select(shape_list):
        selection=[]
        for i,shape in enumerate(shape_list):
            obj=pya.ObjectInstPath();obj.top=top.cell_index();obj.cv_index=cv.index()
            obj.layer=layer;obj.shape=shape;obj.seq=i
            selection.append(obj)
        view.object_selection=selection
    select(shapes);dialog.capture_terminal('D')
    stage('drain_captured')
    assert len(dialog._terminal_ports['D'].polygons)==2
    select(shapes);dialog.capture_terminal('S')
    stage('source_captured')
    report['captured_geometry']={k:dict(boxes=p.boxes_um,polygons=[str(poly) for poly in p.polygons]) for k,p in dialog._terminal_ports.items()}
    assert all(len(p.polygons)==2 for p in dialog._terminal_ports.values())
    assert all(set(p.boxes_um)=={(0.,0.,10.,2.),(0.,4.,10.,6.)} for p in dialog._terminal_ports.values())
    stage('capture_snapshot_diagnostic')
    report['checks']['native_multi_polygon_selection']=True
    assert set(dialog._port_scenes)=={'D','S'}
    assert all(scene.items() for scene in dialog._port_scenes.values())
    report['checks']['native_ds_previews']=True
    for terminal,a,b in [('S',(0,0),(.2,2)),('S',(0,4),(.2,6)),('D',(9.8,0),(10,2)),('D',(9.8,4),(10,6))]:
        ann=pya.Annotation();ann.p1=pya.DPoint(*a);ann.p2=pya.DPoint(*b)
        from klayout_power_switch_extractor.geometry.ruler_contacts import snapshot_rulers
        previous={r.annotation_id for r in snapshot_rulers(view)}
        view.insert_annotation(ann)
        added={r.annotation_id for r in snapshot_rulers(view)}-previous
        assert len(added)==1
        identifier=added.pop()
        dialog.refresh_contact_rulers()
        dialog.contact_ruler_combo.setCurrentIndex(dialog._ruler_choice_ids.index(identifier))
        captured_contact=dialog._on_contact_annotation(terminal)
        assert captured_contact is not None and captured_contact.source_ruler_id==identifier
        stage(terminal+'_contact_captured')
    report['checks']['native_ruler_contact_capture']=True
    result=dialog.run_passive_extraction(mesh_size_um=.5)
    assert result.status=='CONNECTED_PASSIVE'
    rho=store.load(dialog.get_selected_profile_key())['physical_parameters']['sheet_resistances_ohm_per_sq']['metal2']
    report['numeric_diagnostic']=dict(resistance=result.passive_resistance_ohm,expected=2.4*rho,
        contacts={k:[p.__dict__ for p in v] for k,v in dialog._contact_footprints.items()},
        kcl_relative_error=result.kcl_relative_error,power_relative_error=result.power_relative_error)
    stage('passive_solve_diagnostic')
    assert abs(result.passive_resistance_ohm-2.4*rho)<1e-7
    assert all(len(p)==2 for p in dialog._contact_footprints.values())
    try:
        dialog.capture_contact_annotation('D')
        raise AssertionError('Ambiguous ruler selection accepted')
    except ValueError:
        pass
    report['checks']['ambiguous_rulers_refused']=True
    report['passive_resistance_ohm']=result.passive_resistance_ohm
    report['checks']['embedded_passive_solve']=True
    dialog.mesh_size_input.setText('.25');assert dialog.last_passive_result is None
    dialog.run_passive_extraction()
    dialog.set_contact_mode('full_plane');assert dialog.last_passive_result is None
    report['checks']['solver_and_boundary_invalidation']=True
    dialog.set_contact_mode('local')
    dialog.run_passive_extraction()
    dialog.export_passive_report(home/'passive.json')
    report['checks']['native_report_export']=True
    dialog.vds_input.setText('.2');assert dialog.last_passive_result is None
    try:
        dialog.export_passive_report(home/'stale.json')
        raise AssertionError('Stale export accepted')
    except RuntimeError:
        pass
    assert not (home/'stale.json').exists()
    result=dialog.run_passive_extraction()
    assert abs(result.current_a-.2/result.passive_resistance_ohm)<1e-9
    report['checks']['bias_invalidation_and_stale_export_refusal']=True
    assert extract_geometry(ly,['10/0']).provenance['geometry_sha256']==before
    assert hashlib.sha256(file.read_bytes()).hexdigest()==file_sha
    report['fixture_sha256']=file_sha
    report['checks']['contacts_do_not_edit_layout']=True
    dialog.dialog.close();app.process_events()
    dialog=PowerSwitchExtractionDialog(profile_store=store)
    dialog.dialog.show();app.process_events();dialog.dialog.close();app.process_events()
    report['checks']['qt_close_reopen']=True
    # The transient test layout is intentionally never saved.
    report['status']='passed'
except BaseException:
    report['status']='failed';report['error']=traceback.format_exc()
output.write_text(json.dumps(report,indent=2),encoding='utf8')
try: pya.Application.instance().exit(0 if report['status']=='passed' else 1)
except NameError: pass
