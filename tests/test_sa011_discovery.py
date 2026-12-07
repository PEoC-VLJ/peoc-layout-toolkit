"""SA-011 Checkpoint 1: candidate schema, discovery semantics on constructed fixtures, pair classes, profiles."""
import numpy as np
import pytest

from klayout_power_switch_extractor.explorer import fixtures as fx
from klayout_power_switch_extractor.explorer.contract import (Candidate, ContactModel, ContractError, QuantityResult,
                                                              comparable, rank)
from klayout_power_switch_extractor.explorer.discovery import (classify_pair, discover, footprint_nodes, place,
                                                               square, transform_points)
from klayout_power_switch_extractor.explorer.nodal import connected_components, pair_equipotential_direct
from klayout_power_switch_extractor.profiles.registry import Registry, make_stack

M1 = (8, 0)


@pytest.fixture(scope='module')
def stacks():
    out = {}
    for _, spec in Registry().entries():
        if spec['key'] in ('sg13g2:target', 'gf180mcu_1p6m_tm9k_mimB:nominal'):
            out[spec['key'].split(':')[0]] = make_stack(spec)
    assert set(out) == {'sg13g2', 'gf180mcu_1p6m_tm9k_mimB'}
    return out


def cand(cx, cy, s=0.5, layer=M1, **kw):
    return Candidate(layer=layer, footprint=square(cx, cy, s), origin=kw.pop('origin', 'MANUAL'), **kw)


# ------------------------------------------------------------------------------------------------ schema
def test_candidate_schema_and_contact_state():
    c = cand(1, 1)
    assert c.contact.convention == 'IDEAL_EQUIPOTENTIAL_PATCH' and c.contact.interface_state == 'UNKNOWN'
    assert c.record()['contact_interface'] == 'UNKNOWN' and abs(c.area_um2 - 0.25) <= 1e-12
    known = cand(1, 1, contact=ContactModel(interface_resistance_ohm=0.5, interface_source='constructed fixture'))
    assert known.contact.interface_state == 'KNOWN'
    with pytest.raises(ContractError):
        Candidate(layer=M1, footprint=((0, 0), (1, 0), (2, 0)), origin='MANUAL')       # zero area
    with pytest.raises(ContractError):
        Candidate(layer=M1, footprint=square(0, 0, 1), origin='MANUAL', semiconductor_role='DRAIN')
    with pytest.raises(ContractError):
        Candidate(layer=M1, footprint=square(0, 0, 1), origin='GUESS')


def test_stable_id_is_physical_and_order_independent():
    a, b = cand(1, 1, origin='MANUAL'), cand(1, 1, origin='GRID')
    assert a.stable_id == b.stable_id                         # origin excluded
    assert cand(1, 1).stable_id != cand(1, 1, layer=(10, 0)).stable_id
    assert cand(1, 1, source_revision='x').stable_id != cand(1, 1, source_revision='y').stable_id
    rings = {M1: [fx.L_RING]}
    r1 = discover(rings, (0, 0, 6, 6), 1.0, 0.5)
    r2 = discover(rings, (0, 0, 6, 6), 1.0, 0.5, layers=[M1])
    assert [c.stable_id for c in r1['candidates']] == [c.stable_id for c in r2['candidates']]


def test_transform_klayout_convention():
    # mirror at x first, then rotate, then magnify, then displace
    assert transform_points([(1, 2)], rot=90) == ((-2.0, 1.0),)
    assert transform_points([(1, 2)], mirror=True) == ((1.0, -2.0),)
    assert transform_points([(1, 2)], rot=90, mirror=True, mag=2, dx=10, dy=0) == ((14.0, 2.0),)
    cell = Candidate(layer=M1, footprint=square(0.5, 0.25, 0.5), origin='PAD', cell='PADCELL')
    top = place(cell, rot=180, dx=5, dy=1)
    assert top.transform == (180, False, 1.0, 5, 1) and top.cell == 'TOP'
    assert abs(top.area_um2 - cell.area_um2) <= 1e-12
    assert top.bbox == (4.25, 0.5, 4.75, 1.0)
    with pytest.raises(ContractError):
        transform_points([(0, 0)], rot=45)


# ------------------------------------------------------------------------------------------------ discovery
def test_grid_discovery_rules_and_records():
    rings = {M1: [fx.L_RING]}
    manual = [cand(5, 5, s=0.5)]
    res = discover(rings, (0, 0, 6, 6), 1.0, 0.5, exclusions=[((0, 0), (1.25, 0), (1.25, 2), (0, 2))],
                   min_separation_um=0.6, manual=manual)
    cs = res['candidates']
    reasons = {r['reason'] for r in res['rejected']}
    assert cs[0] is manual[0]                                 # manual retained first
    assert {'NOT_INSIDE_CONDUCTOR', 'EXCLUDED', 'MIN_SEPARATION', 'FOOTPRINT_LEAVES_ROI', 'DUPLICATE'} <= reasons
    for c in cs[1:]:
        x0, y0, x1, y1 = c.bbox
        assert not (x1 > 0 and x0 < 1.25 and y1 > 0 and y0 < 2)                  # exclusion honoured
        assert not (x0 < 4 and y1 > 2)                                           # notch of the L is not conductor
        assert c.origin == 'GRID' and c.verification == 'EVALUATED'
    assert len(cs) + len([r for r in res['rejected'] if 'centre' in r]) == res['searched']['positions_evaluated'] + 1
    assert 'not evidence of absence' in res['unsearched']


def test_roi_restricts_positions_not_the_electrical_domain():
    full = fx.annulus(h=0.25)
    crop = fx.annulus(h=0.25, crop_x=4.0)
    res = discover({M1: fx.ANNULUS_RINGS}, (0, 0, 2, 8), 1.0, 1.0, min_separation_um=5.0)   # ROI = left bar only
    cs = res['candidates']
    assert [c.bbox for c in cs] == [(0.5, 0.5, 1.5, 1.5), (0.5, 6.5, 1.5, 7.5)]
    a, b = cs
    r_full = pair_equipotential_direct(full.operator(), footprint_nodes(full, a), footprint_nodes(full, b))['R']
    r_crop = pair_equipotential_direct(crop.operator(), footprint_nodes(crop, a), footprint_nodes(crop, b))['R']
    assert r_full < r_crop * 0.99     # the parallel path outside the ROI is part of the electrical problem


# ------------------------------------------------------------------------------------------------ pairs
def test_pair_classes_in_fixed_order(stacks):
    d = fx.l_shape_with_hole(h=0.25, island=True)
    _, labels = connected_components(d.operator())
    st = stacks['sg13g2']
    m1 = tuple(int(x) for x in st.conductors['Metal1'].gds.split('/')) if 'Metal1' in st.conductors else M1
    mk = lambda cx, cy, s=0.5, **kw: cand(cx, cy, s, layer=m1, **kw)
    nodes = lambda c: footprint_nodes(d, c)
    cases = {
        'VALID_DISTINCT': (mk(0.5, 1), mk(5, 5)),
        'OVERLAPPING': (mk(0.5, 1), mk(0.75, 1)),
        'DISCONNECTED': (mk(0.5, 1), mk(1.5, 4.5)),
        'INACCESSIBLE': (mk(0.5, 1), mk(5, 5, accessible=False)),
        'INVALID': (mk(0.5, 1), mk(3, 4)),                                   # notch: no mesh node of the layer
    }
    for want, (a, b) in cases.items():
        cls, status, _ = classify_pair(a, b, nodes(a), nodes(b), labels, stack=st)
        assert cls == want, (want, cls)
    touching = (mk(0.5, 1), mk(1.0, 1))
    assert classify_pair(*touching, nodes(touching[0]), nodes(touching[1]), labels)[0] == 'OVERLAPPING'
    a, b = mk(0.5, 1), mk(5, 5)
    grp = nodes(a) + nodes(b)
    assert classify_pair(a, b, nodes(a), nodes(b), labels, ideal_groups=[grp])[:2] == ('ELECTRICALLY_EQUIVALENT', 'TRIVIAL_ZERO')


def test_profile_capability_contract(stacks):
    for name, st in stacks.items():
        conductors = [tuple(int(x) for x in c.gds.split('/')) for c in st.conductors.values()]
        assert conductors, name
        lay = conductors[0]
        d = fx.strip()
        d.layers = [f'{lay[0]}/{lay[1]}']; d.sheet = {d.layers[0]: 0.1}
        _, labels = connected_components(d.operator())
        a = Candidate(layer=lay, footprint=square(0.5, 1, 0.5), origin='MANUAL')
        b = Candidate(layer=lay, footprint=square(9.5, 1, 0.5), origin='MANUAL')
        na, nb = footprint_nodes(d, a), footprint_nodes(d, b)
        assert classify_pair(a, b, na, nb, labels, stack=st)[0] == 'VALID_DISTINCT'
        bad = Candidate(layer=(999, 0), footprint=square(9.5, 1, 0.5), origin='MANUAL')
        assert classify_pair(a, bad, na, nb, labels, stack=st)[0] == 'INVALID'
        res = discover({(999, 0): [[(0, 0), (4, 0), (4, 4), (0, 4)]]}, (0, 0, 4, 4), 1.0, 0.5, stack=st)
        assert not res['candidates'] and res['rejected'][0]['reason'] == 'LAYER_NOT_CONDUCTOR_IN_PROFILE'


# ------------------------------------------------------------------------------------------------ results
def test_quantity_guards_and_ranking():
    ok = [QuantityResult('PASSIVE_EFFECTIVE', 'PAIR_EQUIPOTENTIAL', v, 'OK', pair=p,
                         identity=dict(contact='IDEAL_EQUIPOTENTIAL_PATCH', operator='op1'))
          for v, p in ((0.3, ('a', 'b')), (0.1, ('a', 'c')))]
    opn = QuantityResult('PASSIVE_EFFECTIVE', 'PAIR_EQUIPOTENTIAL', None, 'OPEN', pair=('a', 'z'))
    out = rank(ok + [opn])
    assert [r.value for r in out['ranked']] == [0.1, 0.3] and out['not_ranked'] == {'OPEN': [('a', 'z')]}
    with pytest.raises(ContractError):
        comparable(ok[0], QuantityResult('SLICE_LOSS_CONTRIBUTION', None, 0.1, 'OK'))
    with pytest.raises(ContractError):
        comparable(ok[0], QuantityResult('PASSIVE_EFFECTIVE', 'WEIGHTED_INJECTION', 0.1, 'OK',
                                         identity=dict(contact='IDEAL_EQUIPOTENTIAL_PATCH', operator='op1')))
    with pytest.raises(ContractError):
        QuantityResult('PASSIVE_EFFECTIVE', None, 1.0, 'REFUSED_OVERLAP')
    assert QuantityResult('PASSIVE_EFFECTIVE', None, 0.0, 'TRIVIAL_ZERO').value == 0.0
