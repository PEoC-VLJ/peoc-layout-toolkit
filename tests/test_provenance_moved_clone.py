"""Provenance records written in an earlier clone hold absolute source paths that no longer exist (OneDrive
retirement). load() must find the source inside this repository and still require the recorded SHA-256."""
import json
import shutil
from pathlib import Path

import pytest

from klayout_power_switch_extractor.optimisation import geometry as G, provenance as P

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'Examples' / 'sa006_results'


def _record():
    for f in sorted(RES.glob('*.json')):
        rec = json.loads(f.read_text(encoding='utf8'))
        if Path(rec['source_gds']).is_absolute() and not Path(rec['source_gds']).exists():
            return f
    pytest.skip('no record with a stale absolute source path')


def test_stale_absolute_source_path_resolves_inside_repository():
    f = _record()
    s, cand, _ = P.load(f.with_suffix('.gds'))
    assert cand is not None and cand.status == 'GENERATED'
    assert ROOT in P._source_path(json.loads(f.read_text(encoding='utf8'))['source_gds']).parents


def test_source_identity_still_required(tmp_path):
    f = _record()
    rec = json.loads(f.read_text(encoding='utf8'))
    rec['source_sha256'] = '0' * 64
    shutil.copyfile(f.with_suffix('.gds'), tmp_path / 'c.gds')
    (tmp_path / 'c.json').write_text(json.dumps(rec), encoding='utf8')
    with pytest.raises(G.UnsupportedLayout, match='source layout changed'):
        P.load(tmp_path / 'c.gds')


def test_missing_source_is_not_invented():
    assert P._source_path('C:/nowhere/at/all/x.gds') == Path('C:/nowhere/at/all/x.gds')
