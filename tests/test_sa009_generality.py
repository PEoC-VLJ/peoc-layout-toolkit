"""SA-009 test D: an unrecognised layout analysed with an imported user profile; technology independence by remapping and
by linear parameter scaling; wrong-profile selection is refused where it can be detected.

Fixtures: Examples/sa009/synthetic/*.gds (tools/sa009/make_synthetic_fixtures.py). Profile: the SYNTHETIC user profile
Examples/sa009/synthetic_two_metal_profile.json (values are test numbers, not a technology)."""
import copy
import json
from pathlib import Path

import numpy as np
import pytest

from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.profiles.technology import load_profile
from klayout_power_switch_extractor.profiles.registry import make_stack

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / 'Examples/sa009/synthetic'
SYN = json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8'))


def run(gds, stack, a='LowerMetal', b='UpperMetal', h=0.104):
    r = extract_probe_resistance(str(FIX / gds), stack, ProbeSpec('9000/0', a), ProbeSpec('9001/0', b),
                                 cell_name='UNRECOGNISED_TWO_METAL', mesh_size_um=h, excitation={'current_a': 1e-3}, keep_fields=True)
    return r


def summary(r):
    fs = r['_field']
    K = {e['layer']: e['K'] for e in fs.elements()}
    return dict(R=r['resistance']['R_eff_ohm'], V=fs.excitation['V_AB_v'], vias=sorted(v['current_a'] for v in fs.vias()),
                K=[K[k] for k in sorted(K)], P=r['conservation']['p_metal_w'] * fs.excitation['scale_from_1V'] ** 2,     # physical power at the fixed current
                kcl=r['conservation']['kcl_free_node_normalised'])


def remapped(raw, mapping):
    raw = copy.deepcopy(raw)
    for item in raw['conductors'] + raw['cuts']:
        item['gds'] = mapping[item['gds']]
    raw['profile_id'] = raw['profile_id'] + '_remapped'
    return raw


def test_unrecognised_layout_with_imported_profile_and_layer_fields():
    r = run('two_metal_synthetic_layers.gds', load_profile(copy.deepcopy(SYN)))
    assert r['status'] == 'OK' and r['technology']['classification'] == 'SYNTHETIC'
    s = summary(r)
    assert s['R'] > 0 and len(s['vias']) == 2 and sum(s['vias']) == pytest.approx(1e-3, rel=1e-9) and s['kcl'] < 1e-9
    assert any('SYNTHETIC technology profile' in w for w in r['warnings'])
    layers = {e['layer'] for e in r['_field'].elements()}
    assert layers == {'211/0', '213/0'}


def test_remapping_to_other_layer_numbers_gives_the_identical_solution():
    a = summary(run('two_metal_synthetic_layers.gds', load_profile(copy.deepcopy(SYN))))
    st = load_profile(remapped(SYN, {'211/0': '34/0', '212/0': '35/0', '213/0': '36/0'}))
    b = summary(run('two_metal_gf180_layers.gds', st))
    assert a['R'] == b['R'] and a['V'] == b['V'] and a['vias'] == b['vias']
    assert all(np.array_equal(x, y) for x, y in zip(a['K'], b['K']))


def test_scaling_all_resistances_by_three_at_fixed_current():
    n = summary(run('two_metal_synthetic_layers.gds', load_profile(copy.deepcopy(SYN), 'nominal')))
    m = summary(run('two_metal_synthetic_layers.gds', load_profile(copy.deepcopy(SYN), 'max')))     # max = every value x3
    assert m['R'] / n['R'] == pytest.approx(3.0, rel=1e-10) and m['V'] / n['V'] == pytest.approx(3.0, rel=1e-10)
    assert m['P'] / n['P'] == pytest.approx(3.0, rel=1e-10)          # dissipated power I^2 R at the same current
    assert np.allclose(m['vias'], n['vias'], rtol=1e-10, atol=0)      # via currents unchanged
    assert all(np.allclose(x, y, rtol=1e-9, atol=1e-15) for x, y in zip(m['K'], n['K']))   # sheet currents unchanged


def test_wrong_profile_is_refused_when_detectable():
    gf = make_stack(dict(key='gf180mcu_1p6m_tm9k_mimB:nominal', kind='v2', builtin=True, value_set='nominal', digest=None,
                         path=str(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json')))
    r = run('two_metal_synthetic_layers.gds', gf, a=None, b=None)
    assert r['status'] == 'EMPTY_INTERSECTION' and 'resistance' not in r          # no GF180 conductor under the markers
    sg = make_stack('sg13g2:target')
    r2 = run('two_metal_synthetic_layers.gds', sg, a=None, b=None)
    assert r2['status'] == 'EMPTY_INTERSECTION' and 'resistance' not in r2
