"""Execute the unmodified, hash-pinned official IHP LVS extraction deck.

Recognition-only mode is not schematic LVS sign-off. No generic overlap-based
MOS recognizer is substituted if the executable, source closure or output fails.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import shutil
import re
from .terminal_ports import prop


def sha256(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_pdk(pdk_root):
    root=Path(pdk_root).resolve();manifest=json.loads((root/'manifest.json').read_text(encoding='utf8'))
    for relative,record in manifest['files'].items():
        path=(root/relative).resolve()
        if not path.is_relative_to(root):raise ValueError('PDK manifest path escapes source root')
        if sha256(path)!=record['sha256']:raise ValueError('PDK source SHA-256 mismatch: '+relative)
    return manifest


def read_mos_records(lvs_database):
    from .mesh import pya as db
    database=db.LayoutVsSchematic();database.read(str(lvs_database))
    records=[]
    for circuit in database.netlist().each_circuit():
        for device in circuit.each_device():
            cls=prop(device,'device_class');name=prop(cls,'name')
            if name not in ('sg13_lv_nmos','sg13_hv_nmos','sg13_lv_pmos','sg13_hv_pmos'):continue
            terminals={}
            for terminal in ('G','D','S','B'):
                net=device.net_for_terminal(cls.terminal_id(terminal))
                terminals[terminal]=None if net is None else dict(name=str(prop(net,'expanded_name',prop(net,'name',''))),
                    cluster_id=prop(net,'cluster_id',None))
            parameters={}
            for key in ('AS','AD','PS','PD'):
                try:parameters[key]=float(device.parameter(cls.parameter_id(key)))
                except (ValueError,RuntimeError):pass
            records.append(dict(device_id=f'{circuit.name}:{prop(device,"id")}',circuit=circuit.name,parameters=parameters,
                model_key=name,width_um=float(device.parameter(cls.parameter_id('W'))),
                length_um=float(device.parameter(cls.parameter_id('L'))),terminals=terminals))
    return records


class IhpLvsRunner:
    def __init__(self,pdk_root,klayout_executable):
        self.root=Path(pdk_root).resolve();self.executable=Path(klayout_executable).resolve()

    def recognize(self,gds_path,output_dir,*,top_cell=None,timeout_seconds=180):
        manifest=verify_pdk(self.root)
        if not self.executable.is_file():raise FileNotFoundError('KLayout executable unavailable; no LVS recognition performed')
        gds=Path(gds_path).resolve();before=sha256(gds)
        out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
        home=out/'isolated_home';home.mkdir()
        database=out/'layout.lvsdb';target=out/'layout.cir'
        runtime=out/'rules';shutil.copytree(self.root/'lvs',runtime)
        wrapper=runtime/'peoc_recognition.lvs'
        definitions=(runtime/'rule_decks/layers_definitions.lvs').read_text(encoding='utf8')
        mappings=re.findall(r'^\s*(metal[1-5]|topmetal[12])_drw\s*=\s*get_polygons\(\s*(\d+)\s*,\s*(\d+)\s*\)',definitions,re.M)
        if not mappings:raise ValueError('Cannot identify official metal layer declarations for probe metadata')
        contact=re.search(r'^\s*cont_drw\s*=\s*get_polygons\(\s*(\d+)\s*,\s*(\d+)\s*\)',definitions,re.M)
        if not contact:raise ValueError('Official contact mask declaration not found')
        mappings.append(('cont',contact[1],contact[2]))
        names='\n'.join(f'name({name+"_con" if name!="cont" else "cont_drw"}, "PEOC_GDS_{layer}_{dt}", {layer}, {dt})' for name,layer,dt in mappings)
        original=(runtime/'sg13g2.lvs').read_text(encoding='utf8')
        marker='# %include rule_decks/devices_connections.lvs'
        if original.count(marker)!=1:raise ValueError('Unexpected official deck structure; instrumentation refused')
        wrapper.write_text(original.replace(marker,names+'\n'+marker)+'\nlvs_data.write($report)\n',encoding='utf8')
        switches=dict(input=str(gds),report=str(database),target_netlist=str(target),log=str(out/'deck.log'),
            net_only='true',no_simplify='true',run_mode='flat',disable_tap_extraction='true')
        if top_cell:switches['topcell']=top_cell
        command=[str(self.executable),'-b','-r',str(wrapper)]
        for key,value in switches.items():command.extend(['-rd',f'{key}={value}'])
        env=dict(os.environ,KLAYOUT_HOME=str(home),KLAYOUT_PATH=str(home))
        startup=None
        if os.name=='nt':
            startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
        run=subprocess.run(command,cwd=out,env=env,capture_output=True,timeout=timeout_seconds,startupinfo=startup)
        (out/'stdout.log').write_bytes(run.stdout);(out/'stderr.log').write_bytes(run.stderr)
        if sha256(gds)!=before:raise IOError('Input GDS changed during read-only LVS recognition')
        if run.returncode or not database.is_file() or not target.is_file():
            raise RuntimeError(f'Official LVS extraction failed ({run.returncode}); see {out}')
        records=read_mos_records(database)
        result=dict(status='RECOGNIZED' if records else 'NO_MOS_RECOGNIZED',
            classification='official_lvs_rules_recognition_only_not_schematic_lvs_signoff',
            gds_sha256=before,pdk_commit=manifest['commit'],pdk_manifest_sha256=sha256(self.root/'manifest.json'),
            klayout_executable_sha256=sha256(self.executable),lvs_database_sha256=sha256(database),
            serialization_wrapper_sha256=sha256(wrapper),
            probe_layers={f'{layer}/{dt}':f'PEOC_GDS_{layer}_{dt}' for _,layer,dt in mappings},
            contact_layer_id=f'{contact[1]}/{contact[2]}',
            first_metal_layer_id=next(f'{layer}/{dt}' for name,layer,dt in mappings if name=='metal1'),
            extracted_netlist_sha256=sha256(target),devices=records,terminal_ron_ohm=None,
            limitation='LVS net identities are not a calibrated contact/diffusion-to-PEX landing map')
        (out/'recognition.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        return result
