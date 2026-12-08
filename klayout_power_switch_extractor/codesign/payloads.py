"""Accepted SA-012 result payloads for presentation, reuse and lifecycle tests (no solve).

Built only from committed evidence: docs/SA-012/pilot/{init,fine,emfine,search}.json (A, B and the original total-area study),
docs/SA-012/corrective/{coarse,fine,low}.json (per-net matched designs) and docs/SA-012/em_counts.json (full EM section
counts copied from the raw evaluator records, tools/sa012/em_counts.py). Every record keeps its geometry hash, settings,
family label, the evaluator code fingerprint of the campaign and the label ARCHIVED; families are never mixed.

EM is kept per operating point AND mesh (em_points); a comparative EM view uses exactly one (current, mesh) and never
combines mesh levels. Known violations (FAIL counts) are always reported together with unresolved checks, also when the
overall status is EM_UNKNOWN."""
from __future__ import annotations

import json

from .family import ROOT
from .verification import registry, status_of

PILOT = ROOT / 'docs/SA-012/pilot'
CORR = ROOT / 'docs/SA-012/corrective'
EM_COUNTS = ROOT / 'docs/SA-012/em_counts.json'
I_REF, I_LOW = 0.030, 0.00375
H_COARSE, H_FINE = 0.15, 0.075
ARCHIVED = 'ARCHIVED (accepted SA-012 evidence, no solve in this session)'
CAMPAIGN = dict(code_fingerprint_prefix='73756e23', note='evaluator code identity of every SA-012 scientific record; the later '
                'failure-diagnostics patch (0559d045) changed the fingerprint and is NOT part of these records (ERRATA E9)')


def _load(p):
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else {}


def _pt(rec, k=0):
    try:
        p = rec['points'][k]
        return p if p.get('status') == 'OK' else None
    except (KeyError, IndexError, TypeError):
        return None


def known_violations(counts):
    """-> dict(metal3_fail, metal3_unknown, other_fail, other_unresolved, via_fail) from an EM counts record (None if absent)."""
    if not counts:
        return None
    m3, ot, vi = counts.get('metal3_required') or {}, counts.get('other_layers') or {}, counts.get('vias') or {}
    return dict(metal3_fail=m3.get('FAIL', 0), metal3_unknown=m3.get('UNKNOWN', 0), metal3_pass=m3.get('PASS', 0),
                other_fail=ot.get('FAIL', 0), other_unresolved=ot.get('UNRESOLVED', 0), via_fail=vi.get('FAIL', 0))


def em_text(e):
    """Status plus known violations and unresolved checks (never the status alone when violations exist)."""
    if not e or not e.get('status'):
        return 'NOT_AVAILABLE'
    v = e.get('violations')
    if not v:
        return e['status'] + ' (section counts not recorded)'
    parts = [e['status']]
    if v['metal3_fail'] or v['other_fail'] or v['via_fail']:
        parts.append(f"known violations: {v['metal3_fail']} required Metal3 FAIL, {v['other_fail']} other-layer FAIL"
                     + (f", {v['via_fail']} via FAIL" if v['via_fail'] else ''))
    parts.append(f"unresolved: {v['metal3_unknown']} required Metal3 UNKNOWN, {v['other_unresolved']} other-layer UNRESOLVED (excluded)")
    return '; '.join(parts)


def _em(p, counts_key, counts):
    if not p or not (p.get('em') or {}).get('status'):
        return None
    e = p['em']
    c = counts.get(counts_key) or {}
    return dict(I_a=p.get('I_target_a'), h_um=None, status=e.get('status'), max_utilisation=e.get('max_utilisation'),
                violations=known_violations(c.get('counts')), counts_source=c.get('source'))


def _row(name, family, org, coarse=None, fine=None, low=None, validation=None, geometry_hash=None, note=None, low_coarse=None,
         em_points=None, source=ARCHIVED, provenance=None):
    pc, pf = coarse, fine
    em_points = [e for e in (em_points or []) if e]
    lowfine = next((e for e in em_points if e['I_a'] == I_LOW and e['h_um'] == H_FINE), None)
    lowcoarse = next((e for e in em_points if e['I_a'] == I_LOW and e['h_um'] == H_COARSE), None)
    hi = next((e for e in em_points if e['I_a'] == I_REF and e['h_um'] == (H_FINE if pf else H_COARSE)), None)
    leg = lowfine or lowcoarse
    if leg is None and (low or low_coarse):                 # session records without counts
        q = low or low_coarse
        leg = dict(status=(q.get('em') or {}).get('status'), max_utilisation=(q.get('em') or {}).get('max_utilisation'))
    return dict(name=name, family=family, organisation=org, geometry_hash=geometry_hash, status='OK' if pf or pc else 'MISSING',
                source=source, provenance=provenance or dict(CAMPAIGN),
                R_ohm=(pf or pc or {}).get('R_DS_on_ohm'), mesh_h_um=H_FINE if pf else (H_COARSE if pc else None), I_a=I_REF,
                R_coarse=(pc or {}).get('R_DS_on_ohm'), R_fine=(pf or {}).get('R_DS_on_ohm'),
                R_ideal_ohm=(pf or pc or {}).get('R_ideal_ohm'), R_excess_ohm=(pf or pc or {}).get('R_excess_ohm'),
                R_equivalent_ohm=(pf or pc or {}).get('R_equivalent_ohm'),
                em_points=em_points,
                em_status=(leg or {}).get('status'), em_max_utilisation=(leg or {}).get('max_utilisation'),
                em_status_30mA=(hi or {}).get('status'), em_30mA_text=em_text(hi) if hi else None,
                em_basis='fine 3.75 mA' if lowfine else ('coarse 3.75 mA' if lowcoarse else None),
                numerics={k: (pf or pc or {}).get(k) for k in ('setpoint_relative_error', 'kcl_max_relative', 'power_balance_relative')},
                validation=validation, note=note)


def _ems(counts, specs):
    """specs: [(point, counts_key, I_a, h_um)] -> em point list."""
    out = []
    for p, key, i, h in specs:
        e = _em(p, key, counts)
        if e:
            e.update(I_a=i, h_um=h)
            out.append(e)
    return out


def accepted():
    init, fine, emf = _load(PILOT / 'init.json'), _load(PILOT / 'fine.json'), _load(PILOT / 'emfine.json')
    cc, cf, cl = _load(CORR / 'coarse.json'), _load(CORR / 'fine.json'), _load(CORR / 'low.json')
    counts = _load(EM_COUNTS).get('records', {})
    bund = _load(CORR / 'bundles.json').get('rows', {})
    reg = registry()
    man = _load(ROOT / 'docs/SA-012/checkpoint3/layouts/manifest.json')
    fin = lambda lab: status_of((man.get(lab) or {}).get('sha256'), reg) if man.get(lab) else dict(status='NOT_VERIFIED')
    rows = []
    vA = status_of(reg and next((h for h in reg if h.startswith('7fff9097fd00')), ''), reg)
    vB = status_of(reg and next((h for h in reg if h.startswith('e202a24fc2c7')), ''), reg)
    rec = lambda doc, lab: (doc.get('rows', {}).get(lab) or {}).get('record')
    for fam in ('per_net_matched', 'total_area_original'):
        for lab, key, v in (('A_O50_uniform', 'O50', vA), ('B_O50_hist_methodC_best', 'O50', vB)):
            r = init.get('rows', {}).get(lab, {})
            c0, c1, f0, e0 = _pt(r.get('record'), 0), _pt(r.get('record'), 1), _pt(rec(fine, lab)), _pt(rec(emf, lab))
            ems = _ems(counts, [(c0, f'{lab}|{I_REF}|{H_COARSE}', I_REF, H_COARSE), (c1, f'{lab}|{I_LOW}|{H_COARSE}', I_LOW, H_COARSE),
                                (f0, f'fine:{lab}|{I_REF}|{H_FINE}', I_REF, H_FINE), (e0, f'emfine:{lab}|{I_LOW}|{H_FINE}', I_LOW, H_FINE)])
            rows.append(_row(lab, fam, key, c0, f0, e0, v, r.get('geometry_hash'),
                             note='exact historical incumbent (same geometry and identities in both families)', low_coarse=c1, em_points=ems))
    for lab in ('C_O25_uniform', 'D_O25_analytic_taper', 'E_O25_methodB_best', 'C_O25V2CAP_uniform'):
        r = init.get('rows', {}).get(lab)
        org = 'O25V2CAP' if 'V2CAP' in lab else 'O25'
        if lab == 'E_O25_methodB_best':
            sr = _load(PILOT / 'search.json').get('best_new') or {}
            c0, c1 = _pt(sr.get('record'), 0), _pt(sr.get('record'), 1)
            gh = sr.get('geometry_hash')
            ck = (sr.get('record') or {}).get('label') or ''
        else:
            c0, c1 = _pt((r or {}).get('record'), 0), _pt((r or {}).get('record'), 1)
            gh = (r or {}).get('geometry_hash'); ck = lab
        f0, e0 = _pt(rec(fine, lab)), _pt(rec(emf, lab))
        ems = _ems(counts, [(c0, f'{ck}|{I_REF}|{H_COARSE}', I_REF, H_COARSE), (c1, f'{ck}|{I_LOW}|{H_COARSE}', I_LOW, H_COARSE),
                            (f0, f'fine:{lab}|{I_REF}|{H_FINE}', I_REF, H_FINE), (e0, f'emfine:{lab}|{I_LOW}|{H_FINE}', I_LOW, H_FINE)])
        rows.append(_row(lab, 'total_area_original', org, c0, f0, e0, fin(lab), gh,
                         note='original pilot: total Metal3 equal, per-net reallocated by +/-34.25 um^2 (NOT the primary contract)',
                         low_coarse=c1, em_points=ems))
    for lab in ('CM_O25_uniform', 'CM_O25_taper', 'CM_O25V2CAP_uniform', 'CM_O25V2CAP_taper'):
        org = 'O25V2CAP' if 'V2CAP' in lab else 'O25'
        b = bund.get(lab) or {}
        v = status_of(b.get('gds_sha256'), reg) if b else dict(status='NOT_VERIFIED')
        c0, f0, l0 = _pt(rec(cc, lab)), _pt(rec(cf, lab)), _pt(rec(cl, lab))
        ems = _ems(counts, [(c0, f'coarse:{lab}|{I_REF}|{H_COARSE}', I_REF, H_COARSE), (f0, f'fine:{lab}|{I_REF}|{H_FINE}', I_REF, H_FINE),
                            (l0, f'low:{lab}|{I_LOW}|{H_FINE}', I_LOW, H_FINE)])
        rows.append(_row(lab, 'per_net_matched', org, c0, f0, l0, v,
                         ((cf.get('rows', {}).get(lab) or cc.get('rows', {}).get(lab) or {}).get('geometry_hash')),
                         note='corrected: per-net Metal3 = O50 anchor exactly; lower-layer resources of the organisation disclosed',
                         em_points=ems))
    return dict(schema='peoc.sa012.codesign_payload/2', source=ARCHIVED, records=rows, currents_a=dict(primary=I_REF, em_low=I_LOW),
                provenance=dict(CAMPAIGN))
