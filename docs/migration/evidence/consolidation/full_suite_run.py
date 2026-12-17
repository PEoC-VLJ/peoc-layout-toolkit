"""Full regression (tests/ + Testing/) on final develop for the repository consolidation (directive 2026-12-06 §5).

    C:\\Python313\\python.exe full_suite_run.py <repo>      (background; about 25-40 min)

Child env: PEOC_REPO = clone, PEOC_SA010_WORK as registered, KLAYOUT_HOME = new empty folder, PYTHONHOME/PYTHONPATH removed,
PYTHONDONTWRITEBYTECODE=1. Real ~/KLayout hashed before/after; HEAD and tracked status recorded before/after.
Outputs to C:/Users/jduro/peoc_work/consolidation/full_suite (never into the source tree)."""
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path('C:/Users/jduro/peoc_work/consolidation/full_suite'); OUT.mkdir(parents=True, exist_ok=True)
REAL_HOME = Path.home() / 'KLayout'

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def tree(p):
    out = {}
    for f in sorted(p.rglob('*')):
        if f.is_file() and '__pycache__' not in f.parts:
            try:
                out[str(f.relative_to(p))] = sha(f)
            except OSError as e:
                out[str(f.relative_to(p))] = f'UNREADABLE {e}'
    return out

def git(*a):
    return subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True).stdout.strip()

kh = OUT / f'klayout_home_{int(time.time())}'; kh.mkdir()
env = dict(os.environ, PEOC_REPO=str(ROOT), PEOC_SA010_WORK='C:\\Users\\jduro\\peoc_work\\sa010', KLAYOUT_HOME=str(kh),
           PYTHONDONTWRITEBYTECODE='1')
for k in ('PYTHONHOME', 'PYTHONPATH'):
    env.pop(k, None)
head0, status0 = git('rev-parse', 'HEAD'), git('status', '--porcelain=v1')
before = tree(REAL_HOME)
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime, DEFAULT_BACKEND
rt = PspRuntime(); ver = rt.verify()
import klayout_power_switch_extractor as pkg, numpy, scipy, klayout
gp_py = ROOT / 'validation/sa010/gp_env/Scripts/python.exe'
cmd = [sys.executable, '-m', 'pytest', 'tests', 'Testing', '-q', '-rfEs', '-p', 'no:cacheprovider', '--durations=30',
       f'--junitxml={OUT / "full_suite_junit.xml"}']
t0 = time.time()
p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf8', errors='replace')
wall = time.time() - t0
(OUT / 'full_suite_pytest.txt').write_text(p.stdout + '\n--- stderr ---\n' + p.stderr, encoding='utf8')
after = tree(REAL_HOME)
rec = dict(command=cmd, cwd=str(ROOT), returncode=p.returncode, wall_s=round(wall, 1), summary=p.stdout.strip().splitlines()[-1:],
           head_before=head0, head_after=git('rev-parse', 'HEAD'), branch=git('branch', '--show-current'),
           status_before=status0, status_after=git('status', '--porcelain=v1'),
           child_env={k: env.get(k) for k in ('PEOC_REPO', 'PEOC_SA010_WORK', 'KLAYOUT_HOME', 'PEOC_GP_PYTHON')},
           python=sys.executable, python_version=sys.version.split()[0], numpy=numpy.__version__, scipy=scipy.__version__,
           klayout_python_module=getattr(klayout, '__file__', None), package_file=pkg.__file__,
           psp_runtime=dict(config=str(DEFAULT_BACKEND), verify=str(ver), **{a: dict(path=str(getattr(rt, a).path), sha256=getattr(rt, a).sha256)
                                                                          for a in ('executable', 'osdi', 'manifest')}),
           gp_python=dict(path=str(gp_py), exists=gp_py.exists()),
           klayout_app=dict(path=os.path.expandvars(r'%APPDATA%\KLayout\klayout_app.exe'),
                            sha256=sha(os.path.expandvars(r'%APPDATA%\KLayout\klayout_app.exe'))),
           real_klayout_home=str(REAL_HOME), real_home_files=len(before), real_home_unchanged=before == after,
           real_home_diff=sorted(set(before.items()) ^ set(after.items()))[:50],
           isolated_home_files_after=[str(f.relative_to(kh)) for f in kh.rglob('*')][:50])
(OUT / 'full_suite_provenance.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
print(json.dumps({k: rec[k] for k in ('returncode', 'wall_s', 'summary', 'real_home_unchanged', 'head_before', 'head_after', 'status_after')}))
