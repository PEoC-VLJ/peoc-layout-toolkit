"""Migration S3: the 9 previously excluded electrical test files (89 tests), with provenance and a KLayout-home guard.

    python docs/migration/evidence/s3_run.py      (run in the background; about 15 min)

Child environment: PEOC_REPO = this clone, PEOC_SA010_WORK = C:/Users/jduro/peoc_work/sa010, KLAYOUT_HOME = an empty
folder under C:/Users/jduro/peoc_work/migration/s3 (the real ~/KLayout is never the target), PYTHONHOME/PYTHONPATH removed.
The real ~/KLayout tree is hashed before and after. Writes s3_junit.xml, s3_pytest.txt, s3_provenance.json next to this file.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVID = Path(__file__).resolve().parent
WORK = Path('C:/Users/jduro/peoc_work/migration/s3')
FILES = ['test_ihp_backend', 'test_legacy_migration_windows', 'test_mos_gui_states', 'test_multifinger_physics', 'test_rc4_extraction_job',
         'test_sa003_layout', 'test_sa003_mos', 'test_sa004_mos', 'test_sa005_mos']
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


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    kh = WORK / f'klayout_home_{int(time.time())}'; kh.mkdir()
    env = dict(os.environ, PEOC_REPO=str(ROOT), PEOC_SA010_WORK='C:\\Users\\jduro\\peoc_work\\sa010', KLAYOUT_HOME=str(kh),
               PYTHONDONTWRITEBYTECODE='1')
    for k in ('PYTHONHOME', 'PYTHONPATH'):
        env.pop(k, None)
    before = tree(REAL_HOME)
    sys.path.insert(0, str(ROOT))
    from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime, DEFAULT_BACKEND
    rt = PspRuntime(); rt.verify()
    import klayout_power_switch_extractor as pkg, numpy, scipy, klayout
    cmd = [sys.executable, '-m', 'pytest', *[f'tests/{f}.py' for f in FILES], '-q', '-rA', '-p', 'no:cacheprovider',
           '--durations=25', f'--junitxml={EVID / "s3_junit.xml"}']
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf8', errors='replace')
    wall = time.time() - t0
    (EVID / 's3_pytest.txt').write_text(p.stdout + '\n--- stderr ---\n' + p.stderr, encoding='utf8')
    after = tree(REAL_HOME)
    rec = dict(command=cmd, cwd=str(ROOT), returncode=p.returncode, wall_s=round(wall, 1), summary=p.stdout.strip().splitlines()[-1:],
               child_env={k: env.get(k) for k in ('PEOC_REPO', 'PEOC_SA010_WORK', 'KLAYOUT_HOME', 'PEOC_GP_PYTHON')},
               parent_env={k: os.environ.get(k) for k in ('PEOC_REPO', 'PEOC_SA010_WORK', 'KLAYOUT_HOME')},
               python=sys.executable, python_version=sys.version.split()[0], numpy=numpy.__version__, scipy=scipy.__version__,
               klayout_python_module=getattr(klayout, '__file__', None), package_file=pkg.__file__,
               psp_runtime=dict(config=str(DEFAULT_BACKEND), **{a: dict(path=str(getattr(rt, a).path), sha256=getattr(rt, a).sha256)
                                                                for a in ('executable', 'osdi', 'manifest')}),
               klayout_app=dict(path=os.path.expandvars(r'%APPDATA%\KLayout\klayout_app.exe'),
                                sha256=sha(os.path.expandvars(r'%APPDATA%\KLayout\klayout_app.exe'))),
               real_klayout_home=str(REAL_HOME), real_home_files=len(before), real_home_unchanged=before == after,
               real_home_diff=sorted(set(before.items()) ^ set(after.items()))[:50],
               isolated_home_files_after=[str(f.relative_to(kh)) for f in kh.rglob('*')][:50])
    (EVID / 's3_provenance.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    print(json.dumps({k: rec[k] for k in ('returncode', 'wall_s', 'summary', 'real_home_unchanged')}))


if __name__ == '__main__':
    main()
