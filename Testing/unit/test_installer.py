"""Unit tests for automated installer (install.py) and packager (build_dist.py)."""

from __future__ import annotations

import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

from install import (
    resolve_klayout_dir,
    check_dependencies,
    install,
    uninstall,
    purge_duplicate_macros,
    main as install_main,
)
from build_dist import (
    get_version,
    collect_distribution_files,
    build_distribution,
    verify_distribution,
    main as build_dist_main,
)


def test_resolve_klayout_dir_custom(tmp_path: Path):
    """Test custom directory override via parameter."""
    custom = tmp_path / "my_custom_klayout"
    resolved = resolve_klayout_dir(custom)
    assert resolved == custom.resolve()


def test_resolve_klayout_dir_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Test environment variable overrides (KLAYOUT_HOME and KLAYOUT_PATH)."""
    env_home = tmp_path / "env_home_klayout"
    monkeypatch.setenv("KLAYOUT_HOME", str(env_home))
    assert resolve_klayout_dir() == env_home.resolve()

    monkeypatch.delenv("KLAYOUT_HOME", raising=False)
    env_path = tmp_path / "env_path_klayout"
    monkeypatch.setenv("KLAYOUT_PATH", f"{env_path}{os.pathsep}{tmp_path / 'secondary'}")
    assert resolve_klayout_dir() == env_path.resolve()


def test_resolve_klayout_dir_default(monkeypatch: pytest.MonkeyPatch):
    """Test default path resolution when no env vars are set."""
    monkeypatch.delenv("KLAYOUT_HOME", raising=False)
    monkeypatch.delenv("KLAYOUT_PATH", raising=False)
    resolved = resolve_klayout_dir()
    assert isinstance(resolved, Path)
    if sys.platform == "win32":
        assert "KLayout" in resolved.name or "KLayout" in str(resolved)
    else:
        assert resolved == (Path.home() / ".klayout").resolve()


def test_check_dependencies():
    """Verify check_dependencies returns expected structure and detects Python."""
    deps = check_dependencies()
    assert "python" in deps
    assert "numpy" in deps
    assert "klayout" in deps

    assert deps["python"]["ok"] is True
    assert (sys.version_info.major, sys.version_info.minor) >= (3, 10)


def test_install_dry_run(tmp_path: Path):
    """Verify dry-run mode makes no filesystem modifications."""
    dest = tmp_path / "klayout_target"
    ret = install(dest_dir=dest, dry_run=True, verbose=False)
    assert ret == 0
    assert not dest.exists()


def test_install_copy_workflow(tmp_path: Path):
    """Verify full copy installation into target directory with official PEoC macro."""
    dest = tmp_path / "klayout_target"
    ret = install(dest_dir=dest, dry_run=False, verbose=False)
    assert ret == 0

    target_macro = dest / "pymacros" / "PEoC_Layout_Toolkit.lym"
    legacy_macro = dest / "pymacros" / "klayout_power_switch_extractor.lym"
    target_pkg = dest / "python" / "klayout_power_switch_extractor"

    assert target_macro.is_file()
    assert not legacy_macro.exists()
    assert target_pkg.is_dir()
    assert (target_pkg / "__init__.py").is_file()
    assert (target_pkg / "plugin.py").is_file()

    ihp_profile = target_pkg / "profiles" / "data" / "ihp_sg13g2_reference_v0204.json"
    assert ihp_profile.is_file()
    with open(ihp_profile, "r", encoding="utf-8") as f:
        data = json.load(f)
        assert "SG13G2" in data.get("technology", "")

    # Verify idempotency / update overwrite
    ret2 = install(dest_dir=dest, dry_run=False, verbose=False)
    assert ret2 == 0
    assert target_macro.is_file()
    assert (target_pkg / "__init__.py").is_file()


def test_install_symlink_or_fallback(tmp_path: Path):
    """Verify symlink mode succeeds (creating links or gracefully falling back to copy)."""
    dest = tmp_path / "klayout_symlink_target"
    ret = install(dest_dir=dest, symlink=True, dry_run=False, verbose=False)
    assert ret == 0

    target_macro = dest / "pymacros" / "PEoC_Layout_Toolkit.lym"
    target_pkg = dest / "python" / "klayout_power_switch_extractor"

    assert target_macro.exists()
    assert target_pkg.exists()
    assert (target_pkg / "__init__.py").is_file()


def test_uninstall_workflow(tmp_path: Path):
    """Verify uninstall removes installed components."""
    dest = tmp_path / "klayout_uninstall_target"
    # First install
    assert install(dest_dir=dest, verbose=False) == 0

    target_macro = dest / "pymacros" / "PEoC_Layout_Toolkit.lym"
    target_pkg = dest / "python" / "klayout_power_switch_extractor"
    assert target_macro.exists()
    assert target_pkg.exists()

    # Dry-run uninstall should not remove files
    assert uninstall(dest_dir=dest, dry_run=True, verbose=False) == 0
    assert target_macro.exists()
    assert target_pkg.exists()

    # Real uninstall
    assert uninstall(dest_dir=dest, dry_run=False, verbose=False) == 0
    assert not target_macro.exists()
    assert not (target_pkg / "__init__.py").exists()
    assert not (dest / "python" / "peoc_toolkit_app.py").exists()


def test_purge_duplicate_macros(tmp_path: Path):
    """Verify purge_duplicate_macros purges obsolete macros and duplicate klayout_power_switch_extractor.lym while strictly preserving official Toolkit and AutoStack."""
    dest = tmp_path / "klayout_purge_test"
    pymacros = dest / "pymacros"
    pymacros.mkdir(parents=True, exist_ok=True)

    official = pymacros / "PEoC_Layout_Toolkit.lym"
    official.write_text("<klayout-macro><description>PEoC Layout Toolkit...</description></klayout-macro>", encoding="utf-8")

    duplicate_switch = pymacros / "klayout_power_switch_extractor.lym"
    duplicate_switch.write_text("<klayout-macro><description>Power Switch RON Extractor...</description></klayout-macro>", encoding="utf-8")

    autostack = pymacros / "KLayout_Generate_AutoStack.py.lym"
    autostack.write_text("<klayout-macro><description>AutoStack 2.5D</description></klayout-macro>", encoding="utf-8")

    old_test = pymacros / "test_power_switch_macro.lym"
    old_test.write_text("<klayout-macro><description>Power Switch Test</description></klayout-macro>", encoding="utf-8")

    toolkit_bak = pymacros / "PEoC_Layout_Toolkit.lym.bak"
    toolkit_bak.write_text("<klayout-macro>old backup</klayout-macro>", encoding="utf-8")

    # Dry run should identify 3 files (duplicate_switch, old_test, toolkit_bak) but delete none
    purged_dry = purge_duplicate_macros(dest_dir=dest, dry_run=True, verbose=False)
    assert len(purged_dry) == 1
    assert duplicate_switch.exists()
    assert old_test.exists()
    assert toolkit_bak.exists()

    # Real purge
    purged_real = purge_duplicate_macros(dest_dir=dest, dry_run=False, verbose=False)
    assert len(purged_real) == 1
    assert official.exists()
    assert autostack.exists()
    assert not duplicate_switch.exists()
    assert old_test.exists()  # Unowned macros are never claimed by name
    assert toolkit_bak.exists()  # Existing backups remain untouched



def test_cli_main_dry_run_and_check_deps(tmp_path: Path):
    """Verify install CLI entry points for --check-deps and --dry-run."""
    assert install_main(["--check-deps", "--quiet"]) == 0
    assert install_main(["--dest", str(tmp_path), "--dry-run", "--quiet"]) == 0


def test_build_dist_packaging(tmp_path: Path):
    """Verify build_dist generates and verifies a clean zip archive."""
    dist_dir = tmp_path / "dist_out"
    zip_path = build_distribution(output_dir=dist_dir, version="0.3.0.test", verbose=False)

    assert zip_path.is_file()
    assert zip_path.name == "klayout-power-switch-extractor-v0.3.0.test.zip"

    report = verify_distribution(zip_path)
    assert report["verified"] is True
    assert report["entry_count"] > 25

    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()
        assert "install.py" in namelist
        assert "install.bat" in namelist
        assert "PEoC_Layout_Toolkit.lym" in namelist
        assert "klayout_power_switch_extractor.lym" not in namelist
        assert "peoc_toolkit_app.py" in namelist
        assert "peoc_toolkit_xsection_ui.py" in namelist
        assert "peoc_toolkit_qtcompat.py" in namelist
        assert "peoc_toolkit_tools_ui.py" in namelist
        assert "peoc_toolkit_device_ui.py" in namelist
        assert "peoc_toolkit_resistance_ui.py" in namelist
        assert "peoc_toolkit_3d.py" in namelist
        assert "peoc_toolkit_profile_ui.py" in namelist
        assert "klayout_power_switch_extractor/__init__.py" in namelist
        assert "klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json" in namelist

        # Exactly one .lym macro in the entire archive
        lym_files = [n for n in namelist if n.endswith(".lym")]
        assert lym_files == ["PEoC_Layout_Toolkit.lym"], f"Expected single macro, got: {lym_files}"

        for name in namelist:
            assert "__pycache__" not in name
            assert not name.endswith(".pyc")
        assert "Testing/PEoC_IHP_S542_RON_Benchmark/sample_excerpt.mdm" in namelist
        assert "release-manifest.json" in namelist


def test_build_dist_cli(tmp_path: Path):
    """Verify build_dist CLI execution."""
    dist_dir = tmp_path / "cli_dist"
    ret = build_dist_main(["--output-dir", str(dist_dir), "--version", "0.3.0.cli", "--quiet"])
    assert ret == 0
    assert (dist_dir / "klayout-power-switch-extractor-v0.3.0.cli.zip").is_file()
