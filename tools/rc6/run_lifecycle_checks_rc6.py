"""Runs tools/rc6/lifecycle_checks_rc6.py (G6 deferred comparison freshness, G12 optimisation stop at KLayout exit) as new
KLayout processes with a disposable KLAYOUT_HOME; hashes the user's KLayout home before and after. No solve.
Run: C:\\Python313\\python.exe tools/rc6/run_lifecycle_checks_rc6.py"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_gui_sessions_rc6_gui import tree_hash, EXE, REAL_HOME, ROOT  # noqa: E402

OUT = ROOT / 'docs/rc6_hardening/lifecycle_checks'; OUT.mkdir(parents=True, exist_ok=True)
HOME = ROOT / 'validation/rc6/lifecycle_checks/klayout_home'
SCRIPT = ROOT / 'tools/rc6/lifecycle_checks_rc6.py'


def main():
    if HOME.exists():
        shutil.rmtree(HOME)
    HOME.mkdir(parents=True)
    for f in OUT.glob('*.json'):
        f.unlink()
    rec = dict(schema='peoc.rc6_lifecycle_runner/1', disposable_home=str(HOME.relative_to(ROOT)), real_home_before=tree_hash(REAL_HOME),
               phases={})
    env = dict(os.environ, PEOC_REPO=str(ROOT), KLAYOUT_HOME=str(HOME))
    for ph in ('g6', 'g12_coop', 'g12_long', 'g12_check'):
        t = time.time()
        try:
            r = subprocess.run([str(EXE), '-e', '-rm', str(SCRIPT)], env=dict(env, PEOC_LC_PHASE=ph), timeout=600, capture_output=True, text=True)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = 'TIMEOUT'
        f = OUT / f'{ph}.json'
        s = json.loads(f.read_text(encoding='utf8')) if f.is_file() else {}
        rec['phases'][ph] = dict(exit_code=code, wall_s=round(time.time() - t, 1), errors=s.get('errors'),
                                 gates={x['name']: (x.get('result') or {}).get('gate', 'n/a' if x['ok'] else 'ERROR') if not isinstance((x.get('result') or {}).get('gate'), dict)
                                        else x['result']['gate']['gate'] for x in s.get('steps', [])})
        (OUT / 'runner.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['real_home_unchanged'] = rec['real_home_before'] == rec['real_home_after']
    (OUT / 'runner.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    print(json.dumps(rec, indent=1))


if __name__ == '__main__':
    main()
