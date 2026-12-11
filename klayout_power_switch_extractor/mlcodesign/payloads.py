"""Archived SA-013 pilot records as read-only ranking rows (no solve). Every row carries its source record path, the code
fingerprint, the mesh and the GDS SHA-256 it was solved on; failed attempts are kept with their status. Segmentation-study
records (different finger segmentation) are a separate study and are not loaded into the rankings."""
from __future__ import annotations

import json

from ..codesign.family import ROOT

PILOT = 'docs/SA-013/pilot'
PHASES = ('baseline', 'coarse', 'fine')


def point_row(name, org, recipe, contract, p, h_um, gds_sha256, source, fingerprint, verification=None):
    em = p.get('em') or {}
    return dict(name=name, organisation=org, recipe=recipe, contract=contract, source=source, I_a=round(p.get('I_target_a') or 0, 6),
                h_um=h_um, status=p.get('eval_status') or p.get('status'), R_ohm=p.get('R_DS_on_ohm'), R_ideal_ohm=p.get('R_ideal_ohm'),
                R_excess_ohm=p.get('R_excess_ohm'), kcl=p.get('kcl_max_relative'), power_balance=p.get('power_balance_relative'),
                setpoint=p.get('setpoint_relative_error'),
                losses=dict(metal_by_layer_w=p.get('P_metal_by_layer_w'), vias_w=p.get('P_vias_w'), devices_w=p.get('P_devices_w'),
                            total_w=p.get('P_DS_w') or p.get('P_all_terminals_w')),
                em=dict(status=em.get('status'), max_utilisation=em.get('max_utilisation'), counts=em.get('counts'),
                        coverage=em.get('coverage'), unknown=em.get('unknown'), by_layer=em.get('max_utilisation_by_layer')),
                gds_sha256=gds_sha256, code_fingerprint=fingerprint, verification=verification)


def archived():
    """-> dict(records=[ranking rows], attempts=[every record file with its status], schema)."""
    from .verification import registry, status_of
    reg = registry()
    rows, attempts = [], []
    for ph in PHASES:
        for f in sorted((ROOT / PILOT / 'records' / ph).glob('*.json')):
            d = json.loads(f.read_text(encoding='utf8'))
            rel = str(f.relative_to(ROOT)).replace('\\', '/')
            org, tag = d['organisation'], d['candidate']
            fp = (d.get('fingerprints') or {}).get('code')
            attempts.append(dict(name=f'{org}:{tag}', phase=ph, status=d.get('status'), h_um=d['settings']['h_um'], source=rel,
                                 error=d.get('error'), failure_stage=d.get('failure_stage')))
            for p in d.get('points') or []:
                p = dict(p, eval_status=p.get('status'))
                rows.append(point_row(f'{org}:{tag}', org, tag, d.get('contract') or 'reference', p, d['settings']['h_um'], d.get('gds_sha256'),
                                      f'ARCHIVED (SA-013 pilot {ph}: {rel})', fp, status_of(d.get('gds_sha256'), reg)))
    return dict(schema='peoc.sa013.mlcodesign_archived/1', records=rows, attempts=attempts)


def session_rows(results, candidates):
    out = []
    for name, r in (results or {}).items():
        c = (candidates or {}).get(name) or {}
        for p in r.get('points') or []:
            fp = ((p.get('provenance') or {}).get('fingerprints') or {}).get('code')
            out.append(point_row(name, c.get('organisation'), c.get('recipe'), c.get('contract'), p, p.get('mesh_h_um'), p.get('gds_sha256'),
                                 'SESSION (evaluated in this session)', fp, r.get('verification')))
    return out
