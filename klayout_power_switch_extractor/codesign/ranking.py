"""Separate resistance and scoped-EM rankings (never mixed; study families never mixed).

Study families:
  per_net_matched     primary contract: per-net Metal3 equal to the O50 anchor (exact DBU^2), A and B exact incumbents
  total_area_original pilot co-design study: total Metal3 equal, per-net reallocated (+/-34.25 um^2) - shown separately only
A record: dict(name, family, organisation, R_ohm (at the primary current), mesh_h_um, em_status, em_max_utilisation,
validation (DRC/LVS status), numerics (setpoint/KCL/power balance), status)."""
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
    return [dict(rank=i + 1, name=r['name'], R_ohm=r['R_ohm'], mesh_h_um=r.get('mesh_h_um'), validation=r.get('validation'))
            for i, r in enumerate(rows)]


def em_ranking(records, family='per_net_matched'):
    """EM-aware view at the low current: designs passing in the declared scope ranked by max utilisation; FAIL listed with
    their violation; UNKNOWN / UNSUPPORTED / NOT_MODELLED listed verbatim and NOT ranked (never shown as pass)."""
    rows = [r for r in records if r.get('family') == family and r.get('em_status') is not None]
    ranked = sorted([r for r in rows if r['em_status'] in EM_ORDER], key=lambda r: r.get('em_max_utilisation') or 0.0)
    out = [dict(rank=i + 1, name=r['name'], em_status=r['em_status'], max_utilisation=r.get('em_max_utilisation')) for i, r in enumerate(ranked)]
    out += [dict(rank=None, name=r['name'], em_status=r['em_status'], max_utilisation=r.get('em_max_utilisation'))
            for r in rows if r['em_status'] == 'EM_FAIL']
    out += [dict(rank=None, name=r['name'], em_status=r['em_status'], max_utilisation=r.get('em_max_utilisation'))
            for r in rows if r['em_status'] not in EM_ORDER and r['em_status'] != 'EM_FAIL']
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
