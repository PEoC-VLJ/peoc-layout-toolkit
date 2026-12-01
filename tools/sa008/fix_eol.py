"""Restore each modified tracked file's original line-ending convention (CRLF or LF) from HEAD.

    python tools/sa008/fix_eol.py"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
names = subprocess.run(['git', 'diff', '--name-only'], cwd=ROOT, capture_output=True, text=True).stdout.split()
for n in names:
    old = subprocess.run(['git', 'show', f'HEAD:{n}'], cwd=ROOT, capture_output=True).stdout
    p = ROOT / n
    if not p.is_file():
        continue
    cur = p.read_bytes()
    crlf_old = old.count(b'\r\n') > old.count(b'\n') / 2
    norm = cur.replace(b'\r\n', b'\n')
    new = norm.replace(b'\n', b'\r\n') if crlf_old else norm
    if new != cur:
        p.write_bytes(new)
        print('fixed', n, 'CRLF' if crlf_old else 'LF')
