"""SA-009 WP4: the background worker rebuilds exactly the selected profile (spec + digest), records the digest in the
result, refuses a profile that changed after selection, and reports EM as NOT_AVAILABLE for profiles without EM rules."""
import json
import shutil
from pathlib import Path

import pytest

from klayout_power_switch_extractor.ui.extraction_job import compute, worker_main
from klayout_power_switch_extractor.profiles.registry import Registry, make_stack
from klayout_power_switch_extractor.profiles.technology import ProfileError

ROOT = Path(__file__).resolve().parents[1]
STRIP = ROOT / 'Examples/sa009/gf180/strip_metal1.gds'
SYN = ROOT / 'Examples/sa009/synthetic_two_metal_profile.json'


def gf180_spec():
    return next(s for _, s in Registry().entries() if s['key'] == 'gf180mcu_1p6m_tm9k_mimB:nominal')


def job(tmp_path, profile, gds=STRIP, a='Metal1', b='Metal1', **kw):
    j = dict(mode='passive', gds=str(gds), source_path=str(gds), cell='TOP', tech_key=profile['key'], profile=profile,
             probe_a=['9000/0', a], probe_b=['9001/0', b], mesh_um=0.104, method='direct', common=False,
             excitation={'current_a': 1e-3}, result=str(tmp_path / 'result.pkl'), error=str(tmp_path / 'error.txt'),
             status=str(tmp_path / 'status.txt'))
    j.update(kw)
    return j


def test_gf180_profile_through_the_worker_path():
    spec = gf180_spec()
    p = compute(job(Path('.'), spec))
    r = p['extraction']
    assert r['resistance']['R_eff_ohm'] == pytest.approx(0.090 * (5.2 - 1.04) / 0.78, rel=1e-9)
    assert r['technology']['profile_id'] == 'gf180mcu_1p6m_tm9k_mimB' and r['technology']['classification'] == 'CANONICAL_VERIFIED'
    assert r['technology']['provenance']['profile_digest'] == spec['digest']
    assert p['em']['status'] == 'NOT_AVAILABLE' and 'never PASS' in p['em']['diagnostics'][0]


def test_user_profile_import_and_digest_check(tmp_path):
    f = tmp_path / 'my_profile.json'; shutil.copyfile(SYN, f)
    reg = Registry(); entry, _ = reg.import_file(f)
    spec = next(s for _, s in reg.entries() if s['key'].startswith('user:') and s['value_set'] == 'nominal')
    st = make_stack(spec)
    assert st.classification == 'SYNTHETIC' and spec['digest'] == entry['digest']
    raw = json.loads(f.read_text(encoding='utf8')); raw['conductors'][0]['sheet_resistance']['nominal'] = 0.5
    f.write_text(json.dumps(raw), encoding='utf8')           # the file changes after it was selected
    with pytest.raises(ProfileError, match='changed since it was selected'):
        make_stack(spec)


def test_worker_refuses_a_changed_profile_and_reports_failure(tmp_path):
    spec = dict(gf180_spec(), digest='0' * 64)
    j = job(tmp_path, spec); (tmp_path / 'job.json').write_text(json.dumps(j), encoding='utf8')
    worker_main(str(tmp_path / 'job.json'))
    assert (tmp_path / 'status.txt').read_text(encoding='utf8').endswith('FAILED')
    assert 'changed since it was selected' in (tmp_path / 'error.txt').read_text(encoding='utf8')


def test_registry_offers_no_illustrative_or_derived_gf180_entry():
    labels = [l for l, _ in Registry().entries()]
    assert not any('ILLUSTRATIVE' in l for l in labels)
    assert [s['key'] for _, s in Registry().entries()] == ['sg13g2:target', 'sg13g2:min', 'sg13g2:max',
                                                         'gf180mcu_1p6m_tm9k_mimB:nominal', 'gf180mcu_1p6m_tm9k_mimB:max']
