"""SA-009 checkpoint 1: the unchanged passive engine on a SYNTHETIC stack with layer numbers of neither PDK.

Exact strip reference, layer remapping (bit-identical fields) and linear parameter scaling at fixed current.
The synthetic values are arbitrary positive test numbers, not a technology."""
import numpy as np
import pytest
import klayout.db as db

from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.profiles.canonical import TechnologyStack, ConductorLayer


def _stack(gds, rs):
    return TechnologyStack('synthetic_test', 'SYNTHETIC', 'target', {'MA': ConductorLayer('MA', gds, rs, None, 'synthetic')}, {}, {}, {},
                           dict(note='synthetic test stack'))


def _strip(layer):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(*layer)).insert(db.DBox(0, 0, 20, 1))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(0, 0, 1, 1)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(19, 0, 20, 1))
    return ly


def _run(ly, st):
    r = extract_probe_resistance(ly, st, ProbeSpec('9000/0', 'MA'), ProbeSpec('9001/0', 'MA'), cell_name='TOP', mesh_size_um=0.5,
                                 excitation={'current_a': 1e-3}, keep_fields=True)
    assert r['status'] == 'OK', r['diagnostics']
    fs = r['_field']
    return r, fs, np.concatenate([e['Kmag'] for e in fs.elements()])


def test_strip_matches_exact_value_with_conservation():
    r, _, _ = _run(_strip((201, 0)), _stack('201/0', 0.1))
    assert r['resistance']['R_eff_ohm'] == pytest.approx(0.1 * 18 / 1, rel=1e-12)
    c = r['conservation']
    assert c['kcl_free_node_normalised'] < 1e-12 and c['power_balance_relative'] < 1e-12


def test_layer_remapping_gives_identical_solution():
    ra, _, ka = _run(_strip((201, 0)), _stack('201/0', 0.11))
    rb, _, kb = _run(_strip((8, 0)), _stack('8/0', 0.11))
    assert ra['resistance']['R_eff_ohm'] == rb['resistance']['R_eff_ohm'] and np.array_equal(ka, kb)


def test_resistance_scaling_at_fixed_current():
    r1, f1, k1 = _run(_strip((201, 0)), _stack('201/0', 0.1))
    r3, f3, k3 = _run(_strip((201, 0)), _stack('201/0', 0.3))
    assert r3['resistance']['R_eff_ohm'] / r1['resistance']['R_eff_ohm'] == pytest.approx(3.0, rel=1e-12)
    assert f3.excitation['V_AB_v'] / f1.excitation['V_AB_v'] == pytest.approx(3.0, rel=1e-12)
    assert np.max(np.abs(k3 - k1)) <= 1e-12 * np.max(k1)          # sheet current unchanged for the same current
