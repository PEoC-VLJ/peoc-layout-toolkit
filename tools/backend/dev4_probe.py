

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
import subprocess,shutil,os,json,hashlib,zipfile,urllib.request,time
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';out.mkdir(parents=True,exist_ok=True)
def run(args,timeout=30):
 try:
  p=subprocess.run(args,capture_output=True,timeout=timeout);return dict(command=args,returncode=p.returncode,stdout=p.stdout.decode('utf8','replace'),stderr=p.stderr.decode('utf8','replace'))
 except Exception as e:return dict(command=args,error=repr(e))
result={k:shutil.which(k) for k in ['ngspice','openvaf','wsl','cl','link','gcc','clang','docker','7z','tar','git']}
result['wsl']=run(['wsl.exe','--list','--quiet'])
result['vswhere']=run([r'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe','-products','*','-property','installationPath'])
with zipfile.ZipFile(root/'IHP-Open-PDK-main/IHP-Open-PDK-main.zip') as z:
 names=[n for n in z.namelist() if 'openvaf-compile' in n or ('ngspice' in n and ('test' in n.lower() or 'README' in n))]
 result['pdk_archive_paths']=names[:100]
for url in ['https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/5e6d592e4002946a4616f798c357f0f3c06cf3b6/ihp-sg13g2/libs.tech/verilog-a/openvaf-compile-va.sh','https://openvaf.semimod.de/download/']:
 try:
  data=urllib.request.urlopen(url,timeout=25).read();name='official_compile.sh' if url.endswith('.sh') else 'openvaf_download.html';(out/name).write_bytes(data);result[url]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
 except Exception as e:result[url]=repr(e)
(out/'environment_probe.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
