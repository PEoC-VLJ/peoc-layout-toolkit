

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,json,uuid
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from klayout_power_switch_extractor.geometry.drc_preflight import run_drc_preflight
for label,path in [('original',root/'Examples/1.gds'),('constructed',root/'Examples/constructed_dev5/constructed_five_source_vias.gds')]:
 out=root/'validation/dev5'/('drc_'+label+'_'+uuid.uuid4().hex[:8]);result=run_drc_preflight(path,root/'third_party/ihp_sg13g2_drc',__import__('os').environ.get('PEOC_KLAYOUT_EXE',str(Path.home()/'AppData/Roaming/KLayout/klayout_app.exe')),out)
 (root/'validation/dev5'/('drc_'+label+'_latest.json')).write_text(json.dumps(dict(output_dir=str(out),result=result),indent=2));print(label,result,flush=True)
