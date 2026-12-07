"""Accepted SA-012 result payloads for presentation, reuse and lifecycle tests (no solve).

Built only from committed evidence: docs/SA-012/pilot/{init,fine,emfine}.json (A, B and the original total-area study)
and docs/SA-012/corrective/{coarse,fine,low}.json (per-net matched designs). Every record keeps its geometry hash, GDS
SHA-256 (where recorded), settings and family label; families are never mixed."""
from __future__ import annotations

import json

from .family import ROOT
from .verification import registry, status_of

PILOT = ROOT / 'docs/SA-012/pilot'
CORR = ROOT / 'docs/SA-012/corrective'
I_REF, I_LOW = 0.030, 0.00375


def _load(p):
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else {}


def _pt(rec, k=0):
    try:
        p = rec['points'][k]
        return p if p.get('status') == 'OK' else None
    except (KeyError, IndexError, TypeError):
        return None


def _em(p):
    return (p or {}).get('em') or {}


def _row(name, family, org, coarse=None, fine=None, low=None, validation=None, geometry_hash=None, note=None, low_coarse=None):
    pc, pf, pl = coarse, fine, low or low_coarse
    return dict(name=name, family=family, organisation=org, geometry_hash=geometry_hash, status='OK' if pf or pc else 'MISSING',
                R_ohm=(pf or pc or {}).get('R_DS_on_ohm'), mesh_h_um=0.075 if pf else (0.15 if pc else None),
                R_coarse=(pc or {}).get('R_DS_on_ohm'), R_fine=(pf or {}).get('R_DS_on_ohm'),
                R_ideal_ohm=(pf or pc or {}).get('R_ideal_ohm'), R_excess_ohm=(pf or pc or {}).get('R_excess_ohm'),
                R_equivalent_ohm=(pf or pc or {}).get('R_equivalent_ohm'),
                em_status=_em(pl).get('status'), em_max_utilisation=_em(pl).get('max_utilisation'),
                em_status_30mA=_em(pf or pc).get('status'), em_basis='fine 3.75 mA' if low else ('coarse 3.75 mA' if low_coarse else None),
                numerics={k: (pf or pc or {}).get(k) for k in ('setpoint_relative_error', 'kcl_max_relative', 'power_balance_relative')},
                validation=validation, note=note)


def accepted():
    init, fine, emf = _load(PILOT / 'init.json'), _load(PILOT / 'fine.json'), _load(PILOT / 'emfine.json')
    cc, cf, cl = _load(CORR / 'coarse.json'), _load(CORR / 'fine.json'), _load(CORR / 'low.json')
    bund = _load(CORR / 'bundles.json').get('rows', {})
    reg = registry()
    man = _load(ROOT / 'docs/SA-012/checkpoint3/layouts/manifest.json')
    fin = lambda lab: status_of((man.get(lab) or {}).get('sha256'), reg) if man.get(lab) else dict(status='NOT_VERIFIED')
    rows = []
    vA = status_of(reg and next((h for h in reg if h.startswith('7fff9097fd00')), ''), reg)
    vB = status_of(reg and next((h for h in reg if h.startswith('e202a24fc2c7')), ''), reg)
    for fam in ('per_net_matched', 'total_area_original'):
        for lab, key, v in (('A_O50_uniform', 'O50', vA), ('B_O50_hist_methodC_best', 'O50', vB)):
            r = init.get('rows', {}).get(lab, {})
            rows.append(_row(lab, fam, key, _pt(r.get('record'), 0), _pt((fine.get('rows', {}).get(lab) or {}).get('record')),
                             _pt((emf.get('rows', {}).get(lab) or {}).get('record')), v, r.get('geometry_hash'),
                             note='exact historical incumbent (same geometry and identities in both families)',
                             low_coarse=_pt(r.get('record'), 1)))
    for lab in ('C_O25_uniform', 'D_O25_analytic_taper', 'E_O25_methodB_best', 'C_O25V2CAP_uniform'):
        r = init.get('rows', {}).get(lab)
        org = 'O25V2CAP' if 'V2CAP' in lab else 'O25'
        if lab == 'E_O25_methodB_best':
            sr = _load(PILOT / 'search.json').get('best_new') or {}
            coarse, lowc = _pt(sr.get('record'), 0), _pt(sr.get('record'), 1)
            gh = sr.get('geometry_hash')
        else:
            coarse, lowc = _pt((r or {}).get('record'), 0), _pt((r or {}).get('record'), 1)
            gh = (r or {}).get('geometry_hash')
        rows.append(_row(lab, 'total_area_original', org, coarse, _pt((fine.get('rows', {}).get(lab) or {}).get('record')),
                         _pt((emf.get('rows', {}).get(lab) or {}).get('record')), fin(lab), gh,
                         note='original pilot: total Metal3 equal, per-net reallocated by +/-34.25 um^2 (NOT the primary contract)',
                         low_coarse=lowc))
    for lab in ('CM_O25_uniform', 'CM_O25_taper', 'CM_O25V2CAP_uniform', 'CM_O25V2CAP_taper'):
        org = 'O25V2CAP' if 'V2CAP' in lab else 'O25'
        b = bund.get(lab) or {}
        v = status_of(b.get('gds_sha256'), reg) if b else dict(status='NOT_VERIFIED')
        rows.append(_row(lab, 'per_net_matched', org, _pt((cc.get('rows', {}).get(lab) or {}).get('record')),
                         _pt((cf.get('rows', {}).get(lab) or {}).get('record')), _pt((cl.get('rows', {}).get(lab) or {}).get('record')), v,
                         ((cf.get('rows', {}).get(lab) or cc.get('rows', {}).get(lab) or {}).get('geometry_hash')),
                         note='corrected: per-net Metal3 = O50 anchor exactly; lower-layer resources of the organisation disclosed'))
    return dict(schema='peoc.sa012.codesign_payload/1', source='accepted SA-012 evidence (no solve)', records=rows,
                currents_a=dict(primary=I_REF, em_low=I_LOW))
