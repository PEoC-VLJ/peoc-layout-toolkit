#!/usr/bin/env python3
"""Cross-platform automated installer for klayout-power-switch-extractor.

Installs the KLayout macro (`klayout_power_switch_extractor.lym`) and Python package
(`klayout_power_switch_extractor`) into the local user's KLayout configuration directory.

Usage:
    python install.py [OPTIONS]

Options:
    --klayout-dir, --dest PATH  Target KLayout configuration directory override.
    --symlink                   Create symbolic links instead of copying (developer mode).
    --uninstall                 Remove the macro and package from KLayout.
    --dry-run                   Simulate actions without making changes on disk.
    --check-deps                Check environment dependencies and exit.
    -q, --quiet                 Suppress informational messages.
    -h, --help                  Show this help message.
"""

from __future__ import annotations


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)


import argparse
from datetime import datetime
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, Any, Tuple


def resolve_klayout_dir(custom_path: Path | str | None = None) -> Path:
    """Resolve the target KLayout configuration directory.

    Order of precedence:
    1. Explicit custom_path argument / CLI parameter.
    2. KLAYOUT_HOME environment variable.
    3. First entry of KLAYOUT_PATH environment variable.
    4. Platform-specific default:
       - Windows: %USERPROFILE%\\KLayout (fallback: %APPDATA%\\KLayout)
       - Linux/macOS: ~/.klayout
    """
    if custom_path:
        return Path(custom_path).expanduser().resolve()

    if "KLAYOUT_HOME" in os.environ and os.environ["KLAYOUT_HOME"].strip():
        return Path(os.environ["KLAYOUT_HOME"]).expanduser().resolve()

    if "KLAYOUT_PATH" in os.environ and os.environ["KLAYOUT_PATH"].strip():
        first_path = os.environ["KLAYOUT_PATH"].split(os.pathsep)[0].strip()
        if first_path:
            return Path(first_path).expanduser().resolve()

    if sys.platform == "win32" or os.name == "nt":
        user_home_dir = Path.home() / "KLayout"
        appdata = os.environ.get("APPDATA")
        appdata_dir = Path(appdata) / "KLayout" if appdata else None

        if user_home_dir.is_dir():
            return user_home_dir.resolve()
        if appdata_dir and appdata_dir.is_dir():
            return appdata_dir.resolve()
        return user_home_dir.resolve()

    # POSIX (Linux, macOS, BSD)
    return (Path.home() / ".klayout").resolve()


def check_dependencies() -> Dict[str, Dict[str, Any]]:
    """Verify runtime and optional dependencies.

    Returns a dict mapping component name to status info:
    {"ok": bool, "version": str, "message": str}
    """
    results: Dict[str, Dict[str, Any]] = {}

    # 1. Python version >= 3.10
    v = sys.version_info
    py_ver_str = f"{v.major}.{v.minor}.{v.micro}"
    py_ok = (v.major, v.minor) >= (3, 10)
    results["python"] = {
        "ok": py_ok,
        "version": py_ver_str,
        "required": ">=3.10",
        "message": "Python 3.10+ is required." if not py_ok else f"Python {py_ver_str} detected.",
    }

    # 2. NumPy >= 1.24.0
    try:
        import numpy as np
        results["numpy"] = {
            "ok": True,
            "version": getattr(np, "__version__", "unknown"),
            "required": ">=1.24.0",
            "message": f"numpy {getattr(np, '__version__', '')} detected.",
        }
    except ImportError:
        results["numpy"] = {
            "ok": False,
            "version": None,
            "required": ">=1.24.0",
            "message": "numpy is not installed. Run: pip install numpy",
        }

    # 3. KLayout module (pya or klayout)
    has_pya = False
    has_klayout = False
    klayout_version = None

    try:
        import pya  # Available inside KLayout runtime
        has_pya = True
        klayout_version = getattr(pya, "Application", None) and pya.Application.instance() and pya.Application.instance().version()
    except ImportError:
        pass

    try:
        import klayout.db  # Available in standalone Python environment
        has_klayout = True
        import klayout
        klayout_version = getattr(klayout, "__version__", "standalone")
    except ImportError:
        pass

    kl_ok = has_pya or has_klayout
    if kl_ok:
        msg = f"KLayout environment detected ({'KLayout GUI/pya' if has_pya else 'standalone klayout Python package'})."
    else:
        msg = (
            "Neither 'klayout' Python module nor 'pya' runtime found. "
            "For standalone CLI/test runs: run 'pip install klayout'. "
            "(Inside the KLayout GUI application, 'pya' is provided automatically)."
        )

    results["klayout"] = {
        "ok": kl_ok,
        "version": str(klayout_version) if klayout_version else None,
        "required": "pya (GUI) or klayout (CLI)",
        "message": msg,
    }

    return results


def print_dependency_report(deps: Dict[str, Dict[str, Any]]) -> None:
    """Print a clean dependency status report to the terminal."""
    print("------------------------------------------------------------")
    print("Dependency Check:")
    for name, info in deps.items():
        status = "[OK]  " if info["ok"] else "[WARN]"
        print(f"  {status} {name.capitalize()}: {info['message']}")
    print("------------------------------------------------------------")


def get_source_paths():
    root_dir=_PROJECT_ROOT
    from project_paths import source_file
    macro=source_file(root_dir,"PEoC_Layout_Toolkit.lym");pkg=root_dir/"klayout_power_switch_extractor"
    if not macro.is_file() or not (pkg/"__init__.py").is_file():
        raise FileNotFoundError("Incomplete canonical source tree")
    return root_dir,macro,pkg,root_dir


def _safe_remove(path,dry_run=False,verbose=True):
    """Deprecated helper: archive to a sibling filename, never delete a tree."""
    import uuid
    path=Path(path)
    if not path.exists(): return False
    from klayout_power_switch_extractor.deployment import safe_path
    target=safe_path(path.parent,path.name+".archived_"+uuid.uuid4().hex)
    if not dry_run: path.replace(target)
    return True


def purge_duplicate_macros(dest_dir=None,dry_run=False,verbose=True):
    """Compatibility entry: archive only the exact obsolete launcher, not name matches."""
    import uuid
    root=resolve_klayout_dir(dest_dir)
    from klayout_power_switch_extractor.deployment import safe_path
    paths=[]
    for sub in ("pymacros","macros"):
        p=safe_path(root,sub+"/klayout_power_switch_extractor.lym")
        if p.is_file():
            paths.append(p)
            if not dry_run:
                backup=safe_path(root,"_peoc_backups/"+uuid.uuid4().hex+"/"+sub+"/"+p.name)
                backup.parent.mkdir(parents=True,exist_ok=True);p.replace(backup)
    return paths


def install(dest_dir=None,symlink=False,dry_run=False,verbose=True):
    from klayout_power_switch_extractor.deployment import deploy
    try:
        root,_,_,_=get_source_paths()
        if symlink and verbose: print("Developer symlink option uses verified copy for ownership/rollback safety")
        plan=deploy(root,resolve_klayout_dir(dest_dir),dry_run=dry_run,
                    verify_release=(root/"release-manifest.json").exists())
        if verbose: print(plan)
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}",file=sys.stderr);return 1


def uninstall(dest_dir=None,dry_run=False,verbose=True):
    from klayout_power_switch_extractor.deployment import deploy
    try:
        plan=deploy(_PROJECT_ROOT,resolve_klayout_dir(dest_dir),uninstall=True,dry_run=dry_run)
        if verbose: print(plan)
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}",file=sys.stderr);return 1


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for installation."""
    parser = argparse.ArgumentParser(
        description="Cross-platform automated installer for klayout-power-switch-extractor.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--klayout-dir",
        "--dest",
        dest="klayout_dir",
        default=None,
        help="Custom KLayout user directory path (overrides auto-detection).",
    )
    parser.add_argument(
        "--symlink",
        action="store_true",
        help="Create symbolic links to the repository instead of copying files (developer mode).",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Uninstall the macro and python package from KLayout.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview installation/uninstallation actions without writing to disk.",
    )
    parser.add_argument(
        "--purge-legacy",
        action="store_true",
        help="Purge obsolete legacy macros and test entries from KLayout directories.",
    )
    parser.add_argument(
        "--check-deps",
        action="store_true",
        help="Inspect dependencies (Python, NumPy, KLayout) and exit.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress informational output.",
    )

    args = parser.parse_args(argv)

    if args.check_deps:
        deps = check_dependencies()
        print_dependency_report(deps)
        return 0 if deps["python"]["ok"] else 1

    verbose = not args.quiet

    if args.purge_legacy:
        purged = purge_duplicate_macros(dest_dir=args.klayout_dir, dry_run=args.dry_run, verbose=verbose)
        if verbose:
            print(f"Purge complete: {len(purged)} obsolete macro(s) processed. Proceeding with deployment...")

    if args.uninstall:
        return uninstall(dest_dir=args.klayout_dir, dry_run=args.dry_run, verbose=verbose)
    else:
        return install(
            dest_dir=args.klayout_dir,
            symlink=args.symlink,
            dry_run=args.dry_run,
            verbose=verbose,
        )


if __name__ == "__main__":
    sys.exit(main())
