"""Labelled sensitivity representations of the Multilayer & Via co-design workflow (decision s.6 D).

Four categories are never merged or relabelled:
  EXACT_PASSIVE            exact sensitivity of a PASSIVE_LINEAR network (dR/dln rho_layer = P_layer / I^2 holds exactly
                           for a linear network). Not applicable to MOSFET-mode (nonlinear) results; listed as such.
  FROZEN_CURRENT_SCREENING P_layer / I^2 of a nonlinear MOSFET-mode solution: a first-order screening indicator with the
                           current distribution frozen; NOT a nonlinear derivative.
  NONLINEAR_VERIFIED       the SA-013 adjoint derivative that passed the consistent finite-difference verification
                           (docs/SA-013/pilot/adjoint_verification.json): local, numerically approximated, w.r.t. Metal1
                           sheet-resistance scaling, at the O25 corrected reference, 30 mA, h 0.075 um only. Not a shape
                           derivative.
  NONLINEAR_PROVISIONAL    adjoint derivatives of the same solve for other layers / vias: not verified by finite difference.
Loss-density maps in Field analysis show where power is dissipated; they are NOT sensitivity maps."""
from __future__ import annotations

import json

from ..codesign.family import ROOT

VERIFICATION = 'docs/SA-013/pilot/adjoint_verification.json'
ADJOINT = 'docs/SA-013/pilot/adjoint.json'
LAYER_KEYS = (('Metal1', '8/0'), ('Metal2', '10/0'), ('Metal3', '30/0'))
LOSS_MAP_NOTE = ('Loss-density maps (Field analysis) show local dissipation; they are NOT exact or nonlinear sensitivity maps.')
CATEGORY_TEXT = dict(
    EXACT_PASSIVE='exact passive (linear network only)',
    FROZEN_CURRENT_SCREENING='frozen-current screening indicator (not a derivative)',
    NONLINEAR_VERIFIED='verified local nonlinear derivative (FD-checked; Metal1 sheet-resistance scaling only)',
    NONLINEAR_PROVISIONAL='provisional nonlinear adjoint value (not FD-verified)')


def _load(rel):
    try:
        return json.loads((ROOT / rel).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None


def adjoint_entries(org, gds_sha256, I_a, h_um):
    """Adjoint rows for exactly the verified operating point (organisation, reference bytes, current, mesh); else []."""
    from .references import REFERENCES
    v, a = _load(VERIFICATION), _load(ADJOINT)
    if not v or not a or org != a.get('organisation') or a.get('candidate') != 'REF':
        return []
    if gds_sha256 != REFERENCES[org]['sha256'] or abs((I_a or 0) - a.get('I_a', -1)) > 1e-12 or h_um != 0.075:
        return []
    out = []
    verified = v.get('verdict') == 'VERIFIED'
    for k, s in (a.get('sensitivities') or {}).items():
        val = s.get('adjoint_dR_dln_rho_ohm')
        cat = 'NONLINEAR_VERIFIED' if (verified and k == 'Metal1') else 'NONLINEAR_PROVISIONAL'
        note = (v.get('status_statement') if cat == 'NONLINEAR_VERIFIED' else
                'same adjoint solve; this parameter was not finite-difference verified')
        out.append(dict(quantity=f'dR/dln(rho {k})', value_ohm=val, category=cat, source=VERIFICATION if cat == 'NONLINEAR_VERIFIED' else ADJOINT,
                        note=note))
    return out


def rows_for(row):
    """Sensitivity representations available for one ranking row (plain data)."""
    out = [dict(quantity='exact passive sensitivities', value_ohm=None, category='EXACT_PASSIVE',
                source='-', note='NOT APPLICABLE: this is a MOSFET-mode (nonlinear PSP) result; exact passive sensitivities apply '
                                 'to PASSIVE_LINEAR networks only (Resistance Explorer scope)')]
    I = row.get('I_a') or 0
    m = ((row.get('losses') or {}).get('metal_by_layer_w')) or {}
    if I and row.get('status') == 'OK':
        for name, key in LAYER_KEYS:
            p = m.get(key)
            if p is not None:
                out.append(dict(quantity=f'P_{name} / I^2 (~ dR/dln rho {name}, frozen currents)', value_ohm=p / I ** 2,
                                category='FROZEN_CURRENT_SCREENING', source=row.get('source'),
                                note='current distribution frozen; neglects redistribution and the nonlinear device response'))
        pv = (row.get('losses') or {}).get('vias_w')
        if pv is not None:
            out.append(dict(quantity='P_vias / I^2 (frozen currents)', value_ohm=pv / I ** 2, category='FROZEN_CURRENT_SCREENING',
                            source=row.get('source'), note='all Via1 + Via2 cuts together'))
    out += adjoint_entries(row.get('organisation'), row.get('gds_sha256'), I, row.get('h_um'))
    return out
