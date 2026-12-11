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


def _source_path(recorded):
    """Recorded source path -> existing file. Records written in an earlier clone hold an absolute path that may no
    longer exist (the repository moved); then the longest trailing part that exists inside this repository is used.
    Identity is not assumed from the name: load() still requires the recorded SHA-256 (fail closed)."""
    src = Path(str(recorded).replace('\\', '/'))
    if not src.is_absolute():
        return ROOT / src
    if src.is_file():
        return src
    parts = src.parts[1:]
    for i in range(len(parts)):
        c = ROOT.joinpath(*parts[i:])
        if c.is_file():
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
