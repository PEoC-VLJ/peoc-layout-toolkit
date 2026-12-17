"""Provenance records written in an earlier clone held absolute source paths that no longer exist (OneDrive
retirement). load() must find the source inside this repository and still require the recorded SHA-256.
The shipped records were corrected to repository-relative paths (rc7 final decision s.2); the stale-path fallback is
tested on temporary copies with a synthetic stale absolute path."""
import json
import shutil
from pathlib import Path

import pytest

from klayout_power_switch_extractor.optimisation import geometry as G, provenance as P

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'Examples' / 'sa006_results'


def _record():
    return sorted(RES.glob('PS_NG50_*.json'))[0]


def _stale_copy(tmp_path):
    """Copy of a candidate whose record holds a stale absolute path of a former clone (synthetic, no real machine)."""
    f = _record()
    rec = json.loads(f.read_text(encoding='utf8'))
    rec['source_gds'] = 'Z:\\old-clone\\project\\' + rec['source_gds'].replace('/', '\\')
    shutil.copyfile(f.with_suffix('.gds'), tmp_path / 'c.gds')
    (tmp_path / 'c.json').write_text(json.dumps(rec), encoding='utf8')
    return tmp_path / 'c.json', rec


def test_stale_absolute_source_path_resolves_inside_repository(tmp_path):
    side, rec = _stale_copy(tmp_path)
    assert Path(rec['source_gds']).is_absolute() and not Path(rec['source_gds']).exists()
    s, cand, _ = P.load(side.with_suffix('.gds'))
    assert cand is not None and cand.status == 'GENERATED'
    assert ROOT in P._source_path(rec['source_gds']).parents


def test_shipped_records_are_repository_relative_and_load():
    """rc7 s.2: every sa006 record names its source by a contained relative path; the identity check still applies."""
    files = sorted(RES.glob('*.json'))
    assert len(files) == 10
    for f in files:
        rec = json.loads(f.read_text(encoding='utf8'))
        src = rec['source_gds']
        assert not Path(src).is_absolute() and '\\' not in src and '..' not in Path(src).parts, (f.name, src)
        r = P._source_path(src)
        assert ROOT in r.resolve().parents and G.recognise(r).gds_sha256 == rec['source_sha256'], f.name
        s, cand, _ = P.load(f.with_suffix('.gds'))
        assert cand is not None and cand.status == 'GENERATED' and cand.geometry_hash == rec['geometry_hash'], f.name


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


def test_fallback_never_escapes_the_repository():
    # a stale path on a missing drive whose trailing parts climb out of the repository (path traversal)
    for rec in ('Z:/../../Windows/win.ini', 'Z:/x/Examples/../../pyproject.toml'):
        r = P._source_path(rec)
        assert not (r.is_file() and ROOT not in r.resolve().parents), rec
    with pytest.raises(G.UnsupportedLayout, match='not a file inside the repository'):
        P._source_path('../../Windows/win.ini')
    assert P._source_path('Z:/x/Examples/../../pyproject.toml') == Path('Z:/x/Examples/../../pyproject.toml')


def test_bare_file_name_is_never_matched():
    assert P._source_path('Z:/elsewhere/pyproject.toml') == Path('Z:/elsewhere/pyproject.toml')


def test_missing_source_is_refused(tmp_path):
    f = _record()
    rec = json.loads(f.read_text(encoding='utf8'))
    rec['source_gds'] = 'Z:/gone/Examples/sa005_benchmarks/NO_SUCH_LAYOUT.gds'
    shutil.copyfile(f.with_suffix('.gds'), tmp_path / 'c.gds')
    (tmp_path / 'c.json').write_text(json.dumps(rec), encoding='utf8')
    with pytest.raises(RuntimeError, match='Unable to open'):
        P.load(tmp_path / 'c.gds')


def test_historical_records_unchanged_by_loading():
    import hashlib
    files = sorted(RES.glob('*.json')) + sorted(RES.glob('*.gds'))
    before = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    P.load(_record().with_suffix('.gds'))
    assert before == {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
