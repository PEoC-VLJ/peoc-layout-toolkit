

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,json,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from run_native_validation import run_native
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4'
for mode in ('viewer','editor'):
 r=run_native(r'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe',out/('passive_native_'+mode+'_'+uuid.uuid4().hex[:8]),mode=mode)
 (out/('passive_native_'+mode+'.json')).write_text(json.dumps(r,indent=2));print(mode,r['passed'],flush=True)
 if not r['passed']:raise SystemExit(1)
