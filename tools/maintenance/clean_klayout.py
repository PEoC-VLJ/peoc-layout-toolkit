"""Manifest-owned uninstallation preview; no broad name-based deletion."""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

import argparse
from install import uninstall


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest",required=True,help="Explicit KLayout user config directory")
    parser.add_argument("--apply",action="store_true",help="Archive owned, unchanged files; default previews")
    args=parser.parse_args()
    return uninstall(dest_dir=args.dest,dry_run=not args.apply)


if __name__=="__main__":
    raise SystemExit(main())
