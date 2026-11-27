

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
import re,subprocess,json,hashlib,zipfile,sys,os
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';tools=out/'tools'
if sys.argv[1]=='inspect':
 print('\n'.join(re.findall(r'href=["\']?([^"\' >]+)',(tools/'openvaf_download.html').read_text())))
 p=subprocess.run([r'C:\Users\jduro\scoop\shims\7z.exe','x',str(tools/'ngspice47.7z'),'-o'+str(tools/'ngspice47'),'-y'],capture_output=True,text=True);print(p.stdout[-1000:])
 for folder in [Path(r'C:\Program Files\Microsoft Visual Studio\2022\Community'),Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2019\BuildTools')]:
  print(folder, list(folder.glob('VC/Tools/MSVC/*/bin/Hostx64/x64/link.exe')))
elif sys.argv[1]=='snapshot':
 files=[p for p in root.rglob('*') if p.is_file() and not any(x in ('validation','__pycache__','.pytest_cache','.git') for x in p.relative_to(root).parts)]
 manifest={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
 with zipfile.ZipFile(out/'before_dev4.zip','w',zipfile.ZIP_DEFLATED) as z:
  for p in files:z.write(p,p.relative_to(root).as_posix())
 with zipfile.ZipFile(out/'before_dev4.zip') as z:
  assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in manifest.items())
 (out/'before_manifest.json').write_text(json.dumps(manifest,indent=2))
 print('verified',len(files),'files',hashlib.sha256((out/'before_dev4.zip').read_bytes()).hexdigest())
