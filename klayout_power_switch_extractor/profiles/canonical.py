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


@dataclass(frozen=True)
class CutLayer:
    name: str
    gds: str
    lower: str
    upper: str
    resistance_ohm: float
    source: str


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


def load_canonical(path=SG13G2_PROFILE, value_set='target'):
    """Load a canonical profile. value_set: 'target' (nominal), or 'min'/'max'
    (specification bounds, not statistical corners)."""
    raw = Path(path).read_bytes()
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
        conductors[name] = ConductorLayer(name, c['gds'], rs, None if t is None else float(t) / 1000.0, ref)
    cuts = {}
    for name, k in profile['cuts'].items():
        r, ref = pick(k['resistance_per_cut'], f'{name} resistance')
        if k['lower'] not in conductors or k['upper'] not in conductors:
            raise ValueError(f'{name}: landing layer not defined')
        cuts[name] = CutLayer(name, k['gds'], k['lower'], k['upper'], r, ref)
    semi = profile.get('semiconductor_recorded_only', {}).get('layers', {})
    return TechnologyStack(profile['profile_id'], 'CANONICAL', value_set, conductors, cuts,
                           {k: v for k, v in semi.items() if k != 'Cont'}, {'Cont': semi['Cont']} if 'Cont' in semi else {},
                           dict(profile_sha256=hashlib.sha256(raw).hexdigest(), source=src,
                                profile_path=str(Path(path))))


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
