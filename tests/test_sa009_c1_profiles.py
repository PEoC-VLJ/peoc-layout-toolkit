"""SA-009-C1 (C1.1, C1.2): canonical physical layer identity and total validation of user profiles.

Before the correction (docs/SA-009/corrections_c1/findings_before.json): GDS aliases such as '0211/0' were accepted next
to '211/0'; list-typed fields raised TypeError/AttributeError instead of a refusal; a 100 um elevation over a 0.5 um
thickness passed; NaN tokens were accepted when reading; the worker re-read the profile file after verification."""
import copy
import json
import random
import shutil
from pathlib import Path

import pytest
import klayout.db as db

from klayout_power_switch_extractor.profiles.technology import (validate, load_profile, read_profile, ProfileError, layer_id,
                                                                 canonical_gds, process_roles)
from klayout_power_switch_extractor.profiles.registry import Registry, make_stack, freeze_spec
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec

ROOT = Path(__file__).resolve().parents[1]
SYN = json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8'))


def mutate(path, value):
    raw = copy.deepcopy(SYN); node = raw
    keys = path.split('.')
    for k in keys[:-1]:
        node = node[int(k)] if k.isdigit() else node[k]
    node[int(keys[-1]) if keys[-1].isdigit() else keys[-1]] = value
    return raw


def refused(raw, text=None):
    errs, _ = validate(raw)
    assert errs, 'expected a refusal'
    if text:
        assert any(text in e for e in errs), errs
    with pytest.raises(ProfileError):
        load_profile(raw)
    return errs


# ---------------------------------------------------------------------------------------------- C1.1 layer identity
@pytest.mark.parametrize('path, value, text', [
    ('conductors.1.gds', '0211/0', 'not canonical'),            # leading-zero alias of conductor 0
    ('conductors.1.gds', '211/00', 'not canonical'),
    ('conductors.1.gds', ' 211/0', 'not canonical'),            # whitespace alias
    ('conductors.1.gds', '211 / 0', 'not canonical'),
    ('cuts.0.gds', '0211/00', 'not canonical'),                 # cut aliasing a conductor
    ('recorded_only', {'contacts': {'C': '211/000'}}, 'not canonical'),
    ('recorded_only', {'semiconductor': {'X': '212/0'}}, 'already used'),   # recorded role equal to a cut
    ('conductors.1.gds', '211/0', 'already used'),
])
def test_layer_aliases_and_duplicates_across_all_roles_are_refused(path, value, text):
    refused(mutate(path, value), text)


def test_layer_identity_helpers():
    assert canonical_gds('211/0') == (211, 0) and canonical_gds('0211/0') is None and canonical_gds('211/0 ') is None
    assert layer_id('0211 / 0') == (211, 0) and layer_id('9000/0') == (9000, 0) and layer_id('x/0') is None and layer_id('70000/0') is None
    assert set(process_roles(load_profile(copy.deepcopy(SYN)))) == {(211, 0), (212, 0), (213, 0)}


@pytest.mark.parametrize('marker', ['0211/0', '211/00', ' 211 / 0', '212/0'])
def test_engine_refuses_a_marker_that_aliases_a_process_layer(marker):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(211, 0)).insert(db.DBox(0, 0, 10, 1)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(9, 0, 10, 1))
    r = extract_probe_resistance(ly, load_profile(copy.deepcopy(SYN)), ProbeSpec(marker, 'LowerMetal'), ProbeSpec('9001/0', 'LowerMetal'),
                                 cell_name='TOP', mesh_size_um=0.5)
    assert r['status'] == 'MARKER_COLLISION' and 'resistance' not in r


def test_engine_refuses_an_unparseable_marker():
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP'); top.shapes(ly.layer(211, 0)).insert(db.DBox(0, 0, 10, 1))
    r = extract_probe_resistance(ly, load_profile(copy.deepcopy(SYN)), ProbeSpec('abc', None), ProbeSpec('9001/0', None), cell_name='TOP')
    assert r['status'] == 'INVALID_MARKER'


# ---------------------------------------------------------------------------------------------- C1.2 total validation
@pytest.mark.parametrize('path, value', [
    ('conductors.0.sheet_resistance.unit', []), ('cuts.0.lower', []), ('conductors.0.name', []),
    ('recorded_only', {'contacts': ['33/0']}), ('recorded_only', ['x']), ('recorded_only', {'contacts': {'C': 33}}),
    ('conductors.0.level', 1.5), ('conductors.0.level', True), ('conductors.0.level', 0), ('conductors.0.level', 10 ** 30),
    ('conductors.0.sheet_resistance.nominal', True), ('conductors.0.sheet_resistance.nominal', 10 ** 400),
    ('conductors.0.sheet_resistance.nominal', float('nan')), ('conductors.0.sheet_resistance.nominal', float('inf')),
    ('conductors.0.sheet_resistance', [0.08]), ('conductors.0.sheet_resistance', None),
    ('conductors.0.gds', 211), ('conductors.0', 'x'), ('conductors', {'a': 1}), ('cuts', {'a': 1}), ('cuts.0', []),
    ('conductors.0.thickness', [1]), ('conductors.0.thickness', {'unit': [], 'value': 1}), ('conductors.0.thickness', {'unit': 'um', 'value': 'x'}),
    ('conductors.0.elevation', {'unit': 'um', 'bottom': 'a', 'top': 1}), ('conductors.0.elevation', [0, 1]),
    ('source', ['x']), ('source', {'description': 5}), ('reference_conditions', [27]), ('reference_conditions', {'temperature_C': 'hot'}),
    ('validation_state', []), ('notes', 'x'), ('notes', [1]), ('stack_variant', 5), ('profile_id', []), ('name', {}),
    ('cuts.0.resistance_per_cut.unit', {}), ('cuts.0.upper', None),
])
def test_malformed_types_are_refused_not_raised(path, value):
    refused(mutate(path, value))


def test_contradictory_thickness_and_elevation_is_refused_consistent_pair_accepted():
    refused(mutate('conductors.0.elevation', {'unit': 'um', 'bottom': 0.0, 'top': 100.0}), 'contradicts thickness')
    ok = mutate('conductors.0.elevation', {'unit': 'um', 'bottom': 1.0, 'top': 1.5})       # thickness 500 nm = 0.5 um
    assert validate(ok)[0] == []


@pytest.mark.parametrize('token', ['NaN', 'Infinity', '-Infinity'])
def test_non_finite_json_tokens_are_refused_at_read(tmp_path, token):
    f = tmp_path / 'p.json'; f.write_text(json.dumps(SYN).replace('"nominal": 0.08', f'"nominal": {token}'), encoding='utf8')
    with pytest.raises(ProfileError, match='non-finite JSON value'):
        read_profile(f)


def test_fuzzed_mutations_never_escape_as_unhandled_errors():
    rng = random.Random(20261203)
    junk = [None, True, 0, -1, 1.5, 10 ** 400, '', 'x', '0211/0', [], [1], {}, {'a': []}, float('nan')]

    def paths(node, pre=''):
        if isinstance(node, dict):
            for k, v in node.items():
                yield f'{pre}{k}'; yield from paths(v, f'{pre}{k}.')
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield f'{pre}{i}'; yield from paths(v, f'{pre}{i}.')
    all_paths = list(paths(SYN))
    for _ in range(600):
        raw = mutate(rng.choice(all_paths), rng.choice(junk))
        errs, _ = validate(raw)                       # must never raise
        try:
            load_profile(raw)
        except ProfileError:
            pass
        assert isinstance(errs, list)


def test_registry_import_refuses_malformed_file_with_profile_error_only(tmp_path):
    f = tmp_path / 'bad.json'; f.write_text(json.dumps(mutate('cuts.0.lower', [])), encoding='utf8')
    with pytest.raises(ProfileError):
        Registry().import_file(f)


def test_worker_builds_from_the_frozen_bytes_not_from_a_second_read(tmp_path):
    f = tmp_path / 'p.json'; shutil.copyfile(ROOT / 'Examples/sa009/synthetic_two_metal_profile.json', f)
    reg = Registry(); reg.import_file(f)
    spec = next(s for _, s in reg.entries() if s['key'].startswith('user:') and s['value_set'] == 'nominal')
    frozen = freeze_spec(spec)
    raw = json.loads(f.read_text(encoding='utf8')); raw['conductors'][0]['sheet_resistance']['nominal'] = 0.5
    f.write_text(json.dumps(raw), encoding='utf8')       # file changed AFTER the job was frozen
    st = make_stack(frozen)                             # worker: embedded bytes, digest verified
    assert st.conductors['LowerMetal'].sheet_resistance_ohm_sq == pytest.approx(0.08)
    with pytest.raises(ProfileError, match='changed since it was selected'):
        freeze_spec(spec)                               # a new launch sees the change and refuses
    tampered = dict(frozen, content=frozen['content'].replace('0.08', '0.09'))
    with pytest.raises(ProfileError, match='changed since it was selected'):
        make_stack(tampered)                            # embedded bytes must match the digest


def test_sg13g2_frozen_spec_reproduces_the_canonical_stack():
    spec = next(s for _, s in Registry().entries() if s['key'] == 'sg13g2:target')
    a = make_stack(freeze_spec(spec)); b = make_stack('sg13g2:target')
    assert {n: c.sheet_resistance_ohm_sq for n, c in a.conductors.items()} == {n: c.sheet_resistance_ohm_sq for n, c in b.conductors.items()}
    assert a.provenance['profile_digest'] == spec['digest']
