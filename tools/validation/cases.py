

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,json,hashlib,uuid
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
import klayout.db as db
from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
examples=root/'Examples/constructed_dev5';examples.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
target=examples/'constructed_five_source_vias.gds'
if not target.exists():
 ly=db.Layout();ly.read(str(root/'Examples/1.gds'));top=ly.top_cell()
 for y in [-.218,.802,1.822,2.842,3.862]:
  for layer,size in [(8,.29),(19,.19)]:top.shapes(ly.layer(layer,0)).insert(db.DBox(-1.8-size/2,y-size/2,-1.8+size/2,y+size/2).to_itype(ly.dbu))
 options=db.SaveLayoutOptions();options.gds2_write_timestamps=False;ly.write(str(target),options)
base=dict(schema=1,gds='../1.gds',technology_profile='../../klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json',
 top_cell='TOP',expected_devices=10,mesh_target_um=.3,corner='mos_tt',temperature_c=27.,bias_v={'S':0.,'D':.05},
 terminal_access_policy='ideal_equipotential_contact_union',
 ideal_excitations={t:dict(kind='ideal_lvs_net_bias_not_physical_metal',voltage_v=v) for t,v in [('G',1.),('B',0.)]},
 external_contacts={t:dict(layer='10/0',polygon_um=pts) for t,pts in [('S',[[-1.5,-.8],[-1.25,-.8],[-1.25,-.6],[-1.5,-.6]]),('D',[[-5.6,-.8],[-5.4,-.8],[-5.4,-.6],[-5.6,-.6]])]})
base['classification']='original experimental layout; explicit ideal G/B laboratory excitation; source bus remains disconnected'
(examples/'original_open.json').write_text(json.dumps(base,indent=2))
connected={**base,'gds':target.name,'classification':'CONSTRUCTED five-via and landing-pad modification; NOT the missing authentic three-via experiment'}
(examples/'constructed_connected.json').write_text(json.dumps(connected,indent=2))
(examples/'fixture_manifest.json').write_text(json.dumps(dict(original_sha256=sha(root/'Examples/1.gds'),constructed_sha256=sha(target),authentic_three_source_via_variant_found=False,added_geometry='five Via1 cuts and five Metal1 enclosure pads; original GDS not changed'),indent=2))
b=load_backend_config(root/'validation/dev4/backend.json');backend=MultifingerPspBackend(b.pdk_root,executable=b.executable,osdi=b.osdi,expected_version=b.expected_version,osdi_build_manifest=b.osdi_build_manifest,runtime_artifacts=b.runtime_artifacts)
case=sys.argv[1] if len(sys.argv)>1 else 'original_open';out=root/'validation/dev5'/(case+'_'+uuid.uuid4().hex[:8])
request,ports,recognition=build_multifinger_pilot(examples/(case+'.json'),backend.pdk_root,__import__('os').environ.get('PEOC_KLAYOUT_EXE',str(Path.home()/'AppData/Roaming/KLayout/klayout_app.exe')),out,backend)
print('associated',len(request.devices),'nodes',len(request.network.nodes),'edges',len(request.network.edges),flush=True)
result=backend.solve_dc(request,out/'dc',external_ports=ports)
(root/'validation/dev5'/(case+'_latest.json')).write_text(json.dumps(dict(output_dir=str(out),result=result),indent=2))
print(result['status'],result.get('terminal_current_a'),result.get('kcl_relative_error'),result.get('power_relative_error'),flush=True)
for finger in result.get('fingers',[]):print(finger['device_id'],finger['currents_a']['D'],finger['vgs_v'],finger['vds_v'])
