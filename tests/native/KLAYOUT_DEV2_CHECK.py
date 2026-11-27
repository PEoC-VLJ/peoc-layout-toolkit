"""Native GUI regression macro. Requires an explicitly isolated KLAYOUT_HOME.

Run with -nc -t -rx -r KLAYOUT_DEV2_CHECK.py; set PEOC_TEST_OUTPUT as well.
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
report={'checks':{},'shift_keyboard_gesture':'manual_not_executed'}
def stage(name):
    report['stage']=name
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
    cv=app.main_window().create_layout(1)
    ly=cv.layout();ly.dbu=.001;top=ly.create_cell('PEOC_DISPOSABLE_TEST')
    layer=ly.layer(10,0)
    shapes=[top.shapes(layer).insert(pya.Box(0,0,10000,2000)),
            top.shapes(layer).insert(pya.Box(0,4000,10000,6000))]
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
    select(shapes[:1]);dialog.capture_terminal('S')
    stage('source_captured')
    report['checks']['native_multi_polygon_selection']=True
    assert set(dialog._port_scenes)=={'D','S'}
    assert all(scene.items() for scene in dialog._port_scenes.values())
    report['checks']['native_ds_previews']=True
    for terminal,a,b in [('S',(0,0),(.2,2)),('D',(9.8,0),(10,2))]:
        ann=pya.Annotation();ann.p1=pya.DPoint(*a);ann.p2=pya.DPoint(*b)
        view.insert_annotation(ann)
        dialog.capture_contact_annotation(terminal)
        stage(terminal+'_contact_captured')
    report['checks']['native_ruler_contact_capture']=True
    result=dialog.run_passive_extraction(mesh_size_um=.5)
    assert result.status=='CONNECTED_PASSIVE'
    rho=store.load(dialog.get_selected_profile_key())['physical_parameters']['sheet_resistances_ohm_per_sq']['metal2']
    assert abs(result.passive_resistance_ohm-4.8*rho)<1e-7
    report['passive_resistance_ohm']=result.passive_resistance_ohm
    report['checks']['embedded_passive_solve']=True
    dialog.mesh_size_input.setText('.25');assert dialog.last_passive_result is None
    dialog.run_passive_extraction()
    dialog.set_contact_mode('full_plane');assert dialog.last_passive_result is None
    report['checks']['solver_and_boundary_invalidation']=True
    assert extract_geometry(ly,['10/0']).provenance['geometry_sha256']==before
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
