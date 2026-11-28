"""SA-005 Test B (mesher equivalence) and Test K (mesh resource limits / recovery fallback).

The SA-005 mesher keeps the SA-004 algorithm and point insertion order; the frozen SA-004
triangulator is tests/reference/conforming_sa004.py. For every input the reference can mesh,
nodes and triangles must be bit-for-bit identical, and so is the assembled FEM operator."""
import importlib.util
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from klayout_power_switch_extractor.geometry import conforming as C
from klayout_power_switch_extractor.geometry.contact_footprints import intersections
from klayout_power_switch_extractor.geometry.mesh import (MeshGenerator2D, point_in_polygon_with_holes, points_in_polygon_with_holes,
                                                          cotangent_edges)

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('conforming_sa004', HERE / 'reference' / 'conforming_sa004.py')
REF = importlib.util.module_from_spec(spec); spec.loader.exec_module(REF)


def _ref_regions(outer, holes, patches):
    dom = SimpleNamespace(outer=tuple(outer), holes=tuple(tuple(h) for h in holes))
    return tuple(p for hull, voids in patches for p in intersections(hull, voids, dom))


def box(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


CASES = {
    'rectangle_plain': ([(0, 0), (6.0, 0), (6.0, 1.3), (0, 1.3)], [], 0.15, []),
    'rectangle_two_patches': ([(0, 0), (6.0, 0), (6.0, 1.3), (0, 1.3)], [], 0.2, [(box(0, 0, 0.5, 1.3), ()), (box(5.5, 0, 6.0, 1.3), ())]),
    'L_with_hole': ([(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4)], [[(0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)]], 0.1, []),
    'via_array_landings': ([(0, 0), (3.0, 0), (3.0, 2.35), (0, 2.35)], [], 0.15,
                           [(box(0.195 + 0.48 * i, 0.12 + 0.48 * j, 0.385 + 0.48 * i, 0.31 + 0.48 * j), ()) for i in range(5) for j in range(4)]),
    'comb_far_from_origin': ([(100.0, 50.0), (110.0, 50.0), (110.0, 51.0), (101.0, 51.0), (101.0, 55.0), (100.0, 55.0)], [], 0.15,
                             [(box(100.2, 50.2, 100.39, 50.39), ()), (box(109.0, 50.1, 109.9, 50.9), ())]),
}


@pytest.mark.parametrize('name', sorted(CASES))
def test_b_triangulation_bitwise_identical_to_sa004(name):
    outer, holes, h, patches = CASES[name]
    reg = _ref_regions(outer, holes, patches)
    n1, t1, a1 = C.triangulate(outer, holes, h, True, reg)
    n0, t0, a0 = REF.triangulate(outer, holes, h, True, reg)
    assert n1.shape == n0.shape and np.array_equal(n1, n0)
    assert t1.shape == t0.shape and np.array_equal(t1, t0)
    assert math.isclose(a1, a0, rel_tol=1e-12)


def test_b_points_in_polygon_identical_decisions():
    rng = np.random.default_rng(3)
    outer = [(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4)]
    hole = [(0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)]
    pts = np.concatenate([rng.uniform(-0.5, 4.5, (4000, 2)),
                          np.array([(x, y) for x, y in outer + hole]),        # vertices
                          np.array([(2.0, 0.0), (4.0, 0.5), (0.5, 0.3), (1.0, 2.5), (0.0, 2.0)])])   # on edges
    vec = points_in_polygon_with_holes(pts[:, 0], pts[:, 1], outer, [hole])
    ref = np.array([point_in_polygon_with_holes(x, y, outer, [hole]) for x, y in pts])
    assert np.array_equal(vec, ref)


def test_b_cotangent_edges_match_scalar_loop():
    outer, holes, h, patches = CASES['via_array_landings']
    n, t, _ = C.triangulate(outer, holes, h, True, _ref_regions(outer, holes, patches))
    rho = 0.088
    ref = {}
    for tri in t:
        a, b, c = map(int, tri)
        ab = n[b] - n[a]; ac = n[c] - n[a]; tw = float(ab[0] * ac[1] - ab[1] * ac[0])
        for u, v, o in ((b, c, a), (c, a, b), (a, b, c)):
            cot = float(np.dot(n[u] - n[o], n[v] - n[o])) / tw
            k = tuple(sorted((u, v))); ref[k] = ref.get(k, 0.0) + 0.5 * cot / rho
    new = cotangent_edges(n, t, rho)
    assert list(new) == list(ref)                                       # same keys, same insertion order
    assert max(abs(new[k] - ref[k]) for k in ref) <= 1e-12 * max(abs(v) for v in ref.values())


def test_b_network_operator_identical_and_analytic(tmp_path, monkeypatch):
    """Full probe extraction (FEM + vias): production mesher vs SA-004 reference triangulator give
    the same assembled matrix; the straight-conductor resistance matches the analytic value."""
    from sa004_fixtures import rectangle, solve, canonical, via_strip, PA, PB
    from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec
    gds = rectangle(tmp_path, 6.0, 1.0)
    r1, f1 = solve(gds, canonical(), h=0.2)
    rs = canonical().conductors['Metal1'].sheet_resistance_ohm_sq
    exact = rs * (6.0 - 2 * 0.5) / 1.0                                  # ideal probe patches of length 0.5 at both ends
    assert abs(r1['resistance']['R_eff_ohm'] - exact) / exact < 5e-3
    gds2, _, _ = via_strip(tmp_path, n=4)
    ra, fa = solve(gds2, canonical(), h=0.2, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    monkeypatch.setattr(C, 'triangulate', lambda o, hs, st, it=True, rr=(), budget=None, info=None: REF.triangulate(o, hs, st, it, rr))
    rb, fb = solve(gds2, canonical(), h=0.2, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    ma, mb = fa.system.matrix, fb.system.matrix
    assert ma.shape == mb.shape and ma.nnz == mb.nnz
    assert abs(ma - mb).max() == 0.0
    assert ra['resistance']['R_eff_ohm'] == rb['resistance']['R_eff_ohm']


# ------------------------------------------------------------------ Test K: controlled resource handling and recovery
def test_k_mesh_budget_domain_points():
    outer = [(0, 0), (10.0, 0), (10.0, 10.0), (0, 10.0)]
    with pytest.raises(C.MeshResourceError) as e:
        C.triangulate(outer, [], 0.05, True, (), budget=C.MeshBudget(max_domain_points=10000))
    assert e.value.code == 'MESH_RESOURCE_LIMIT' and e.value.details['stage'] == 'interior_grid'


def test_k_mesh_budget_network_estimate(tmp_path):
    from sa004_fixtures import rectangle, canonical
    from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry  # noqa: F401  (import check)
    from klayout_power_switch_extractor.resistance.physical_network import build_network, Electrode
    from klayout_power_switch_extractor.geometry.physical_layout import GeometrySnapshot, PolygonDomain
    snap = GeometrySnapshot((PolygonDomain('8/0', 'd0', ((0, 0), (20, 0), (20, 20), (0, 20)), ()),), (), dict(source='test', warnings=[]))
    el = dict(layers={'8/0': 0.11}, bridges=[])
    s = Electrode('8/0', ((0, 0), (1, 0), (1, 20), (0, 20)), 'S'); d = Electrode('8/0', ((19, 0), (20, 0), (20, 20), (19, 20)), 'D')
    with pytest.raises(C.MeshResourceError) as e:
        build_network(snap, el, s, d, 0.02, budget=C.MeshBudget(max_total_nodes=50000))
    assert e.value.details['stage'] == 'network_estimate'


def test_k_near_duplicate_seed_fallback():
    """NG1000 drain-pad footprint: a footprint edge sampled in both directions gives two seeds
    1e-12 um apart (different 12-decimal keys); the SA-004 algorithm refuses the domain. The SA-005
    mesher retries with near-duplicate seeds merged, records the fallback, and the result passes
    the coverage and boundary-conformity checks."""
    outer = [(63.0, 80.0), (73.0, 80.0), (73.0, 90.0), (63.0, 90.0)]
    reg = _ref_regions(outer, [], [(box(64.0, 81.0, 72.0, 89.0), ())])
    with pytest.raises(ValueError, match='coordinate precision'):
        REF.triangulate(outer, [], 0.15, True, reg)
    info = {}
    n, t, a = C.triangulate(outer, [], 0.15, True, reg, info=info)
    assert info['fallback'] and 'merged' in info['fallback']['action']
    assert math.isclose(a, 100.0, rel_tol=1e-9)
    # every refinement-patch vertex is a mesh node (exact boundaries preserved)
    keys = {tuple(p) for p in n.tolist()}
    for p in [(64.0, 81.0), (72.0, 81.0), (72.0, 89.0), (64.0, 89.0), (63.0, 80.0), (73.0, 90.0)]:
        assert p in keys
    # no two nodes closer than the merge tolerance
    from scipy.spatial import cKDTree
    d, _ = cKDTree(n).query(n, k=2)
    assert d[:, 1].min() > C.MERGE_TOL_UM


def test_k_fallback_moves_only_seed_points():
    outer = [(63.0, 80.0), (73.0, 80.0), (73.0, 90.0), (63.0, 90.0)]
    reg = _ref_regions(outer, [], [(box(64.0, 81.0, 72.0, 89.0), ())])
    info = {}
    C.triangulate(outer, [], 0.15, True, reg, info=info)
    fb = info['fallback']
    assert fb['domain_boundary_points_moved'] == 0
    assert all(k.split(' -> ')[0] in ('feature_seed', 'interior_grid', 'recovery_midpoint') for k in fb['merges_by_kind'])
    assert fb['max_merge_distance_um'] <= C.MERGE_TOL_UM


def test_k_fallback_network_connectivity(tmp_path):
    """Probe extraction through the fallback domain: the footprint resolves, the fallback is recorded
    in the mesh provenance, and the resistance agrees with a mesh that needs no fallback."""
    from sa004_fixtures import write_polys, canonical, PA, PB
    from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
    gds = write_polys(tmp_path / 'pad.gds', {'8/0': [(63.0, 80.0, 73.0, 90.0)], PA: [(64.0, 81.0, 72.0, 89.0)], PB: [(62.5, 79.5, 63.4, 90.5)]})
    out = {}
    for h in (0.15, 0.16):
        r = extract_probe_resistance(str(gds), canonical(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=h, keep_fields=True)
        assert r['status'] == 'OK', r['diagnostics']
        meshes = r['_field'].network.provenance['meshes']
        out[h] = (r['resistance']['R_eff_ohm'], any(m.get('mesh_fallback') for m in meshes.values()))
    assert out[0.15][1] and not out[0.16][1]
    assert abs(out[0.15][0] / out[0.16][0] - 1) < 5e-3
