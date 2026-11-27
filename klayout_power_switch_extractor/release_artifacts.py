"""Narrow, non-installable runtime artifacts allowed beside verified release files.

Declared files are always hashed first, even when their names match this policy.
Unknown code/configuration is never accepted just because it sits in a cache.
Keep the equivalent Is-Ephemeral function in install_windows.ps1 in sync.
"""
from pathlib import PurePosixPath
import re


def is_ephemeral(name):
    parts = PurePosixPath(name).parts
    if not parts:
        return False
    leaf = parts[-1]
    if PurePosixPath(leaf).suffix.lower() in {'.py', '.pyw', '.lym', '.ps1', '.bat', '.cmd', '.rb', '.dll', '.pyd', '.so'}:
        return False
    if leaf == '.DS_Store':
        return True
    if '__pycache__' in parts[:-1] and leaf.endswith(('.pyc', '.pyo')):
        return True
    if '.pytest_cache' in parts[:-1]:
        suffix = '/'.join(parts[parts.index('.pytest_cache') + 1:])
        return suffix in {
            '.gitignore', 'CACHEDIR.TAG', 'README.md',
            'v/cache/nodeids', 'v/cache/lastfailed', 'v/cache/stepwise',
            'v/cache/durations',
        }
    if len(parts) == 1 and not leaf.endswith('.json') and re.fullmatch(r'\.coverage(?:\.[A-Za-z0-9_-]+\.[0-9]+\.[A-Za-z0-9_-]+)?', leaf):
        return True
    if any(p in ('.mypy_cache', '.ruff_cache') for p in parts[:-1]):
        return (leaf in ('.gitignore', 'CACHEDIR.TAG') or
                leaf.endswith(('.data.json', '.meta.json', '.db', '.db-journal', '.db-wal', '.db-shm')) or
                bool(re.fullmatch(r'[0-9]+', leaf)))
    if parts[0] == '.tox':
        return leaf in ('.gitignore', 'CACHEDIR.TAG') or (len(parts) > 2 and 'log' in parts[1:-1] and leaf.endswith('.log'))
    return False
