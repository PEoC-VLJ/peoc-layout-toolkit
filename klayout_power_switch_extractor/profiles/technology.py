"""Versioned, data-only passive technology profiles (SA-009, schema 'peoc.technology/2'; corrected in SA-009-C1).

A profile is a JSON document: conductors (GDS layer, level, sheet resistance with unit and value set, optional thickness
and elevation), vias (GDS layer, lower/upper conductor, resistance per cut) and recorded-only layers. It is DATA: the
loader uses json only, never executes anything, and validates every field (types first) before a stack is built.

Physical layer identity (C1.1): a GDS role is the integer pair (layer, datatype). Profiles must spell it canonically,
"L/D" with decimal integers 0..65535, no leading zeros, no spaces; every collision check compares the integer pairs.
User-typed marker inputs are parsed to the same pair (``layer_id``) and compared against the profile's roles.

Validation states (separate from capabilities and from silicon validation):
  CANONICAL_VERIFIED        built-in, source-traceable and numerically verified in this project (only built-ins);
  USER_DEFINED_UNVERIFIED   any imported file (a file can declare a LOWER state, never a higher one);
  ILLUSTRATIVE, SYNTHETIC   workflow or test stacks.
Silicon validation is NOT_ESTABLISHED for every profile; a profile cannot declare otherwise.

Thickness and elevation convention: ``elevation`` gives the bottom and top surfaces of the SAME conductor whose
``thickness`` is given; if both are present, top - bottom must equal the thickness to within 1 nm (the resolution of
values stated in um with three decimals). Otherwise the profile is refused as contradictory.

The SG13G2 canonical profile (schema 'peoc.technology.canonical/1') keeps loading through profiles.canonical, unchanged.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from .canonical import TechnologyStack, ConductorLayer, CutLayer

SCHEMA = 'peoc.technology/2'
STATES = ('CANONICAL_VERIFIED', 'USER_DEFINED_UNVERIFIED', 'ILLUSTRATIVE', 'SYNTHETIC')
STATE_RANK = {'CANONICAL_VERIFIED': 3, 'USER_DEFINED_UNVERIFIED': 2, 'ILLUSTRATIVE': 1, 'SYNTHETIC': 0}
VALUE_SETS = ('nominal', 'min', 'max')
UNITS = dict(sheet_resistance={'ohm/sq': 1.0, 'mohm/sq': 1e-3},
             resistance_per_cut={'ohm/cut': 1.0, 'ohm/via': 1.0},
             thickness={'um': 1.0, 'nm': 1e-3},
             elevation={'um': 1.0})
MARKER_DEFAULTS = ('9000/0', '9001/0', '9002/0', '9003/0')
MAX_BYTES = 1_000_000
THICKNESS_ELEVATION_TOL_UM = 1e-3
CANONICAL_GDS = re.compile(r'^(0|[1-9][0-9]{0,4})/(0|[1-9][0-9]{0,4})$')
LOOSE_GDS = re.compile(r'^\s*([0-9]{1,6})\s*/\s*([0-9]{1,6})\s*$')
SLUG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')
# Implemented, verified model bindings and design-space families (code, not profile data): exact profile ids only.
DEVICE_BINDINGS = {'ihp_sg13g2_spec_rev1p2': 'sg13_lv_nmos (official IHP LVS + PSP 103)'}
OPTIMISATION_FAMILIES = {'ihp_sg13g2_spec_rev1p2': 'PS_NG power-switch family, Metal3 header/comb shapes'}


class ProfileError(ValueError):
    """A profile was refused; .errors lists every problem found (shown to the user before any solve)."""

    def __init__(self, errors, where=''):
        self.errors = list(errors)
        super().__init__((f'{where}: ' if where else '') + '; '.join(self.errors))


# ------------------------------------------------------------------ layer identity (C1.1)
def canonical_gds(v):
    """(layer, datatype) for a canonical profile spelling, else None."""
    if not isinstance(v, str):
        return None
    m = CANONICAL_GDS.match(v)
    if not m:
        return None
    pair = (int(m.group(1)), int(m.group(2)))
    return pair if pair[0] <= 65535 and pair[1] <= 65535 else None


def layer_id(text):
    """(layer, datatype) for a user-typed layer (marker inputs): tolerant spelling ('09000 / 0'), same integer identity."""
    if not isinstance(text, str):
        return None
    m = LOOSE_GDS.match(text)
    if not m:
        return None
    pair = (int(m.group(1)), int(m.group(2)))
    return pair if pair[0] <= 65535 and pair[1] <= 65535 else None


def process_roles(stack):
    """{(layer, datatype): role name} of every conductor, cut and recorded layer of a stack (v1 or v2)."""
    roles = {}
    for n, c in stack.conductors.items():
        roles[layer_id(c.gds)] = f'conductor {n}'
    for n, k in stack.cuts.items():
        roles[layer_id(k.gds)] = f'cut {n}'
    for n, g in {**stack.semiconductor, **stack.semiconductor_cuts}.items():
        roles[layer_id(g)] = f'recorded layer {n}'
    roles.pop(None, None)
    return roles


# ------------------------------------------------------------------ type helpers (C1.2)
def _is_str(x):
    return isinstance(x, str) and bool(x.strip())


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _num(x):
    """float(x) for a real JSON number (not bool), finite; else None (also for integers too large for a float)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        f = float(x)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _pos(x):
    f = _num(x)
    return f is not None and f > 0


def _reject_constant(token):
    raise ProfileError([f'non-finite JSON value {token} is not allowed (every number must be finite)'])


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ProfileError([f'duplicate JSON key(s) {dup}'])
    return dict(pairs)


def _value_block(block, kind, what, errors):
    """{'unit': ..., 'nominal': x, 'min': x|null, 'max': x|null, 'ref': ...}; every value finite, > 0, and finite after
    unit conversion."""
    if not isinstance(block, dict):
        errors.append(f'{what}: {kind} must be an object {{"unit": ..., "nominal": ..., "min": ..., "max": ...}}'); return
    unit = block.get('unit')
    if not (isinstance(unit, str) and unit in UNITS[kind]):
        errors.append(f'{what}: {kind}.unit {unit!r} not accepted (use one of {sorted(UNITS[kind])})')
        scale = None
    else:
        scale = UNITS[kind][unit]
    vals = {}
    for vs in VALUE_SETS:
        v = block.get(vs)
        if vs == 'nominal' or v is not None:
            if not _pos(v):
                errors.append(f'{what}: {kind}.{vs} must be {"" if vs == "nominal" else "null or "}a finite positive number (got {v!r})')
                continue
            f = _num(v)
            if scale is not None and not (math.isfinite(f * scale) and f * scale > 0):
                errors.append(f'{what}: {kind}.{vs} = {v!r} {unit} is not representable after conversion')
                continue
            vals[vs] = f
    if 'nominal' in vals and 'min' in vals and vals['min'] > vals['nominal']:
        errors.append(f"{what}: {kind}.min {vals['min']} > nominal {vals['nominal']}")
    if 'nominal' in vals and 'max' in vals and vals['max'] < vals['nominal']:
        errors.append(f"{what}: {kind}.max {vals['max']} < nominal {vals['nominal']}")
    ref = block.get('ref')
    if ref is not None and not isinstance(ref, str):
        errors.append(f'{what}: {kind}.ref must be text')


def _role(raw_gds, what, roles, errors):
    """Register a GDS role by its integer identity; reports noncanonical spellings and duplicates across all roles."""
    pair = canonical_gds(raw_gds)
    if pair is None:
        loose = layer_id(raw_gds) if isinstance(raw_gds, str) else None
        if loose is not None:
            errors.append(f'{what}: gds {raw_gds!r} is not canonical: write "{loose[0]}/{loose[1]}" (no leading zeros or spaces)')
        else:
            errors.append(f'{what}: gds must be "layer/datatype" with integers 0..65535 (got {raw_gds!r})')
        return None
    if pair in roles:
        errors.append(f'{what}: layer {pair[0]}/{pair[1]} is already used by {roles[pair]}')
        return None
    roles[pair] = what
    return pair


def validate(raw):
    """(errors, warnings) for a parsed profile. Never raises for content problems: every field is type-checked before use."""
    errors, warnings = [], []
    if not isinstance(raw, dict):
        return ['the profile must be a JSON object'], warnings
    if raw.get('schema') != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r} (got {raw.get('schema')!r})")
    if not (isinstance(raw.get('profile_id'), str) and SLUG.match(raw['profile_id'])):
        errors.append('profile_id: 1-80 characters, letters, digits, _ . - (stable identifier)')
    for key in ('name', 'technology'):
        if not _is_str(raw.get(key)):
            errors.append(f'{key}: required descriptive text')
    if not (isinstance(raw.get('validation_state'), str) and raw['validation_state'] in STATES):
        errors.append(f"validation_state must be one of {list(STATES)}")
    if raw.get('silicon_validation', 'NOT_ESTABLISHED') != 'NOT_ESTABLISHED':
        errors.append('silicon_validation cannot be declared by a profile (must be NOT_ESTABLISHED)')
    src = raw.get('source')
    if not (isinstance(src, dict) and _is_str(src.get('description'))):
        errors.append('source.description: required (source must be an object with a non-empty "description": where the values come from)')
    rc = raw.get('reference_conditions')
    if not isinstance(rc, dict) or 'temperature_C' not in rc:
        errors.append('reference_conditions must be an object with "temperature_C" (null if the source states none)')
    elif rc['temperature_C'] is not None and _num(rc['temperature_C']) is None:
        errors.append('reference_conditions.temperature_C must be a finite number or null')
    if raw.get('em') is not None:
        errors.append("em: EM rules are not supported in passive profiles of this release (set 'em' to null or remove it; "
                      "EM screening is then NOT_AVAILABLE, never PASS)")
    for key in ('stack_variant',):
        if key in raw and raw[key] is not None and not isinstance(raw[key], str):
            errors.append(f'{key} must be text')
    if 'notes' in raw and not (isinstance(raw['notes'], list) and all(isinstance(n, str) for n in raw['notes'])):
        errors.append('notes must be a list of texts')
    conductors = raw.get('conductors')
    if not isinstance(conductors, list) or not conductors:
        errors.append('conductors: a non-empty list is required'); conductors = []
    cuts = raw.get('cuts', [])
    if not isinstance(cuts, list):
        errors.append('cuts: must be a list (may be empty)'); cuts = []
    roles, names, levels = {}, {}, {}
    good = {}                                        # conductor name -> level (only well-formed conductors)
    for i, c in enumerate(conductors):
        what = f'conductors[{i}]'
        if not isinstance(c, dict):
            errors.append(f'{what}: must be an object'); continue
        n = c.get('name')
        if not _is_str(n):
            errors.append(f'{what}: name must be non-empty text (got {n!r})'); n = None
        else:
            what = f'conductor {n}'
            if n in names:
                errors.append(f'{what}: duplicate name')
            names[n] = 'conductor'
        _role(c.get('gds'), what, roles, errors)
        lv = c.get('level')
        if not (_is_int(lv) and 1 <= lv <= 10000):
            errors.append(f'{what}: level must be an integer 1..10000 (stack order, 1 = lowest; got {lv!r})'); lv = None
        elif lv in levels:
            errors.append(f'{what}: level {lv} already used by {levels[lv]}'); lv = None
        else:
            levels[lv] = what
        _value_block(c.get('sheet_resistance'), 'sheet_resistance', what, errors)
        t_um = None
        t = c.get('thickness')
        if t is not None:
            if not isinstance(t, dict) or not (isinstance(t.get('unit'), str) and t['unit'] in UNITS['thickness']) or not _pos(t.get('value')):
                errors.append(f'{what}: thickness must be {{"unit": "um"|"nm", "value": finite > 0}} or absent')
            else:
                t_um = _num(t['value']) * UNITS['thickness'][t['unit']]
        e = c.get('elevation')
        if e is not None:
            ok = (isinstance(e, dict) and isinstance(e.get('unit'), str) and e['unit'] in UNITS['elevation']
                  and _num(e.get('bottom')) is not None and _num(e.get('top')) is not None and _num(e['top']) > _num(e['bottom']))
            if not ok:
                errors.append(f'{what}: elevation must be {{"unit": "um", "bottom": z0, "top": z1 > z0}} (finite numbers) or absent')
            elif t_um is not None and abs((_num(e['top']) - _num(e['bottom'])) - t_um) > THICKNESS_ELEVATION_TOL_UM:
                errors.append(f"{what}: elevation span {_num(e['top']) - _num(e['bottom']):.6g} um contradicts thickness {t_um:.6g} um "
                              '(both describe the same conductor; they must agree within 1 nm)')
        if n is not None and lv is not None:
            good[n] = (lv, c.get('elevation') if isinstance(c.get('elevation'), dict) else None)
    # stack order: elevations must increase with level and must not overlap
    elev = sorted((lv, _num(e.get('bottom')), _num(e.get('top')), n) for n, (lv, e) in good.items()
                  if e is not None and _num(e.get('bottom')) is not None and _num(e.get('top')) is not None)
    for (l0, b0, t0, n0), (l1, b1, t1, n1) in zip(elev, elev[1:]):
        if b1 < t0:
            errors.append(f'stack order: {n1} (level {l1}) starts at {b1} um below the top of {n0} (level {l0}, {t0} um)')
    for i, k in enumerate(cuts):
        what = f'cuts[{i}]'
        if not isinstance(k, dict):
            errors.append(f'{what}: must be an object'); continue
        n = k.get('name')
        if not _is_str(n):
            errors.append(f'{what}: name must be non-empty text (got {n!r})')
        else:
            what = f'cut {n}'
            if n in names:
                errors.append(f'{what}: name already used')
            names[n] = 'cut'
        _role(k.get('gds'), what, roles, errors)
        lo, up = k.get('lower'), k.get('upper')
        for role, v in (('lower', lo), ('upper', up)):
            if not _is_str(v):
                errors.append(f'{what}: {role} must be the name of a conductor (got {v!r})')
            elif v not in good:
                errors.append(f'{what}: {role} conductor {v!r} is not defined')
        if isinstance(lo, str) and isinstance(up, str) and lo in good and up in good and not good[lo][0] < good[up][0]:
            errors.append(f'{what}: lower {lo} (level {good[lo][0]}) must be below upper {up} (level {good[up][0]})')
        _value_block(k.get('resistance_per_cut'), 'resistance_per_cut', what, errors)
    rec = raw.get('recorded_only')
    if rec is None:
        rec = {}
    if not isinstance(rec, dict):
        errors.append('recorded_only: must be an object {"semiconductor": {name: "L/D"}, "contacts": {name: "L/D"}}'); rec = {}
    for group in ('semiconductor', 'contacts'):
        g = rec.get(group)
        if g is None:
            continue
        if not isinstance(g, dict):
            errors.append(f'recorded_only.{group}: must be an object {{name: "layer/datatype"}} (got {type(g).__name__})'); continue
        for n, v in g.items():
            _role(v, f'recorded_only.{group}.{n}', roles, errors)
    for m in MARKER_DEFAULTS:
        pair = canonical_gds(m)
        if pair in roles:
            warnings.append(f'{roles[pair]} uses {m}, a default terminal-marker layer: choose other marker layers in the dialog')
    return errors, warnings


def digest(raw):
    """SHA-256 of the normalised profile (sorted keys, compact): identical content gives the identical digest."""
    return hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf8')).hexdigest()


def parse_profile_bytes(data, where='profile'):
    """Parse profile bytes as data (size limit, non-finite tokens and duplicate keys refused). Returns the raw dict."""
    if len(data) > MAX_BYTES:
        raise ProfileError([f'file larger than {MAX_BYTES} bytes'], where)
    try:
        return json.loads(data.decode('utf8'), object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except ProfileError as exc:
        raise ProfileError(exc.errors, where)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ProfileError([f'not valid UTF-8 JSON: {exc}'], where)


def read_profile(path):
    """Read a profile file ONCE. Returns (raw dict, file bytes)."""
    p = Path(path)
    if not p.is_file():
        raise ProfileError([f'file not found: {p}'])
    data = p.read_bytes()
    return parse_profile_bytes(data, p.name), data


def load_profile(source, value_set='nominal', *, builtin=False):
    """TechnologyStack from a v2 profile (path, bytes or parsed dict). builtin=True only for files shipped in profiles/verified."""
    if isinstance(source, dict):
        raw, data, path = source, json.dumps(source, sort_keys=True).encode('utf8'), None
    elif isinstance(source, (bytes, bytearray)):
        data = bytes(source); raw, path = parse_profile_bytes(data), None
    else:
        raw, data = read_profile(source); path = str(Path(source))
    return build_stack(raw, data, path, value_set, builtin=builtin)


def build_stack(raw, data, path, value_set='nominal', *, builtin=False):
    """Stack from an already parsed profile and the exact bytes it was parsed from (no second read)."""
    errors, warnings = validate(raw)
    where = Path(path).name if path else raw.get('profile_id', 'profile') if isinstance(raw, dict) else 'profile'
    if errors:
        raise ProfileError(errors, where)
    if value_set not in VALUE_SETS:
        raise ProfileError([f'value set {value_set!r} unknown (use {list(VALUE_SETS)})'], where)
    missing_vs = [f"{c['name']} sheet_resistance.{value_set}" for c in raw['conductors'] if raw_value(c['sheet_resistance'], value_set) is None]
    missing_vs += [f"{k['name']} resistance_per_cut.{value_set}" for k in raw.get('cuts', []) if raw_value(k['resistance_per_cut'], value_set) is None]
    if missing_vs:
        raise ProfileError([f"value set '{value_set}' is not available: not published for " + ', '.join(missing_vs)], where)
    declared = raw['validation_state']
    state = declared if builtin else min(declared, 'USER_DEFINED_UNVERIFIED', key=lambda s: STATE_RANK[s])
    if not builtin and declared != state:
        warnings.append(f'declared validation_state {declared} ignored for an imported file: {state}')
    conductors = {}
    missing = []
    for c in sorted(raw['conductors'], key=lambda c: c['level']):
        sr = c['sheet_resistance']
        rs = raw_value(sr, value_set) * UNITS['sheet_resistance'][sr['unit']]
        t = c.get('thickness')
        t_um = _num(t['value']) * UNITS['thickness'][t['unit']] if t else None
        if t is None:
            missing.append(f"{c['name']} thickness (volume-averaged J unavailable)")
        e = c.get('elevation')
        elev = dict(bottom=_num(e['bottom']), top=_num(e['top']), basis=str(e.get('basis', 'profile'))) if e else None
        if e is None:
            missing.append(f"{c['name']} elevation (native 2.5D unavailable for this layer)")
        conductors[c['name']] = ConductorLayer(c['name'], c['gds'], rs, t_um, f"{sr.get('ref', 'profile')} ({value_set})", None, (), elev)
    cuts = {}
    for k in raw.get('cuts', []):
        rc = k['resistance_per_cut']
        cuts[k['name']] = CutLayer(k['name'], k['gds'], k['lower'], k['upper'], raw_value(rc, value_set) * UNITS['resistance_per_cut'][rc['unit']],
                                   f"{rc.get('ref', 'profile')} ({value_set})")
    missing.append('EM rules (EM screening NOT_AVAILABLE)')
    rec = raw.get('recorded_only') or {}
    prov = dict(schema=SCHEMA, profile_digest=digest(raw), profile_sha256=hashlib.sha256(data).hexdigest(), profile_path=path,
                name=raw['name'], technology=raw['technology'], stack_variant=raw.get('stack_variant'), source=raw['source'],
                validation_state=state, declared_validation_state=declared, silicon_validation='NOT_ESTABLISHED',
                reference_temperature_c=raw['reference_conditions'].get('temperature_C'),
                reference_conditions=raw['reference_conditions'], missing_parameters=missing, warnings=warnings,
                available_value_sets=[vs for vs in VALUE_SETS if _set_complete(raw, vs)], notes=raw.get('notes', []),
                note=f"{state}: {raw['name']}")
    return TechnologyStack(raw['profile_id'], state, value_set, conductors, cuts, dict(rec.get('semiconductor') or {}),
                           dict(rec.get('contacts') or {}), prov)


def raw_value(block, value_set):
    v = block.get(value_set)
    return _num(v) if v is not None else None


def _set_complete(raw, vs):
    return all(raw_value(c['sheet_resistance'], vs) is not None for c in raw['conductors']) and \
        all(raw_value(k['resistance_per_cut'], vs) is not None for k in raw.get('cuts', []))


def capability_report(stack):
    """What the selected profile supports, derived from its data (never from GDS numbers). Works for v1 and v2 stacks."""
    cond = stack.conductors
    with_t = [n for n, c in cond.items() if c.thickness_um]
    with_z = [n for n, c in cond.items() if c.elevation_um]
    em_l = [n for n, c in cond.items() if getattr(c, 'em_limits', ())] + [n for n, k in stack.cuts.items() if getattr(k, 'em_limits', ())]

    def part(have, total, what):
        if len(have) == len(total):
            return dict(status='AVAILABLE')
        if have:
            return dict(status='PARTIAL', missing=[n for n in total if n not in have], reason=f'{what} missing for some layers')
        return dict(status='NOT_AVAILABLE', reason=f'the profile gives no {what}')
    canonical = stack.classification in ('CANONICAL', 'CANONICAL_VERIFIED')
    caps = dict(
        passive_extraction=dict(status='AVAILABLE', layers=len(cond), vias=len(stack.cuts)),
        sheet_current=dict(status='AVAILABLE'),
        volume_current=part(with_t, list(cond), 'thickness'),
        native_2p5d=part(with_z, list(cond), 'elevation'),
        em_screening=(dict(status='AVAILABLE', layers=em_l, contact='NOT_MODELLED') if em_l else
                      dict(status='NOT_AVAILABLE', reason='the profile defines no EM rules', contact='NOT_MODELLED')),
        nonlinear_device=(dict(status='AVAILABLE', binding=DEVICE_BINDINGS[stack.profile_id]) if canonical and stack.profile_id in DEVICE_BINDINGS
                          else dict(status='NOT_AVAILABLE', reason='no implemented and verified device-model binding for this profile')),
        optimisation=(dict(status='AVAILABLE', family=OPTIMISATION_FAMILIES[stack.profile_id]) if canonical and stack.profile_id in OPTIMISATION_FAMILIES
                      else dict(status='NOT_AVAILABLE', reason='no implemented and verified design-space family for this profile')))
    return dict(profile_id=stack.profile_id, validation_state=stack.classification, value_set=stack.value_set,
                silicon_validation='NOT_ESTABLISHED', capabilities=caps,
                digest=stack.provenance.get('profile_digest') or stack.provenance.get('profile_sha256'))


def capability_text(report):
    c = report['capabilities']
    word = dict(AVAILABLE='yes', PARTIAL='partial', NOT_AVAILABLE='no')
    parts = [f"passive R: {word[c['passive_extraction']['status']]}", f"sheet current K: {word[c['sheet_current']['status']]}",
             f"volume current J: {word[c['volume_current']['status']]}", f"native 2.5D: {word[c['native_2p5d']['status']]}",
             f"EM: {word[c['em_screening']['status']]}", f"MOSFET: {word[c['nonlinear_device']['status']]}",
             f"optimisation: {word[c['optimisation']['status']]}"]
    reasons = [f"{k.replace('_', ' ')}: {v['reason']}" for k, v in c.items() if v.get('reason')]
    return '; '.join(parts) + ('. ' + '; '.join(reasons) + '.' if reasons else '.')
