"""Separate resistance and scoped-EM rankings of the Multilayer & Via co-design workflow (decision s.6 C).

Rows are compared only within one reference organisation, one drain current and one mesh; fixed-resource (Contract A) and
expanded-resource (Contract B) candidates are ranked in separate tables, each against the reference at the same point.
Measured deltas use a reference row of the same code fingerprint; otherwise the delta is NOT_COMPARABLE. EM_FAIL and
EM_UNKNOWN rows are never ranked by EM (they are listed with their known violations and unresolved checks)."""
from __future__ import annotations

EM_RANKABLE = ('EM_PASS_IN_DECLARED_SCOPE',)
CLASSES = dict(fixed=('A',), expanded=('B',))


def _sel(rows, org, I_a, h_um):
    return [r for r in rows if r.get('organisation') == org and abs((r.get('I_a') or 0) - I_a) < 1e-9 and r.get('h_um') == h_um]


def reference_row(rows, org, I_a, h_um, fingerprint=None):
    refs = [r for r in _sel(rows, org, I_a, h_um) if r.get('recipe') == 'REF' and r.get('status') == 'OK' and r.get('R_ohm') is not None]
    if fingerprint is not None:
        refs = [r for r in refs if r.get('code_fingerprint') == fingerprint]
    refs.sort(key=lambda r: not str(r.get('source', '')).startswith('SESSION'))      # a session reference first
    return refs[0] if refs else None


def resistance_ranking(rows, org, resource_class, I_a=0.03, h_um=0.075):
    """-> list of dict(rank, row, dR_measured_ohm, comparison, dR_predicted_ohm, increments, per-resource improvement)."""
    out = []
    pool = [r for r in _sel(rows, org, I_a, h_um) if r.get('contract') in CLASSES[resource_class]
            and r.get('status') == 'OK' and r.get('R_ohm') is not None]
    pool.sort(key=lambda r: (r['R_ohm'], r['name'], r.get('source', '')))
    for k, r in enumerate(pool, 1):
        ref = reference_row(rows, org, I_a, h_um, r.get('code_fingerprint'))
        d = dict(rank=k, row=r, reference=ref['name'] + (' [SESSION]' if ref and ref['source'].startswith('SESSION') else ' [ARCHIVED]') if ref else None)
        d['dR_measured_ohm'] = (r['R_ohm'] - ref['R_ohm']) if ref else None
        d['comparison'] = 'same organisation, current, mesh and code fingerprint' if ref else \
            'NOT_COMPARABLE (no reference row of the same code fingerprint at this current and mesh)'
        out.append(d)
    return out


def em_ranking(rows, org, I_a=0.00375, h_um=0.075):
    """-> (ranked, unranked). Ranked: EM_PASS_IN_DECLARED_SCOPE rows by maximum utilisation. Unranked: every other status."""
    pool = [r for r in _sel(rows, org, I_a, h_um) if r.get('status') == 'OK']
    ranked = sorted((r for r in pool if (r.get('em') or {}).get('status') in EM_RANKABLE),
                    key=lambda r: (r['em'].get('max_utilisation') or 0, r['name']))
    unranked = [r for r in pool if (r.get('em') or {}).get('status') not in EM_RANKABLE]
    return [dict(rank=k, row=r) for k, r in enumerate(ranked, 1)], unranked


def em_violations(em):
    """-> (known FAIL count, unresolved required count, layer of every unresolved required check)."""
    c = (em or {}).get('counts') or {}
    fails = sum((v or {}).get('FAIL', 0) for v in c.values() if isinstance(v, dict))
    cov = (em or {}).get('coverage') or {}
    unk = cov.get('unknown_required', 0) or 0
    layers = sorted({u.get('layer_name') or u.get('layer') for u in ((em or {}).get('unknown') or []) if isinstance(u, dict)} - {None})
    return fails, unk, layers


def em_text(em):
    if not em or not em.get('status'):
        return 'NOT_AVAILABLE'
    f, u, layers = em_violations(em)
    by = em.get('by_layer') or {}
    worst = max(by.items(), key=lambda kv: kv[1] or 0)[0] if by else '-'
    return (f"{em['status']}; max utilisation {em.get('max_utilisation') or 0:.3g} ({worst}); {f} known FAIL checks; "
            f"{u} unresolved required" + (f" ({', '.join(layers)})" if layers else ''))


def loss_rows(rows):
    """Loss contributions (W) per row: Metal1 / Metal2 / Metal3 / vias / devices, and the share of each."""
    out = []
    for r in rows:
        L = r.get('losses') or {}
        m = L.get('metal_by_layer_w') or {}
        parts = dict(Metal1=m.get('8/0'), Metal2=m.get('10/0'), Metal3=m.get('30/0'), vias=L.get('vias_w'), devices=L.get('devices_w'))
        tot = sum(v for v in parts.values() if v is not None) or None
        out.append(dict(name=r['name'], source=r.get('source'), I_a=r.get('I_a'), h_um=r.get('h_um'), parts=parts, total_w=tot))
    return out


def predicted_vs_measured(ranking, candidates):
    """Frozen-current 1-D prediction (made from the reference record, 30 mA, h 0.075 um) next to the measured delta."""
    frozen = {}
    try:                                                 # predictions of the frozen SA-013 manifest, keyed by exact GDS bytes
        from .references import frozen_manifest
        for o in frozen_manifest()['orgs'].values():
            for c in o['candidates'].values():
                if isinstance(c, dict) and c.get('gds_sha256') and c.get('prediction_dR_ohm') is not None:
                    frozen[c['gds_sha256']] = c['prediction_dR_ohm']
    except Exception:
        pass
    out = []
    for d in ranking:
        r = d['row']
        c = next((v for v in (candidates or {}).values() if v.get('gds_sha256') == r.get('gds_sha256')), None)
        pred = ((c or {}).get('prediction') or {}).get('dR_predicted_ohm')
        where = 'generated candidate'
        if pred is None and r.get('gds_sha256') in frozen:
            pred, where = frozen[r['gds_sha256']], 'frozen SA-013 manifest (same bytes)'
        out.append(dict(name=r['name'], source=r.get('source'), dR_predicted_ohm=pred, dR_measured_ohm=d.get('dR_measured_ohm'),
                        prediction_label=f'FROZEN_CURRENT_1D_MODEL ({where})' if pred is not None else 'no prediction for this row',
                        increments=((c or {}).get('budget') or {}).get('increments')))
    return out


def per_resource(dR, increments):
    """Improvement per added resource (expanded class only); None where the increment is zero."""
    if dR is None or not increments:
        return dict(ohm_per_um2=None, ohm_per_cut=None)
    t = increments.get('total') or {}
    return dict(ohm_per_um2=dR / t['metal_um2'] if t.get('metal_um2') else None, ohm_per_cut=dR / t['cuts'] if t.get('cuts') else None)
