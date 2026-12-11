"""SA-013 WP1: resource audit of the accepted SA-012 references (geometry only)."""
from pathlib import Path

import pytest

pytest.importorskip('klayout.db')
from klayout_power_switch_extractor.multilayer import resources as R  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds'
T = ROOT / 'docs/SA-012/corrective/layouts/CM_O25_taper.gds'


def test_reference_hashes_unchanged():
    assert R.sha256(B) == 'e202a24fc2c7e881e3320e59a50021e4a791e514ab63a7a4cef6d69767872a1a'
    assert R.sha256(T) == 'b666aebfa576a01cbcf5f9421e747019f1c5bf9da3ea5ccd5e81f8c1feb7f8d2'


@pytest.mark.parametrize('gds,src', [(B, ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'),
                                     (T, ROOT / 'Examples/sa012/SA12_NG50_O25x10.gds')])
def test_every_routing_shape_assigned_and_device_frozen(gds, src):
    r = R.resource_table(gds)
    assert set(r['nets']) == {'S', 'D', 'G', 'B'}
    for k, v in r['totals'].items():
        assert v.get('unassigned_dbu2', v.get('unassigned')) == 0, k
    assert r['frozen_device_identity'] == R.resource_table(src)['frozen_device_identity']
    assert r['pcell_instances_by_cell'] == {'nmos': 5, 'ptap1': 1}


def test_intrinsic_split_and_counts():
    r = R.resource_table(B)['nets']
    # 30 S / 25 D PCell straps of 0.16 um x 5 um are intrinsic; widening to 0.25 um is discretionary
    assert r['S']['Metal1']['intrinsic_dbu2'] == 30 * 160 * 5000
    assert r['D']['Metal1']['intrinsic_dbu2'] == 25 * 160 * 5000
    assert r['S']['Metal1']['area_dbu2'] == 30 * 250 * 5000
    assert (r['S']['Via1']['cuts'], r['D']['Via1']['cuts'], r['S']['Via2']['cuts'], r['D']['Via2']['cuts']) == (150, 125, 150, 150)
    t = R.resource_table(T)['nets']
    assert (t['S']['Via1']['cuts'], t['D']['Via1']['cuts'], t['S']['Via2']['cuts'], t['D']['Via2']['cuts']) == (180, 180, 300, 300)
    assert t['S']['Metal3']['area_dbu2'] == r['S']['Metal3']['area_dbu2']   # exact per-net Metal3 equal to the O50 anchor
