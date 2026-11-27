"""Actual Windows Qt -> captured metal -> official LVS -> PSP -> export regression."""
import os,sys,json,traceback
from pathlib import Path
root=Path(os.environ['PEOC_NATIVE_SOURCE']);sys.path.insert(0,str(root))
output=Path(os.environ['PEOC_TEST_OUTPUT']);home=Path(os.environ['KLAYOUT_HOME'])
report=dict(status='failed',checks={},physical_shift_gesture='not_executed')
try:
 import pya
 from klayout_power_switch_extractor import __version__
 from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
 from klayout_power_switch_extractor.profiles.manager import ProfileStore
 from klayout_power_switch_extractor.geometry.contact_footprints import ContactFootprint
 from klayout_power_switch_extractor.ui.qtcompat import qt_str
 app=pya.Application.instance();report.update(klayout=app.version(),plugin_version=__version__,python=sys.version)
 pilot=root/'Examples/constructed_dev3/pilot_config.json';cfg=json.loads(pilot.read_text())
 cv=app.main_window().load_layout(str(pilot.parent/cfg['gds']),1);ly=cv.layout();top=ly.top_cell();layer=ly.find_layer(8,0);view=cv.view()
 view.select_cell(top.cell_index(),cv.index());view.add_missing_layers()
 store=ProfileStore(home/'profiles',root/'klayout_power_switch_extractor/profiles/data')
 dialog=PowerSwitchExtractionDialog(profile_store=store);dialog.dialog.show();app.process_events()
 keys=[p['key'] for p in store.list_profiles()] if hasattr(store,'list_profiles') else []
 for p in dialog.get_available_profiles():
  if 'ihp_sg13g2_reference_v0204' in p['key']:dialog.set_selected_profile(p['key']);break
 shapes=[s.dup() for s in top.shapes(layer).each()]
 for terminal,x in [('S',.3),('D',1.4)]:
  shape=next(s for s in shapes if s.bbox().left*ly.dbu<=x<=s.bbox().right*ly.dbu and s.bbox().bottom*ly.dbu<=.3<=s.bbox().top*ly.dbu)
  obj=pya.ObjectInstPath();obj.top=top.cell_index();obj.cv_index=cv.index();obj.layer=layer;obj.shape=shape;obj.seq=0;view.object_selection=[obj]
  dialog.capture_terminal(terminal)
 for terminal in ('S','D'):
  contact=cfg['external_contacts'][terminal];patch=ContactFootprint(terminal,tuple(tuple(p) for p in contact['polygon_um']))
  dialog.set_contact_footprints(terminal,(patch,))
 dialog.set_contact_mode('local');dialog.mesh_size_input.setText('.025');dialog.set_vgs(1);dialog.set_vds(.05);dialog.set_temperature(27)
 dialog.configure_mos_backend(pilot,root/'validation/dev4/backend.json',home/'mos_results',sys.executable)
 dialog.set_mos_conditions(vbs=0,corner='mos_tt')
 prepared=dialog.run_mos_extraction(execute=False);assert dialog.mos_state=='PREPARED'
 report['checks']['gui_prepared_without_simulation']=True
 result=dialog.run_mos_extraction();assert dialog.mos_state=='EXECUTED_UNVALIDATED'
 assert result['terminal_current_a']>0 and result['kcl_relative_error']<1e-6
 report['nominal_result']=result;report['checks']['gui_actual_psp_pex_execution']=True
 verification=dialog.verify_mos_result();assert dialog.mos_state=='VALIDATED_AGAINST_REFERENCE'
 assert verification['mos_only_relative_current_delta']<1e-6
 report['checks']['gui_independent_same_model_reference_verification']=True
 dialog.export_mos_report(home/'mos_report.json');report['checks']['gui_mos_export']=True
 dialog._on_gate_bias_changed(80);assert dialog.last_mos_result is None and dialog.mos_state=='INVALID'
 try:dialog.export_mos_report(home/'stale_mos.json');raise AssertionError('stale report accepted')
 except RuntimeError:pass
 lower=dialog.run_mos_extraction();assert 0<lower['terminal_current_a']<result['terminal_current_a']
 report['gate_08_current_a']=lower['terminal_current_a'];report['checks']['gate_slider_controls_real_psp_and_invalidates']=True
 dialog.mos_vbs_input.setText('-.1');app.process_events();assert dialog.last_mos_result is None
 report['checks']['vbs_widget_invalidates']=True
 dialog.dialog.close();app.process_events();other=PowerSwitchExtractionDialog(profile_store=store);other.dialog.show();app.process_events();other.dialog.close()
 report['checks']['native_close_reopen']=True;report['status']='passed'
except BaseException:report['error']=traceback.format_exc()
output.write_text(json.dumps(report,indent=2),encoding='utf8')
import pya
pya.Application.instance().exit(0 if report['status']=='passed' else 1)
