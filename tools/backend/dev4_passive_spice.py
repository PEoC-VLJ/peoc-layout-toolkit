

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
import subprocess,os,json,numpy as np
from klayout_power_switch_extractor.resistance.spice_operator import export_passive_operator
from klayout_power_switch_extractor.resistance.ngspice_backend import read_ascii_operating_point
import runpy
triangle_edges=runpy.run_path(str(Path(__file__).resolve().parents[2]/'tests/test_spice_passivity.py'))['triangle_edges']
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4/passivity';out.mkdir(exist_ok=True);exe=json.loads((out.parent/'compile_result.json').read_text())['ngspice'];reports=[]
for index,points in enumerate([[[0,0],[2,0],[.1,.2]],[[0,0],[10,0],[.1,.001]],[[0,0],[1,0],[0,1]]]):
 for layers in [1,2]:
  edges,_=triangle_edges(points)
  if layers==2:edges.update({(a+3,b+3):g for (a,b),g in list(edges.items())});edges[(2,5)]=3.
  count=3*layers;nodes=list(range(count));s=0;d=count-1;lines,cert=export_passive_operator(nodes,edges)
  work=out/f'case_{index}_{layers}';work.mkdir(exist_ok=True)
  (work/'test.cir').write_text('* certified FEM multiport with local nodal contacts\n'+'\n'.join(lines)+f'\nVS n{s} 0 0\nVD n{d} 0 1\n.control\nop\nset filetype=ascii\nwrite dc.raw all\nquit\n.endc\n.end\n')
  p=subprocess.run([exe,'-n','-b','test.cir'],cwd=work,env=dict(os.environ,SPICE_USERINIT_DIR=str(work),SPICE_SCRIPTS=str(work)),capture_output=True,timeout=60)
  (work/'stdout.log').write_bytes(p.stdout);(work/'stderr.log').write_bytes(p.stderr);assert p.returncode==0
  raw=read_ascii_operating_point(work/'dc.raw');v=np.array([raw[f'v(n{n})'] for n in nodes]);K=np.zeros((count,count))
  for (a,b),g in edges.items():K[a,a]+=g;K[b,b]+=g;K[a,b]-=g;K[b,a]-=g
  free=[n for n in nodes if n not in (s,d)];ref=np.zeros(count);ref[d]=1;ref[free]=np.linalg.solve(K[np.ix_(free,free)],-K[np.ix_(free,[d])].ravel())
  error=float(max(abs(v-ref)));power=float(v@K@v);external=-raw['i(vd)'];assert error<1e-8;assert abs(power-external)<1e-7*max(1,power)
  reports.append(dict(case=index,layers=layers,spice_exit_code=p.returncode,max_voltage_delta=error,absorbed_power_w=power,external_power_w=external,certificate=cert))
(out/'results.json').write_text(json.dumps(reports,indent=2));print(json.dumps(reports,indent=2))
