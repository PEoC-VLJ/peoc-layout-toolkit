"""Restore each modified tracked TEXT file's original line-ending convention (CRLF or LF) from HEAD.
Binary files (PNG, GDS, archives, anything containing a NUL byte) are never touched.

    python tools/sa008/fix_eol.py"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BINARY = ('.png', '.gds', '.zip', '.gz', '.xlsx', '.pdf', '.jpg', '.jpeg', '.oas', '.lyd25')
NUL = bytes([0])
names = subprocess.run(['git', 'diff', '--name-only'], cwd=ROOT, capture_output=True, text=True).stdout.split()
for n in names:
    p = ROOT / n
    if not p.is_file() or p.suffix.lower() in BINARY:
        continue
    old = subprocess.run(['git', 'show', f'HEAD:{n}'], cwd=ROOT, capture_output=True).stdout
    cur = p.read_bytes()
    if NUL in cur or NUL in old:
        continue
    crlf_old = old.count(b'\r\n') > old.count(b'\n') / 2
    norm = cur.replace(b'\r\n', b'\n')
    new = norm.replace(b'\n', b'\r\n') if crlf_old else norm
    if new != cur:
        p.write_bytes(new)
        print('fixed', n, 'CRLF' if crlf_old else 'LF')
