"""Migration S5: portability of the isolated SA-010 GP environment.

    python docs/migration/evidence/s5_gp_env_probe.py  -> prints JSON (saved as s5_gp_env.json)

1. resolves the client exactly as sa010_methods.gp_python() does;
2. starts it the way gp_subprocess does (-I, single-thread env, temp dir) with an introspection snippet;
3. compares installed versions with tools/sa010/gp_env/requirements.lock.txt;
4. runs one gp_subprocess round trip (3-point fit).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import sa010_methods as m  # noqa: E402

SNIPPET = r'''
import json, sys, os, importlib.metadata as md
import numpy, scipy, sklearn, joblib, threadpoolctl
out = dict(executable=sys.executable, prefix=sys.prefix, base_prefix=sys.base_prefix, exec_prefix=sys.exec_prefix,
           version=sys.version, flags_isolated=sys.flags.isolated, flags_ignore_environment=sys.flags.ignore_environment,
           sys_path=sys.path, cwd=os.getcwd(),
           files={k: v.__file__ for k, v in dict(numpy=numpy, scipy=scipy, sklearn=sklearn, joblib=joblib, threadpoolctl=threadpoolctl).items()},
           env_threads={k: os.environ.get(k) for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')},
           dists=sorted(f"{d.metadata['Name'].lower()}=={d.version}" for d in md.distributions()))
print(json.dumps(out))
'''


def main():
    py = m.gp_python()
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    with tempfile.TemporaryDirectory(prefix='peoc_gp_') as td:
        f = Path(td) / 'probe.py'; f.write_text(SNIPPET, encoding='utf8')
        p = subprocess.run([py, '-I', str(f)], capture_output=True, text=True, env=env, cwd=td)
    info = json.loads(p.stdout)
    lock = ROOT / 'tools/sa010/gp_env/requirements.lock.txt'
    locked = sorted(l.strip().lower() for l in lock.read_text(encoding='utf8').splitlines() if l.strip() and not l.startswith('#'))
    installed = [d for d in info['dists'] if d.split('==')[0] not in ('pip', 'setuptools', 'wheel')]
    rt = m.gp_subprocess([[0.0], [0.5], [1.0]], [0.0, 0.25, 1.0], [[0.25], [0.75]], 1)
    cfg = (Path(py).parents[1] / 'pyvenv.cfg').read_text(encoding='utf8')
    rec = dict(gp_python=py, PEOC_GP_PYTHON=os.environ.get('PEOC_GP_PYTHON'), gp_service=str(m.GP_SERVICE),
               launch=dict(argv=[py, '-I', str(m.GP_SERVICE), '<tmp>/in.json', '<tmp>/out.json'],
                           env_overrides=dict(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1'),
                           temp_dir_prefix='peoc_gp_ (tempfile.TemporaryDirectory, %TEMP%)'),
               interpreter=info, pyvenv_cfg=cfg, lock_file=str(lock), locked=locked, installed=installed,
               lock_match=locked == installed, lock_diff=dict(missing=sorted(set(locked) - set(installed)), extra=sorted(set(installed) - set(locked))),
               all_package_files_in_clone=all(str(v).lower().startswith(str(ROOT).lower()) for v in info['files'].values()),
               round_trip={k: rt.get(k) for k in ('status', 'versions', 'error')}, round_trip_keys=sorted(rt))
    print(json.dumps(rec, indent=1))


if __name__ == '__main__':
    main()
