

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
import subprocess,json,os,shutil
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';info=json.loads((out/'compile_result.json').read_text());work=out/'first_psp';work.mkdir(exist_ok=True)
for p in (root/'third_party/ihp_sg13g2/ngspice/models').glob('*.lib'):shutil.copyfile(p,work/p.name)
for p in (out/'compile').glob('*.osdi'):shutil.copyfile(p,work/p.name)
(work/'circuit.cir').write_text('''* Actual official IHP LV NMOS model-only baseline
.lib "cornerMOSlv.lib" mos_tt
.temp 27
VD d 0 .05
VG g 0 1
VS s 0 0
VB b 0 0
XM d g s b sg13_lv_nmos w=.6u l=.13u ng=1 as=.48p ad=.642p ps=2.8u pd=3.34u
.end
''')
(work/'driver.cir').write_text('''* Isolated real PSP
.control
pre_osdi psp103.osdi
pre_osdi psp103_nqs.osdi
source circuit.cir
op
set filetype=ascii
write op.raw all
dc VG 0 1.2 .02
wrdata id_vgs.dat v(g) i(VD) i(VG) i(VS) i(VB)
alter VG 1.2
dc VD 0 1.2 .02
wrdata id_vds.dat v(d) i(VD) i(VG) i(VS) i(VB)
quit
.endc
.end
''')
(work/'spinit').write_text('')
env=dict(os.environ,SPICE_USERINIT_DIR=str(work),SPICE_SCRIPTS=str(work))
p=subprocess.run([info['ngspice'],'-n','-b','driver.cir'],cwd=work,env=env,capture_output=True,timeout=120)
(work/'stdout.log').write_bytes(p.stdout);(work/'stderr.log').write_bytes(p.stderr)
print('exit',p.returncode,p.stdout.decode('utf8','replace')[-4000:],p.stderr.decode('utf8','replace')[-4000:])
