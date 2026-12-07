"""Runs tools/sa012/codesign_closeout_session.py in a NEW KLayout GUI process with a disposable KLAYOUT_HOME and the stub
evaluator enabled for that process only. No FEM-PSP evaluation. The user's own KLayout home is hashed before and after; the
worker running at shutdown must be gone after exit.

    python tools/sa012/run_codesign_closeout_session.py [out_dir]   (default docs/SA-012/closeout/gui_session)
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / (sys.argv[1] if len(sys.argv) > 1 else 'docs/SA-012/closeout/gui_session')
HOME = ROOT / 'validation/sa012/closeout_gui/klayout_home'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
SCRIPT = ROOT / 'tools/sa012/codesign_closeout_session.py'


def tree_hash(d):
    if not d.is_dir():
        return None
    h = hashlib.sha256(); n = 0
    for p in sorted(d.rglob('*')):
        if p.is_file():
            try:
                h.update(str(p.relative_to(d)).encode() + hashlib.sha256(p.read_bytes()).digest()); n += 1
            except OSError:
                h.update(str(p.relative_to(d)).encode() + b'unreadable')
    return dict(sha256=h.hexdigest(), files=n)


def pid_alive(pid):
    if not pid:
        return False
    r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True)
    return str(pid) in r.stdout


def main():
    if HOME.exists():
        shutil.rmtree(HOME)
    HOME.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob('*'):
        if f.is_file():
            f.unlink()
    rec = dict(schema='peoc.sa012.codesign_closeout_runner/1', klayout_exe=EXE.name, stub_evaluator=True, fem_psp_evaluations=0,
               disposable_home=str(HOME.relative_to(ROOT)).replace('\\', '/'), real_home_before=tree_hash(REAL_HOME))
    env = dict(os.environ, PEOC_REPO=str(ROOT), KLAYOUT_HOME=str(HOME), PEOC_CODESIGN_ALLOW_STUB='1', PEOC_CLOSEOUT_OUT=str(OUT))
    t = time.time()
    try:
        r = subprocess.run([str(EXE), '-e', '-rm', str(SCRIPT)], env=env, timeout=1800, capture_output=True, text=True)
        rec['exit_code'] = r.returncode
    except subprocess.TimeoutExpired:
        rec['exit_code'] = 'TIMEOUT'
    rec['wall_s'] = round(time.time() - t, 1)
    sf = OUT / 'session.json'
    s = json.loads(sf.read_text(encoding='utf8')) if sf.is_file() else {}
    pid = s.get('worker_pid_at_shutdown')
    time.sleep(1.0)
    rec['worker_pid_at_shutdown'] = pid
    rec['worker_alive_after_exit'] = pid_alive(pid)
    rec['steps'] = {x['name']: (x.get('result') or {}).get('gate', 'n/a' if x['ok'] else 'ERROR') for x in s.get('steps', [])}
    rec['errors'] = s.get('errors')
    rec['originals_and_ledgers_unchanged'] = s.get('originals_and_ledgers_unchanged')
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['real_home_unchanged'] = rec['real_home_before'] == rec['real_home_after']
    (OUT / 'runner.json').write_text(json.dumps(rec, indent=1) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
