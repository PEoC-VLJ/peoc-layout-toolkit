"""SA-013 adjoint verification prerequisite: consistent sheet-resistance perturbation (synthetic, no PSP, no layout).

Two meshed sheets ('8/0' Metal1-like, '10/0' Metal2-like) joined by a lumped via; terminals at both ends."""
import math
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from klayout_power_switch_extractor.resistance.sparse_fem import SparseSystem, SortedIndex, element_matrices
from klayout_power_switch_extractor.resistance.partitioned_newton import FullOperator
from klayout_power_switch_extractor.resistance.mos_coupled import _passive_power
from klayout_power_switch_extractor.multilayer.perturbation import perturbed_sheet, layer_matrix
from klayout_power_switch_extractor.multilayer.sensitivity import from_sparse_system


def _grid(nx, ny, x0, dx=0.1, dy=0.1):
    xy = np.array([(x0 + i * dx, j * dy) for j in range(ny) for i in range(nx)], float)
    tri = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i; b = a + 1; c = a + nx; d = c + 1
            tri += [(a, b, d), (a, d, c)]
    return xy, np.array(tri, np.int64)


def _system(rho1=0.11, rho2=0.088, g_via=1 / 9.0):
    meshes = [('8/0', rho1, *_grid(8, 4, 0.0)), ('10/0', rho2, *_grid(8, 4, 0.0))]
    rows, cols, vals, blocks, off = [], [], [], [], 0
    for k, (layer, rho, xy, tri) in enumerate(meshes):
        gmap = np.arange(off, off + len(xy)); off += len(xy)
        r, c, v, area, bx, by = element_matrices(xy, tri, rho)
        rows.append(gmap[r]); cols.append(gmap[c]); vals.append(v)
        blocks.append(dict(pid=k, layer=layer, sheet_rho=rho, map=gmap, tri=tri, area=area, bx=bx, by=by, xy=xy))
    n = off
    i, j = 31, 32 + 31                       # last node of sheet 1 <-> last node of sheet 2
    rows.append(np.array([i, j, i, j])); cols.append(np.array([i, j, j, i])); vals.append(np.array([g_via, g_via, -g_via, -g_via]))
    lumped = [(i, j, g_via, dict(cut_layer='19/0', layer='19/0'))]
    m = sp.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    m.sum_duplicates()
    ids = np.arange(n, dtype=np.int64)
    return SparseSystem(m, ids, SortedIndex(ids), blocks, lumped, 0.0)


def _problem(system):
    ports = {'A': 0, 'B': 32}                # sheet-1 first node (source), sheet-2 first node (drain)
    return SimpleNamespace(system=system, system_index=None, reduction=FullOperator(system.matrix, ports))


def _solve(K, a=0, b=32, I=1e-3):
    n = K.shape[0]; keep = np.array([k for k in range(n) if k != a])
    rhs = np.zeros(n); rhs[b] = I
    v = np.zeros(n); v[keep] = spla.spsolve(K[keep][:, keep].tocsc(), rhs[keep])
    return v


def _quad(K, v):
    return float(v @ (K @ v))


@pytest.mark.parametrize('delta', [0.05, -0.05])
def test_perturbed_operator_equals_fresh_assembly(delta):
    s0 = _system(); s1 = _system(rho1=0.11 * math.exp(delta))
    p = _problem(s0)
    with perturbed_sheet(p, s0, '8/0', math.exp(delta)) as info:
        assert abs(info['operator'] - s1.matrix).max() < 1e-12 * abs(s1.matrix).max()
        assert info['check'] < 1e-12 * abs(s1.matrix).max()
        assert abs(p.reduction.matrix - s1.matrix).max() < 1e-12 * abs(s1.matrix).max()


def test_power_audit_kcl_and_energy_are_consistent_under_perturbation():
    s = _system(); p = _problem(s); f = math.exp(0.05)
    with perturbed_sheet(p, s, '8/0', f):
        K = p.reduction.matrix
        v = _solve(K)
        layers, vias = _passive_power(p, v)
        p_ext = v[32] * 1e-3                                  # V_B * I (A is the gauge, V_A = 0)
        assert abs(sum(layers.values()) + vias - _quad(K, v)) <= 1e-12 * _quad(K, v)
        assert abs(p_ext - (sum(layers.values()) + vias)) <= 1e-10 * p_ext           # four-terminal-type energy balance
        res = K @ v; interior = np.ones(K.shape[0], bool); interior[[0, 32]] = False
        assert np.max(np.abs(res[interior])) < 1e-12                                     # recovered KCL
        assert abs(res[32] - 1e-3) < 1e-12                                               # actual drain current


def test_operator_only_replacement_reproduces_the_original_audit_failure():
    """What the pilot did: operator perturbed, blocks not -> power audit off by (1/f - 1) * P_Metal1 (relative ~ 1e-2 here)."""
    s = _system(); f = math.exp(0.05)
    G, _ = layer_matrix(s, '8/0')
    K1 = (s.matrix + (1 / f - 1) * G).tocsr()
    p = SimpleNamespace(system=s, system_index=None, reduction=FullOperator(K1, {'A': 0, 'B': 32}))
    v = _solve(K1)
    layers, vias = _passive_power(p, v)
    gap = _quad(K1, v) - (sum(layers.values()) + vias)
    assert gap == pytest.approx((1 / f - 1) * layers['8/0'], rel=1e-9)
    assert abs(gap) / _quad(K1, v) > 1e-6                                               # would fail rel_tol = 1e-6


def test_restoration_is_exact_and_parameterisation_matches_adjoint_groups():
    s = _system(); p = _problem(s)
    red0, mat0, rho0 = p.reduction, s.matrix, [b['sheet_rho'] for b in s.element_blocks]
    net = from_sparse_system(s, 'layer')                       # the grouping used by the pilot adjoint (tools/sa013/pilot_adjoint.py)
    G_m1 = net.matrix([1.0 if str(g.layer) == '8/0' else 0.0 for g in net.groups])
    with perturbed_sheet(p, s, '8/0', math.exp(0.05)) as info:
        assert abs(info['G_layer'] - G_m1).max() < 1e-12 * abs(G_m1).max()
        d = info['operator'] - mat0
        assert abs(d - (math.exp(-0.05) - 1) * info['G_layer']).max() < 1e-12 * abs(mat0).max()   # d K / d ln rho = -G at 0
    assert p.reduction is red0 and s.matrix is mat0 and [b['sheet_rho'] for b in s.element_blocks] == rho0


def test_invalid_factor_and_inconsistent_reduction_fail_closed():
    s = _system(); p = _problem(s)
    with pytest.raises(ValueError):
        with perturbed_sheet(p, s, '8/0', 0.0):
            pass
    p.reduction = FullOperator(s.matrix * 2.0, {'A': 0, 'B': 32})
    with pytest.raises(RuntimeError):
        with perturbed_sheet(p, s, '8/0', 1.05):
            pass
