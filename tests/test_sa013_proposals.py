"""SA-013 WP3.3: legal proposal generation on the SA-012 references (geometry only, no electrical solve)."""
import json
from pathlib import Path

import klayout.db as db
import pytest

from klayout_power_switch_extractor.multilayer import proposals as P, resources as R

ROOT = Path(__file__).resolve().parents[1]
O50 = ROOT / 'docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds'
O25 = ROOT / 'docs/SA-012/corrective/layouts/CM_O25_taper.gds'
REC = {O50: ('docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'), O25: ('docs/SA-012/corrective/fine.json', 'CM_O25_taper')}


def _rec(g):
    f, k = REC[g]
    return json.loads((ROOT / f).read_text())['rows'][k]['record']['points'][0]


def _counts(g):
    res = R.resource_table(g)['nets']
    return {n: {k: res[n][k]['cuts'] for k in ('Via1', 'Via2')} for n in ('S', 'D')}


@pytest.mark.parametrize('g', [O50, O25], ids=['O50_B', 'O25_taper'])
def test_reference_is_rule_clean_and_reconstructed_exactly(g, tmp_path):
    sha = R.sha256(g)
    assert not any(P.check_rules(g).values())
    r = P.evaluate(g, {}, tmp_path / 'recon.gds', _rec(g))
    assert r['status'] == 'LEGAL' and r['generator_reproduces_reference_resources']
    assert not any(any(d.values()) for d in r['resources']['delta_vs_reference'].values())
    assert R.sha256(g) == sha                                  # original GDS untouched


@pytest.mark.parametrize('g', [O50, O25], ids=['O50_B', 'O25_taper'])
def test_capacity_constrained_split_is_legal_under_contract_a(g, tmp_path):
    fam = P.recognise(g)
    split, alloc = P.split_from_allocation(fam, _rec(g), h_min=P.capacity_h_min(fam))
    assert alloc['status'] == 'OK'
    r = P.evaluate(g, {'split': split, 'counts': _counts(g), 'restore_area': True}, tmp_path / 'a6.gds', _rec(g), contract='A')
    assert r['status'] == 'LEGAL', r['reasons']
    assert r['frozen_device_identity_equal'] and not any(r['rules'].values())
    assert r['prediction']['label'] == 'FROZEN_CURRENT_1D_MODEL'


def test_restore_area_is_exact_on_grid():
    reg = db.Region(db.Box(0, 0, 30950, 2350)) - db.Region(db.Box(1000, 2000, 1300, 2350))
    target = 30950 * 2350
    out, res = P.restore_area(reg, target, 0, 0, 30950, -1, 5)
    assert res == 0 and out.area() == target


def test_rejections_are_detected(tmp_path):
    fam = P.recognise(O50)
    wide = P.evaluate(O50, {'metal1_width': {'S': 0.32, 'D': 0.32}, 'counts': _counts(O50)}, tmp_path / 'w.gds', _rec(O50))
    assert wide['status'] == 'REJECTED' and wide['rules']['M1.e wide space'] > 0
    base = fam.bus_y['S'][1]
    deep = P.split_spec(fam, [base + (2.0 if n == 'S' else -2.0) for _, _, n in P.stripe_plateaus(fam)])
    r = P.evaluate(O50, {'split': deep, 'counts': _counts(O50), 'restore_area': True}, tmp_path / 'd.gds', _rec(O50))
    assert r['status'] == 'REJECTED' and any('Via1' in x for x in r['reasons'])


def test_via1_lattice_option_keeps_reference_phase_and_default(tmp_path):
    """Pilot representability variant: Via1 only on the reference column lattice; A0 with and without it is byte-identical."""
    pitch = P.VIA + P.V1SP
    cuts = P._via_lattice(0.15, 0.0, 3.0, 0.075)
    assert cuts and all(abs(((y - 0.075) / pitch) - round((y - 0.075) / pitch)) < 1e-6 for _, y in cuts)
    assert all(y >= P.ENC - 1e-9 and y + P.VIA <= 3.0 - P.ENC + 1e-9 for _, y in cuts)
    assert P._via_lattice(0.15, 0.0, 3.0, None) == []
    a = P.evaluate(O25, {'counts': _counts(O25)}, tmp_path / 'a0.gds', _rec(O25), contract='A')
    b = P.evaluate(O25, {'counts': _counts(O25), 'via1_lattice': True}, tmp_path / 'a0l.gds', _rec(O25), contract='A')
    assert a['status'] == b['status'] == 'LEGAL'
    assert R.sha256(tmp_path / 'a0.gds') == R.sha256(tmp_path / 'a0l.gds')
