"""SA-008 WP3: production drain-side capacity proof (geometry only)."""
import dataclasses
import copy
import json
from pathlib import Path

import klayout.db as db
import pytest

from klayout_power_switch_extractor.optimisation import geometry as G, capacity_proof as CP, workflow
from klayout_power_switch_extractor.profiles.canonical import load_canonical

ROOT = Path(__file__).resolve().parents[1]
SA007 = json.loads((ROOT / 'docs/SA-007/evidence/drain_cutset_proof.json').read_text(encoding='utf8'))
FAM2 = G.Family(stations=4, groups=('near', 'mid', 'far'))
FAM1 = G.Family(stations=4)


@pytest.fixture(scope='module')
def ng50():
    return G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')


@pytest.mark.parametrize('name,n', [('PS_NG50', 50), ('PS_NG200', 200), ('PS_NG1000', 1000)])
def test_reproduces_accepted_sa007_proof(name, n):
    st = G.recognise(ROOT / f'Examples/sa005_benchmarks/{name}.gds')
    ref = SA007['benchmarks'][name]
    for lab, i in (('I_ref', 0.6e-3 * n), ('I_low', 0.6e-3 * n / 8)):
        p = CP.drain_capacity_proof(st, FAM2, i, stack=load_canonical())
        assert p['capacity_a'] == pytest.approx(ref['T5_capacity']['stage2']['capacity_a'], rel=1e-12)
        assert p['status'] == ref['operating_points'][lab]['classification']


def test_sign_stage_and_boundary(ng50):
    st = load_canonical()
    a = CP.drain_capacity_proof(ng50, FAM2, 30e-3, stack=st); b = CP.drain_capacity_proof(ng50, FAM2, -30e-3, stack=st)
    assert a['status'] == b['status'] == 'INFEASIBLE_PROVEN'
    cap = a['capacity_a']
    assert CP.drain_capacity_proof(ng50, FAM2, cap, stack=st)['status'] == 'NOT_DECIDED_BY_BOUND'          # equality is not exceedance
    assert CP.drain_capacity_proof(ng50, FAM2, cap / (1 - CP.SETPOINT_REL_TOL) * (1 + 1e-9), stack=st)['status'] == 'INFEASIBLE_PROVEN'
    s1 = CP.drain_capacity_proof(ng50, FAM1, 30e-3, stack=st)
    assert s1['capacity_a'] < cap and s1['stage'] == 1


def test_unsupported_drive_and_rule(ng50):
    st = load_canonical()
    assert CP.drain_capacity_proof(ng50, FAM2, 30e-3, stack=st, drive='fixed_voltage')['status'] == 'UNSUPPORTED'
    s2 = copy.deepcopy(st); s2.conductors['Metal3'] = dataclasses.replace(s2.conductors['Metal3'], em_limits=())
    assert CP.drain_capacity_proof(ng50, FAM2, 30e-3, stack=s2)['status'] == 'UNSUPPORTED'


@pytest.mark.parametrize('kind', ['metal4', 'via_outside', 'marker_m2'])
def test_adversarial_geometry_refused(tmp_path, ng50, kind):
    ly = db.Layout(); ly.read(str(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')); top = ly.top_cell()
    if kind == 'metal4':
        top.shapes(ly.layer(50, 0)).insert(G._box(1, ng50.y_dh + 1, 5, ng50.y_dh + 3))
    elif kind == 'via_outside':
        s = ng50.stripes[3]; x = s.x1 + ng50.gap / 2; y = (s.y0 + s.y1) / 2
        top.shapes(ly.layer(29, 0)).insert(G._box(x - 0.095, y - 0.095, x + 0.095, y + 0.095))
    else:
        x0, y0, x1, y1 = ng50.pads['D']; top.shapes(ly.layer(10, 0)).insert(G._box(x0, y0, x0 + 2, y0 + 2))
    p = tmp_path / f'{kind}.gds'; ly.write(str(p))
    try:
        st = G.recognise(p)
    except G.UnsupportedLayout:
        return                                                          # refused earlier: also safe
    assert CP.drain_capacity_proof(st, FAM2, 30e-3, stack=load_canonical())['status'] == 'UNSUPPORTED'


def test_workflow_classification_uses_the_proof():
    prob = workflow.Problem('E', point=0)
    proven = dict(status='INFEASIBLE_PROVEN')
    assert workflow.classify(dict(best_feasible=None), prob, proven, []) == 'INFEASIBLE_PROVEN'
    assert workflow.classify(dict(best_feasible=None), prob, dict(status='UNSUPPORTED'), []) != 'INFEASIBLE_PROVEN'
