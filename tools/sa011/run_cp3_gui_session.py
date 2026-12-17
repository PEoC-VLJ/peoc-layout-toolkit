"""Runs the SA-011 CP3 row-H scripted KLayout session (tools/sa011/cp3_gui_session.py) in a NEW KLayout GUI process with a
disposable KLAYOUT_HOME (validation/sa011/cp3_gui/klayout_home) and PEOC_EXPLORER_LEDGER = docs/SA-011/checkpoint3/ledger.json.
The user's own KLayout home is hashed before and after (it must be unchanged); after KLayout exits, the worker that was
running at shutdown must be gone. Scripted evidence, NOT the hands-on acceptance.
Run: python tools/sa011/run_cp3_gui_session.py [full|lifecycle]   (lifecycle: no map, no 66-pair run)"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE = sys.argv[1] if len(sys.argv) > 1 else 'full'
OUT = (ROOT / 'docs/SA-011/closeout/gui_usability' if PHASE == 'usability' else ROOT / 'docs/SA-011/checkpoint3/gui_session' / PHASE)
OUT.mkdir(parents=True, exist_ok=True)
HOME = ROOT / f'validation/sa011/cp3_gui/klayout_home_{PHASE}'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
SCRIPT = ROOT / ('tools/sa011/closeout_gui_usability.py' if PHASE == 'usability' else 'tools/sa011/cp3_gui_session.py')
LEDGER = ROOT / ('docs/SA-011/closeout/ledger.json' if PHASE == 'usability' else 'docs/SA-011/checkpoint3/ledger.json')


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
    for f in OUT.glob('*'):
        if f.is_file():
            f.unlink()
    led0 = json.loads(LEDGER.read_text(encoding='utf8'))['totals']
    rec = dict(schema='peoc.sa011.cp3_gui_runner/1', phase=PHASE, klayout_exe=str(EXE), disposable_home=str(HOME.relative_to(ROOT)),
               real_home_before=tree_hash(REAL_HOME), ledger_before=led0)
    env = dict(os.environ, PEOC_NO_PAIR_SOLVE=os.environ.get('PEOC_NO_PAIR_SOLVE', ''), PEOC_CP3_PHASE=PHASE, PEOC_REPO=str(ROOT), KLAYOUT_HOME=str(HOME), PEOC_EXPLORER_LEDGER=str(LEDGER))
    t = time.time()
    try:
        r = subprocess.run([str(EXE), '-e', '-rm', str(SCRIPT)], env=env, timeout=1800, capture_output=True, text=True)
        rec['exit_code'] = r.returncode
    except subprocess.TimeoutExpired:
        rec['exit_code'] = 'TIMEOUT'
    rec['wall_s'] = round(time.time() - t, 1)
    sf = OUT / ('usability.json' if PHASE == 'usability' else 'session.json')
    s = json.loads(sf.read_text(encoding='utf8')) if sf.is_file() else {}
    pid = s.get('worker_pid_at_shutdown')
    time.sleep(1.0)
    rec['worker_pid_at_shutdown'] = pid
    rec['worker_alive_after_exit'] = pid_alive(pid)
    rec['steps'] = {x['name']: (x.get('result') or {}).get('gate', 'n/a' if x['ok'] else 'ERROR') for x in s.get('steps', [])}
    rec['errors'] = s.get('errors')
    rec['originals_unchanged'] = s.get('originals_unchanged', s.get('original_unchanged'))
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['real_home_unchanged'] = rec['real_home_before'] == rec['real_home_after']
    led1 = json.loads(LEDGER.read_text(encoding='utf8'))['totals']
    rec['ledger_after'] = led1
    rec['ledger_charged_by_session'] = {k: led1.get(k, 0) - led0.get(k, 0) for k in led1}
    (OUT / 'runner.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
