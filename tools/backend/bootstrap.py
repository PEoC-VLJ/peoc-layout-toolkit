"""Download only locked tool archives, extract locally, compile official PSP.

Run from an extracted complete release. Requires existing 7-Zip and MSVC x64
build tools; no installer, PATH changes, user spiceinit or KLayout changes.
"""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import hashlib,json,urllib.request,subprocess,shutil,sys
root=Path(__file__).resolve().parents[2];tools=root/'validation/dev4/tools';tools.mkdir(parents=True,exist_ok=True)
lock=json.loads((Path(__file__).parent/'toolchain.lock.json').read_text())
for name,record in lock.items():
 path=tools/name
 if not path.exists():
  with urllib.request.urlopen(record['url'],timeout=120) as r:data=r.read()
  if hashlib.sha256(data).hexdigest()!=record['sha256']:raise ValueError('Downloaded tool archive hash mismatch: '+name)
  path.write_bytes(data)
 if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('Tool archive hash mismatch: '+name)
seven=shutil.which('7z')
if not seven:raise RuntimeError('Existing 7-Zip CLI required; no system installation performed')
subprocess.run([seven,'x',str(tools/'ngspice47.7z'),'-o'+str(tools/'ngspice47'),'-y'],check=True)
subprocess.run([sys.executable,'-B',str(Path(__file__).parent/'dev4_compile.py')],cwd=root,check=True)
subprocess.run([sys.executable,'-B',str(Path(__file__).parent/'dev4_coupled.py')],cwd=root,check=True)
subprocess.run([sys.executable,'-B',str(Path(__file__).parent/'dev4_verify.py')],cwd=root,check=True)
