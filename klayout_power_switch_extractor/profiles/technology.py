"""Versioned, data-only passive technology profiles (SA-009, schema 'peoc.technology/2').

A profile is a JSON document: conductors (GDS layer, level, sheet resistance with unit and value set, optional thickness
and elevation), vias (GDS layer, lower/upper conductor, resistance per cut) and recorded-only layers. It is DATA: the
loader uses json only, never executes anything, and validates every field before a stack is built.

Validation states (separate from capabilities and from silicon validation):
  CANONICAL_VERIFIED        built-in, source-traceable and numerically verified in this project (only built-ins);
  USER_DEFINED_UNVERIFIED   any imported file (a file can declare a LOWER state, never a higher one);
  ILLUSTRATIVE, SYNTHETIC   workflow or test stacks.
Silicon validation is NOT_ESTABLISHED for every profile; a profile cannot declare otherwise.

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
GDS = re.compile(r'^(\d{1,5})/(\d{1,5})$')
SLUG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')
# Implemented, verified model bindings and design-space families (code, not profile data): exact profile ids only.
DEVICE_BINDINGS = {'ihp_sg13g2_spec_rev1p2': 'sg13_lv_nmos (official IHP LVS + PSP 103)'}
OPTIMISATION_FAMILIES = {'ihp_sg13g2_spec_rev1p2': 'PS_NG power-switch family, Metal3 header/comb shapes'}


class ProfileError(ValueError):
    """A profile was refused; .errors lists every problem found (shown to the user before any solve)."""

    def __init__(self, errors, where=''):
        self.errors = list(errors)
        super().__init__((f'{where}: ' if where else '') + '; '.join(self.errors))


def _gds_ok(v):
    m = GDS.match(str(v)) if isinstance(v, str) else None
    return bool(m) and int(m.group(1)) <= 65535 and int(m.group(2)) <= 65535


def _pos(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ProfileError([f'duplicate JSON key(s) {dup}'])
    return dict(pairs)


def _value_block(block, kind, what, errors):
    """{'unit': ..., 'nominal': x, 'min': x|null, 'max': x|null, 'ref': ...}"""
    if not isinstance(block, dict):
        errors.append(f'{what}: missing {kind} block'); return
    unit = block.get('unit')
    if unit not in UNITS[kind]:
        errors.append(f'{what}: unit {unit!r} not accepted for {kind} (use one of {sorted(UNITS[kind])})')
    if not _pos(block.get('nominal')):
        errors.append(f'{what}: {kind}.nominal must be a finite positive number (got {block.get("nominal")!r})')
    for vs in ('min', 'max'):
        v = block.get(vs)
        if v is not None and not _pos(v):
            errors.append(f'{what}: {kind}.{vs} must be null or a finite positive number (got {v!r})')
    lo, nom, hi = block.get('min'), block.get('nominal'), block.get('max')
    if _pos(nom) and _pos(lo) and lo > nom:
        errors.append(f'{what}: {kind}.min {lo} > nominal {nom}')
    if _pos(nom) and _pos(hi) and hi < nom:
        errors.append(f'{what}: {kind}.max {hi} < nominal {nom}')


def validate(raw):
    """(errors, warnings) for a parsed profile dict. Never raises for content problems."""
    errors, warnings = [], []
    if not isinstance(raw, dict):
        return ['the profile must be a JSON object'], warnings
    if raw.get('schema') != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r} (got {raw.get('schema')!r})")
    if not (isinstance(raw.get('profile_id'), str) and SLUG.match(raw['profile_id'])):
        errors.append('profile_id: 1-80 characters, letters, digits, _ . - (stable identifier)')
    for key in ('name', 'technology'):
        if not (isinstance(raw.get(key), str) and raw[key].strip()):
            errors.append(f'{key}: required descriptive text')
    if raw.get('validation_state') not in STATES:
        errors.append(f"validation_state must be one of {list(STATES)}")
    if raw.get('silicon_validation', 'NOT_ESTABLISHED') != 'NOT_ESTABLISHED':
        errors.append('silicon_validation cannot be declared by a profile (must be NOT_ESTABLISHED)')
    src = raw.get('source')
    if not (isinstance(src, dict) and isinstance(src.get('description'), str) and src['description'].strip()):
        errors.append('source.description: required (where the values come from)')
    rc = raw.get('reference_conditions')
    if not isinstance(rc, dict) or 'temperature_C' not in rc:
        errors.append('reference_conditions.temperature_C: required (null if the source states none)')
    elif rc['temperature_C'] is not None and not (isinstance(rc['temperature_C'], (int, float)) and math.isfinite(rc['temperature_C'])):
        errors.append('reference_conditions.temperature_C must be a number or null')
    if raw.get('em') not in (None,):
        errors.append("em: EM rules are not supported in passive profiles of this release (set 'em' to null or remove it; "
                      "EM screening is then NOT_AVAILABLE, never PASS)")
    conductors, cuts = raw.get('conductors'), raw.get('cuts', [])
    if not isinstance(conductors, list) or not conductors:
        errors.append('conductors: a non-empty list is required')
        conductors = []
    if not isinstance(cuts, list):
        errors.append('cuts: must be a list (may be empty)'); cuts = []
    names, gds_used, levels = {}, {}, {}
    for i, c in enumerate(conductors):
        what = f'conductors[{i}]'
        if not isinstance(c, dict):
            errors.append(f'{what}: must be an object'); continue
        n = c.get('name')
        if not (isinstance(n, str) and n.strip()):
            errors.append(f'{what}: name required')
        else:
            what = f'conductor {n}'
            if n in names:
                errors.append(f'{what}: duplicate name')
            names[n] = c
        g = c.get('gds')
        if not _gds_ok(g):
            errors.append(f'{what}: gds must be "layer/datatype" with integers 0..65535 (got {g!r})')
        elif g in gds_used:
            errors.append(f'{what}: gds {g} already used by {gds_used[g]}')
        else:
            gds_used[g] = what
        lv = c.get('level')
        if not (isinstance(lv, int) and not isinstance(lv, bool) and lv >= 1):
            errors.append(f'{what}: level must be an integer >= 1 (stack order, 1 = lowest)')
        elif lv in levels:
            errors.append(f'{what}: level {lv} already used by {levels[lv]}')
        else:
            levels[lv] = what
        _value_block(c.get('sheet_resistance'), 'sheet_resistance', what, errors)
        t = c.get('thickness')
        if t is not None:
            if not isinstance(t, dict) or t.get('unit') not in UNITS['thickness'] or not _pos(t.get('value')):
                errors.append(f'{what}: thickness must be {{"unit": um|nm, "value": > 0}} or absent')
        e = c.get('elevation')
        if e is not None:
            if (not isinstance(e, dict) or e.get('unit') not in UNITS['elevation'] or not all(
                    isinstance(e.get(k), (int, float)) and math.isfinite(e[k]) for k in ('bottom', 'top')) or not e['top'] > e['bottom']):
                errors.append(f'{what}: elevation must be {{"unit": "um", "bottom": z0, "top": z1 > z0}} or absent')
    # stack order: elevations must increase with level and must not overlap
    elev = sorted((c['level'], c['elevation']['bottom'], c['elevation']['top'], c['name']) for c in conductors
                  if isinstance(c, dict) and isinstance(c.get('level'), int) and isinstance(c.get('elevation'), dict)
                  and all(isinstance(c['elevation'].get(k), (int, float)) for k in ('bottom', 'top')))
    for (l0, b0, t0, n0), (l1, b1, t1, n1) in zip(elev, elev[1:]):
        if b1 < t0:
            errors.append(f'stack order: {n1} (level {l1}) starts at {b1} um below the top of {n0} (level {l0}, {t0} um)')
    for i, k in enumerate(cuts):
        what = f'cuts[{i}]'
        if not isinstance(k, dict):
            errors.append(f'{what}: must be an object'); continue
        n = k.get('name')
        if not (isinstance(n, str) and n.strip()):
            errors.append(f'{what}: name required')
        else:
            what = f'cut {n}'
            if n in names:
                errors.append(f'{what}: name already used')
            names[n] = k
        g = k.get('gds')
        if not _gds_ok(g):
            errors.append(f'{what}: gds must be "layer/datatype" (got {g!r})')
        elif g in gds_used:
            errors.append(f'{what}: gds {g} already used by {gds_used[g]}')
        else:
            gds_used[g] = what
        lo, up = k.get('lower'), k.get('upper')
        cn = {c.get('name'): c for c in conductors if isinstance(c, dict)}
        for role, v in (('lower', lo), ('upper', up)):
            if v not in cn:
                errors.append(f'{what}: {role} conductor {v!r} is not defined')
        if lo in cn and up in cn:
            a, b = cn[lo].get('level'), cn[up].get('level')
            if isinstance(a, int) and isinstance(b, int) and not a < b:
                errors.append(f'{what}: lower {lo} (level {a}) must be below upper {up} (level {b})')
        _value_block(k.get('resistance_per_cut'), 'resistance_per_cut', what, errors)
    rec = raw.get('recorded_only') or {}
    if not isinstance(rec, dict):
        errors.append('recorded_only: must be an object')
        rec = {}
    for group in ('semiconductor', 'contacts'):
        for n, g in (rec.get(group) or {}).items():
            if not _gds_ok(g):
                errors.append(f'recorded_only.{group}.{n}: invalid gds {g!r}')
            elif g in gds_used:
                errors.append(f'recorded_only.{group}.{n}: gds {g} already used by {gds_used[g]}')
            else:
                gds_used[g] = f'recorded layer {n}'
    for m in MARKER_DEFAULTS:
        if m in gds_used:
            warnings.append(f'{gds_used[m]} uses {m}, a default terminal-marker layer: choose other marker layers in the dialog')
    return errors, warnings


def digest(raw):
    """SHA-256 of the normalised profile (sorted keys, compact): identical content gives the identical digest."""
    return hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf8')).hexdigest()


def read_profile(path):
    """Parse a profile file as data (size limit, duplicate keys refused). Returns (raw dict, file bytes)."""
    p = Path(path)
    if not p.is_file():
        raise ProfileError([f'file not found: {p}'])
    data = p.read_bytes()
    if len(data) > MAX_BYTES:
        raise ProfileError([f'file larger than {MAX_BYTES} bytes'], p.name)
    try:
        raw = json.loads(data.decode('utf8'), object_pairs_hook=_no_duplicate_keys)
    except ProfileError as exc:
        raise ProfileError(exc.errors, p.name)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProfileError([f'not valid UTF-8 JSON: {exc}'], p.name)
    return raw, data


def load_profile(source, value_set='nominal', *, builtin=False):
    """TechnologyStack from a v2 profile (path or parsed dict). builtin=True only for files shipped in profiles/verified."""
    if isinstance(source, dict):
        raw, data, path = source, json.dumps(source, sort_keys=True).encode('utf8'), None
    else:
        raw, data = read_profile(source); path = str(Path(source))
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
        t_um = t['value'] * UNITS['thickness'][t['unit']] if t else None
        if t is None:
            missing.append(f"{c['name']} thickness (volume-averaged J unavailable)")
        e = c.get('elevation')
        elev = dict(bottom=float(e['bottom']), top=float(e['top']), basis=e.get('basis', 'profile')) if e else None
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
    return float(v) if v is not None else None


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
