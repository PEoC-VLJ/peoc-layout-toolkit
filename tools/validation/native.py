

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
from run_native_validation import run_native
for mode in ('viewer','editor'):
 out=root/'validation/dev5'/('native_'+mode+'_'+uuid.uuid4().hex[:8]);r=run_native(__import__('os').environ.get('PEOC_KLAYOUT_EXE',str(Path.home()/'AppData/Roaming/KLayout/klayout_app.exe')),out,mode=mode,timeout_seconds=240,macro_name='KLAYOUT_DEV5_CHECK.py')
 (root/'validation/dev5'/('native_'+mode+'_latest.json')).write_text(json.dumps(dict(output_dir=str(out),result=r),indent=2));print(mode,r,flush=True)
 if not r['passed']:raise SystemExit(1)
