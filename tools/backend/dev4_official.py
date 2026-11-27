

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
import urllib.request,json,hashlib,zipfile
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4/official';out.mkdir(exist_ok=True)
commit='5e6d592e4002946a4616f798c357f0f3c06cf3b6'
tree=json.load(urllib.request.urlopen('https://api.github.com/repos/IHP-GmbH/IHP-Open-PDK/git/trees/'+commit+'?recursive=1'))
paths=[r['path'] for r in tree['tree'] if r['type']=='blob' and (('ngspice' in r['path'] and ('moslv' in r['path'] and ('id_vd_ng1' in r['path'] or 'id_vg' in r['path']))) or r['path'].endswith('openvaf-compile-va.sh'))]
manifest={}
for name in paths:
 data=urllib.request.urlopen('https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/'+commit+'/'+name,timeout=30).read();dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
 manifest[name]=hashlib.sha256(data).hexdigest()
(out/'manifest.json').write_text(json.dumps(dict(commit=commit,files=manifest),indent=2));print(json.dumps(manifest,indent=2))
