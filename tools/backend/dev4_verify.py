

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import json,os,subprocess,shutil,uuid,hashlib
from dataclasses import replace
import numpy as np
from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
from klayout_power_switch_extractor.resistance.pilot import build_configured_pilot
from klayout_power_switch_extractor.resistance.ngspice_backend import read_ascii_operating_point
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';info=json.loads((out/'compile_result.json').read_text());manifest=out/'osdi_build.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
config=dict(pdk_root='../../third_party/ihp_sg13g2',ngspice_version='ngspice-47',ngspice=dict(path='tools/ngspice47/Spice64/bin/ngspice_con.exe',sha256=info['ngspice_sha256']),osdi=dict(path='compile/psp103.osdi',sha256=sha(out/'compile/psp103.osdi')),osdi_build_manifest=dict(path='osdi_build.json',sha256=sha(manifest)))
config['runtime_artifacts']=[dict(path=p.relative_to(out).as_posix(),sha256=sha(p)) for p in sorted((out/'tools/ngspice47/Spice64/bin').glob('*.dll'))]
(out/'backend.json').write_text(json.dumps(config,indent=2));backend=load_backend_config(out/'backend.json')
work=out/('verified_'+uuid.uuid4().hex[:8]);work.mkdir();base=json.loads((root/'Examples/constructed_dev3/pilot_config.json').read_text());base['gds']=str(root/'Examples/constructed_dev3'/base['gds']);base['technology_profile']=str(root/'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json')
rows=[]
for mesh in [.05,.025,.0125]:
 c=dict(base,mesh_target_um=mesh);file=work/('config_'+str(mesh)+'.json');file.write_text(json.dumps(c))
 request,ports,recognition,anchors=build_configured_pilot(file,backend.pdk_root,r'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe',work/('mesh_'+str(mesh)),backend=backend)
 result=backend.solve_dc(request,work/('dc_'+str(mesh)),external_ports=ports)
 rows.append(dict(mesh_um=mesh,**result));print(mesh,result['terminal_current_a'],result['kcl_relative_error'],flush=True)
 if mesh==.025:
  nominal_request,nominal_ports=request,ports
  path=work/('dc_'+str(mesh));(path/'independent_driver.cir').write_text('* independent exported netlist replay\n.control\npre_osdi psp103.osdi\nsource coupled.cir\nop\nset filetype=ascii\nwrite replay.raw all\nquit\n.endc\n.end\n')
  run=subprocess.run([backend.executable.path,'-n','-b','independent_driver.cir'],cwd=path,env=dict(os.environ,SPICE_USERINIT_DIR=str(path),SPICE_SCRIPTS=str(path)),capture_output=True,timeout=120)
  (path/'replay_stdout.log').write_bytes(run.stdout);(path/'replay_stderr.log').write_bytes(run.stderr)
  a=read_ascii_operating_point(path/'operating_point.raw');b=read_ascii_operating_point(path/'replay.raw');assert set(a)==set(b)
  replay=dict(exit_code=run.returncode,vectors=len(a),max_absolute_delta=max(abs(a[k]-b[k]) for k in a));assert replay['max_absolute_delta']<1e-12
  # Separate MOS-only netlist at precisely the solved intrinsic terminal voltages.
  local={t:a['v(n'+str(request.devices[0].terminals[t][0])+')'] for t in 'DGSB'}
  text=(path/'coupled.cir').read_text();x=next(line for line in text.splitlines() if line.startswith('XPEOC'))
  solo='* independent MOS-only baseline at local biases\n.lib "cornerMOSlv.lib" mos_tt\n.temp 27\n.options reltol=1e-8 abstol=1e-15 vntol=1e-10\n'
  solo+='\n'.join(f'V{t} intrinsic_{t} 0 {v:.17g}' for t,v in local.items())+'\n'+x+'\n.end\n';(path/'mos_only.cir').write_text(solo)
  (path/'mos_only_driver.cir').write_text('* independent local-bias compact model\n.control\npre_osdi psp103.osdi\nsource mos_only.cir\nop\nset filetype=ascii\nwrite mos_only.raw all\nquit\n.endc\n.end\n')
  run=subprocess.run([backend.executable.path,'-n','-b','mos_only_driver.cir'],cwd=path,env=dict(os.environ,SPICE_USERINIT_DIR=str(path),SPICE_SCRIPTS=str(path)),capture_output=True,timeout=120)
  (path/'mos_only_stdout.log').write_bytes(run.stdout);(path/'mos_only_stderr.log').write_bytes(run.stderr)
  raw=read_ascii_operating_point(path/'mos_only.raw');baseline_delta=abs(-raw['i(vd)']-result['four_terminal_currents_a']['D'])/abs(raw['i(vd)']);assert baseline_delta<1e-6
delta=.0001;near=[]
for sign in [-1,1]:
 biases=dict(nominal_request.terminal_biases_v);biases[nominal_ports['D']]+=(sign*delta)
 near.append(backend.solve_dc(replace(nominal_request,terminal_biases_v=biases),work/('incremental_'+str(sign)),external_ports=nominal_ports)['terminal_current_a'])
incremental=2*delta/(near[1]-near[0])
assert abs(rows[-1]['terminal_current_a']/rows[-2]['terminal_current_a']-1)<1e-4
report=dict(status='VERIFIED_AGAINST_SAME_MODEL_REFERENCE',classification='numerical_and_executed_spice_verification_not_independent_model_or_silicon_validation',mesh_results=rows,independent_export_replay=replay,local_bias_mos_only_relative_current_delta=baseline_delta,incremental_resistance_ohm=incremental,secant_definition='VDS_external/ID_external',incremental_definition='central dVDS/dID at fixed external VGS,VBS,T',output_dir=str(work))
(work/'verification.json').write_text(json.dumps(report,indent=2));(out/'verification_latest.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
