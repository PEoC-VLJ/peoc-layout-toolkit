"""SA-011 Checkpoint 2: real-layout explorer (common mesh, methods M/F/S, discovery, cache, ledger, fields).

Small project fixtures only (Examples/sa009/gf180, Examples/sa011); no ledger charges, no campaign."""
import copy
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from klayout_power_switch_extractor.explorer import engine as en
from klayout_power_switch_extractor.explorer import layout_discovery as ld
from klayout_power_switch_extractor.explorer.assembly import LayoutScope, OperatorCache, StaleOperator, build_model
from klayout_power_switch_extractor.explorer.contract import Candidate
from klayout_power_switch_extractor.explorer.ledger import BudgetExceeded, Ledger
from klayout_power_switch_extractor.explorer.operator import from_system
from klayout_power_switch_extractor.explorer.partition import assign_slices
from klayout_power_switch_extractor.profiles.registry import make_stack
from klayout_power_switch_extractor.profiles.technology import load_profile
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec, extract_probe_resistance

ROOT = Path(__file__).resolve().parents[1]
GF = load_profile(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json', 'nominal', builtin=True)
SG = make_stack('sg13g2:target')
SYN = load_profile(json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8')))
THREE = ROOT / 'Examples/sa009/gf180/asymmetric_three_cuts.gds'
BUS = {k: ROOT / f'Examples/sa011/{k}/explorer_bus.gds' for k in ('sg13g2', 'gf180', 'synthetic')}
STACK = dict(sg13g2=SG, gf180=GF, synthetic=SYN)
NAMES = dict(sg13g2=('Metal2', 'Metal3'), gf180=('Metal2', 'Metal3'), synthetic=('LowerMetal', 'UpperMetal'))


def sq(stack, cname, cx, cy, s=0.5, **kw):
    lay = tuple(int(x) for x in stack.conductors[cname].gds.split('/'))
    h = s / 2
    return Candidate(layer=lay, footprint=((cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)),
                     origin=kw.pop('origin', 'USER'), **kw)


@pytest.fixture(scope='module')
def three():
    sc = LayoutScope(THREE, GF, 'TOP')
    (a, b), _ = ld.marker_candidates(sc, [('9000/0', 'Metal5'), ('9001/0', 'MetalTop')])
    return sc, a, b


def test_common_operator_reproduces_production_extraction(three):
    sc, a, b = three
    prod = extract_probe_resistance(str(THREE), GF, ProbeSpec('9000/0', 'Metal5'), ProbeSpec('9001/0', 'MetalTop'),
                                    cell_name='TOP', mesh_size_um=0.104)
    m = build_model(sc, [b, a], 0.104)                      # production electrode order: source = B, drain = A
    r = en.direct_pair(m, m.candidate(a.stable_id), m.candidate(b.stable_id))
    assert prod['status'] == 'OK' and r['status'] == 'OK'
    assert abs(r['R'] - prod['resistance']['R_eff_ohm']) <= 1e-10 * r['R']
    assert prod['numerics']['triangles'] == m.summary()['triangles']


def test_methods_m_f_s_agree_with_unused_candidates(three):
    sc, a, b = three
    extra = [sq(GF, 'Metal5', x, 0.26, 0.26) for x in (2.6, 3.9, 7.8)] + [sq(GF, 'MetalTop', x, 0.26, 0.26) for x in (3.9, 9.1)]
    m = build_model(sc, [a, b] + extra, 0.104)
    assert all(x.status == 'VALID' for x in m.bound)
    pairs = en.pair_list(m)
    rm = en.run_pairs(m, pairs, 'M')
    cr = en.ContactResponse(m)
    rf = en.run_pairs(m, pairs, 'F', engine=cr)
    rs = en.run_pairs(m, pairs, 'S', engine=en.Reduced(m, 'x', 4))
    ok = [(x, y, z) for x, y, z in zip(rm, rf, rs) if x['status'] == 'OK']
    assert len(ok) == len(pairs) == 21
    for x, y, z in ok:
        assert abs(y['R'] - x['R']) <= 1e-8 * x['R'] and abs(z['R'] - x['R']) <= 1e-8 * x['R']
        assert y['method'] == 'F' and y['bordered_residual'] <= 1e-10
    assert cr.stats['factorisations'] == 1 and cr.stats['fallbacks'] == 0
    assert cr.stats['rhs_solves'] == len(m.unique_contact_rows()) and cr.symmetry <= 1e-10
    # the A-B value with five unused (free) candidates present differs from the 2-candidate mesh only by discretisation
    ab = [x for x, _, _ in ok if {x['a'], x['b']} == {a.stable_id, b.stable_id}][0]
    m2 = build_model(sc, [b, a], 0.104)
    r2 = en.direct_pair(m2, m2.candidate(a.stable_id), m2.candidate(b.stable_id))
    assert abs(ab['R'] - r2['R']) <= 1e-3 * r2['R']


def test_contact_rows_are_deduplicated(three):
    sc, a, b = three
    c1, c2 = sq(GF, 'Metal5', 3.9, 0.26, 0.26), sq(GF, 'Metal5', 4.0, 0.26, 0.26)   # overlapping footprints
    m = build_model(sc, [a, b, c1, c2], 0.104)
    s = sum(len(x.rows) for x in m.valid())
    assert len(m.unique_contact_rows()) < s
    labels = en.components(m.system.matrix)
    assert en.classify(m, m.candidate(c1.stable_id), m.candidate(c2.stable_id), labels)[0] == 'OVERLAPPING'


def test_field_reconstruction_f_equals_m_and_conserves(three):
    sc, a, b = three
    m = build_model(sc, [a, b, sq(GF, 'Metal5', 5.2, 0.26, 0.26)], 0.104)
    A, B = m.candidate(a.stable_id), m.candidate(b.stable_id)
    d = en.direct_pair(m, A, B, keep_potential=True)
    cr = en.ContactResponse(m)
    p = cr.pair(A, B)
    vf = cr.potentials(A, B, p)
    act = ~np.isnan(d['v'])
    assert np.max(np.abs(vf[act] - d['v'][act])) <= 1e-9
    chk = en.conservation_checks(m, A, B, vf)
    assert chk['kcl_free_rows_normalised'] <= 1e-9 and chk['energy_residual_relative'] <= 1e-9
    fs, ia = en.field_solution(m, A, B, vf, GF, current_a=1e-3)
    vias = fs.vias()
    assert len(vias) == 3 and abs(sum(v['current_a'] for v in vias) - 1e-3) <= 1e-9
    e = fs.energy_check()
    assert e['P_field_integrated_w'] == pytest.approx(1e-6 / ia, rel=1e-9)
    assert any(any(f) for f in (el['flags'] for el in fs.elements()))   # singular / ideal flags retained


def test_cache_identity_fails_closed(three, tmp_path):
    sc, a, b = three
    m = build_model(sc, [a, b], 0.104)
    cache = OperatorCache(tmp_path / 'cache')
    cache.put(m)
    got, ident = cache.get(sc, [a, b], 0.104)
    assert got is not None and ident == m.identity and cache.hits == 1
    assert cache.get(sc, [a, b], 0.052)[0] is None                       # other mesh: miss, never reused
    assert cache.get(sc, [b, a], 0.104)[0] is None                       # other candidate order: other identity
    gds = tmp_path / 'copy.gds'; shutil.copy(THREE, gds)
    sc2 = LayoutScope(gds, GF, 'TOP')
    m2 = build_model(sc2, [a, b], 0.104); cache.put(m2)
    gds.write_bytes(gds.read_bytes() + b'\0' * 0)                        # unchanged: still valid
    assert cache.get(sc2, [a, b], 0.104)[0] is not None
    data = bytearray(gds.read_bytes()); data[-3] ^= 1; gds.write_bytes(bytes(data))
    with pytest.raises(StaleOperator):
        m2.identity_record = dict(m2.identity_record)
        cache.verify(m2, m2.identity_record, sc2)


def test_discovery_exact_containment_hierarchy_and_records():
    sc = LayoutScope(BUS['sg13g2'], SG, 'TOP')
    lab, rej = ld.label_candidates(sc, [('30/25', 'Metal3', 1.0)])
    assert len(lab) == 1 and lab[0].bbox == (24.0, 7.5, 25.0, 8.5)       # rotation 90 + mirror applied
    res = ld.discover(sc, layers=['Metal2', 'Metal3', 'Metal9'], roi=(0, 0, 26, 9), pitch_um=1.0, side_um=0.5,
                      exclusions=[(14, 0, 16, 4)], min_separation_um=1.0, labels=[('30/25', 'Metal3', 1.0)],
                      markers=[('9000/0', 'Metal2')], access_regions={'A': [(0, 0, 2, 4)], 'B': [(23, 4, 26, 9)]})
    cs = res['candidates']
    reasons = res['counts']['rejected_by_reason']
    assert {'NOT_INSIDE_CONDUCTOR', 'EXCLUDED', 'MIN_SEPARATION', 'LAYER_NOT_CONDUCTOR_IN_PROFILE'} <= set(reasons)
    import klayout.db as db
    from klayout_power_switch_extractor.geometry.contact_footprints import region
    for c in cs:
        if c.origin != 'GRID':
            continue
        fr = region(list(c.footprint))
        cond = sc.conductor_region(f'{c.layer[0]}/{c.layer[1]}')
        assert (fr - cond).is_empty()                                   # exact containment (hole, chamfer)
        x0, y0, x1, y1 = c.bbox
        assert not (x1 > 14 and x0 < 16 and y0 < 4)                     # exclusion
        if c.layer == (10, 0):
            assert not (x1 > 8 and x0 < 10 and y1 > 1.5 and y0 < 2.5)   # hole
            assert not (x1 > 19.5 and y1 > 3.5)                         # chamfer corner
    assert {c.origin for c in cs} == {'MANUAL', 'LABEL', 'GRID'}
    assert any(c.access_set == 'A' for c in cs) and any(c.access_set == 'B' for c in cs)
    assert res['counts']['accepted'] + sum(reasons.values()) >= res['searched']['positions_evaluated']


def test_pair_classes_on_layout():
    sc = LayoutScope(BUS['sg13g2'], SG, 'TOP')
    c = dict(left=sq(SG, 'Metal2', 1.0, 2.0), right=sq(SG, 'Metal3', 25.0, 2.0), touch=sq(SG, 'Metal2', 1.5, 2.0),
             island=sq(SG, 'Metal3', 31.0, 1.0), hidden=sq(SG, 'Metal3', 22.0, 2.0, accessible=False),
             bad=Candidate(layer=(999, 0), footprint=((0.5, 5.5), (1.5, 5.5), (1.5, 6.5), (0.5, 6.5)), origin='USER'),
             via_l=Candidate(layer=(30, 0), footprint=((12.85, 1.4), (12.95, 1.4), (12.95, 1.6), (12.85, 1.6)), origin='USER'),
             via_r=Candidate(layer=(30, 0), footprint=((13.05, 1.4), (13.15, 1.4), (13.15, 1.6), (13.05, 1.6)), origin='USER'))
    m = build_model(sc, list(c.values()), 0.25)
    B = {k: m.candidate(v.stable_id) for k, v in c.items()}
    labels = en.components(m.system.matrix)
    want = dict(VALID_DISTINCT=('left', 'right'), OVERLAPPING=('left', 'touch'), DISCONNECTED=('left', 'island'),
                INACCESSIBLE=('left', 'hidden'), INVALID=('left', 'bad'), ELECTRICALLY_EQUIVALENT=('via_l', 'via_r'))
    for cls, (x, y) in want.items():
        assert en.classify(m, B[x], B[y], labels)[0] == cls, cls
    rec = en.run_pairs(m, [(B['left'], B['island']), (B['left'], B['right'])], 'M')
    assert rec[0]['status'] == 'OPEN' and 'R' not in rec[0] and rec[1]['status'] == 'OK'


@pytest.mark.parametrize('prof', ['sg13g2', 'gf180', 'synthetic'])
def test_technology_independent_explorer(prof):
    st = STACK[prof]; lo, up = NAMES[prof]
    sc = LayoutScope(BUS[prof], st, 'TOP')
    cs = [sq(st, lo, 1.0, 2.0), sq(st, up, 25.0, 2.0), sq(st, up, 24.5, 7.5), sq(st, lo, 5.0, 1.0)]
    m = build_model(sc, cs, 0.25)
    rm = en.run_pairs(m, en.pair_list(m), 'M')
    rf = en.run_pairs(m, en.pair_list(m), 'F', engine=en.ContactResponse(m))
    assert all(x['status'] == 'OK' for x in rm)
    assert max(abs(x['R'] - y['R']) / x['R'] for x, y in zip(rm, rf)) <= 1e-8
    bad = Candidate(layer=(999, 0), footprint=((0.5, 5.5), (1.5, 5.5), (1.5, 6.5), (0.5, 6.5)), origin='USER')
    assert build_model(sc, cs[:2] + [bad], 0.25).candidate(bad.stable_id).status == 'INVALID'


def test_partition_ownership_on_layout_with_landings_across_slices():
    sc = LayoutScope(BUS['sg13g2'], SG, 'TOP')
    cs = [sq(SG, 'Metal2', 1.0, 2.0), sq(SG, 'Metal3', 25.0, 2.0)]
    m = build_model(sc, cs, 0.25)
    op = from_system(m.system)
    t, v = assign_slices(op, 'x', 2, bounds=(0.0, 26.0))                  # slice edge x = 13: through a via column
    red = en.Reduced.__new__(en.Reduced)
    from klayout_power_switch_extractor.explorer.partition import SpatialReduction
    r = SpatialReduction(op, t, v, retained_extra=m.unique_contact_rows())
    own = r.ownership
    assert own['triangles_owned'] == own['triangles'] and own['vias_owned'] == own['vias'] == 21
    landing_rows = {x['i'] for x in op.vias} | {x['j'] for x in op.vias}
    spanning = landing_rows & set(r.interface.tolist())
    assert spanning                                                      # landing patches cut by the slice edge
    A, B = m.candidate(cs[0].stable_id), m.candidate(cs[1].stable_id)
    ref = en.direct_pair(m, A, B)['R']
    assert abs(r.pair_equipotential(A.rows, B.rows, reconstruct=False)['R'] - ref) <= 1e-8 * ref


def test_ledger_refuses_before_exceeding(tmp_path):
    led = Ledger(tmp_path / 'ledger.json', caps=dict(direct_pair_factorisations=2, production_manual_per_fixture=1))
    led.charge('direct_pair_factorisations', 2)
    with pytest.raises(BudgetExceeded):
        led.charge('direct_pair_factorisations')
    led.charge('production_manual_total', fixture='f1')
    with pytest.raises(BudgetExceeded):
        led.charge('production_manual_total', fixture='f1')
    with pytest.raises(BudgetExceeded):
        led.check_pairs(20, 190, 'exhaustive')
    with pytest.raises(BudgetExceeded):
        led.preflight(7 * 2 ** 30, 'test')
    d = json.loads((tmp_path / 'ledger.json').read_text())
    assert d['totals']['direct_pair_factorisations'] == 2 and any(e['kind'] == 'REFUSED' for e in d['events'])


def test_contact_response_reports_backward_probe_and_conditioning(three):
    """CP2 finding: the single-node grounded operator is checked with a backward-error probe b = G r; the all-ones probe
    residual (forward accuracy x cond) is reported, never used to hide a result; F stays verified against M."""
    sc, a, b = three
    m = build_model(sc, [a, b], 0.104)
    cr = en.ContactResponse(m)
    g = cr.stats['grounded_factorisations']
    assert len(g) == 1 and g[0]['backward_probe_relative_residual'] <= 1e-13
    assert g[0]['ones_probe_relative_residual'] > g[0]['backward_probe_relative_residual']
    A, B = m.candidate(a.stable_id), m.candidate(b.stable_id)
    p, d = cr.pair(A, B), en.direct_pair(m, A, B)
    assert abs(p['R'] - d['R']) <= 1e-10 * d['R'] and p['bordered_residual'] <= 1e-10
