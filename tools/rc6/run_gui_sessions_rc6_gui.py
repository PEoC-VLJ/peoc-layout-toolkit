"""Runs the rc6 GUI hardening session (tools/rc6/gui_session_rc6_gui.py) as three NEW KLayout processes, p1 -> p2 -> p3,
with one disposable KLAYOUT_HOME (validation/rc6/gui_session/klayout_home). The user's own KLayout home is hashed before
and after (it must be unchanged). Scripted evidence, NOT the manual GUI acceptance.
Run: C:\\Python313\\python.exe tools/rc6/run_gui_sessions_rc6_gui.py   (about 3-6 min; one real S1 solve in p1)"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/rc6_hardening/gui_session'; OUT.mkdir(parents=True, exist_ok=True)
HOME = ROOT / 'validation/rc6/gui_session/klayout_home'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
SCRIPT = ROOT / 'tools/rc6/gui_session_rc6_gui.py'


def tree_hash(d):
    """sha256 over (relative path, file sha256) of every file; None if the folder does not exist."""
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


def main():
    if HOME.exists():
        shutil.rmtree(HOME)
    HOME.mkdir(parents=True)
    for f in OUT.glob('session_p*.json'):
        f.unlink()
    rec = dict(schema='peoc.rc6_gui_session_runner/1', klayout_exe=str(EXE), disposable_home=str(HOME.relative_to(ROOT)),
               real_home_before=tree_hash(REAL_HOME), phases={})
    env = dict(os.environ, PEOC_REPO=str(ROOT), KLAYOUT_HOME=str(HOME))
    if len(sys.argv) > 1 and sys.argv[1] == '--use-s1-cache':     # supplementary run: the cached S1 payload, no solve
        env['PEOC_S1_CACHE'] = 'use'
    rec['s1_source'] = 'cache (no solve)' if env.get('PEOC_S1_CACHE') == 'use' else 'real solve'
    for phase, limit in (('p1', 1800), ('p2', 300), ('p3', 300)):
        t = time.time()
        try:
            r = subprocess.run([str(EXE), '-e', '-rm', str(SCRIPT)], env=dict(env, PEOC_GUI_PHASE=phase), timeout=limit,
                               capture_output=True, text=True)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = 'TIMEOUT'
        f = OUT / f'session_{phase}.json'
        s = json.loads(f.read_text(encoding='utf8')) if f.is_file() else {}
        rec['phases'][phase] = dict(exit_code=code, wall_s=round(time.time() - t, 1), steps=len(s.get('steps', [])),
                                    errors=s.get('errors'), gates={x['name']: (x.get('result') or {}).get('gate', 'n/a' if x['ok'] else 'ERROR')
                                                                   for x in s.get('steps', [])})
        (OUT / 'runner.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    rc = HOME / 'klayoutrc'
    rec['disposable_klayoutrc_has_key'] = rc.is_file() and 'peoc-extractor-window' in rc.read_text(encoding='utf8', errors='replace')
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['real_home_unchanged'] = rec['real_home_before'] == rec['real_home_after']
    (OUT / 'runner.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
