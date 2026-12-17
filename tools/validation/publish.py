

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,json,hashlib,shutil,math
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root));out=root/'validation/dev5';dest=root/'docs/dev5_evidence';dest.mkdir(exist_ok=True)
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
def copy(source,target,fields=False):
 target.mkdir(parents=True,exist_ok=True)
 for p in source.rglob('*'):
  if not p.is_file() or p.suffix not in ('.json','.csv','.cir','.log','.raw','.lyrdb'):continue
  if p.name=='bus_fields.json' and not fields:continue
  if p.name=='triangle_fields.csv' and not fields:continue
  if 'rules' in p.relative_to(source).parts or 'isolated_home' in p.relative_to(source).parts:continue
  q=target/p.relative_to(source);q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
candidates=sorted(out.glob('study_*/study_result.json'),key=lambda p:p.stat().st_mtime)
study_path=next(p for p in reversed(candidates) if (Path(json.loads(p.read_text())['mesh_position_cases'][0]['output_directory'])/'dc/bus_sections.csv').is_file())
study=json.loads(study_path.read_text());nominal=next(c for c in study['mesh_position_cases'] if c['mesh_um']==.2 and c['position']=='bottom')
for c in study['mesh_position_cases']:copy(Path(c['output_directory']),dest/'convergence'/f"h{c['mesh_um']}_{c['position']}",fields=c is nominal or c['mesh_um']==.1)
for c in study['bias_cases']:copy(Path(c['output_directory']),dest/'bias'/f"g{c['vgs_v']}_d{c['vds_v']}")
for c in study['uncertainty_cases']:copy(Path(c['output_directory']),dest/'uncertainty'/str(c['scale']))
for name in ('original_open_latest.json','native_viewer_latest.json','native_editor_latest.json','drc_original_latest.json','drc_constructed_latest.json'):
 data=json.loads((out/name).read_text());shutil.copyfile(out/name,dest/name)
 if name.startswith(('drc_','original_')):copy(Path(data['output_dir']),dest/name.removesuffix('_latest.json'),fields=False)
shutil.copyfile(out/'variant_search.json',dest/'variant_search.json');shutil.copyfile(study_path,dest/'study_result.json')
result=nominal['result'];table=['# Executed ten-finger result (constructed, h=0.2 um, bottom Source pad)','',
 '| LVS identity | ID [uA], signed | VGS [V] | VDS [V] | Power [uW] | Rsec [ohm] |','|---|---:|---:|---:|---:|---:|']
for f in result['fingers']:table.append(f"| {f['device_id']} | {f['currents_a']['D']*1e6:.9g} | {f['vgs_v']:.9g} | {f['vds_v']:.9g} | {f['power_w']*1e6:.9g} | {f['effective_secant_ohm']:.9g} |")
(dest/'finger_table.md').write_text('\n'.join(table)+'\n')
plt.rcParams.update({'svg.hashsalt':'peoc-dev5','font.family':'DejaVu Sans'})
fig,axes=plt.subplots(1,3,figsize=(15,4.5),layout='constrained')
for p in ('bottom','top'):
 cases=[c for c in study['mesh_position_cases'] if c['position']==p];axes[0].plot([c['mesh_um'] for c in cases],[c['result']['terminal_secant_resistance_ohm'] for c in cases],'o-',label=p)
axes[0].set(xlabel='Mesh target [um]',ylabel='External secant resistance [ohm]',title='Pad position and mesh convergence');axes[0].invert_xaxis();axes[0].legend()
fingers=result['fingers'];axes[1].bar(range(1,11),[abs(f['currents_a']['D'])*1e6 for f in fingers]);axes[1].set(xlabel='LVS finger index',ylabel='|ID| [uA]',title='Individual solved currents, not equal shares')
bias=[c for c in study['bias_cases'] if c['vds_v']==.05];axes[2].plot([c['vgs_v'] for c in bias],[c['result']['terminal_current_a']*1e3 for c in bias],'o-');axes[2].set(xlabel='VGS [V]',ylabel='External ID [mA]',title='Ten official PSP instances, VDS=0.05 V')
for a in axes:a.grid(alpha=.3)
fig.suptitle('CONSTRUCTED five-via layout — ideal G/B and Contact access; no silicon validation')
fig.savefig(dest/'multifinger_benchmarks.png',dpi=150);fig.savefig(dest/'multifinger_benchmarks.svg',metadata={'Date':None});plt.close(fig)
fields=json.loads((Path(nominal['output_directory'])/'dc/bus_fields.json').read_text());fig,axes=plt.subplots(1,2,figsize=(12,5),layout='constrained')
for ax,quantity in zip(axes,('potential','current')):
 polygons=[];values=[]
 for field in fields['fields']:
  if field['layer']!='10/0':continue
  nodes=np.array(field['nodes_um']);tri=np.array(field['triangles']);polygons.extend(nodes[tri])
  values.extend(np.array(field['potential_v'])[tri].mean(axis=1) if quantity=='potential' else np.hypot(field['sheet_current_x_a_per_um'],field['sheet_current_y_a_per_um']))
 collection=PolyCollection(polygons,array=np.asarray(values),cmap='viridis',edgecolors='face');ax.add_collection(collection);ax.autoscale_view();ax.set_aspect('equal')
 ax.set(xlabel='x [um]',ylabel='y [um]',title='Metal2 potential [V]' if quantity=='potential' else 'Metal2 |sheet current| [A/um]');fig.colorbar(collection,ax=ax)
fig.suptitle('Actual trapezoidal Metal2 polygons and conforming FEM — constructed connection case')
fig.savefig(dest/'physical_bus_fields.png',dpi=150);fig.savefig(dest/'physical_bus_fields.svg',metadata={'Date':None});plt.close(fig)
summary=dict(nominal_current_a=result['terminal_current_a'],nominal_secant_ohm=result['terminal_secant_resistance_ohm'],
 kcl_relative_error=result['kcl_relative_error'],power_relative_error=result['power_relative_error'],pex_power_w=result['passive_power_w'],mos_power_w=result['device_power_w'],
 physical_bus_summary=result['physical_bus_summary'],drain_vs_fingers_delta_a=result['external_vs_fingers_current_delta_a'],
 semiconductor_partition_audit=result['semiconductor_partition_audit'],significance=study['significance'],independent_reference=study['independent_reference'],
 classification='constructed geometry connection; official PSP numerical verification, NOT experimental/silicon validation')
(dest/'summary.json').write_text(json.dumps(summary,indent=2))
manifest={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file() and p.name!='evidence-manifest.json'}
(dest/'evidence-manifest.json').write_text(json.dumps(dict(schema=1,files=manifest),sort_keys=True,indent=2))
print('published',len(manifest),'files',json.dumps({k:v for k,v in summary.items() if k not in ('semiconductor_partition_audit','independent_reference')},indent=2))
