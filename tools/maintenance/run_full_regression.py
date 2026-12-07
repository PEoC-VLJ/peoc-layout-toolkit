"""Full regression of tests/ and Testing/ in an isolated, unique temporary root (SA-012 final s.4 and s.5).

Isolation (test harness only; no test is skipped, retried or relaxed):
  * a unique run root outside OneDrive (default C:/peoc_pytest/<label>_<time>_<pid>), refused if the path contains 'OneDrive';
  * pytest --basetemp=<run root>/basetemp: no shared pytest-of-<user> numbered folders, so no other pytest process can
    clean this run's temporary folders (and this run cleans no one else's);
  * TEMP / TMP / TMPDIR point to <run root>/tmp for this process tree; KLAYOUT_HOME is an empty <run root>/klayout_home;
  * a run lock (C:/peoc_pytest/FULL_REGRESSION.lock with the owner pid) refuses a second concurrent full regression.
Records: collection list, JUnit XML, console log, and run.json (commit, command, start/end, runtime, counts of tests,
failures, errors, skips and warnings). User and host names are replaced by REDACTED in the stored evidence.

    python tools/maintenance/run_full_regression.py --evidence docs/SA-012/final2 --label sa012_final
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(os.environ.get('PEOC_REGRESSION_ROOT', 'C:/peoc_pytest'))


def _alive(pid):
    try:
        import psutil
        return psutil.pid_exists(pid)
    except Exception:
        return True                                   # unknown: assume alive (fail closed)


def _redact(text):
    for k in ('USERNAME', 'USER', 'COMPUTERNAME', 'HOSTNAME'):
        v = os.environ.get(k)
        if v and len(v) > 2:
            text = re.sub(re.escape(v), 'REDACTED', text, flags=re.IGNORECASE)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--evidence', required=True)
    ap.add_argument('--label', default='full')
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--paths', nargs='+', default=['tests', 'Testing'], help='smoke runs only; the acceptance run uses the default')
    a = ap.parse_args(argv)
    ev = (ROOT / a.evidence).resolve()
    ev.mkdir(parents=True, exist_ok=True)
    BASE.mkdir(parents=True, exist_ok=True)
    lock = BASE / 'FULL_REGRESSION.lock'
    if lock.exists():
        try:
            pid = int(lock.read_text(encoding='utf8').split()[0])
        except Exception:
            pid = -1
        if pid > 0 and _alive(pid):
            print(f'REFUSED: another full regression holds {lock} (pid {pid})'); return 2
        lock.unlink()
    lock.write_text(f'{os.getpid()} {time.strftime("%Y-%m-%dT%H:%M:%S")}\n', encoding='utf8')
    try:
        run = BASE / f'{a.label}_{time.strftime("%Y%m%d_%H%M%S")}_{os.getpid()}'
        if 'onedrive' in str(run).lower():
            print('REFUSED: run root inside OneDrive'); return 2
        run.mkdir(parents=True)
        tmp, home = run / 'tmp', run / 'klayout_home'
        tmp.mkdir(); home.mkdir()
        env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp), KLAYOUT_HOME=str(home), PYTHONDONTWRITEBYTECODE='1')
        env.pop('PEOC_CODESIGN_ALLOW_STUB', None)
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        base = [a.python, '-m', 'pytest', *a.paths, '-p', 'no:cacheprovider', f'--basetemp={run / "basetemp"}']
        col = subprocess.run(base[:-1] + [f'--basetemp={run / "basetemp_collect"}', '--collect-only', '-q'], cwd=ROOT, env=env,
                             capture_output=True, text=True)
        (ev / 'collection.txt').write_text(_redact(col.stdout + col.stderr), encoding='utf8', newline='\n')
        junit = run / 'junit.xml'
        cmd = base + ['-q', '-rfEs', f'--junitxml={junit}']
        t0 = time.time(); start = time.strftime('%Y-%m-%dT%H:%M:%S')
        with open(run / 'console.log', 'w', encoding='utf8', errors='replace') as log:
            rc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        wall = time.time() - t0
        console = (run / 'console.log').read_text(encoding='utf8', errors='replace')
        (ev / 'console.log').write_text(_redact(console), encoding='utf8', newline='\n')
        jx = _redact(junit.read_text(encoding='utf8')) if junit.is_file() else ''
        (ev / 'full_regression_junit.xml').write_text(jx, encoding='utf8', newline='\n')
        counts = {}
        if jx:
            r = ET.fromstring(jx)
            s = r if r.tag == 'testsuite' else r.find('testsuite')
            counts = {k: int(s.get(k, 0)) for k in ('tests', 'failures', 'errors', 'skipped')}
            counts['passed'] = counts['tests'] - counts['failures'] - counts['errors'] - counts['skipped']
            counts['failed_cases'] = [f"{tc.get('classname')}::{tc.get('name')}" for tc in s.iter('testcase')
                                      if tc.find('failure') is not None or tc.find('error') is not None]
            counts['skipped_cases'] = [f"{tc.get('classname')}::{tc.get('name')}: {(tc.find('skipped').get('message') or '')[:160]}"
                                       for tc in s.iter('testcase') if tc.find('skipped') is not None]
        m = re.search(r'(\d+) warnings?', console.splitlines()[-1] if console else '')
        n_collected = len([ln for ln in col.stdout.splitlines() if '::' in ln])
        rec = dict(schema='peoc.full_regression/1', label=a.label, paths=a.paths, commit=commit, tracked_changes=bool(dirty), start=start,
                   end=time.strftime('%Y-%m-%dT%H:%M:%S'), wall_s=round(wall, 1), returncode=rc, collected=n_collected,
                   collection_returncode=col.returncode, warnings=int(m.group(1)) if m else 0, summary_line=console.splitlines()[-1] if console else '',
                   counts=counts, command=_redact(' '.join(str(c) for c in cmd)),
                   isolation=dict(basetemp='<run root>/basetemp (unique, outside OneDrive)', temp='<run root>/tmp',
                                  klayout_home='<run root>/klayout_home (empty)', run_lock=str(lock).replace('\\', '/'),
                                  run_root=_redact(str(run)).replace('\\', '/')))
        (ev / 'run.json').write_text(json.dumps(rec, indent=1) + '\n', encoding='utf8', newline='\n')
        print(json.dumps({k: rec[k] for k in ('commit', 'wall_s', 'returncode', 'collected', 'warnings', 'summary_line')}, indent=1))
        return rc
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


if __name__ == '__main__':
    sys.exit(main())
