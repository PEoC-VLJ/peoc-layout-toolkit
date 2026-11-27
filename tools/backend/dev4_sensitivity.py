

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
import json,uuid,copy
from dataclasses import replace
from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
from klayout_power_switch_extractor.resistance.pilot import build_configured_pilot
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';work=out/('sensitivity_'+uuid.uuid4().hex[:8]);work.mkdir();backend=load_backend_config(out/'backend.json')
base=json.loads((root/'Examples/constructed_dev3/pilot_config.json').read_text());base['gds']=str(root/'Examples/constructed_dev3'/base['gds']);base['technology_profile']=str(root/'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json')
file=work/'nominal.json';file.write_text(json.dumps(base));request,ports,_,_=build_configured_pilot(file,backend.pdk_root,r'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe',work/'nominal',backend=backend)
rows=[]
for gate,body,temp,corner in [(1.,0.,27.,'mos_tt'),(.8,0.,27.,'mos_tt'),(1.,-.2,27.,'mos_tt'),(1.,0.,85.,'mos_tt'),(1.,0.,27.,'mos_ff'),(1.,0.,27.,'mos_ss')]:
 biases=dict(request.terminal_biases_v);biases[ports['G']]=gate;biases[ports['B']]=body
 r=replace(request,models=replace(request.models,corner=corner),terminal_biases_v=biases,temperature_c=temp)
 result=backend.solve_dc(r,work/('bias_'+str(len(rows))),external_ports=ports)
 rows.append(dict(vgs_v=gate,vbs_v=body,temperature_c=temp,**result));print(gate,body,temp,corner,result['terminal_current_a'],flush=True)
material=[]
profile=json.loads(Path(base['technology_profile']).read_text());profile['physical_parameters']['sheet_resistances_ohm_per_sq']={k:v*10000 for k,v in profile['physical_parameters']['sheet_resistances_ohm_per_sq'].items()}
(work/'high_sheet_r.json').write_text(json.dumps(profile))
for position in ('far','near'):
 config=copy.deepcopy(base);config['technology_profile']=str(work/'high_sheet_r.json')
 if position=='near':
  config['external_contacts']['S']['polygon_um']=[[.45,.15],[.48,.15],[.48,.45],[.45,.45]]
  config['external_contacts']['D']['polygon_um']=[[1.47,.15],[1.50,.15],[1.50,.45],[1.47,.45]]
 file=work/(position+'.json');file.write_text(json.dumps(config));r,p,_,_=build_configured_pilot(file,backend.pdk_root,r'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe',work/position,backend=backend)
 result=backend.solve_dc(r,work/(position+'_dc'),external_ports=p);material.append(dict(position=position,sheet_r_scale=10000,sensitivity_classification='constructed material/contact sensitivity; not a foundry material claim',**result))
assert rows[1]['terminal_current_a']<rows[0]['terminal_current_a'] and rows[2]['terminal_current_a']<rows[0]['terminal_current_a']
assert material[0]['terminal_current_a']<material[1]['terminal_current_a']<rows[0]['terminal_current_a']
report=dict(bias_cases=rows,material_contact_cases=material,output_directory=str(work));(work/'results.json').write_text(json.dumps(report,indent=2));(out/'sensitivity_latest.json').write_text(json.dumps(report,indent=2));print('material/contact sensitivity passed')
