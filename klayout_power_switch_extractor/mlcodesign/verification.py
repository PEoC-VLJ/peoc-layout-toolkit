"""DRC/LVS verification registry of the Multilayer & Via co-design workflow.

A geometry is VERIFIED only if a pinned scoped DRC/LVS bundle on exactly these GDS bytes (SHA-256) is on record with
device/routing DRC clean and LVS match: the SA-012 bundles (references) and the SA-013 pilot bundles (finalists). A newly
generated candidate inherits that evidence only when its bytes are identical; otherwise it keeps its actual status
(NOT_VERIFIED: construction-level rule check only). Nothing is inferred from similar geometry."""
from __future__ import annotations

import json

from ..codesign.family import ROOT
from ..codesign.verification import registry as sa012_registry

SA013_DIR = 'docs/SA-013/pilot/drc_lvs'


def registry():
    out = dict(sa012_registry())
    for f in sorted((ROOT / SA013_DIR).glob('*.json')):
        try:
            r = json.loads(f.read_text(encoding='utf8'))
        except (OSError, ValueError):
            continue
        h = r.get('gds_sha256') or (r.get('drc') or {}).get('gds_sha256')
        if not h:
            continue
        lvs = r.get('lvs') or {}
        out[h] = dict(evidence=str(f.relative_to(ROOT)).replace('\\', '/'), drc_clean=bool((r.get('drc') or {}).get('clean_device_and_routing')),
                      lvs_match=bool(lvs.get('match')) and lvs.get('gds_sha256', h) == h, cell=r.get('cell'),
                      devices=r.get('extracted_devices'), classification=r.get('classification'))
    return out


def status_of(gds_sha256, reg=None):
    reg = registry() if reg is None else reg
    r = reg.get(gds_sha256)
    if r is None:
        return dict(status='NOT_VERIFIED', reason='no pinned DRC/LVS bundle on record for these exact GDS bytes '
                                                  '(construction-level rule check only; run the pinned DRC/LVS decks on the export)')
    if r['drc_clean'] and r['lvs_match']:
        return dict(status='VERIFIED', evidence=r['evidence'], devices=r.get('devices'))
    return dict(status='FAILED', evidence=r['evidence'], reason=f"DRC clean {r['drc_clean']}, LVS match {r['lvs_match']}")
