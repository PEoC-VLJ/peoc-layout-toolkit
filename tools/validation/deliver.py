"""Freeze, test extracted release with caches, install, rebuild byte-identically."""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys,os,json,hashlib,zipfile,subprocess,uuid,argparse,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root));os.chdir(root)
from build_dist import build_distribution,collect_distribution_files
from klayout_power_switch_extractor.deployment import validate_release,deploy
out=root/'validation/dev5'
parser=argparse.ArgumentParser();parser.add_argument('--work-root',type=Path,default=out)
args=parser.parse_args();work_root=args.work_root.resolve();work_root.mkdir(parents=True,exist_ok=True)
work=work_root/('delivery_'+uuid.uuid4().hex[:8]);work.mkdir();tmp=work_root/'tmp';tmp.mkdir(exist_ok=True)
os.environ['TEMP']=os.environ['TMP']=str(tmp);os.environ['PYTHONIOENCODING']='utf-8'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# Accept the current canonical tree; obsolete milestone snapshots are not inputs.
before={n:sha(p) for p,n in collect_distribution_files(root)}
archive=build_distribution(output_dir=work/'build',verbose=False);extracted=work/'extracted'
with zipfile.ZipFile(archive) as z:z.extractall(extracted)
validate_release(extracted);deploy(extracted,work/'isolated_install')
env=dict(os.environ);env.pop('PYTHONDONTWRITEBYTECODE',None)
with (work/'release_tests.log').open('w',encoding='utf8') as stream:
 run=subprocess.run([sys.executable,'-m','pytest','Testing','tests','-q','--junitxml='+str(work/'release_tests.xml')],cwd=extracted,env=env,stdout=stream,stderr=subprocess.STDOUT)
result=dict(test_exit_code=run.returncode,work_directory=str(work),candidate_archive=str(archive),sha256=sha(archive),bytes=archive.stat().st_size)
if run.returncode==0:
 validate_release(extracted);deploy(extracted,work/'isolated_install')
 rebuilt=build_distribution(root_dir=extracted,output_dir=work/'rebuilt_after_caches',verbose=False);assert archive.read_bytes()==rebuilt.read_bytes()
 final=build_distribution(output_dir=root/'dist',verbose=False);assert final.read_bytes()==archive.read_bytes()
 result.update(final_archive=str(final),installed_before_caches=True,updated_after_caches=True,manifest_valid_after_caches=True,reproducible_after_tests=True)
 result['junit_suites']=[s.attrib for s in ET.parse(work/'release_tests.xml').iter('testsuite')]
(out/'delivery_results.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result,indent=2));print((work/'release_tests.log').read_text(encoding='utf8')[-9000:]);raise SystemExit(run.returncode)
