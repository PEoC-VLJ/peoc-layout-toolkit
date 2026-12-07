"""SA-012 final s.4: a failed distribution ZIP write is reported with diagnostics (output-folder existence chain, listing,
time since the folder was created) and keeps its exception type; nothing is suppressed or retried. The historical failure
mode (output folder gone between creation and write) is simulated here by removing the folder just before the write."""
from __future__ import annotations

import pathlib
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/packaging'))
from build_dist import build_distribution  # noqa: E402


def test_vanished_output_folder_is_diagnosed_not_suppressed(tmp_path, monkeypatch):
    real = pathlib.Path.write_bytes
    calls = []

    def write_bytes(self, data):
        if self.suffix == '.zip':
            calls.append(self)
            shutil.rmtree(self.parent)              # simulate the folder disappearing before the write
        return real(self, data)
    monkeypatch.setattr(pathlib.Path, 'write_bytes', write_bytes)
    out = tmp_path / 'two'
    with pytest.raises(FileNotFoundError) as ei:
        build_distribution(output_dir=out, verbose=False)
    msg = str(ei.value)
    assert len(calls) == 1                           # exactly one attempt: no retry
    assert 'release write diagnostics' in msg and 'seconds_since_mkdir=' in msg
    assert f'{out.resolve()} exists=False' in msg and f'{tmp_path.resolve()} exists=True' in msg
    assert isinstance(ei.value.__cause__, FileNotFoundError)
    assert not out.exists()
