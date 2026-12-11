#!/usr/bin/env python3
"""Packaging and distribution builder for klayout-power-switch-extractor.

Creates a clean, production-ready distribution ZIP archive containing the
installer, macro, python package, profiles, and metadata, while filtering
out test suites, build caches, git artifacts, and temporary files.

Usage:
    python build_dist.py [OPTIONS]

Options:
    --output-dir, -o PATH   Directory to place distribution archive (default: dist/).
    --version VERSION       Override package version string.
    --no-verify             Skip post-build archive verification check.
    -h, --help              Show this help message.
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
import fnmatch
import os
import re
import sys
import zipfile
from pathlib import Path
from typing import Dict, Any, List, Set


# Directories and patterns to exclude from distribution
EXCLUDE_DIRS: Set[str] = {
    "__pycache__",
    ".pytest_cache",
    ".git",
    ".github",
    ".agents",
    ".agent",
    ".vscode",
    ".idea",
    "Testing",
    "dist",
    "build",
    ".venv",
    "venv",
    "env",
    "docs",
    "Examples",
    "Plugins",
    "IHP-Open-PDK-main",
}

EXCLUDE_FILE_PATTERNS: List[str] = [
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.bak",
    "*.tmp",
    "*.log",
    ".gitignore",
    ".DS_Store",
    "Thumbs.db",
    "*.egg-info*",
    "klayout_power_switch_extractor.lym",
]

# Root files required in the distribution
INCLUDED_ROOT_FILES: List[str] = [
    "KLAYOUT_DEV5_CHECK.py", "run_multifinger_pilot.py",
    "KLAYOUT_DEV4_CHECK.py",
    "KLAYOUT_DEV3_CHECK.py", "run_native_validation.py", "run_mos_pilot.py", "requirements/requirements-benchmarks.txt",
    "KLAYOUT_DEV2_CHECK.py",
    "install.py",
    "install.bat",
    "PEoC_Layout_Toolkit.lym",
    "README.md",
    "pyproject.toml",
    "grain.xml",
]

# Key files that MUST exist inside the generated ZIP for verification
# Pinned layouts the co-design workflows read at run time (references / baselines; SHA-256 checked at build time).
WORKFLOW_LAYOUTS = {
    'docs/SA-012/checkpoint3/layouts/A_O50_uniform.gds': '7fff9097fd00fff7008b502796080dffe928b21fce166af8cd9a40ea14e977d2',
    'docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds': 'e202a24fc2c7e881e3320e59a50021e4a791e514ab63a7a4cef6d69767872a1a',
    'docs/SA-013/pilot/layouts/O50_B_REF.gds': 'e202a24fc2c7e881e3320e59a50021e4a791e514ab63a7a4cef6d69767872a1a',
    'docs/SA-013/pilot/layouts/O25_taper_REF.gds': 'b666aebfa576a01cbcf5f9421e747019f1c5bf9da3ea5ccd5e81f8c1feb7f8d2',
}
PYCELL_RUNTIME_FILES = ('libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json',)

REQUIRED_ZIP_ENTRIES: List[str] = [
    "KLAYOUT_RUNTIME_CHECK_v033.py",
    "PORT_UI_AND_CONNECTIVITY_GUIDE.md",
    "klayout_power_switch_extractor/geometry/port_net_probes.py",
    "klayout_power_switch_extractor/ui/port_previews.py",
    "klayout_power_switch_extractor/ui/port_workflow.py",
    "klayout_power_switch_extractor/reporting/passive_report.py",
    "tests/test_port_previews_and_metal_probes.py",
    "install.py",
    "install.bat",
    "PEoC_Layout_Toolkit.lym",
    "README.md",
    "pyproject.toml",
    "grain.xml",
    "peoc_toolkit_app.py",
    "peoc_toolkit_profiles.py",
    "peoc_toolkit_profile_ui.py",
    "peoc_toolkit_xsection_ui.py",
    "peoc_toolkit_xsection.py",
    "peoc_toolkit_resistance_ui.py",
    "peoc_toolkit_device_ui.py",
    "peoc_toolkit_core.py",
    "peoc_gf180_default.json",
    "peoc_profiles/gf180mcu_educational_profile.json",
    "klayout_power_switch_extractor/__init__.py",
    "klayout_power_switch_extractor/plugin.py",
    "klayout_power_switch_extractor/core/models.py",
    "klayout_power_switch_extractor/core/physics.py",
    "klayout_power_switch_extractor/geometry/connectivity.py",
    "klayout_power_switch_extractor/geometry/device_extractor.py",
    "klayout_power_switch_extractor/geometry/layer_discovery.py",
    "klayout_power_switch_extractor/geometry/layout_loader.py",
    "klayout_power_switch_extractor/geometry/mesh.py",
    "klayout_power_switch_extractor/geometry/rasterizer.py",
    "klayout_power_switch_extractor/geometry/tech_generator.py",
    "klayout_power_switch_extractor/profiles/manager.py",
    "klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json",
    "klayout_power_switch_extractor/profiles/data/gf180mcu_reference_v015.json",
    "klayout_power_switch_extractor/profiles/data/gf180mcu_reference_v01.json",
    "klayout_power_switch_extractor/profiles/data/sky130_reference_v01.json",
    "klayout_power_switch_extractor/profiles/data/generic_cmos65_reference_v01.json",
    "klayout_power_switch_extractor/profiles/data/sky130_educational_profile.json",
    "klayout_power_switch_extractor/resistance/pipeline.py",
    "klayout_power_switch_extractor/resistance/sheet.py",
    "klayout_power_switch_extractor/resistance/solvers.py",
    "klayout_power_switch_extractor/resistance/transistor.py",
    "klayout_power_switch_extractor/resistance/benchmark.py",
    "klayout_power_switch_extractor/resistance/em_analyzer.py",
    "klayout_power_switch_extractor/resistance/electro_thermal.py",
    "klayout_power_switch_extractor/resistance/mdm_parser.py",
    "klayout_power_switch_extractor/reporting/__init__.py",
    "klayout_power_switch_extractor/reporting/report_generator.py",
    "klayout_power_switch_extractor/ui/dialogs.py",
    "klayout_power_switch_extractor/ui/menu.py",
]


def get_version(root_dir: Path) -> str:
    """Extract project version from package source or pyproject.toml."""
    init_py = root_dir / "klayout_power_switch_extractor" / "__init__.py"
    if init_py.is_file():
        content = init_py.read_text(encoding="utf-8")
        match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', content)
        if match:
            # Clean version string (e.g., '0.3.0-dev' -> '0.3.0')
            raw_ver = match.group(1)
            clean_ver = raw_ver.lstrip("v")
            return clean_ver

    pyproject = root_dir / "pyproject.toml"
    if pyproject.is_file():
        content = pyproject.read_text(encoding="utf-8")
        match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
        if match:
            raw_ver = match.group(1)
            clean_ver = raw_ver.split(".dev")[0].lstrip("v")
            return clean_ver

    grain = root_dir / "grain.xml"
    if grain.is_file():
        content = grain.read_text(encoding="utf-8")
        match = re.search(r'<version>([^<]+)</version>', content)
        if match:
            return match.group(1).strip().lstrip("v")

    return "0.3.0"


def should_exclude(rel_path: Path) -> bool:
    """Determine whether a relative file path should be excluded."""
    # Check directory parts
    for part in rel_path.parts[:-1]:
        if part in EXCLUDE_DIRS or any(fnmatch.fnmatch(part, pat) for pat in ("*.egg-info*", ".*")):
            return True

    # Check filename patterns
    filename = rel_path.name
    if any(fnmatch.fnmatch(filename, pat) for pat in EXCLUDE_FILE_PATTERNS):
        return True

    return False


def collect_distribution_files(root_dir):
    root_dir=Path(root_dir)
    names=set(INCLUDED_ROOT_FILES+[
        "legacy_migration.ps1","legacy-hashes.json","install_windows.ps1","gestor_peoc.bat","manage_versions.ps1","build_dist.py","KLAYOUT_SMOKE_CHECK.py",
        "docs/ROADMAP.md","docs/CHANGELOG.md","clean_klayout.py","UI_QUICKSTART.md","requirements/requirements-validation.txt","KLAYOUT_GEOMETRY_CHECK.py","KLAYOUT_RUNTIME_CHECK_v033.py","PORT_UI_AND_CONNECTIVITY_GUIDE.md","peoc_gf180_default.json"])
    names.update(p.name for folder in (root_dir,root_dir/"src") for p in folder.glob("peoc_toolkit_*.py"))
    for folder in ("klayout_power_switch_extractor","peoc_profiles","tests","Testing","docs"):
        for p in (root_dir/folder).rglob("*"):
            if p.is_file() and not p.is_relative_to(root_dir/"tests/native") and p.suffix in (".py",".json",".md",".mdm",".csv",".png",".svg",".cir",".log",".raw",".dat",".sp",".out",".lib",".sh",".cmd",".lyrdb") and not any(x.startswith(".") or x=="__pycache__" for x in p.relative_to(root_dir).parts):
                names.add(p.relative_to(root_dir).as_posix())
    for folder in ('tools/backend','tools/validation'):
        for p in (root_dir/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.json','.md') and '__pycache__' not in p.parts:
                names.add(p.relative_to(root_dir).as_posix())
    # Minimal scientific fixtures needed by the shipped integration tests.
    for folder in ("Examples","IHP-Open-PDK-main"):
        for p in (root_dir/folder).rglob("*.gds"):
            names.add(p.relative_to(root_dir).as_posix())
    for folder in ('Examples/constructed_dev3','Examples/constructed_dev5'):
        for p in (root_dir/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.json','.lvsdb','.cir'):
                names.add(p.relative_to(root_dir).as_posix())
    import json,hashlib
    vendor=root_dir/'third_party/ihp_sg13g2'
    metadata=json.loads((vendor/'manifest.json').read_text(encoding='utf8'))
    names.add('third_party/ihp_sg13g2/manifest.json')
    for name,record in metadata['files'].items():
        path=vendor/name
        if not path.resolve().is_relative_to(vendor.resolve()):raise ValueError('Unsafe vendor path')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('Vendor hash mismatch: '+name)
        names.add(path.relative_to(root_dir).as_posix())
    drc=root_dir/'third_party/ihp_sg13g2_drc';drc_metadata=json.loads((drc/'manifest.json').read_text())
    names.add('third_party/ihp_sg13g2_drc/manifest.json')
    for name,record in drc_metadata['files'].items():
        path=(drc/name).resolve()
        if not path.is_relative_to(drc.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('DRC source closure mismatch')
        names.add(path.relative_to(root_dir).as_posix())
    # SA-013 WP6 (and SA-012 co-design): pinned runtime data of the co-design workflows, byte-verified before shipping.
    pyc=root_dir/'third_party/ihp_sg13g2_pycell';pyc_hash=json.loads((pyc/'SOURCES.json').read_text(encoding='utf8'))['files_sha256']
    names.add('third_party/ihp_sg13g2_pycell/SOURCES.json')
    for name in PYCELL_RUNTIME_FILES:            # Apache-2.0 rule values read by multilayer.proposals (no GPL component)
        if hashlib.sha256((pyc/name).read_bytes()).hexdigest()!=pyc_hash[name]:raise ValueError('PCell rule-value hash mismatch: '+name)
        names.add(f'third_party/ihp_sg13g2_pycell/{name}')
    for name,digest in WORKFLOW_LAYOUTS.items():
        if hashlib.sha256((root_dir/name).read_bytes()).hexdigest()!=digest:raise ValueError('Pinned workflow layout changed: '+name)
        names.add(name)
    missing=[n for n in REQUIRED_ZIP_ENTRIES if n not in names]
    if missing: raise ValueError(f"Required source missing: {missing}")
    from project_paths import source_file
    return [(root_dir/n if (root_dir/n).is_file() else source_file(root_dir,n),n) for n in sorted(names)]


def verify_distribution(zip_path):
    import json, hashlib
    with zipfile.ZipFile(zip_path) as z:
        entries=z.namelist(); names=set(entries)
        if len(names)!=len(entries): raise ValueError("Duplicate ZIP paths")
        if z.testzip(): raise ValueError("ZIP CRC failure")
        if [n for n in entries if n.endswith(".lym")]!=["PEoC_Layout_Toolkit.lym"]:
            raise ValueError("Exactly one active launcher required")
        required=set(REQUIRED_ZIP_ENTRIES)|{"install_windows.ps1","release-manifest.json","KLAYOUT_SMOKE_CHECK.py"}
        if not required.issubset(names): raise ValueError(f"Missing required entries: {required-names}")
        manifest=json.loads(z.read("release-manifest.json"))
        if set(manifest["files"])!=names-{"release-manifest.json"}: raise ValueError("Manifest file set mismatch")
        for n,h in manifest["files"].items():
            if Path(n).is_absolute() or ".." in Path(n).parts or ":" in n or "\\" in n: raise ValueError("Unsafe archive path")
            if hashlib.sha256(z.read(n)).hexdigest()!=h: raise ValueError(f"Hash mismatch: {n}")
        total=sum(i.file_size for i in z.infolist())
    return dict(zip_path=Path(zip_path),entry_count=len(names),total_uncompressed_bytes=total,
                archive_size_bytes=Path(zip_path).stat().st_size,verified=True)


def _write_diagnostics(out, target, t_mkdir):
    """Existence of the output folder and its parents, folder listing and elapsed time since the folder was created."""
    import time as _time
    chain=[]
    for p in [out,*list(out.parents)[:4]]:
        try: chain.append(f"{p} exists={p.exists()} is_dir={p.is_dir()}")
        except OSError as e: chain.append(f"{p} stat failed: {e}")
    try: listing=sorted(x.name for x in out.iterdir())[:20] if out.is_dir() else 'n/a'
    except OSError as e: listing=f'listing failed: {e}'
    return (f"target={target}; target_exists={target.exists()}; seconds_since_mkdir={_time.time()-t_mkdir:.1f}; "
            f"folders=[{'; '.join(chain)}]; listing={listing}; pid={os.getpid()}")


def build_distribution(root_dir=None, output_dir=None, version=None, verify=True, verbose=True):
    import hashlib,json
    root=Path(root_dir).resolve() if root_dir else _PROJECT_ROOT
    out=Path(output_dir).resolve() if output_dir else root/"dist"
    ver=version or get_version(root)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+",ver): raise ValueError("Invalid version")
    out.mkdir(parents=True,exist_ok=True)
    import time as _time; t_mkdir=_time.time()
    target=out/f"klayout-power-switch-extractor-v{ver}.zip"
    contents={n:p.read_bytes() for p,n in collect_distribution_files(root)}
    # A flat installable ZIP uses flat Python module paths; projection is idempotent.
    contents["pyproject.toml"]=contents["pyproject.toml"].replace(b'"" = "src"', b'"" = "."')
    manifest={"schema":1,"version":ver,"source_version":get_version(root),
              "files":{n:hashlib.sha256(b).hexdigest() for n,b in sorted(contents.items())}}
    contents["release-manifest.json"]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
    # Fixed timestamp, permissions, sort order and compression; no source mtimes.
    import io
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(contents.items()):
            info=zipfile.ZipInfo(n,(2026,1,1,0,0,0));info.create_system=3
            info.external_attr=0o100644<<16; info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,b,compresslevel=9)
    data=buffer.getvalue()
    if target.exists() and target.read_bytes()!=data:
        raise FileExistsError(f"Refusing to overwrite different release: {target}; choose a new version/output directory")
    if not target.exists():
        try:
            target.write_bytes(data)
        except OSError as exc:  # SA-012 final s.4: diagnose (never suppress) a failed release write
            raise type(exc)(exc.errno, f"{exc.strerror}; release write diagnostics: {_write_diagnostics(out, target, t_mkdir)}",
                            str(target)) from exc
    if verify: verify_distribution(target)
    target.with_suffix(".zip.sha256").write_text(hashlib.sha256(data).hexdigest()+"  "+target.name+"\n",encoding="ascii")
    if verbose: print(f"Verified release: {target}")
    return target


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for distribution builder."""
    parser = argparse.ArgumentParser(
        description="Package clean distribution zip for klayout-power-switch-extractor.",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        dest="output_dir",
        default=None,
        help="Target directory for output zip file (default: dist/).",
    )
    parser.add_argument(
        "--version",
        dest="version",
        default=None,
        help="Override version string in output archive filename.",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip post-build archive verification check.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress informational output.",
    )

    args = parser.parse_args(argv)
    verbose = not args.quiet

    try:
        build_distribution(
            output_dir=args.output_dir,
            version=args.version,
            verify=not args.no_verify,
            verbose=verbose,
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] Build failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
