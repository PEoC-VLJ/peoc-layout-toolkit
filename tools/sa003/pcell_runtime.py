"""Run unmodified IHP SG13G2 PCells (PDK 5e6d592) in KLayout batch mode.

third_party/ihp_sg13g2_pycell mirrors the PDK paths libs.tech/klayout/{python,tech}:
  python/sg13g2_pycell_lib           from the PDK archive (commit 5e6d592, zip comment)
  python/pycell4klayout-api          IHP-GmbH/pycell4klayout-api @ 21c0555 (submodule pin)
  python/pypreprocessor              IHP-GmbH/pypreprocessor   @ cf1ff9b (submodule pin)
  tech/sg13g2.lyp, sg13g2.lyt        from the PDK archive
No file is edited. Three runtime-environment adaptations are needed on this host and
are recorded in every run record:
  * the tree is copied to a path without spaces (the PCell Tcl callbacks `source`
    unquoted paths);
  * TCL_LIBRARY points to a Tcl 8.6.12 script library matching KLayout's tcl86.dll;
  * the callbacks spawn `python`; an isolated venv (no packages) with a .pth file
    for the callback and cni directories is put first on PATH, PYTHONHOME (set by
    KLayout for its embedded interpreter) is removed for that child, and the
    WindowsApps python stub is removed from PATH.
"""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE = ROOT / 'third_party/ihp_sg13g2_pycell'
KLAYOUT = Path.home() / 'AppData/Roaming/KLayout/klayout_app.exe'
TCL_CANDIDATES = [Path.home() / 'AppData/Local/Programs/Python/Python310/tcl/tcl8.6',
                  Path.home() / 'anaconda3/Library/lib/tcl8.6']
BASE_PYTHON = Path(r'C:\Python313\python.exe')


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree_manifest():
    files = {}
    for p in sorted(TREE.rglob('*')):
        if p.is_file() and '_downloads' not in p.parts and '__pycache__' not in p.parts:
            files[p.relative_to(TREE).as_posix()] = sha256(p)
    return files


def _tcl_library():
    for c in TCL_CANDIDATES:
        init = c / 'init.tcl'
        if init.is_file() and 'package require -exact Tcl 8.6.12' in init.read_text(errors='replace'):
            return c
    raise RuntimeError('No Tcl 8.6.12 script library found for KLayout tcl86.dll')


def runtime(workdir=None):
    """Prepare a space-free runtime copy + callback venv. Returns (env, record)."""
    base = Path(workdir or tempfile.mkdtemp(prefix='peoc_pycell_'))
    if ' ' in str(base):
        raise RuntimeError('Runtime directory must not contain spaces')
    rt = base / 'tree'
    if rt.exists():
        shutil.rmtree(rt)
    shutil.copytree(TREE, rt, ignore=shutil.ignore_patterns('_downloads', '__pycache__'))
    venv = base / 'venv'
    if not (venv / 'Scripts/python.exe').is_file():
        subprocess.run([str(BASE_PYTHON), '-m', 'venv', '--without-pip', str(venv)], check=True)
    py = rt / 'libs.tech/klayout/python'
    (venv / 'Lib/site-packages/peoc_pycell_callbacks.pth').write_text(
        f"{py / 'sg13g2_pycell_lib/callbacks'}\n{py / 'pycell4klayout-api/source/python/cni'}\n")
    path = [str(venv / 'Scripts')] + [p for p in os.environ.get('PATH', '').split(os.pathsep) if 'windowsapps' not in p.lower()]
    env = dict(os.environ, PATH=os.pathsep.join(path), TCL_LIBRARY=str(_tcl_library()),
               KLAYOUT_HOME=str(base / 'klayout_home'), KLAYOUT_LYP_FILE=str(rt / 'libs.tech/klayout/tech/sg13g2.lyp'),
               PEOC_PYCELL=os.pathsep.join([str(py), str(py / 'pycell4klayout-api/source/python')]))
    (base / 'klayout_home').mkdir(exist_ok=True)
    record = dict(tree=str(TREE.relative_to(ROOT)), runtime_copy=str(rt), tcl_library=env['TCL_LIBRARY'],
                  callback_python=str(venv / 'Scripts/python.exe'), base_python=str(BASE_PYTHON),
                  klayout=str(KLAYOUT), klayout_sha256=sha256(KLAYOUT),
                  sources=json.loads((TREE / 'SOURCES.json').read_text()) if (TREE / 'SOURCES.json').is_file() else None)
    return env, record


def run_klayout(script, args, workdir=None, timeout=600):
    env, record = runtime(workdir)
    cmd = [str(KLAYOUT), '-b', '-r', str(script)]
    for k, v in args.items():
        cmd += ['-rd', f'{k}={v}']
    run = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    record.update(command=cmd, returncode=run.returncode, stdout=run.stdout[-4000:], stderr=run.stderr[-4000:])
    if run.returncode != 0 or 'ERROR' in run.stdout:
        raise RuntimeError(f'KLayout PCell run failed:\n{run.stdout[-3000:]}\n{run.stderr[-2000:]}')
    return record


if __name__ == '__main__':
    print(json.dumps(tree_manifest(), indent=1)[:2000])
