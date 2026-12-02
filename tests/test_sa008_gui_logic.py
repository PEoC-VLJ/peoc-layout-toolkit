"""SA-008 WP4: headless GUI logic (result text, proof text, scope text) and the advisory progress writer."""
import json
import sys

import pytest

from klayout_power_switch_extractor.resistance import presentation as pres
from klayout_power_switch_extractor.optimisation.search import write_progress


def test_passive_headline_and_refusal_text():
    ok = dict(status='OK', configuration=dict(mesh_size_um=0.1), technology=dict(profile_id='ihp_sg13g2_spec_rev1p2', value_set='target'),
              resistance=dict(R_eff_ohm=8.171074335595675), diagnostics=[], warnings=[])
    head, det = pres.passive_summary(ok)
    assert head.startswith('Passive resistance  R = 8.171 Ω') and 'mesh 0.1' in head and '[OK] OK' in det
    bad = dict(status='FOOTPRINT_MISMATCH', configuration={}, technology={}, diagnostics=['x'], warnings=[],
               footprint_conformity=dict(status='FOOTPRINT_MISMATCH', failures=['A'], gate=dict(max_relative_symmetric_difference=5e-3),
                                         terminals=dict(A=dict(layer_name='Metal1', intended_area_um2=1.0, represented_area_um2=0.98,
                                                               max_piece_symmetric_difference_relative=0.02))))
    head, det = pres.passive_summary(bad)
    assert head.startswith('[!] FOOTPRINT_MISMATCH') and 'not a quantitative result' in head and 'mismatch 2.00 %' in det
    assert 'R =' not in head                                   # never a number for a refused extraction


def test_mos_headline_states_bias_and_static_ratio():
    r = dict(status='OK', control='fixed_voltage', bias=dict(VDS_v=0.1, VGS_v=1.2, VBS_v=0.0), R_DS_on_ohm=141.537,
             external=dict(currents_into_network_a=dict(D=7.065e-4, S=-7.065e-4, G=1e-10, B=-1e-12)),
             energy_equivalent_resistance_ohm=dict(components={'metals': 0.87, 'vias': 3.6, 'devices': 137.1, 'metal_8/0': 0.21},
                                                   gate_body_term_ohm=3e-4, identity_residual_ohm=1e-10),
             finger_current_statistics=dict(min_a=7.065e-4, max_a=7.065e-4, spread_relative=0.0),
             kcl=dict(max_relative=2e-9), power=dict(balance_relative=1e-12))
    head, det = pres.mos_summary(dict(status='PREPARED', numerics=dict(mesh_size_um=0.15, network_nodes=1, triangles=1, vias=1),
                                      fingers=[dict(model='sg13_lv_nmos')], gate=dict(net_name='G'), body=dict(net_name='sub!'),
                                      model_boundary=dict(production='p', excluded='e')), r)
    assert 'R_DS(on) = 141.5 Ω' in head and 'V_GS 1.2 V' in head and 'static V_DS/I_D, not differential' in head
    import re                                                  # rc4: LOSS SPLIT is a table (label, ohm, % of R_DS(on))
    assert re.search(r'Metal1\s+0\.21 \u03a9\s+0\.15 %', det) and 'gate/body term' in det and re.search(r'R_DS\(on\)\s+141\.5 \u03a9\s+100\.00 %', det)


def test_proof_text_distinguishes_statuses():
    assert 'PROVEN' in pres.proof_text(dict(status='INFEASIBLE_PROVEN', current_a=0.03, capacity_a=0.02348, ratio=1.28))
    nd = pres.proof_text(dict(status='NOT_DECIDED_BY_BOUND', current_a=0.00375, capacity_a=0.02348, ratio=0.16))
    assert 'not exceeded' in nd and 'PROVEN' not in nd
    assert 'not available' in pres.proof_text(dict(status='UNSUPPORTED', reason='T1'))
    assert 'NOT a proof' in pres.OPT_CLASS_TEXT['NO_FEASIBLE_CANDIDATE_FOUND']


def test_scope_text_lists_the_limitations():
    for key in ('NOT ESTABLISHED', 'NOT_MODELLED', 'not a 3-D solution', 'not a lifetime prediction', 'fabrication-ready', 'frozen'):
        assert key in pres.SCOPE_TEXT


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows file-sharing semantics')
def test_progress_write_survives_a_reader_holding_the_file(tmp_path):
    p = tmp_path / 'progress.json'
    assert write_progress(p, dict(state='a'))
    with open(p, encoding='utf8'):                    # a reader holds the file: os.replace is refused on Windows
        ok = write_progress(p, dict(state='b'), attempts=3, wait_s=0.01)
    assert ok is False and json.loads(p.read_text(encoding='utf8'))['state'] == 'a'   # no exception, old file kept
    assert write_progress(p, dict(state='c')) and json.loads(p.read_text(encoding='utf8'))['state'] == 'c'
