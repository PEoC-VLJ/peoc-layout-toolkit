"""rc6 configuration hardening (docs/directives/SA-009_final_acceptance.md, release conditions 1-3), headless parts:
total number checks (no OverflowError), side-effect-free staging of an unregistered profile, nested source types.
The dialog-side parts (atomic refusal with registry and controls unchanged, export re-check after the modal file
dialog) are exercised in tools/rc6/gui_session_rc6.py."""
import json
import shutil

import pytest

from klayout_power_switch_extractor.profiles.registry import Registry, VERIFIED_DIR
from klayout_power_switch_extractor.ui import settings_validation as SV

GF = VERIFIED_DIR / 'gf180mcu_1p6m_tm9k_mimB.json'


@pytest.mark.parametrize('v', [10 ** 400, -10 ** 400, float('nan'), float('inf'), True, '1.0', None, [1]])
def test_non_finite_or_unrepresentable_numbers_are_refused_without_raising(v):
    P = []
    assert SV.finite_number(v) is None
    assert SV.check_number(P, v, 0.01, 10.0, 'mesh_um') is None
    assert len(P) == 1 and 'finite number' in P[0]


def test_numbers_in_range_pass_and_out_of_range_are_not_clamped():
    P = []
    assert SV.check_number(P, 2, 0.01, 10.0, 'x') == 2.0 and P == []
    assert SV.check_number(P, 10 ** 30, 0.01, 10.0, 'x') is None and 'not clamped' in P[0]


@pytest.mark.parametrize('v', [10 ** 400, -1, 3, True, 1.0, '1'])
def test_index_and_int_range_refuse_bad_values(v):
    P = []
    assert SV.check_index(P, v, 3, 'solver') is None
    assert SV.check_int_range(P, v, 1, 2, 'segments') is None
    assert len(P) == 2


@pytest.mark.parametrize('src, n', [
    (None, 0), ({}, 0),
    ([], 1), ('x', 1),
    ({'path': 12}, 1), ({'path': ['a']}, 1), ({'cell': {}}, 1),
    ({'sha256': 'abc'}, 1), ({'sha256': 'A' * 64}, 1), ({'geometry_snapshot': 5}, 1),
    ({'unsaved_edits': 'no'}, 1),
    ({'path': 'a.gds', 'sha256': 'a' * 64, 'cell': 'TOP', 'geometry_snapshot': '0' * 64, 'unsaved_edits': False}, 0),
])
def test_malformed_source_metadata_is_reported(src, n):
    assert len(SV.source_problems(src)) == n


def _pr(reg_entry_digest, vs='nominal', path=None):
    return dict(profile_id='gf180', digest=reg_entry_digest, value_set=vs, path=path)


def test_stage_profile_has_no_side_effect_and_matches_digest(tmp_path):
    p = tmp_path / 'user.json'; shutil.copyfile(GF, p)
    reg = Registry()
    entry, _ = reg.stage_file(str(p))
    assert reg.user == []                                         # staging registers nothing
    spec, staged, P = SV.stage_profile([], _pr(entry['digest'], path=str(p)), reg)
    assert P == [] and staged['digest'] == entry['digest'] and spec['key'] == f"user:{entry['digest'][:12]}:nominal"
    assert reg.user == []
    reg.commit(staged)
    assert [s for _, s in reg.entries() if s['key'] == spec['key']] == [spec]   # the committed entry gives the same spec


def test_stage_profile_refusals(tmp_path):
    p = tmp_path / 'user.json'; shutil.copyfile(GF, p)
    reg = Registry()
    dg = reg.stage_file(str(p))[0]['digest']
    cases = [
        (_pr('0' * 64, path=str(p)), 'has digest'),                   # different content
        (_pr(dg, vs='target', path=str(p)), 'no complete value set'),
        (_pr(dg, path=str(tmp_path / 'missing.json')), 'not available'),
        (_pr(dg, path=7), 'profile.path'),
        (dict(digest=5, value_set='nominal'), 'must be text'),
        ([], 'must be an object'),
    ]
    bad = tmp_path / 'bad.json'
    raw = json.loads(p.read_text(encoding='utf8')); raw['conductors'] = 'x'
    bad.write_text(json.dumps(raw), encoding='utf8')
    cases.append((_pr(dg, path=str(bad)), 'refused'))
    for pr, why in cases:
        spec, staged, P = SV.stage_profile([], pr, reg)
        assert spec is None and staged is None and len(P) == 1 and why in P[0], (pr, P)
    assert reg.user == []


def test_import_file_still_registers():
    reg = Registry()
    entry, _ = reg.import_file(str(GF))
    assert reg.user == [entry]
    reg.import_file(str(GF))
    assert len(reg.user) == 1
