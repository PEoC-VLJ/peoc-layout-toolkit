"""Canonical (specification-traceable) technology stacks for probe extraction (SA-002).

Only files with schema 'peoc.technology.canonical/1' and canonical=true load as
CANONICAL. The older illustrative profiles in profiles/data are refused here, so
they cannot be used by accident in the canonical mode. An illustrative stack is
possible only through `illustrative_stack`, and every result made with it is
labelled ILLUSTRATIVE.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import hashlib
import json

SCHEMA = 'peoc.technology.canonical/1'
CANONICAL_DIR = Path(__file__).parent / 'canonical'
SG13G2_PROFILE = CANONICAL_DIR / 'ihp_sg13g2_spec_rev1p2.json'


@dataclass(frozen=True)
class ConductorLayer:
    name: str
    gds: str
    sheet_resistance_ohm_sq: float
    thickness_um: float | None
    source: str
    tc1_ppm_per_k: float | None = None     # recorded (SA-004: optional BEOL temperature model)
    em_limits: tuple = ()                  # published EM limits (SA-004 screening), dicts as in the profile
    elevation_um: dict | None = None       # DERIVED planar elevations (2.5D view only)


@dataclass(frozen=True)
class CutLayer:
    name: str
    gds: str
    lower: str
    upper: str
    resistance_ohm: float
    source: str
    em_limits: tuple = ()


@dataclass(frozen=True)
class TechnologyStack:
    profile_id: str
    classification: str            # CANONICAL | ILLUSTRATIVE
    value_set: str                 # target | min | max
    conductors: dict               # name -> ConductorLayer
    cuts: dict                     # name -> CutLayer
    semiconductor: dict            # recorded-only layers used for path diagnostics: name -> gds
    semiconductor_cuts: dict       # name -> gds (e.g. Cont), diagnostics only
    provenance: dict = field(default_factory=dict)

    def conductor_by_gds(self, gds):
        for c in self.conductors.values():
            if c.gds == gds:
                return c
        return None

    def electrical(self):
        """physical_network-style mapping {'layers': {gds: Rs}, 'bridges': [...]}"""
        return dict(layers={c.gds: c.sheet_resistance_ohm_sq for c in self.conductors.values()},
                    bridges=[dict(cut=k.gds, lower=self.conductors[k.lower].gds, upper=self.conductors[k.upper].gds,
                                  resistance_ohm_per_cut=k.resistance_ohm) for k in self.cuts.values()],
                    material_metadata=dict(profile_id=self.profile_id, classification=self.classification,
                                           value_set=self.value_set, **self.provenance))


def load_canonical(path=SG13G2_PROFILE, value_set='target', *, data=None):
    """Load a canonical profile. value_set: 'target' (nominal), or 'min'/'max'
    (specification bounds, not statistical corners). data: the exact file bytes already read and verified by the
    caller (SA-009-C1: no second, independent read)."""
    raw = Path(path).read_bytes() if data is None else bytes(data)
    profile = json.loads(raw)
    if profile.get('schema') != SCHEMA or profile.get('canonical') is not True:
        raise ValueError(f'{Path(path).name} is not a canonical technology profile (schema {SCHEMA!r}); '
                         'illustrative profiles are not accepted in canonical mode')
    if value_set not in ('target', 'min', 'max'):
        raise ValueError('value_set must be target, min or max')
    src = profile['source']
    for key in ('document', 'revision', 'pdk_commit', 'pdf_sha256'):
        if not src.get(key):
            raise ValueError(f'Canonical profile lacks source.{key}')

    def pick(entry, what):
        for key in ('spec_name', 'section', 'page', 'unit'):
            if entry.get(key) in (None, ''):
                raise ValueError(f'{what}: missing {key}')
        value = entry.get(value_set)
        if value is None:
            raise ValueError(f'{what}: no {value_set} value in the specification')
        return float(value), f"{entry['spec_name']} (§{entry['section']}, p.{entry['page']}, {value_set})"

    scale = {'ohm/sq': 1.0, 'ohm/cut': 1.0}
    conductors = {}
    for name, c in profile['conductors'].items():
        rs, ref = pick(c['sheet_resistance'], f'{name} sheet resistance')
        rs *= scale[c['sheet_resistance']['unit']]
        t = c.get('thickness', {}).get('target')
        em = c.get('electromigration', {})
        conductors[name] = ConductorLayer(name, c['gds'], rs, None if t is None else float(t) / 1000.0, ref,
                                          c.get('tc1', {}).get('target'),
                                          tuple(dict(l, conditions=em.get('conditions'), section=em.get('section'), page=em.get('page'))
                                                for l in em.get('limits', [])),
                                          c.get('elevation_um'))
    cuts = {}
    for name, k in profile['cuts'].items():
        r, ref = pick(k['resistance_per_cut'], f'{name} resistance')
        if k['lower'] not in conductors or k['upper'] not in conductors:
            raise ValueError(f'{name}: landing layer not defined')
        em = k.get('electromigration', {})
        cuts[name] = CutLayer(name, k['gds'], k['lower'], k['upper'], r, ref,
                              tuple(dict(l, conditions=em.get('conditions'), section=em.get('section'), page=em.get('page'))
                                    for l in em.get('limits', [])))
    semi = profile.get('semiconductor_recorded_only', {}).get('layers', {})
    return TechnologyStack(profile['profile_id'], 'CANONICAL', value_set, conductors, cuts,
                           {k: v for k, v in semi.items() if k != 'Cont'}, {'Cont': semi['Cont']} if 'Cont' in semi else {},
                           dict(profile_sha256=hashlib.sha256(raw).hexdigest(), source=src,
                                profile_path=str(Path(path)),
                                contact_em=profile.get('semiconductor_recorded_only', {}).get('contact_em'),
                                missing_parameters=profile.get('missing_parameters', []),
                                reference_temperature_c=profile.get('reference_conditions', {}).get('temperature_C')))


def illustrative_stack(profile_id, conductors, cuts, *, semiconductor=None, semiconductor_cuts=None, note):
    """Explicitly illustrative stack (e.g. GF180 without a verified spec table).

    conductors: {name: (gds, R_sheet)}; cuts: {name: (gds, lower, upper, R_cut)}.
    """
    if not note:
        raise ValueError('An illustrative stack must state why its values are illustrative')
    return TechnologyStack(profile_id, 'ILLUSTRATIVE', 'illustrative',
                           {n: ConductorLayer(n, g, float(r), None, 'ILLUSTRATIVE') for n, (g, r) in conductors.items()},
                           {n: CutLayer(n, g, lo, up, float(r), 'ILLUSTRATIVE') for n, (g, lo, up, r) in cuts.items()},
                           dict(semiconductor or {}), dict(semiconductor_cuts or {}), dict(note=note))


def stack_at_temperature(stack, temperature_c, model='reference'):
    """BEOL temperature model (SA-004 s.6). 'reference': the published 27 C values are used
    unchanged (default; recorded). 'tc1': R_s(T) = R_s(27 C) * (1 + TC1 (T - 27 C)) for every
    metal with a published TC1, inside its published validity range (-40..125 C). Via/contact
    resistances have no published temperature coefficient (profile missing_parameters) and stay
    at their reference value; this is recorded, not hidden."""
    from dataclasses import replace
    t_ref = float(stack.provenance.get('reference_temperature_c') or 27.0)
    if model == 'reference':
        return stack, dict(model='reference', reference_temperature_c=t_ref, simulation_temperature_c=temperature_c,
                           applied=False, note='Metal and via resistances at the published reference temperature; TC1 recorded, not applied.')
    if model != 'tc1':
        raise ValueError(f'Unknown BEOL temperature model {model!r}')
    if not -40.0 <= temperature_c <= 125.0:
        raise ValueError(f'TC1 validity range is -40..125 C; {temperature_c} C requested')
    cond, factors = {}, {}
    for n, c in stack.conductors.items():
        if c.tc1_ppm_per_k is None:
            raise ValueError(f'{n}: no published TC1; tc1 temperature model not applicable')
        f = 1.0 + c.tc1_ppm_per_k * 1e-6 * (temperature_c - t_ref)
        factors[n] = f
        cond[n] = replace(c, sheet_resistance_ohm_sq=c.sheet_resistance_ohm_sq * f, source=c.source + f'; TC1-scaled to {temperature_c} C')
    new = replace(stack, conductors=cond, provenance=dict(stack.provenance, beol_temperature_c=temperature_c, beol_temperature_model='tc1'))
    return new, dict(model='tc1', reference_temperature_c=t_ref, simulation_temperature_c=temperature_c, applied=True,
                     sheet_resistance_factors=factors, vias='unchanged: no published via/contact temperature coefficient')
