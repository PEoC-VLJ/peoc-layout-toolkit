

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
import urllib.request,json,hashlib,sys
out=Path(__file__).resolve().parents[2]/'validation/dev4/tools';out.mkdir(parents=True,exist_ok=True)
urls={
 'openvaf_download.html':'https://fides.fe.uni-lj.si/openvaf/download/',
 'ngspice47.7z':'https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47_64.7z',
}
if len(sys.argv)>2:urls={sys.argv[1]:sys.argv[2]}
for name,url in urls.items():
 try:
  with urllib.request.urlopen(url,timeout=60) as r:data=r.read();final=r.url
  (out/name).write_bytes(data);record=dict(url=url,final_url=final,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
 except Exception as e:record=dict(url=url,error=repr(e))
 (out/(name+'.receipt.json')).write_text(json.dumps(record,indent=2));print(name,record,flush=True)
