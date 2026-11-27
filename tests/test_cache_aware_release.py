"""Verified deployment tolerates recognized test caches, not undeclared payload."""

from project_paths import source_file
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile
import pytest
from build_dist import build_distribution
from klayout_power_switch_extractor.deployment import validate_release, deploy
from klayout_power_switch_extractor.release_artifacts import is_ephemeral

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def release(tmp_path_factory):
    folder = tmp_path_factory.mktemp('cache-release')
    archive = build_distribution(output_dir=folder/'dist', verbose=False)
    source = folder/'source'
    with zipfile.ZipFile(archive) as z:
        z.extractall(source)
    return source


def test_install_before_and_after_normal_pytest_cache_generation(release, tmp_path):
    validate_release(release)
    deploy(release, tmp_path/'clean', verify_release=True)
    env = dict(os.environ)
    env.pop('PYTHONDONTWRITEBYTECODE', None)
    result = subprocess.run([sys.executable, '-m', 'pytest', 'tests/test_distribution_audit.py',
                             '-k', 'close_callback_handles_qt_clicked_bool', '-q'],
                            cwd=release, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (release/'.pytest_cache').is_dir()
    assert list(release.rglob('*.pyc'))
    validate_release(release)
    deploy(release, tmp_path/'cached', verify_release=True)
    deploy(release, tmp_path/'cached', verify_release=True)
    assert not list((tmp_path/'cached/python').rglob('*.pyc'))
    rebuilt = build_distribution(root_dir=release, output_dir=tmp_path/'rebuilt', verbose=False)
    initial = next((release.parent/'dist').glob('*.zip'))
    assert rebuilt.read_bytes() == initial.read_bytes()


@pytest.mark.parametrize('name', [
    '.pytest_cache/v/cache/nodeids', '.pytest_cache/CACHEDIR.TAG', '.coverage',
    '.coverage.host.1234.abcxyz', '.DS_Store', 'klayout_power_switch_extractor/__pycache__/x.cpython-313.pyc',
    '.ruff_cache/0.1/12345', '.mypy_cache/3.13/module.data.json', '.tox/test/log/1.log',
])
def test_known_metadata_allowed_without_deployment(release, tmp_path, name):
    path = release/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('runtime metadata')
    assert is_ephemeral(name)
    validate_release(release)
    result = deploy(release, tmp_path/'target', dry_run=True, verify_release=True)
    assert all('.mypy_cache' not in item and '__pycache__' not in item for item in result['install'])


@pytest.mark.parametrize('name', [
    'injected.py', 'klayout_power_switch_extractor/injected.json', '.pytest_cache/evil.py',
    'klayout_power_switch_extractor/__pycache__/evil.py', '.mypy_cache/evil.py',
    '.pytest_cache/v/cache/unknown', '.coverage.host.1234.py', '.tox/lib/evil.py',
    'nested/release-manifest.json',
])
def test_unexpected_payload_rejected_even_inside_cache_names(release, name):
    path = release/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('unexpected payload')
    try:
        with pytest.raises(ValueError, match='file set mismatch'):
            validate_release(release)
    finally:
        path.unlink()  # A single test-owned file only, never historical material.


def test_declared_hash_is_enforced_even_for_cache_named_file(tmp_path):
    source = tmp_path/'source';cache = source/'.pytest_cache/README.md'
    cache.parent.mkdir(parents=True)
    cache.write_text('declared content')
    manifest = {'files': {'.pytest_cache/README.md': hashlib.sha256(cache.read_bytes()).hexdigest()}}
    (source/'release-manifest.json').write_text(json.dumps(manifest))
    validate_release(source)
    cache.write_text('tampered')
    with pytest.raises(ValueError, match='hash mismatch'):
        validate_release(source)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows PowerShell integration')
def test_powershell_cached_release_and_python_policy_parity(release, tmp_path):
    def run(*args):
        return subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
            str(source_file(ROOT,'install_windows.ps1')), '-Source', str(release), '-Destination', str(tmp_path/'windows'), *args],
            text=True, capture_output=True)
    good = run('-DryRun')
    assert good.returncode == 0, good.stdout + good.stderr
    installed = run()
    assert installed.returncode == 0, installed.stdout + installed.stderr
    injected = release/'.pytest_cache/evil.py'
    injected.write_text('unowned source')
    try:
        bad = run('-DryRun')
        assert bad.returncode != 0 and 'mismatch' in bad.stderr
    finally:
        injected.unlink()
    original = release/'peoc_toolkit_core.py'
    before = original.read_bytes()
    original.write_bytes(before+b'\n# tampered\n')
    try:
        bad = run('-DryRun')
        assert bad.returncode != 0 and 'hash mismatch' in bad.stderr
    finally:
        original.write_bytes(before)
