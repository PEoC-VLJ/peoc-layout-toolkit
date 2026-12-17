"""Geometry description of a layout for the topology-aware EM scope.

Source layouts (separate pad / header / stripe shapes) are recognised directly. A generated
candidate stores each net's Metal3 as merged polygons; its description is rebuilt from the
provenance sidecar (<gds>.json: source GDS + drawn design), regenerated, and accepted only if
the regenerated Metal3 equals the file's Metal3 exactly (geometry hash) and the source file
is unchanged."""
from __future__ import annotations
import json
from pathlib import Path

import klayout.db as db

from . import geometry as G
from . import em_scope


ROOT = Path(__file__).resolve().parents[2]


def _inside(c):
    """True if c resolves to a file inside this repository (no escape through '..' or links)."""
    try:
        r = c.resolve()
    except OSError:
        return False
    return r.is_file() and (r == ROOT or ROOT in r.parents)


def _source_path(recorded):
    """Recorded source path -> file to open. Records written in an earlier clone hold an absolute path that may no
    longer exist (the repository moved). Then the longest trailing part of that path (at least folder + file name)
    that is a file inside this repository is used; parts with '.' or '..' are never used and a candidate outside
    the repository is refused. Identity is never assumed from the name: load() still requires the recorded SHA-256
    (fail closed). A source that cannot be found is returned unchanged, so opening it fails."""
    src = Path(str(recorded).replace('\\', '/'))
    if not src.is_absolute():
        c = ROOT / src
        if not _inside(c):
            raise G.UnsupportedLayout(f'recorded source {recorded!r} is not a file inside the repository')
        return c
    if src.is_file():
        return src                      # the recorded file itself (behaviour before the repository move)
    parts = src.parts[1:]
    for i in range(len(parts) - 1):    # at least a folder and the file name: a bare name is never matched
        tail = parts[i:]
        if any(t in ('.', '..') for t in tail):
            continue
        c = ROOT.joinpath(*tail)
        if _inside(c):
            return c
    return src


def load(gds):
    """-> (source_struct, candidate or None, description)."""
    gds = Path(gds)
    try:
        s = G.recognise(gds)
        return s, None, em_scope.describe(s)
    except G.UnsupportedLayout as first:
        side = gds.with_suffix('.json')
        if not side.is_file():
            raise
        rec = json.loads(side.read_text(encoding='utf8'))
        src = _source_path(rec['source_gds'])
        s = G.recognise(src)
        if s.gds_sha256 != rec['source_sha256']:
            raise G.UnsupportedLayout('source layout changed since the candidate was generated')
        d = rec['candidate']['design']
        groups = tuple(sorted({g for v in d['e'].values() for g in v}, key=('near', 'mid', 'far').index)) if d['e'] else ()
        fam = G.Family(stations=len(d['h']['S']), groups=groups)
        cand = G.generate(s, fam, G.Design({k: tuple(v) for k, v in d['h'].items()}, {k: dict(v) for k, v in d['e'].items()}, d.get('label', '')))
        ly = db.Layout(); ly.read(str(gds))
        h = G.region_hash(G._region(ly, ly.top_cell(), G.M3).merged())
        if cand.status != 'GENERATED' or h != cand.geometry_hash:
            raise G.UnsupportedLayout(f'candidate Metal3 does not match its provenance ({first})')
        return s, cand, em_scope.describe(s, cand)
