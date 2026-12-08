"""DRC/LVS verification registry: a geometry is VERIFIED only if a pinned scoped DRC/LVS bundle on exactly these GDS bytes
(SHA-256) is on record with device/routing DRC clean and LVS match. Nothing is inferred from similar geometry."""
from __future__ import annotations

import json
from pathlib import Path

from .family import ROOT

EVIDENCE_DIRS = ('docs/SA-012/checkpoint2', 'docs/SA-012/checkpoint3', 'docs/SA-012/corrective')
BASELINES = dict(
    A=dict(label='A: O50 uniform (historical layout, exact)', gds='docs/SA-012/checkpoint3/layouts/A_O50_uniform.gds',
           sha256='7fff9097fd00', organisation='O50'),
    B=dict(label='B: O50 historical Method C Metal3 geometry (strongest incumbent, exact)',
           gds='docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds', sha256='e202a24fc2c7', organisation='O50'))


def registry():
    """-> {gds_sha256: dict(evidence, drc_clean, lvs_match, cell, devices)} for every bundle record on file."""
    out = {}
    for d in EVIDENCE_DIRS:
        for f in sorted((ROOT / d).glob('drc_lvs_*.json')):
            try:
                r = json.loads(f.read_text(encoding='utf8'))
            except (OSError, ValueError):
                continue
            h = r.get('gds_sha256') or (r.get('drc') or {}).get('gds_sha256')
            if not h:
                continue
            out[h] = dict(evidence=str(f.relative_to(ROOT)).replace('\\', '/'), drc_clean=bool((r.get('drc') or {}).get('clean_device_and_routing')),
                          lvs_match=bool((r.get('lvs') or {}).get('match')), cell=r.get('cell'), devices=r.get('extracted_devices'))
    return out


def status_of(gds_sha256, reg=None):
    reg = registry() if reg is None else reg
    r = reg.get(gds_sha256)
    if r is None:
        return dict(status='NOT_VERIFIED', reason='no pinned DRC/LVS bundle on record for these exact GDS bytes')
    if r['drc_clean'] and r['lvs_match']:
        return dict(status='VERIFIED', evidence=r['evidence'], devices=r['devices'])
    return dict(status='FAILED', evidence=r['evidence'], reason=f"DRC clean {r['drc_clean']}, LVS match {r['lvs_match']}")


def baseline_path(key):
    b = BASELINES[key]
    p = ROOT / b['gds']
    from .family import sha256
    h = sha256(p) if p.is_file() else None
    return p, h, bool(h and h.startswith(b['sha256']))
