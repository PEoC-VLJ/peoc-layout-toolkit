"""Profile registry for the dialog and the background worker (SA-009).

Built-in profiles: IHP SG13G2 (canonical v1 file, loaded unchanged through profiles.canonical) and the verified GF180MCU
1P6M/TM9K profile (v2). User profiles: v2 JSON files imported in the dialog (always USER_DEFINED_UNVERIFIED or lower).
A profile SPEC (key, path, expected digest) travels with every job; the worker rebuilds the stack from it and refuses a
digest mismatch, so a result can never belong to a different profile than the one selected.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from .canonical import load_canonical, SG13G2_PROFILE
from .technology import load_profile, read_profile, validate, digest, ProfileError, SCHEMA

VERIFIED_DIR = Path(__file__).parent / 'verified'
VALUE_SET_TEXT = dict(target='target (nominal)', nominal='nominal (TYP)', min='min bound', max='max bound')
BUILTIN = [
    dict(family='sg13g2', kind='v1', path=SG13G2_PROFILE, value_sets=('target', 'min', 'max')),
    dict(family='gf180mcu_1p6m_tm9k_mimB', kind='v2', path=VERIFIED_DIR / 'gf180mcu_1p6m_tm9k_mimB.json', value_sets=('nominal', 'max')),
]


def _v1_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _label_v1(path, value_set):
    raw = json.loads(Path(path).read_text(encoding='utf8'))
    src = raw.get('source', {})
    return (f"{raw.get('technology', raw['profile_id'])} - {src.get('document', 'profile')} Rev. {src.get('revision', '?')}, "
            f"{VALUE_SET_TEXT.get(value_set, value_set)} [verified]")


class Registry:
    def __init__(self):
        self.user = []            # [dict(family, path, digest, name, value_sets)]

    # --------------------------------------------------------------------- entries shown in the selector
    def entries(self):
        """[(label, spec)] spec = dict(key, kind, path, value_set, digest)."""
        out = []
        for b in BUILTIN:
            for vs in b['value_sets']:
                if b['kind'] == 'v1':
                    label = _label_v1(b['path'], vs); dg = _v1_digest(b['path'])
                else:
                    raw, _ = read_profile(b['path'])
                    label = f"{raw['name']}, {VALUE_SET_TEXT.get(vs, vs)} [verified]"; dg = digest(raw)
                out.append((label, dict(key=f"{b['family']}:{vs}", kind=b['kind'], path=str(b['path']), value_set=vs, digest=dg, builtin=True)))
        for u in self.user:
            for vs in u['value_sets']:
                out.append((f"{u['name']}, {VALUE_SET_TEXT.get(vs, vs)} [USER-DEFINED, unverified]",
                            dict(key=f"user:{u['digest'][:12]}:{vs}", kind='v2', path=u['path'], value_set=vs, digest=u['digest'], builtin=False)))
        return out

    def import_file(self, path):
        """Validate a user profile file. Returns (entry dict, warnings). Raises ProfileError with every problem."""
        raw, _ = read_profile(path)
        errors, warnings = validate(raw)
        if errors:
            raise ProfileError(errors, Path(path).name)
        dg = digest(raw)
        vs = [v for v in ('nominal', 'min', 'max') if _complete(raw, v)]
        stack = load_profile(path, vs[0])                   # full build check (raises on any problem)
        entry = dict(family=raw['profile_id'], path=str(Path(path).resolve()), digest=dg, name=raw['name'], value_sets=vs,
                     validation_state=stack.classification)
        self.user = [u for u in self.user if u['digest'] != dg] + [entry]
        return entry, warnings + stack.provenance.get('warnings', [])


def _complete(raw, vs):
    return all(c['sheet_resistance'].get(vs) is not None for c in raw['conductors']) and \
        all(k['resistance_per_cut'].get(vs) is not None for k in raw.get('cuts', []))


def make_stack(spec):
    """TechnologyStack for a spec (dict, or a legacy key string 'sg13g2:target'); verifies the digest."""
    if isinstance(spec, str):
        family, vs = spec.split(':')[0], spec.split(':')[-1]
        if family != 'sg13g2':
            raise ProfileError([f'profile key {spec!r} needs a full profile specification (path and digest)'])
        spec = dict(key=spec, kind='v1', path=str(SG13G2_PROFILE), value_set=vs, digest=_v1_digest(SG13G2_PROFILE), builtin=True)
    if spec['kind'] == 'v1':
        dg = _v1_digest(spec['path'])
        if spec.get('digest') and dg != spec['digest']:
            raise ProfileError([f"profile file changed since it was selected (digest {dg[:12]} != {spec['digest'][:12]})"])
        st = load_canonical(spec['path'], value_set=spec['value_set'])
        return replace(st, provenance=dict(st.provenance, profile_digest=dg, validation_state='CANONICAL_VERIFIED'))
    raw, _ = read_profile(spec['path'])
    dg = digest(raw)
    if spec.get('digest') and dg != spec['digest']:
        raise ProfileError([f"profile file changed since it was selected (digest {dg[:12]} != {spec['digest'][:12]}); import it again"])
    return load_profile(spec['path'], spec['value_set'], builtin=bool(spec.get('builtin')) and Path(spec['path']).parent == VERIFIED_DIR)


__all__ = ['Registry', 'make_stack', 'BUILTIN', 'SCHEMA', 'ProfileError']
