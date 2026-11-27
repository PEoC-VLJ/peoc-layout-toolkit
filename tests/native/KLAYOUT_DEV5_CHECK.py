"""Isolated native multifinger Qt + actual PSP test; no physical mouse/Shift claim."""
import os,sys,json,traceback
from pathlib import Path
root=Path(os.environ['PEOC_NATIVE_SOURCE']);sys.path.insert(0,str(root));home=Path(os.environ['KLAYOUT_HOME']);output=Path(os.environ['PEOC_TEST_OUTPUT'])
report=dict(status='failed',checks={},manual_shift_gesture='not_executed')
def checkpoint(stage):
 report['stage']=stage;report['status']='running';output.write_text(json.dumps(report,indent=2),encoding='utf8')
checkpoint('bootstrap')
try:
 import faulthandler
 crash_log=open(str(output)+'.fault.log','w');faulthandler.enable(file=crash_log)
 import pya
 from klayout_power_switch_extractor import __version__
 from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
 from klayout_power_switch_extractor.profiles.manager import ProfileStore
 from klayout_power_switch_extractor.geometry.contact_footprints import ContactFootprint
 from klayout_power_switch_extractor.geometry.terminal_ports import prop
 app=pya.Application.instance();report.update(klayout=app.version(),plugin_version=__version__,python=sys.version)
 store=ProfileStore(home/'profiles',root/'klayout_power_switch_extractor/profiles/data')
 def dialog_for(name):
  config=root/'Examples/constructed_dev5'/name;definition=json.loads(config.read_text());gds=(config.parent/definition['gds']).resolve()
  cv=app.main_window().load_layout(str(gds),1);ly=cv.layout();top=ly.top_cell();layer=ly.find_layer(10,0);view=cv.view()
  view.select_cell(top.cell_index(),cv.index());view.add_missing_layers();dialog=PowerSwitchExtractionDialog(profile_store=store)
  for p in dialog.get_available_profiles():
   if 'ihp_sg13g2_reference_v0204' in p['key']:dialog.set_selected_profile(p['key']);break
  merged=pya.Region(top.begin_shapes_rec(layer));merged.merge();planes=sorted([p.dup() for p in merged.each()],key=lambda p:p.bbox().right)
  for t,plane in [('D',planes[0]),('S',planes[1])]:
   choices=[]
   for shape in top.shapes(layer).each():
    if not (pya.Region(shape.polygon)&pya.Region(plane)).is_empty():
     obj=pya.ObjectInstPath();obj.top=top.cell_index();obj.cv_index=cv.index();obj.layer=layer;obj.shape=shape.dup();obj.seq=len(choices);choices.append(obj)
   view.object_selection=choices;dialog.capture_terminal(t)
  for t in ('D','S'):
   patch=ContactFootprint(t,tuple(tuple(p) for p in definition['external_contacts'][t]['polygon_um']));dialog.set_contact_footprints(t,(patch,))
  dialog.set_contact_mode('local');dialog.mesh_size_input.setText('.3');dialog.set_vgs(1);dialog.set_vds(.05);dialog.set_temperature(27)
  dialog.configure_mos_backend(config,root/'validation/dev4/backend.json',home/'results',sys.executable);dialog.set_mos_conditions(vbs=0,corner='mos_tt')
  dialog.dialog.show();app.process_events();return dialog
 checkpoint('dialog_and_capture');dialog=dialog_for('constructed_connected.json');checkpoint('solve_nominal');result=dialog.run_mos_extraction();checkpoint('render_nominal')
 assert len(result['fingers'])==10 and prop(dialog.finger_table,'rowCount')==10
 assert dialog.finger_scene.items() and len(dialog._port_scenes)==2
 report['checks']['ten_finger_table_and_physical_current_map']=True
 assert result['kcl_relative_error']<1e-6 and result['power_relative_error']<1e-6
 assert max(abs(f['currents_a']['D']) for f in result['fingers'])>min(abs(f['currents_a']['D']) for f in result['fingers'])
 report['checks']['actual_multifinger_currents_not_assumed_equal']=True
 checkpoint('independent_verification');reference=dialog.verify_mos_result();report['checks']['independent_multifinger_reference']=reference['replay_max_absolute_delta']<1e-9
 dialog.export_mos_report(home/'multifinger_report.json');report['checks']['multifinger_export']=True
 dialog._on_gate_bias_changed(80);assert dialog.last_mos_result is None and prop(dialog.finger_table,'rowCount')==0
 checkpoint('solve_low_gate');low=dialog.run_mos_extraction();assert low['terminal_current_a']<result['terminal_current_a']
 report['checks']['gate_bias_controls_ten_real_psp_instances']=True
 report['nominal_current_a']=result['terminal_current_a'];report['low_gate_current_a']=low['terminal_current_a'];report['drc_status']=result['drc_preflight']['status']
 dialog.dialog.close();app.process_events()
 checkpoint('original_open');original=dialog_for('original_open.json');opened=original.run_mos_extraction()
 assert opened['status']=='OPEN' and not opened['spice_executed'] and opened['terminal_secant_resistance_ohm'] is None
 assert opened['recognized_device_count']==10 and prop(original.finger_table,'rowCount')==0
 report['checks']['original_source_metal2_open_no_fabricated_finger_currents']=True
 original.dialog.close();app.process_events();report['checks']['native_close_reopen']=True;report['status']='passed'
except BaseException:report['status']='failed';report['error']=traceback.format_exc()
output.write_text(json.dumps(report,indent=2),encoding='utf8')
import pya
pya.Application.instance().exit(0 if report['status']=='passed' else 1)
