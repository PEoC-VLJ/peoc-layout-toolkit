"""Explicit single-device native PSP workflow, separate from passive D/S solving."""
from pathlib import Path
import hashlib
import json
import uuid


class MosWorkflow:
    def configure_mos_backend(self,pilot_config,backend_config,output_root,klayout_executable):
        self._mos_configuration=tuple(str(Path(p).resolve()) for p in (pilot_config,backend_config,output_root,klayout_executable))
        self.invalidate_results()
        self.mos_state='INVALID'

    def _mos_context_key(self):
        if not getattr(self,'_mos_configuration',None):raise ValueError('Configure an explicit pilot and hash-pinned PSP backend first')
        pilot,backend,_,_=self._mos_configuration
        return hashlib.sha256((self._context_key()+Path(pilot).read_text()+Path(backend).read_text()+
            repr((getattr(self,'_mos_vbs',0.),getattr(self,'_mos_corner','mos_tt')))).encode()).hexdigest()

    def set_mos_conditions(self,*,vbs=0.,corner='mos_tt'):
        self.invalidate_results();self._mos_vbs=float(vbs);self._mos_corner=corner

    def run_mos_extraction(self,*,execute=True):
        self.invalidate_results()
        try:
            self._assert_port_context()
            if set(self._terminal_ports)!={'S','D'} or self._contact_mode!='local':
                raise ValueError('MOS–PEX requires captured D/S and explicit local contact footprints')
            from ..resistance.backend_config import load_backend_config
            from ..resistance.pilot import prepare_configured_pilot
            from ..geometry.physical_layout import extract_geometry
            from ..geometry.ihp_lvs import sha256
            pilot_path,backend_path,output_root,klayout=self._mos_configuration
            context_before=self._mos_context_key()
            backend=load_backend_config(backend_path);pilot_path=Path(pilot_path)
            config=json.loads(pilot_path.read_text(encoding='utf8'));configured_gds=(pilot_path.parent/config['gds']).resolve()
            multi=config.get('expected_devices',1)>1
            if not multi and any(len(self._contact_footprints[t])!=1 for t in ('D','S')):
                raise NotImplementedError('Single-NMOS pilot requires one local external footprint per D/S terminal')
            loaded=getattr(self.layout_loader,'file_path',None)
            if loaded is None or sha256(Path(loaded))!=sha256(configured_gds):
                raise ValueError('Pilot identity does not match the captured saved GDS')
            profile=self.profile_store.load(self.get_selected_profile_key())
            file_snapshot=extract_geometry(configured_gds,profile['layers'],cell_name=self.get_selected_cell())
            db_snapshot=extract_geometry(self.layout_loader,profile['layers'],cell_name=self.get_selected_cell())
            if file_snapshot.provenance['geometry_sha256']!=db_snapshot.provenance['geometry_sha256']:
                raise ValueError('Unsaved geometry differs from the pilot GDS')
            work=Path(output_root)/('mos_'+uuid.uuid4().hex);work.mkdir(parents=True,exist_ok=False)
            (work/'technology_profile.json').write_text(json.dumps(profile,indent=2),encoding='utf8')
            config.update(gds=str(configured_gds),technology_profile='technology_profile.json',
                top_cell=self.get_selected_cell(),mesh_target_um=self._get_passive_mesh_size(),
                bias_v=dict(S=0.,D=self.get_vds(),G=self.get_vgs(),B=getattr(self,'_mos_vbs',0.)),
                corner=getattr(self,'_mos_corner','mos_tt'),temperature_c=self.get_temperature())
            if any(abs(a-b)>1.6 for a in config['bias_v'].values() for b in config['bias_v'].values()):
                raise ValueError('LV pilot bias exceeds the official 1.6 V terminal-difference limit')
            for t in ('D','S'):
                patch=self._contact_footprints[t][0];port=self._terminal_ports[t]
                if multi:
                    config['external_contacts'][t]=dict(layer=port.layer_id,patches=[dict(polygon_um=p.polygon,holes_um=p.holes) for p in self._contact_footprints[t]])
                else:config['external_contacts'][t]=dict(layer=port.layer_id,polygon_um=patch.polygon,holes_um=patch.holes)
            if multi:
                config['ideal_excitations']['G']['voltage_v']=self.get_vgs()
                config['ideal_excitations']['B']['voltage_v']=getattr(self,'_mos_vbs',0.)
            (work/'pilot.json').write_text(json.dumps(config,indent=2),encoding='utf8')
            if multi:
                from ..resistance.multifinger_backend import MultifingerPspBackend
                from ..resistance.multifinger_pilot import build_multifinger_pilot
                backend=MultifingerPspBackend(backend.pdk_root,executable=backend.executable,osdi=backend.osdi,expected_version=backend.expected_version,
                    osdi_build_manifest=backend.osdi_build_manifest,runtime_artifacts=backend.runtime_artifacts)
                request,ports,recognition=build_multifinger_pilot(work/'pilot.json',backend.pdk_root,klayout,work/'run',backend)
                result=backend.solve_dc(request,work/'run/dc',external_ports=ports) if execute else backend.prepare(request,work/'run/dc',external_ports=ports)
                result['multifinger']=True;result['recognized_device_count']=len(request.devices)
                drc_root=backend.pdk_root.parent/'ihp_sg13g2_drc'
                if drc_root.is_dir():
                    from ..geometry.drc_preflight import run_drc_preflight
                    result['drc_preflight']=run_drc_preflight(configured_gds,drc_root,klayout,work/'drc')
                else:result['drc_preflight']={'status':'NOT_RUN','reason':'Pinned official DRC closure unavailable'}
            else:result=prepare_configured_pilot(work/'pilot.json',backend.pdk_root,klayout,work/'run',backend=backend,execute=execute)
            result.update(ui_configuration=config,technology_profile_sha256=sha256(work/'technology_profile.json'),
                selected_resistive_conductors=self.port_signature(),output_directory=str(work),
                validation_scope='PSP execution with numerical checks; not independent model or silicon validation')
            if context_before!=self._mos_context_key():
                self.invalidate_results();raise RuntimeError('Geometry, profile, bias or contacts changed during MOS–PEX execution; results invalidated')
            self.last_mos_result=result;self._mos_context=context_before
            self.mos_state=result['status'] if result['status'] in ('OPEN','SHORT','OFF_LEAKAGE','METALLIC_BYPASS') else ('EXECUTED_UNVALIDATED' if execute else 'PREPARED')
            result['ui_state']=self.mos_state
            self._update_finger_views(result)
            self._present_diagnostic('MOS–PEX '+self.mos_state,json.dumps(result,indent=2))
            return result
        except Exception as exc:
            self.mos_state=getattr(exc,'status','INVALID' if isinstance(exc,(ValueError,NotImplementedError,AttributeError)) else ('SOLVER_ERROR' if execute else 'INVALID'))
            self._present_diagnostic('MOS–PEX '+self.mos_state,str(exc));raise

    def export_mos_report(self,path):
        self._assert_port_context()
        if getattr(self,'last_mos_result',None) is None or self._mos_context!=self._mos_context_key():
            self.invalidate_results();raise RuntimeError('Stale MOS–PEX results; solve again')
        from ..resistance.backend_config import load_backend_config
        from ..geometry.ihp_lvs import verify_pdk
        backend=load_backend_config(self._mos_configuration[1]);verify_pdk(backend.pdk_root)
        for artifact in (backend.executable,backend.osdi,backend.osdi_build_manifest,*backend.runtime_artifacts):artifact.verify()
        Path(path).write_text(json.dumps(self.last_mos_result,indent=2),encoding='utf8');return Path(path)

    def _on_configure_mos(self):
        backend=self._pya_backend()
        pilot=backend.QFileDialog.getOpenFileName(self.dialog,'Single/multifinger LVS pilot configuration','','JSON (*.json)')
        if not pilot:return
        tools=backend.QFileDialog.getOpenFileName(self.dialog,'Hash-pinned PSP backend configuration','','JSON (*.json)')
        if not tools:return
        destination=backend.QFileDialog.getExistingDirectory(self.dialog,'Isolated MOS–PEX results directory','')
        if not destination:return
        app=backend.Application.instance()
        import sys
        self.configure_mos_backend(pilot,tools,destination,sys.executable)
        self._present_diagnostic('MOS–PEX configured','Capture D/S and local footprints; choose explicit mesh target and bias before solving.')

    def _on_solve_mos(self,execute=True):
        from .qtcompat import qt_float,qt_str
        self.set_mos_conditions(vbs=qt_float(self.mos_vbs_input,'text',0),corner=qt_str(self.mos_corner_combo,'currentText'))
        try:return self.run_mos_extraction(execute=execute)
        except Exception:return None  # Diagnostic and SOLVER_ERROR/INVALID already shown.

    def _on_export_mos(self):
        path=self._pya_backend().QFileDialog.getSaveFileName(self.dialog,'Export MOS–PEX provenance','','JSON (*.json)')
        if path:
            try:self.export_mos_report(path)
            except Exception as exc:self._present_diagnostic('MOS–PEX export refused',str(exc))

    def verify_mos_result(self):
        self._assert_port_context()
        if getattr(self,'last_mos_result',None) is None or self._mos_context!=self._mos_context_key():
            self.invalidate_results();raise RuntimeError('No current MOS–PEX execution to verify')
        if self.mos_state not in ('EXECUTED_UNVALIDATED','VALIDATED_AGAINST_REFERENCE','OFF_LEAKAGE','METALLIC_BYPASS'):raise ValueError('An executed circuit is required')
        from ..resistance.backend_config import load_backend_config
        from ..resistance.spice_verification import verify_exported_dc
        backend=load_backend_config(self._mos_configuration[1])
        try:
            if self.last_mos_result.get('multifinger'):
                from ..resistance.multifinger_verification import verify_multifinger_dc
                verification=verify_multifinger_dc(backend,Path(self.last_mos_result['output_directory'])/'run/dc')
            else:verification=verify_exported_dc(backend,Path(self.last_mos_result['output_directory'])/'run/dc')
        except Exception as exc:
            self.mos_state='SOLVER_ERROR';self._present_diagnostic('MOS–PEX verification failed',str(exc));raise
        self.last_mos_result['reference_verification']=verification
        self.mos_state='VALIDATED_AGAINST_REFERENCE';self.last_mos_result['ui_state']=self.mos_state
        self._present_diagnostic('MOS–PEX: verified against same-model reference',json.dumps(verification,indent=2))
        return verification

    def _on_verify_mos(self):
        try:return self.verify_mos_result()
        except Exception as exc:self._present_diagnostic('MOS–PEX verification refused',str(exc))

    def _update_finger_views(self,result=None):
        from .finger_views import update_finger_views
        return update_finger_views(self,result)
