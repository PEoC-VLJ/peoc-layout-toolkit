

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
import json,shutil,hashlib,struct
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from klayout_power_switch_extractor.resistance.multifinger import prepare_device_inventory
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';dest=root/'docs/dev4_evidence';dest.mkdir(exist_ok=True)
def copy_tree(source,target):
 target.mkdir(parents=True,exist_ok=True)
 for p in source.rglob('*'):
  if p.is_file() and p.suffix.lower() in ('.json','.log','.cir','.sp','.out','.raw','.dat','.csv','.lib','.sh','.cmd'):
   q=target/p.relative_to(source);q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
verification=json.loads((out/'verification_latest.json').read_text());work=Path(verification['output_dir'])
copy_tree(work,dest/'coupled')
copy_tree(out/'official',dest/'official');copy_tree(out/'official_run',dest/'official_run')
copy_tree(out/'first_psp',dest/'model_only');copy_tree(out/'passivity',dest/'passivity')
sensitivity=json.loads((out/'sensitivity_latest.json').read_text());copy_tree(Path(sensitivity['output_directory']),dest/'sensitivity')
for name in ('compile_result.json','environment_probe.json','osdi_build.json','verification_latest.json','sensitivity_latest.json','native_viewer.json','native_editor.json','passive_native_viewer.json','passive_native_editor.json'):
 if (out/name).exists():shutil.copyfile(out/name,dest/name)
copy_tree(out/'compile',dest/'compiler')
# Compiler sources are already vendored; avoid duplicate generated Windows batch paths.
inventory=prepare_device_inventory(json.loads((root/'docs/dev3_original_lvs_latest.json').read_text()));(dest/'ten_finger_inventory.json').write_text(json.dumps(inventory,indent=2))
info=json.loads((out/'compile_result.json').read_text());platforms={}
for name,path in [('ngspice',Path(info['ngspice'])),('openvaf',Path(info['compiler'])),('psp_osdi',out/'compile/psp103.osdi')]:
 data=path.read_bytes();offset=struct.unpack_from('<I',data,0x3c)[0];machine=struct.unpack_from('<H',data,offset+4)[0];assert data[offset:offset+4]==b'PE\x00\x00' and machine==0x8664
 platforms[name]=dict(pe_machine=hex(machine),architecture='x86-64',sha256=hashlib.sha256(data).hexdigest())
(dest/'architecture.json').write_text(json.dumps(platforms,indent=2))
plt.rcParams.update({'svg.hashsalt':'peoc-dev4','font.family':'DejaVu Sans'})
figure,axes=plt.subplots(1,3,figsize=(15,4.2),layout='constrained')
g=np.loadtxt(out/'first_psp/id_vgs.dat');d=np.loadtxt(out/'first_psp/id_vds.dat')
axes[0].plot(g[:,0],-g[:,3]*1e6);axes[0].set(xlabel='VGS [V]',ylabel='ID [uA]',title='Official PSP: VDS = 0.05 V')
axes[1].plot(d[:,0],-d[:,3]*1e6);axes[1].set(xlabel='VDS [V]',ylabel='ID [uA]',title='Official PSP: VGS = 1.2 V')
axes[2].plot([r['mesh_um'] for r in verification['mesh_results']],[r['terminal_secant_resistance_ohm'] for r in verification['mesh_results']],'o-');axes[2].set(xlabel='Mesh target [um]',ylabel='External secant resistance [ohm]',title='Actual PSP + finite-contact PEX');axes[2].invert_xaxis()
for ax in axes:ax.grid(alpha=.3)
figure.suptitle('IHP LV NMOS W=0.6 um, L=0.13 um, mos_tt, 27 C — simulated, not silicon-validated')
figure.savefig(dest/'bias_and_convergence.png',dpi=150);figure.savefig(dest/'bias_and_convergence.svg',metadata={'Date':None});plt.close(figure)
manifest={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file() and p.name!='evidence-manifest.json'}
(dest/'evidence-manifest.json').write_text(json.dumps(dict(schema=1,classification='executed_verification_not_silicon_validation',files=manifest),sort_keys=True,indent=2));print('published',len(manifest),'evidence files')
