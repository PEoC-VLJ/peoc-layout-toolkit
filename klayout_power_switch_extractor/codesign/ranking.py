"""Separate resistance and scoped-EM rankings (never mixed; study families never mixed; mesh levels never mixed).

Study families:
  per_net_matched     primary contract: per-net Metal3 equal to the O50 anchor (exact DBU^2), A and B exact incumbents
  total_area_original pilot co-design study: total Metal3 equal, per-net reallocated (+/-34.25 um^2) - shown separately only
A record: dict(name, family, organisation, R_ohm (at the primary current), mesh_h_um, em_points (list of dict(I_a, h_um,
status, max_utilisation, violations)), validation (DRC/LVS status), numerics, status, source)."""
from __future__ import annotations

EM_ORDER = ('EM_PASS_IN_DECLARED_SCOPE',)
EM_UNRANKED = ('EM_UNKNOWN', 'EM_UNSUPPORTED', 'NOT_MODELLED', 'UNKNOWN', 'UNSUPPORTED', None)


def resistance_ranking(records, family='per_net_matched', h_um=None):
    rows = [r for r in records if r.get('family') == family and r.get('status') == 'OK' and r.get('R_ohm') is not None
            and (h_um is None or abs((r.get('mesh_h_um') or 0) - h_um) < 1e-12)]
    hs = {r.get('mesh_h_um') for r in rows}
    if len(hs) > 1:
        raise ValueError(f'resistance ranking refused: mixed mesh sizes {sorted(hs)} (rank one mesh at a time)')
    rows = sorted(rows, key=lambda r: r['R_ohm'])
    return [dict(rank=i + 1, name=r['name'], R_ohm=r['R_ohm'], mesh_h_um=r.get('mesh_h_um'), I_a=r.get('I_a'), validation=r.get('validation'),
                 source=r.get('source')) for i, r in enumerate(rows)]


def em_point(r, current_a, h_um):
    for e in r.get('em_points') or []:
        if abs((e.get('I_a') or 0) - current_a) < 1e-12 and abs((e.get('h_um') or 0) - h_um) < 1e-12:
            return e
    return None


def em_ranking(records, family='per_net_matched', h_um=None, current_a=0.00375):
    """EM-aware view at ONE operating point and ONE mesh: designs passing in the declared scope ranked by max utilisation;
    FAIL listed with their violations; UNKNOWN / UNSUPPORTED / NOT_MODELLED listed verbatim with their known violations and
    NOT ranked (never shown as pass); a record without an EM result at exactly this (current, mesh) is listed as
    NOT_AVAILABLE_AT_THIS_MESH (never filled in from another mesh).
    h_um=None (legacy records without em_points): one status per record, refused if the records state different bases."""
    rows = [r for r in records if r.get('family') == family]
    ent = []
    if h_um is None:
        bases = {r.get('em_basis') for r in rows if r.get('em_status') is not None and r.get('em_basis')}
        if len(bases) > 1:
            raise ValueError(f'EM ranking refused: mixed EM bases {sorted(bases)} (rank one mesh at a time)')
        for r in rows:
            if r.get('em_status') is not None:
                ent.append((r, dict(status=r['em_status'], max_utilisation=r.get('em_max_utilisation'), violations=None)))
    else:
        for r in rows:
            e = em_point(r, current_a, h_um)
            ent.append((r, e or dict(status='NOT_AVAILABLE_AT_THIS_MESH', max_utilisation=None, violations=None)))
    mk = lambda rank, r, e: dict(rank=rank, name=r['name'], em_status=e['status'], max_utilisation=e.get('max_utilisation'),
                                 violations=e.get('violations'), I_a=current_a if h_um is not None else None, h_um=h_um,
                                 source=r.get('source'))
    ranked = sorted([(r, e) for r, e in ent if e['status'] in EM_ORDER], key=lambda x: x[1].get('max_utilisation') or 0.0)
    out = [mk(i + 1, r, e) for i, (r, e) in enumerate(ranked)]
    out += [mk(None, r, e) for r, e in ent if e['status'] == 'EM_FAIL']
    out += [mk(None, r, e) for r, e in ent if e['status'] not in EM_ORDER and e['status'] != 'EM_FAIL']
    return out


def paired(x, y):
    """Preregistered paired rule on dicts with R_coarse and R_fine: X improves on Y only if favourable at fine mesh and
    |dF| > |mesh delta(X) - mesh delta(Y)|."""
    if None in (x.get('R_fine'), y.get('R_fine'), x.get('R_coarse'), y.get('R_coarse')):
        return dict(verdict='NOT_AVAILABLE')
    dF = x['R_fine'] - y['R_fine']
    s = abs((x['R_fine'] - x['R_coarse']) - (y['R_fine'] - y['R_coarse']))
    v = 'IMPROVES' if dF < 0 and abs(dF) > s else 'WORSE' if dF > 0 and abs(dF) > s else 'NOT_RESOLVED'
    return dict(d_fine_ohm=dF, d_fine_rel=dF / y['R_fine'], sensitivity_indicator_ohm=s, verdict=v)
