"""SA-009 WP3 / test E: user-defined profiles are validated data; malformed or contradictory profiles are refused before
any solve, a missing optional field disables only its capability, and nothing falls back to SG13G2 values."""
import copy
import json
from pathlib import Path

import pytest

from klayout_power_switch_extractor.profiles.technology import (load_profile, validate, digest, ProfileError, capability_report,
                                                                 read_profile)

ROOT = Path(__file__).resolve().parents[1]
SYN = json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8'))


def P(**changes):
    raw = copy.deepcopy(SYN)
    for path, value in changes.items():
        node = raw
        keys = path.split('__')
        for k in keys[:-1]:
            node = node[int(k)] if k.isdigit() else node[k]
        last = keys[-1]
        if value is DELETE:
            del node[int(last) if last.isdigit() else last]
        else:
            node[int(last) if last.isdigit() else last] = value
    return raw


DELETE = object()


def errors(raw):
    return validate(raw)[0]


def test_valid_synthetic_profile_and_unit_conversion():
    s = load_profile(copy.deepcopy(SYN))
    assert s.conductors['UpperMetal'].sheet_resistance_ohm_sq == pytest.approx(0.030)      # mohm/sq
    assert s.conductors['LowerMetal'].thickness_um == pytest.approx(0.5)                  # nm
    assert s.cuts['Cut12'].lower == 'LowerMetal' and s.provenance['profile_digest'] == digest(SYN)


@pytest.mark.parametrize('change, message', [
    (dict(conductors__0__sheet_resistance__unit='ohm/square'), "unit 'ohm/square' not accepted"),
    (dict(conductors__0__sheet_resistance__nominal=-0.1), 'finite positive'),
    (dict(conductors__0__sheet_resistance__nominal=0), 'finite positive'),
    (dict(conductors__0__sheet_resistance__nominal=float('nan')), 'finite positive'),
    (dict(conductors__0__sheet_resistance__nominal='0.08'), 'finite positive'),
    (dict(conductors__1__gds='211/0'), 'already used'),
    (dict(cuts__0__gds='213/0'), 'already used'),
    (dict(conductors__1__name='LowerMetal'), 'duplicate name'),
    (dict(cuts__0__upper='Metal9'), "upper conductor 'Metal9' is not defined"),
    (dict(cuts__0__lower='UpperMetal', cuts__0__upper='LowerMetal'), 'must be below'),
    (dict(conductors__1__level=1), 'level 1 already used'),
    (dict(conductors__0__gds='211'), 'layer/datatype'),
    (dict(conductors__0__gds='70000/0'), 'layer/datatype'),
    (dict(cuts__0__resistance_per_cut__unit='mohm'), 'not accepted'),
    (dict(conductors__0__thickness__unit='mil'), 'thickness must be'),
    (dict(conductors__0__sheet_resistance__max=0.01), 'max 0.01 < nominal'),
    (dict(schema='peoc.technology.canonical/1'), 'schema must be'),
    (dict(silicon_validation='VALIDATED'), 'cannot be declared'),
    (dict(em={'Metal1': 1.0}), 'EM rules are not supported'),
    (dict(source=DELETE), 'source.description'),
    (dict(reference_conditions=DELETE), 'temperature_C'),
    (dict(conductors=[]), 'non-empty list'),
    (dict(recorded_only={'semiconductor': {'X': '211/0'}}), 'already used'),
])
def test_malformed_profiles_are_refused_with_a_reason(change, message):
    errs = errors(P(**change))
    assert any(message in e for e in errs), errs
    with pytest.raises(ProfileError):
        load_profile(P(**change))


def test_contradictory_stack_order_from_elevations():
    raw = P(conductors__0__elevation={'unit': 'um', 'bottom': 1.0, 'top': 1.5}, conductors__1__elevation={'unit': 'um', 'bottom': 1.2, 'top': 1.6})
    assert any('stack order' in e for e in errors(raw))


def test_missing_thickness_disables_only_the_volume_current_of_that_layer():
    s = load_profile(copy.deepcopy(SYN))
    caps = capability_report(s)['capabilities']
    assert caps['passive_extraction']['status'] == 'AVAILABLE'
    assert caps['volume_current']['status'] == 'PARTIAL' and caps['volume_current']['missing'] == ['UpperMetal']
    assert caps['em_screening']['status'] == 'NOT_AVAILABLE' and caps['native_2p5d']['status'] == 'NOT_AVAILABLE'
    assert caps['nonlinear_device']['status'] == caps['optimisation']['status'] == 'NOT_AVAILABLE'


def test_imported_file_cannot_claim_verified_status(tmp_path):
    f = tmp_path / 'p.json'; f.write_text(json.dumps(P(validation_state='CANONICAL_VERIFIED')), encoding='utf8')
    s = load_profile(f)
    assert s.classification == 'USER_DEFINED_UNVERIFIED' and 'ignored for an imported file' in ' '.join(s.provenance['warnings'])
    f2 = tmp_path / 'q.json'; f2.write_text(json.dumps(P(validation_state='USER_DEFINED_UNVERIFIED')), encoding='utf8')
    assert load_profile(f2).classification == 'USER_DEFINED_UNVERIFIED'


def test_unpublished_value_set_is_refused_not_borrowed():
    with pytest.raises(ProfileError, match="value set 'min' is not available"):
        load_profile(copy.deepcopy(SYN), 'min')


def test_file_level_refusals(tmp_path):
    dup = tmp_path / 'dup.json'; dup.write_text('{"schema": "a", "schema": "b"}', encoding='utf8')
    with pytest.raises(ProfileError, match='duplicate JSON key'):
        read_profile(dup)
    bad = tmp_path / 'bad.json'; bad.write_text('{"schema": ', encoding='utf8')
    with pytest.raises(ProfileError, match='not valid UTF-8 JSON'):
        read_profile(bad)
    big = tmp_path / 'big.json'; big.write_bytes(b' ' * 1_000_001)
    with pytest.raises(ProfileError, match='larger than'):
        read_profile(big)


def test_code_in_a_profile_is_only_text():
    raw = P(name="__import__('os').system('echo pwned')", notes=["exec('x=1')"])
    s = load_profile(raw)                     # loads as text; nothing is evaluated
    assert s.provenance['name'].startswith('__import__')


def test_marker_layer_collision_is_reported():
    w = validate(P(conductors__0__gds='9000/0'))[1]
    assert any('default terminal-marker layer' in x for x in w)


def test_digest_is_independent_of_formatting_and_key_order():
    a = copy.deepcopy(SYN); b = json.loads(json.dumps(SYN, indent=4, sort_keys=True))
    assert digest(a) == digest(b) and digest(P(conductors__0__sheet_resistance__nominal=0.081)) != digest(a)
