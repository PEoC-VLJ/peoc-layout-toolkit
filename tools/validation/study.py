

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,json,uuid,copy,subprocess,os,hashlib
from dataclasses import replace
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
from klayout_power_switch_extractor.resistance.multifinger_verification import verify_multifinger_dc
from klayout_power_switch_extractor.resistance.mos_pex import network_fingerprint
b=load_backend_config(root/'validation/dev4/backend.json');backend=MultifingerPspBackend(b.pdk_root,executable=b.executable,osdi=b.osdi,expected_version=b.expected_version,osdi_build_manifest=b.osdi_build_manifest,runtime_artifacts=b.runtime_artifacts)
base=json.loads((root/'Examples/constructed_dev5/constructed_connected.json').read_text());base['gds']=str(root/'Examples/constructed_dev5'/base['gds']);base['technology_profile']=str(root/'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json')
work=root/'validation/dev5'/('study_'+uuid.uuid4().hex[:8]);work.mkdir(parents=True);rows=[];nominal=None
for size in [.3,.2,.1]:
 for position,y in [('bottom',-.8),('top',4.2)]:
    config=copy.deepcopy(base);config['mesh_target_um']=size
    config['external_contacts']['S']['polygon_um']=[[-1.5,y],[-1.25,y],[-1.25,y+.2],[-1.5,y+.2]]
    name=f'mesh_{size}_{position}';file=work/(name+'.json');file.write_text(json.dumps(config))
    request,ports,rec=build_multifinger_pilot(file,backend.pdk_root,__import__('os').environ.get('PEOC_KLAYOUT_EXE',str(Path.home()/'AppData/Roaming/KLayout/klayout_app.exe')),work/name,backend)
    result=backend.solve_dc(request,work/name/'dc',external_ports=ports)
    rows.append(dict(mesh_um=size,position=position,result=result,output_directory=str(work/name)));print(size,position,result['terminal_current_a'],result['terminal_secant_resistance_ohm'],flush=True)
    if size==.2 and position=='bottom':nominal=(request,ports,work/name)
request,ports,nominal_dir=nominal;reference=verify_multifinger_dc(backend,nominal_dir/'dc');bias=[]
for gate,drain in [(0.,.05),(.8,.05),(1.2,.05),(1.,.025),(1.,.1)]:
 values=dict(request.terminal_biases_v);values[ports['D']]=drain
 for d in request.devices:values[d.terminals['G'][0]]=gate
 r=replace(request,terminal_biases_v=values);out=work/f'bias_{gate}_{drain}';result=backend.solve_dc(r,out,external_ports=ports)
 bias.append(dict(vgs_v=gate,vds_v=drain,result=result,output_directory=str(out)));print('bias',gate,drain,result['status'],result['terminal_current_a'],flush=True)
uncertainty=[]
for factor in [.8,1.2]:
 net=copy.deepcopy(request.network);net.edges={k:g/factor for k,g in net.edges.items()}
 for m in net.meshes.values():m.sheet_rho*=factor
 net.provenance['passive_layer_mapping']['layers']={k:v*factor for k,v in net.provenance['passive_layer_mapping']['layers'].items()}
 for rule in net.provenance['passive_layer_mapping']['bridges']:rule['resistance_ohm_per_cut']*=factor
 for v in net.provenance['via_branches']:v['conductance_s']/=factor;v['resistance_ohm']*=factor
 net.provenance['profile_sha256']=hashlib.sha256((net.provenance['profile_sha256']+str(factor)).encode()).hexdigest()
 net.provenance['material_uncertainty_assumption']=dict(correlated_interconnect_resistance_scale=factor,classification='assumed +/-20 percent scenario, not a measured PDK tolerance')
 r=replace(request,network=net,devices=tuple(replace(d,network_sha256=network_fingerprint(net)) for d in request.devices))
 out=work/f'uncertainty_{factor}';result=backend.solve_dc(r,out,external_ports=ports);uncertainty.append(dict(scale=factor,result=result,output_directory=str(out)))
finer={p:[r for r in rows if r['position']==p] for p in ('bottom','top')}
numerical=max(abs(x[-1]['result']['terminal_secant_resistance_ohm']-x[-2]['result']['terminal_secant_resistance_ohm']) for x in finer.values())
effect=abs(finer['top'][-1]['result']['terminal_secant_resistance_ohm']-finer['bottom'][-1]['result']['terminal_secant_resistance_ohm'])
envelope=abs(uncertainty[1]['result']['terminal_secant_resistance_ohm']-uncertainty[0]['result']['terminal_secant_resistance_ohm'])
report=dict(mesh_position_cases=rows,bias_cases=bias,uncertainty_cases=uncertainty,independent_reference=reference,
 significance=dict(contact_position_delta_ohm=effect,last_mesh_step_ohm=numerical,assumed_material_envelope_width_ohm=envelope,
  conclusion='No robust bus improvement claim' if effect<=max(numerical,envelope) else 'Resolved within these assumed scenarios only; not physical validation',
  uncertainty_scope='correlated interconnect +/-20 percent sensitivity assumption; no semiconductor/contact calibration'),output_directory=str(work))
(work/'study_result.json').write_text(json.dumps(report,indent=2));(root/'validation/dev5/study_latest.json').write_text(json.dumps(dict(output_dir=str(work),significance=report['significance']),indent=2));print(report['significance'])
