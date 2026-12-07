"""SA-011 Checkpoint 1: effective resistance on a fixed passive operator, port semantics and counterexamples."""
import numpy as np
import pytest

from klayout_power_switch_extractor.explorer import fixtures as fx
from klayout_power_switch_extractor.explorer.contract import ContractError, QuantityResult
from klayout_power_switch_extractor.explorer.nodal import (FootprintSchur, GroundedOperator, contract_footprints,
                                                           laplacian, pair_equipotential_direct, r_from_z,
                                                           route_resistance)


def pinv_r(g, i, j):
    """Test-only dense reference: b^T G^+ b."""
    b = np.zeros(g.shape[0]); b[i] = 1; b[j] = -1
    return float(b @ np.linalg.pinv(g.toarray()) @ b)


def test_series_six_ohm():
    op = GroundedOperator(laplacian(3, [(0, 1, 2.0), (1, 2, 4.0)]))
    st, r = op.effective_resistance(0, 2)
    assert st == 'OK' and abs(r - 6.0) <= 1e-12


def test_parallel_four_thirds_is_not_route_resistance():
    # 2 ohm directly in parallel with a 1 + 3 ohm route (4 ohm)
    res = [(0, 1, 2.0), (0, 2, 1.0), (2, 1, 3.0)]
    op = GroundedOperator(laplacian(3, res))
    st, r = op.effective_resistance(0, 1)
    assert st == 'OK' and abs(r - 4.0 / 3.0) <= 1e-12
    route = route_resistance({(u, v): x for u, v, x in res}, [0, 1])
    assert route == 2.0 and abs(route - r) > 0.6
    # slice (branch) loss contributions for this ONE excitation: 8/9 + 4/9 = 4/3; not intrinsic branch resistances
    v = np.nan_to_num(op.solve(np.array([1.0, -1.0, 0.0])))
    p_direct = (v[0] - v[1]) ** 2 / 2.0
    p_route = (v[0] - v[2]) ** 2 / 1.0 + (v[2] - v[1]) ** 2 / 3.0
    assert abs(p_direct - 8 / 9) <= 1e-12 and abs(p_route - 4 / 9) <= 1e-12
    assert abs(p_direct + p_route - r) <= 1e-12
    assert abs(p_direct - 2.0) > 1  # the contribution is not the branch resistance


def test_bridge_matches_independent_pinv():
    g = laplacian(4, [(0, 1, 1.0), (0, 2, 2.0), (1, 3, 2.0), (2, 3, 1.0), (1, 2, 5.0)])
    st, r = GroundedOperator(g).effective_resistance(0, 3)
    assert st == 'OK' and abs(r - pinv_r(g, 0, 3)) <= 1e-12 and abs(r - 1.5) > 1e-3


def test_open_and_trivial_and_floating():
    g = laplacian(6, [(0, 1, 1.0), (1, 2, 1.0), (3, 4, 1.0)])   # node 5 isolated, {3,4} floating
    op = GroundedOperator(g)
    assert op.effective_resistance(0, 3) == ('OPEN', None)
    assert op.effective_resistance(0, 5) == ('OPEN', None)
    assert op.effective_resistance(1, 1) == ('TRIVIAL_ZERO', 0.0)
    st, r = op.effective_resistance(0, 2)
    assert st == 'OK' and abs(r - 2.0) <= 1e-12          # the floating island neither leaks nor is grounded
    with pytest.raises(ContractError):
        QuantityResult('PASSIVE_EFFECTIVE', 'FIXED_MULTIPORT', float('inf'), 'OPEN')
    with pytest.raises(ContractError):
        op.solve(np.array([1.0, 0, 0, 0, 0, 0]))           # net injection into one component


def test_z_formula_equals_grounded_and_pinv_on_random_network():
    rng = np.random.default_rng(11)
    n = 30
    res = [(k, k + 1, float(rng.uniform(0.5, 5))) for k in range(n - 1)]
    res += [(int(a), int(b), float(rng.uniform(0.5, 5))) for a, b in rng.integers(0, n, (40, 2)) if a != b]
    g = laplacian(n, res)
    op = GroundedOperator(g)
    ports = [0, 3, 7, 12, 25, 29]
    z = op.port_response(ports)
    for a in range(len(ports)):
        for b in range(len(ports)):
            if a == b:
                continue
            _, r = op.effective_resistance(ports[a], ports[b])
            assert abs(r_from_z(z, a, b) - r) <= 1e-10 * r
            assert abs(r - pinv_r(g, ports[a], ports[b])) <= 1e-10 * r
    assert op.stats['factorisations'] == 1


def test_excitation_invariance_and_nonlinear_guard():
    g = laplacian(3, [(0, 1, 2.0), (1, 2, 4.0)])
    op = GroundedOperator(g)
    for i in (1e-3, 1.0, 37.0):
        b = np.array([i, 0, -i]); v = op.solve(b)
        assert abs((v[0] - v[2]) / i - 6.0) <= 1e-12
    q = QuantityResult('PASSIVE_EFFECTIVE', 'FIXED_MULTIPORT', 6.0, 'OK')
    assert q.scaled_fields(5.0)['power_factor'] == 25.0
    with pytest.raises(ContractError):
        QuantityResult('MOS_STATIC_RON', None, 1.0, 'OK').scaled_fields(2.0)


def test_unused_finite_electrode_counterexample_nodal():
    # A=0, B=3; unused candidate C = {n1=1, n2=2}. A-n1 1, A-n2 2, n1-B 2, n2-B 1 ohm.
    g = laplacian(4, [(0, 1, 1.0), (0, 2, 2.0), (1, 3, 2.0), (2, 3, 1.0)])
    manual = pair_equipotential_direct(g, [0], [3])
    assert abs(manual['R'] - 1.5) <= 1e-12                 # manual probe: C is NOT an electrode
    fs = FootprintSchur(g, {'A': [0], 'B': [3], 'C': [1, 2]})
    assert abs(fs.pair('A', 'B')['R'] - 1.5) <= 1e-12
    gc, port = contract_footprints(g, {'A': [0], 'B': [3], 'C': [1, 2]})
    _, r_short = GroundedOperator(gc).effective_resistance(port['A'], port['B'])
    assert abs(r_short - 4.0 / 3.0) <= 1e-12               # shorting all candidates changes the problem


def _edge(d, x):
    return d.nodes_in('8/0', [(x - 1e-6, -1e-6), (x + 1e-6, -1e-6), (x + 1e-6, 2 + 1e-6), (x - 1e-6, 2 + 1e-6)])


def _band(d, x0, x1):
    return d.nodes_in('8/0', [(x0, -1e-6), (x1, -1e-6), (x1, 2 + 1e-6), (x0, 2 + 1e-6)])


def test_unused_finite_electrode_counterexample_fem_strip():
    # strip L=10, W=2, Rs=0.1; unused full-width patch 4 <= x <= 6 (p = 2): exact P1 values
    d = fx.strip()
    g = d.operator()
    a, b, c = _edge(d, 0.0), _edge(d, 10.0), _band(d, 4.0, 6.0)
    manual = pair_equipotential_direct(g, a, b)
    assert abs(manual['R'] - 0.1 * 10 / 2) <= 1e-12
    gc, port = contract_footprints(g, {'A': a, 'B': b, 'C': c})
    _, r_short = GroundedOperator(gc).effective_resistance(port['A'], port['B'])
    assert abs(r_short - 0.1 * (10 - 2) / 2) <= 1e-12
    fs = FootprintSchur(g, {'A': a, 'B': b, 'C': c})
    assert abs(fs.pair('A', 'B')['R'] - manual['R']) <= 1e-12


def test_footprint_schur_equals_direct_and_thomson_bound():
    d = fx.l_shape_with_hole(h=0.5)
    g = d.operator()
    sq = lambda x, y, s: d.nodes_in('8/0', [(x, y), (x + s, y), (x + s, y + s), (x, y + s)])
    cands = {'A': sq(0, 0, 1), 'B': sq(5, 5, 1), 'C': sq(3, 0, 1), 'D': sq(4, 3, 1)}
    fs = FootprintSchur(g, cands)
    op = GroundedOperator(g)
    for p, q in [('A', 'B'), ('A', 'C'), ('C', 'D'), ('B', 'D')]:
        direct = pair_equipotential_direct(g, cands[p], cands[q])['R']
        got = fs.pair(p, q)
        assert abs(got['R'] - direct) <= 1e-10 * direct
        st, rw, vm = op.weighted_resistance({k: 1.0 for k in cands[p]}, {k: 1.0 for k in cands[q]})
        assert st == 'OK' and abs(rw - vm) <= 1e-12 * rw and rw >= direct * (1 - 1e-12)   # Thomson
    assert fs.stats['factorisations'] == 1
    assert fs.pair('A', 'A')['status'] == 'REFUSED_OVERLAP'
