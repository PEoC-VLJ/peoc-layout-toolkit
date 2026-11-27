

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
import subprocess,zipfile,shutil,json,hashlib,os
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';tools=out/'tools';work=out/'compile';work.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with zipfile.ZipFile(tools/'openvaf03.zip') as z:z.extractall(tools/'openvaf03')
compiler=next((tools/'openvaf03').rglob('openvaf*.exe'));exe=next((tools/'ngspice47').rglob('ngspice_con.exe'))
source=root/'third_party/ihp_sg13g2/verilog-a/psp103'
shutil.copytree(source,work/'psp103',dirs_exist_ok=True)
vs=Path(os.environ.get('PEOC_VCVARS64',r'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat'))
batch=work/'compile.cmd'
batch.write_text('@echo off\ncall "'+str(vs)+'"\n"'+str(compiler)+'" --version\n"'+str(compiler)+'" -D__NGSPICE__ --target_cpu generic -o psp103.osdi psp103/psp103.va\n"'+str(compiler)+'" -D__NGSPICE__ --target_cpu generic -o psp103_nqs.osdi psp103/psp103_nqs.va\n',encoding='utf8')
p=subprocess.run(['cmd.exe','/d','/c',str(batch)],cwd=work,capture_output=True,timeout=300)
(work/'compile_stdout.log').write_bytes(p.stdout);(work/'compile_stderr.log').write_bytes(p.stderr)
version=subprocess.run([str(exe),'--version'],capture_output=True,timeout=30)
record=dict(compiler=str(compiler),compiler_sha256=sha(compiler),command=batch.read_text(),returncode=p.returncode,stdout=p.stdout.decode('utf8','replace'),stderr=p.stderr.decode('utf8','replace'),ngspice=str(exe),ngspice_sha256=sha(exe),ngspice_version=version.stdout.decode('utf8','replace'),osdi={p.name:sha(p) for p in work.glob('*.osdi')})
(out/'compile_result.json').write_text(json.dumps(record,indent=2));print(json.dumps(record,indent=2))
