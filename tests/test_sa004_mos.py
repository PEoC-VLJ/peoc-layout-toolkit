"""SA-004 MOSFET-mode field recovery, EM screening and nonlinear-excitation rules on the
realistic official-PCell NG10 layout (needs the pinned PSP backend and KLayout LVS)."""
import numpy as np
import pytest

from sa003_fixtures import NG10, runtime_or_skip, klayout_or_skip
from klayout_power_switch_extractor.profiles.canonical import load_canonical
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding
from klayout_power_switch_extractor.resistance.field_analysis import NonlinearScalingError, EQUIPOTENTIAL, IDEAL
from klayout_power_switch_extractor.resistance import em_screening as em
from klayout_power_switch_extractor.resistance.bottlenecks import bottleneck_report

GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')


@pytest.fixture(scope='module')
def rt():
    return runtime_or_skip()


@pytest.fixture(scope='module')
def ng10(rt, tmp_path_factory):
    klayout_or_skip()
    wd = tmp_path_factory.mktemp('sa004_ng10')
    x = MosOnResistanceExtraction(NG10, load_canonical(), MosSetup(gate=GATE, body=BODY, mesh_size_um=0.3, width_segments='contacts'),
                                  workdir=wd / 'k14', runtime=rt)
    prep = x.prepare()
    assert prep['status'] == 'PREPARED', prep['diagnostics']
    return x, wd


@pytest.fixture(scope='module')
def point(ng10):
    x, _ = ng10
    r = x.solve(0.05, 1.0, 0.0, keep_fields=True)
    assert r['status'] == 'OK'
    return r


def test_contact_resolved_segmentation(ng10):
    x, _ = ng10
    assert x.prepared['width_segments'] == 14 and x.prepared['contacts_per_finger_terminal'] == [14]
    assert 'Contact row' in x.prepared['segmentation_basis']
    v = x.prepared['numerics']['reduction']['unreduced_verification']
    assert v['max_port_current_relative'] < 1e-9 and v['max_energy_relative'] < 1e-9
    assert x.prepared['numerics']['reduction']['diagonal_correction_vs_cancellation_scale_max'] < 1e-10


def test_field_recovery_original_matrix(point):
    rec = point['field_recovery']
    assert rec['independent_recovery_max_abs_v'] < 1e-12
    assert rec['interior_kcl_max_abs_a'] < 1e-12
    en = rec['energy']
    assert en['field_vs_quadratic_relative'] < 1e-12 and en['terminals_vs_quadratic_relative'] < 1e-9
    pw = point['power']
    assert abs(en['P_field_integrated_w'] / (pw['P_metals_w'] + pw['P_vias_w']) - 1) < 1e-9
    assert abs(pw['P_external_w'] - (en['P_field_integrated_w'] + pw['P_devices_w'])) / pw['P_external_w'] < 1e-6


def test_via_and_cross_section_conservation(point):
    fs = point['_field']
    i_d = point['external']['currents_into_network_a']['D']
    i_s = point['external']['currents_into_network_a']['S']
    vias = fs.vias()
    d = sum(v['current_a'] for v in vias if v['net'] == 'D'); s = sum(v['current_a'] for v in vias if v['net'] == 'S')
    assert abs(abs(d) / i_d - 1) < 1e-9 and abs(abs(s) / abs(i_s) - 1) < 1e-9       # all drain current crosses the D vias
    cd = fs.cross_section('10/0', (6.0, 2.5), (6.0, 5.1))                             # drain Metal2 bus beyond the last finger
    cs = fs.cross_section('10/0', (-3.0, -0.1), (-3.0, 2.45))                         # source Metal2 bus
    assert abs(abs(cd['I_consistent_a']) / i_d - 1) < 1e-9 and abs(abs(cs['I_consistent_a']) / abs(i_s) - 1) < 1e-9
    assert abs(cd['conductor_width_um'] - 2.35) < 1e-9


def test_em_screening_realistic(point):
    fs = point['_field']
    rep = em.screen(fs)
    assert rep['contacts']['status'] == em.NOT_MODELLED
    assert len(rep['vias']) == 55 and all(v['limit']['rule'] == 'JMAXVIA1' for v in rep['vias'])
    m1 = [s for s in rep['sections'] if s['layer'] == '8/0' and s['status'] in (em.PASS, em.FAIL)]
    assert m1 and all(s['limit']['rule'] == 'IMAXM1' for s in m1)                     # 0.25 um stripes: narrow-line rule
    assert rep['status'] != em.PASS or not rep['counts'].get(em.UNRESOLVED)
    b = bottleneck_report(fs, rep, reference_current_a=point['external']['currents_into_network_a']['D'])
    assert set(b['rankings']) == {'power', 'resistance_equivalent', 'em_utilisation', 'region_averaged_sheet_current', 'via_overload'}


def test_nonlinear_mode_new_solution_and_no_scaling(ng10, point):
    x, _ = ng10
    r2 = x.solve(0.1, 1.0, 0.0, keep_fields=True)
    assert r2['status'] == 'OK'
    assert r2['simulator']['circuit_sha256'] != point['simulator']['circuit_sha256']
    f1, f2 = point['_field'], r2['_field']
    assert f1.field_id != f2.field_id
    i1 = point['external']['currents_into_network_a']['D']; i2 = r2['external']['currents_into_network_a']['D']
    assert abs(i2 / i1 - 2.0) > 1e-2                                                   # the device is nonlinear in VDS
    k1 = np.concatenate([e['K'] for e in f1.elements()]) / i1; k2 = np.concatenate([e['K'] for e in f2.elements()]) / i2
    assert np.max(np.abs(k2 - k1)) / np.max(np.abs(k1)) > 1e-6                        # current-normalised map changes shape too
    for f, i in ((f1, i1), (f2, i2)):                                                  # each field is consistent with its own point
        cd = f.cross_section('10/0', (6.0, 2.5), (6.0, 5.1))
        assert abs(abs(cd['I_consistent_a']) / i - 1) < 1e-9
    with pytest.raises(NonlinearScalingError):
        f1.scaled(2.0, excitation={})


def test_failed_operating_point_has_no_field(ng10):
    x, _ = ng10
    r = x.solve(0.05, 1.0, 0.0, keep_fields=True,
                options=dict(reltol=1e-30, abstol=1e-40, vntol=1e-40, itl1=5, gminsteps=0, srcsteps=0))
    assert r['status'] == 'NOT_CONVERGED' and '_field' not in r


def test_k1_marks_equipotential_region(ng10, rt, point):
    x, wd = ng10
    x1 = MosOnResistanceExtraction(NG10, load_canonical(), MosSetup(gate=GATE, body=BODY, mesh_size_um=0.3, width_segments=1),
                                   workdir=wd / 'k1', runtime=rt, lvs_bundle=x.lvs_dir)
    assert x1.prepare()['status'] == 'PREPARED'
    r = x1.solve(0.05, 1.0, 0.0, keep_fields=True)
    eq = sum(float(e['area'][(e['flags'] & EQUIPOTENTIAL) != 0].sum()) for e in r['_field'].elements() if e['layer'] == '8/0')
    eq14 = sum(float(e['area'][(e['flags'] & EQUIPOTENTIAL) != 0].sum()) for e in point['_field'].elements() if e['layer'] == '8/0')
    assert eq > 8.0                                                                    # 11 contact columns (0.16 x 4.86 um hulls)
    assert x.k == 14 and eq14 == 0.0                                                   # contact-resolved: only the cut patches are ideal


def test_beol_tc1_temperature_model(ng10, rt):
    x, wd = ng10
    out = {}
    for model in ('reference', 'tc1'):
        xx = MosOnResistanceExtraction(NG10, load_canonical(), MosSetup(gate=GATE, body=BODY, mesh_size_um=0.3, width_segments=1,
                                                                        temperature_c=105.0, beol_temperature_model=model),
                                       workdir=wd / f't_{model}', runtime=rt, lvs_bundle=x.lvs_dir)
        p = xx.prepare(); assert p['status'] == 'PREPARED'
        out[model] = (p['beol_temperature'], xx.solve(0.05, 1.0, 0.0))
    (b_ref, r_ref), (b_tc, r_tc) = out['reference'], out['tc1']
    assert not b_ref['applied'] and b_tc['applied'] and abs(b_tc['sheet_resistance_factors']['Metal2'] - 1.273) < 1e-12
    m_ref = r_ref['energy_equivalent_resistance_ohm']['components']['metals']
    m_tc = r_tc['energy_equivalent_resistance_ohm']['components']['metals']
    assert 1.2 < m_tc / m_ref < 1.32                                                   # metal share follows TC1; vias unchanged
    assert r_tc['R_DS_on_ohm'] > r_ref['R_DS_on_ohm']
