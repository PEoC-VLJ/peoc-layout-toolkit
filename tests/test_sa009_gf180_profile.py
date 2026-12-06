"""SA-009 WP2: every value of the GF180MCU passive profile equals its row in the stored, byte-verified source table.

The source tables are unmodified copies from google/gf180mcu-pdk @ de3240d (third_party/gf180mcu_docs_excerpt); their git
blob SHAs are checked first. Nothing is derived (no resistivity / thickness arithmetic)."""
import csv
import hashlib
import io
import json
from pathlib import Path

import pytest

from klayout_power_switch_extractor.profiles.technology import load_profile, ProfileError, capability_report

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'third_party/gf180mcu_docs_excerpt'
PROFILE = ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json'
RAW = json.loads(PROFILE.read_text(encoding='utf8'))


def blob_sha(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def rows(rel):
    return list(csv.reader(io.StringIO((EX / rel).read_text(encoding='utf8'))))


def test_stored_sources_are_byte_identical_to_upstream_blobs():
    src = json.loads((EX / 'SOURCES.json').read_text(encoding='utf8'))
    assert src['commit'] == 'de3240d7529a6970437ac3344820aaae7839f215' and src['license'].startswith('Apache-2.0')
    for rel, rec in src['files'].items():
        data = (EX / rel).read_bytes()
        assert blob_sha(data) == rec['git_blob_sha1'], rel
        assert hashlib.sha256(data).hexdigest() == rec['sha256'], rel


def test_sheet_resistance_values_equal_the_specification_rows():
    table = {r[1]: r for r in rows('docs/analog/spice/elec_specs/tables_clear/5_General_Specification1.csv') if len(r) > 7}
    names = {'Metal1': 'Metal 1', 'Metal2': 'Metal 2', 'Metal3': 'Metal 3', 'Metal4': 'Metal 4', 'Metal5': 'Metal 5', 'MetalTop': 'Top metal (9kA)'}
    for c in RAW['conductors']:
        r = table[names[c['name']]]
        assert r[7] == 'mΩ/sq' and c['sheet_resistance']['unit'] == 'mohm/sq'
        assert (c['sheet_resistance']['min'], c['sheet_resistance']['nominal'], c['sheet_resistance']['max']) == (float(r[4]), float(r[5]), float(r[6]))


def test_via_resistance_values_equal_the_specification_rows():
    table = {r[1]: r for r in rows('docs/analog/spice/elec_specs/tables_clear/5_General_Specification2.csv') if len(r) > 7}
    names = {'Via1': 'Via 1', 'Via2': 'Via 2', 'Via3': 'Via 3', 'Via4': 'Via 4', 'Via5': 'Via 5 (Top Via)'}
    for k in RAW['cuts']:
        r = table[names[k['name']]]
        assert r[3] == '0.26 x 0.26' and r[7] == 'Ω/via' and r[4] == '--'
        assert k['resistance_per_cut']['min'] is None
        assert (k['resistance_per_cut']['nominal'], k['resistance_per_cut']['max']) == (float(r[5]), float(r[6]))


def test_thickness_equals_the_typical_conductor_table_row():
    table = {r[0]: r for r in rows('docs/analog/layout/inter_specs/tables_clear/3_General_conductor.csv')[1:]}
    names = {'Metal1': 'M1', 'Metal2': 'M2', 'Metal3': 'M3', 'Metal4': 'M4', 'Metal5': 'M5', 'MetalTop': 'TM (9KA)'}
    for c in RAW['conductors']:
        assert c['thickness'] == dict(unit='um', value=float(table[names[c['name']]][1]), ref=c['thickness']['ref'])


def test_gds_numbers_equal_the_drawn_layer_table():
    table = {r[1].strip(): r for r in rows('docs/physical_verification/design_manual/tables_clear/06_Drawn_layer10.csv')[1:] if len(r) >= 5}
    for item in RAW['conductors'] + RAW['cuts']:
        r = table[item['name']]
        assert r[0] == 'Drawn' and item['gds'] == f'{int(r[3])}/{int(r[4])}'
    rec = RAW['recorded_only']
    assert rec['contacts']['Contact'] == '33/0' and rec['semiconductor'] == {'COMP': '22/0', 'Poly2': '30/0'}
    assert table['Contact'][3:5] == ['33', '0'] and table['COMP (1)'][3:5] == ['22', '0'] and table['Poly2'][3:5] == ['30', '0']


def test_stack_order_matches_the_6lm_option():
    lv = {c['name']: c['level'] for c in RAW['conductors']}
    assert [c['name'] for c in sorted(RAW['conductors'], key=lambda c: c['level'])] == ['Metal1', 'Metal2', 'Metal3', 'Metal4', 'Metal5', 'MetalTop']
    assert all(lv[k['lower']] + 1 == lv[k['upper']] for k in RAW['cuts'])


def test_profile_loads_with_explicit_capabilities_and_refuses_the_unpublished_min_set():
    s = load_profile(PROFILE, 'nominal', builtin=True)
    assert s.classification == 'CANONICAL_VERIFIED' and s.conductors['Metal1'].sheet_resistance_ohm_sq == pytest.approx(0.090)
    assert s.conductors['MetalTop'].sheet_resistance_ohm_sq == pytest.approx(0.040) and s.cuts['Via5'].resistance_ohm == 4.5
    mx = load_profile(PROFILE, 'max', builtin=True)
    assert mx.conductors['Metal1'].sheet_resistance_ohm_sq == pytest.approx(0.104) and mx.cuts['Via1'].resistance_ohm == 15
    with pytest.raises(ProfileError, match="value set 'min' is not available"):
        load_profile(PROFILE, 'min', builtin=True)
    caps = capability_report(s)['capabilities']
    assert caps['passive_extraction']['status'] == caps['volume_current']['status'] == 'AVAILABLE'
    assert caps['native_2p5d']['status'] == caps['em_screening']['status'] == 'NOT_AVAILABLE'
    assert caps['nonlinear_device']['status'] == caps['optimisation']['status'] == 'NOT_AVAILABLE'


def test_no_illustrative_or_derived_value_in_the_verified_profile():
    text = PROFILE.read_text(encoding='utf8')
    assert '0.0614' not in text and '3.5e-08' not in text and 'resistivity' not in text.lower()
