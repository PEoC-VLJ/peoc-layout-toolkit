"""SA-011 Checkpoint 1: exact spatial reduction on a common conforming discretisation."""
import numpy as np
import pytest
import scipy.sparse as sp

from klayout_power_switch_extractor.explorer import fixtures as fx
from klayout_power_switch_extractor.explorer.contract import ContractError
from klayout_power_switch_extractor.explorer.nodal import GroundedOperator, pair_equipotential_direct
from klayout_power_switch_extractor.explorer.partition import (SpatialReduction, assign_slices,
                                                               checks_against_monolithic, dense_schur)

R_TOL = 1e-8          # same-mesh R (decision s.7)
RES_TOL = 1e-6        # KCL and energy residuals


def box(d, layer, x0, y0, x1, y1, e=1e-6):
    return d.nodes_in(layer, [(x0 - e, y0 - e), (x1 + e, y0 - e), (x1 + e, y1 + e), (x0 - e, y1 + e)])


def reduce(d, n, axis='x', extra=(), bounds=None):
    t, v = assign_slices(d, axis, n, bounds)
    return SpatialReduction(d, t, v, retained_extra=extra)


def assert_exact(c, tight=False):
    tol = 1e-10 if tight else R_TOL
    assert c['R_relative_discrepancy'] <= tol
    assert c['kcl_free_node_normalised'] <= RES_TOL and c['energy_residual_relative'] <= RES_TOL
    assert c['terminal_current_consistency'] <= RES_TOL and c['slice_loss_sum_vs_total'] <= RES_TOL


@pytest.mark.parametrize('n', [1, 2, 4, 8])
def test_strip_slicing_equivalence_and_strict_series(n):
    d = fx.strip()
    a, b = box(d, '8/0', 0, 0, 0, 2), box(d, '8/0', 10, 0, 10, 2)
    red = reduce(d, n, extra=a + b)
    c = checks_against_monolithic(red, a, b)
    assert_exact(c, tight=True)
    assert abs(c['R_reduced'] - 0.1 * 10 / 2) <= 1e-12          # exact analytical (uniform field)
    own = red.ownership
    assert own['triangles_owned'] == own['triangles'] and own['floating_nodes'] == 0
    if n in (1, 2, 4):                                          # slice edges on grid lines: strict series
        i2 = c['I_A'] ** 2
        for p in c['slice_loss_w']:
            assert abs(p / i2 - 0.1 * (10 / n) / 2) <= 1e-12


@pytest.mark.parametrize('n', [1, 2, 3, 10])
def test_two_layer_vias_owned_once_and_exact(n):
    d = fx.two_layer_strip()
    a, b = box(d, '8/0', 0, 0, 0, 2), box(d, '8/0', 10, 0, 10, 2)
    red = reduce(d, n, extra=a + b, bounds=(0.0, 10.0))
    own = red.ownership
    assert own['vias_owned'] == own['vias'] == 10 and own['triangles_owned'] == own['triangles']
    c = checks_against_monolithic(red, a, b)
    assert_exact(c, tight=True)
    k = red.K.toarray(); s = dense_schur(red.full, red.retained)
    assert np.linalg.norm(k - s) <= 1e-12 * np.linalg.norm(s)


def test_patch_spanning_slices_and_holes():
    d = fx.l_shape_with_hole(h=0.25)
    a = box(d, '8/0', 0, 0, 0, 2)
    b = box(d, '8/0', 4, 5.5, 6, 6)                              # finite patch across the x = 5 slice edge
    for axis, n in (('x', 2), ('x', 4), ('y', 3)):
        red = reduce(d, n, axis, extra=a + b)
        c = checks_against_monolithic(red, a, b)
        assert_exact(c)
        assert abs(c['R_reduced'] - pair_equipotential_direct(d.operator(), a, b)['R']) <= R_TOL * c['R_reduced']


def test_signed_entries_preserved_not_resistors():
    d = fx.strip(h=0.5)
    d.xy = d.xy.copy(); d.xy[:, 0] += 1.5 * d.xy[:, 1]           # sheared mesh: obtuse triangles
    g = d.operator()
    assert int(((g - sp.diags(g.diagonal())) > 1e-12).sum()) > 0  # positive off-diagonals in the P1 operator
    red = reduce(d, 4)
    assert red.ownership['reduced_positive_off_diagonals'] > 0   # kept, signed; not converted to resistor edges
    k = red.K.toarray(); s = dense_schur(red.full, red.retained)
    assert np.linalg.norm(k - s) <= 1e-12 * np.linalg.norm(s)
    a, b = box(d, '8/0', 0, 0, 0.01, 0), box(d, '8/0', 13, 2, 13.01, 2)
    red2 = reduce(d, 4, extra=a + b)
    assert_exact(checks_against_monolithic(red2, a, b), tight=True)


def test_rhs_reduction_for_interior_injection():
    d = fx.strip()
    red = reduce(d, 4)
    src = box(d, '8/0', 1, 1, 1, 1); snk = box(d, '8/0', 8.5, 1, 8.5, 1)
    assert len(src) == len(snk) == 1 and src[0] not in red.rpos and snk[0] not in red.rpos
    f = np.zeros(len(d.xy)); f[src[0]] = 1e-3; f[snk[0]] = -1e-3
    ground = int(red.retained[0])
    v = red.solve_injection(f, ground)
    ref = GroundedOperator(red.full).solve(f)
    ref = ref - ref[ground]
    assert np.max(np.abs(v - ref)) <= 1e-12 * np.max(np.abs(ref))
    p_tri, _ = d.element_power(v)
    assert abs(p_tri.sum() - f @ v) <= 1e-10 * abs(f @ v)        # energy of the reconstructed field


def test_floating_island_excluded_without_leakage():
    d = fx.l_shape_with_hole(h=0.25, island=True)
    d0 = fx.l_shape_with_hole(h=0.25)
    a, b = box(d, '8/0', 0, 0, 0, 2), box(d, '8/0', 4, 6, 6, 6)
    red = reduce(d, 2, extra=a + b)
    assert red.ownership['floating_nodes'] > 0
    c = checks_against_monolithic(red, a, b)
    assert_exact(c)
    r0 = pair_equipotential_direct(d0.operator(), box(d0, '8/0', 0, 0, 0, 2), box(d0, '8/0', 4, 6, 6, 6))['R']
    assert abs(c['R_reduced'] - r0) <= 1e-10 * r0
    f = np.zeros(len(d.xy)); f[red.floating[0]] = 1.0; f[red.floating[1]] = -1.0
    with pytest.raises(ContractError):
        red.reduce_rhs(f)


def test_route_effective_and_excitation_dependent_slice_loss():
    d = fx.l_shape_with_hole(h=0.25)
    a = box(d, '8/0', 0, 0, 0, 2)
    b = box(d, '8/0', 4, 6, 6, 6)
    c_ = box(d, '8/0', 6, 0, 6, 2)
    red = reduce(d, 3, extra=a + b + c_)
    ab = checks_against_monolithic(red, a, b)
    ac = checks_against_monolithic(red, a, c_)
    sab = np.array(ab['slice_loss_w']) / ab['I_A'] ** 2
    sac = np.array(ac['slice_loss_w']) / ac['I_A'] ** 2
    assert abs(sab.sum() - ab['R_reduced']) <= 1e-10 * ab['R_reduced']
    assert abs(sac.sum() - ac['R_reduced']) <= 1e-10 * ac['R_reduced']
    assert np.max(np.abs(sab - sac)) > 1e-3                      # same slice, different value: not intrinsic


def test_current_return_slice_has_loss_without_net_current():
    d = fx.u_shape()
    a, b = box(d, '8/0', 0, 0, 0, 1), box(d, '8/0', 0, 2, 0, 3)
    red = reduce(d, 4, extra=a + b, bounds=(0.0, 8.0))
    c = checks_against_monolithic(red, a, b)
    assert_exact(c)
    v = pair_equipotential_direct(red.full, a, b)['v']
    last = red.parts[3]
    i_loc = last['G'] @ np.nan_to_num(v[np.concatenate([last['b'], last['i']])][np.argsort(
        np.concatenate([last['bi'], last['ii']]))])
    nodes = np.empty(len(i_loc), np.int64); nodes[last['bi']] = last['b']; nodes[last['ii']] = last['i']
    iface = np.isin(nodes, red.interface)
    lower = iface & (d.xy[nodes, 1] <= 1 + 1e-9)
    assert abs(i_loc[iface].sum()) <= 1e-9 * c['I_A']           # zero net current through the cut
    assert abs(abs(i_loc[lower].sum()) - c['I_A']) <= 1e-9 * c['I_A']   # but the full current flows out and back
    assert c['slice_loss_w'][3] > 0.05 * c['power_w']           # so a "series slice resistance" is undefined


def test_refined_independent_reference_within_half_percent():
    """L-bend with hole (reentrant corners, no exact analytical value). P1 conforming FEM overestimates the
    conductance (energy bound), so R must increase monotonically under nested refinement. h = 0.25 misses the
    0.5 % target (0.86 %, recorded in CHECKPOINT1.md); h = 0.125 meets it (0.32 %) against an h = 0.03125 reference.
    No convergence order is claimed."""
    vals = {}
    for h in (0.25, 0.125, 0.0625, 0.03125):
        d = fx.l_shape_with_hole(h=h)
        vals[h] = pair_equipotential_direct(d.operator(), box(d, '8/0', 0, 0, 0, 2), box(d, '8/0', 4, 6, 6, 6))['R']
    seq = [vals[h] for h in (0.25, 0.125, 0.0625, 0.03125)]
    assert all(x < y for x, y in zip(seq, seq[1:]))
    assert abs(vals[0.25] - vals[0.03125]) / vals[0.03125] > 5e-3
    assert abs(vals[0.125] - vals[0.03125]) / vals[0.03125] <= 5e-3
