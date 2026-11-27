"""Unit tests for Unstructured 2D Delaunay Meshing Engine and Resistance Solver (Task 6.2)."""

from __future__ import annotations

import math
import pytest
import numpy as np

from klayout_power_switch_extractor.geometry.mesh import (
    point_in_polygon,
    point_in_polygon_with_holes,
    sample_polygon_boundary,
    extract_polygon_coordinates,
    MeshGenerator2D,
    PolygonMesh2D,
)
from klayout_power_switch_extractor.resistance.solvers import (
    solve_unstructured_mesh_resistance,
    UnstructuredMeshSolveResult,
)

# Headless-safe import of pya
try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None


def test_point_in_polygon():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert point_in_polygon(5.0, 5.0, square) is True
    assert point_in_polygon(0.0, 5.0, square) is True  # Boundary
    assert point_in_polygon(-1.0, 5.0, square) is False
    assert point_in_polygon(12.0, 5.0, square) is False

    # L-shaped polygon
    l_shape = [
        (0.0, 0.0), (20.0, 0.0), (20.0, 10.0),
        (10.0, 10.0), (10.0, 20.0), (0.0, 20.0)
    ]
    assert point_in_polygon(5.0, 5.0, l_shape) is True
    assert point_in_polygon(5.0, 15.0, l_shape) is True
    assert point_in_polygon(15.0, 5.0, l_shape) is True
    # In the cut-out corner (15, 15)
    assert point_in_polygon(15.0, 15.0, l_shape) is False


def test_point_in_polygon_with_holes():
    outer = [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)]
    hole = [(8.0, 8.0), (12.0, 8.0), (12.0, 12.0), (8.0, 12.0)]

    assert point_in_polygon_with_holes(5.0, 5.0, outer, [hole]) is True
    # Inside the hole -> must be False
    assert point_in_polygon_with_holes(10.0, 10.0, outer, [hole]) is False
    # Outside the outer perimeter
    assert point_in_polygon_with_holes(25.0, 10.0, outer, [hole]) is False


def test_sample_polygon_boundary():
    pts = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    refined = sample_polygon_boundary(pts, max_edge_length=2.5)
    assert len(refined) == 16  # 4 segments subdivided into 4 parts each
    for x, y in refined:
        assert (x == 0.0 or x == 10.0 or y == 0.0 or y == 10.0)


def test_mesh_rectangle_analytic_square():
    """Verify that a 10 um x 10 um square with R_sq = 1.0 Ohm/sq solves to 1.0 Ohm +/- 2%."""
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(
        square,
        max_edge_length=1.0,
        sheet_rho=1.0,
    )

    assert mesh.node_count > 20
    assert mesh.triangle_count > 30

    # Source is on left boundary (x = 0), Drain on right boundary (x = 10)
    source_nodes = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drain_nodes = mesh.find_nodes_near_segment((10.0, 0.0), (10.0, 10.0), tol=1e-4)

    assert len(source_nodes) >= 5
    assert len(drain_nodes) >= 5

    res = solve_unstructured_mesh_resistance(
        mesh,
        source_nodes=source_nodes,
        drain_nodes=drain_nodes,
        v_ds=1.0,
    )

    # Analytic value is 1.0 Ohm
    expected_r = 1.0
    rel_error = abs(res.resistance_ohm - expected_r) / expected_r
    assert rel_error < 0.02, f"Expected 1.0 Ohm, got {res.resistance_ohm:.4f} Ohm (error: {rel_error*100:.2f}%)"
    assert res.conservation_error < 1e-4


def test_mesh_rectangle_aspect_ratio_2x1():
    """Verify that a 20 um (L) x 10 um (W) rectangle with R_sq = 1.0 Ohm/sq solves to 2.0 Ohm +/- 2%."""
    rect = [(0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(
        rect,
        max_edge_length=1.0,
        sheet_rho=1.0,
    )

    # Current flows along X: Left (x=0) to Right (x=20)
    source_nodes = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drain_nodes = mesh.find_nodes_near_segment((20.0, 0.0), (20.0, 10.0), tol=1e-4)

    res = solve_unstructured_mesh_resistance(
        mesh,
        source_nodes=source_nodes,
        drain_nodes=drain_nodes,
        v_ds=1.0,
    )

    # Analytic value is 2.0 Ohm
    expected_r = 2.0
    rel_error = abs(res.resistance_ohm - expected_r) / expected_r
    assert rel_error < 0.02, f"Expected 2.0 Ohm, got {res.resistance_ohm:.4f} Ohm (error: {rel_error*100:.2f}%)"
    assert res.conservation_error < 1e-4


def test_mesh_l_shaped_polygon():
    """Verify meshing of concave L-shaped polygon and check that cut-out quadrant is void."""
    l_shape = [
        (0.0, 0.0), (20.0, 0.0), (20.0, 10.0),
        (10.0, 10.0), (10.0, 20.0), (0.0, 20.0)
    ]
    mesh = MeshGenerator2D.create_polygon_mesh(
        l_shape,
        max_edge_length=2.0,
        sheet_rho=0.05,
    )

    # Check that no triangle centroid lies in the cutout region (x > 10 and y > 10)
    for tri in mesh.triangles:
        p1 = mesh.nodes[tri[0]]
        p2 = mesh.nodes[tri[1]]
        p3 = mesh.nodes[tri[2]]
        cx = (p1[0] + p2[0] + p3[0]) / 3.0
        cy = (p1[1] + p2[1] + p3[1]) / 3.0
        assert not (cx > 10.01 and cy > 10.01), f"Triangle centroid {cx}, {cy} found in cutout!"

    # Solve from bottom edge (y=0) to top-left edge (y=20, x in [0, 10])
    source_nodes = mesh.find_nodes_near_segment((0.0, 0.0), (20.0, 0.0), tol=1e-4)
    drain_nodes = mesh.find_nodes_near_segment((0.0, 20.0), (10.0, 20.0), tol=1e-4)

    res = solve_unstructured_mesh_resistance(
        mesh,
        source_nodes=source_nodes,
        drain_nodes=drain_nodes,
        v_ds=1.5,
    )

    assert res.resistance_ohm > 0
    assert res.current_A > 0
    assert res.conservation_error < 1e-4


def test_mesh_polygon_with_hole():
    """Verify that a polygon with an interior hole has higher resistance than solid."""
    outer = [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)]
    hole = [(6.0, 6.0), (14.0, 6.0), (14.0, 14.0), (6.0, 14.0)]

    # Solid mesh
    solid_mesh = MeshGenerator2D.create_polygon_mesh(outer, max_edge_length=1.5, sheet_rho=1.0)
    solid_src = solid_mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 20.0), tol=1e-4)
    solid_drn = solid_mesh.find_nodes_near_segment((20.0, 0.0), (20.0, 20.0), tol=1e-4)
    solid_res = solve_unstructured_mesh_resistance(solid_mesh, source_nodes=solid_src, drain_nodes=solid_drn)

    # Mesh with hole
    holed_mesh = MeshGenerator2D.create_polygon_mesh(outer, holes=[hole], max_edge_length=1.5, sheet_rho=1.0)
    holed_src = holed_mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 20.0), tol=1e-4)
    holed_drn = holed_mesh.find_nodes_near_segment((20.0, 0.0), (20.0, 20.0), tol=1e-4)
    holed_res = solve_unstructured_mesh_resistance(holed_mesh, source_nodes=holed_src, drain_nodes=holed_drn)

    # Verify no nodes or triangle centroids inside the hole
    for tri in holed_mesh.triangles:
        p1 = holed_mesh.nodes[tri[0]]
        p2 = holed_mesh.nodes[tri[1]]
        p3 = holed_mesh.nodes[tri[2]]
        cx = (p1[0] + p2[0] + p3[0]) / 3.0
        cy = (p1[1] + p2[1] + p3[1]) / 3.0
        assert not (6.01 < cx < 13.99 and 6.01 < cy < 13.99), f"Centroid ({cx}, {cy}) inside hole!"

    # Hole obstructs current flow, so resistance must increase
    assert holed_res.resistance_ohm > solid_res.resistance_ohm


def test_klayout_shape_ingestion():
    if pya is not None and hasattr(pya, "DBox"):
        box = pya.DBox(0.0, 0.0, 15.0, 5.0)
        mesh = MeshGenerator2D.create_polygon_mesh(box, max_edge_length=1.0, sheet_rho=1.0)
        assert mesh.node_count > 10

        src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 5.0), tol=1e-4)
        drn = mesh.find_nodes_near_segment((15.0, 0.0), (15.0, 5.0), tol=1e-4)
        res = solve_unstructured_mesh_resistance(mesh, source_nodes=src, drain_nodes=drn)
        # Expected: 15 / 5 = 3.0 Ohm
        assert abs(res.resistance_ohm - 3.0) / 3.0 < 0.03


def test_solver_error_conditions():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(square, max_edge_length=2.0, sheet_rho=1.0)

    # Empty boundary sets
    with pytest.raises(ValueError, match="must both be non-empty"):
        solve_unstructured_mesh_resistance(mesh, source_nodes=[], drain_nodes=[0, 1])

    # Overlapping boundary sets
    with pytest.raises(ValueError, match="must be disjoint"):
        solve_unstructured_mesh_resistance(mesh, source_nodes=[0, 1], drain_nodes=[1, 2])

    # Negative sheet_rho
    with pytest.raises(ValueError, match="sheet_rho must be positive"):
        MeshGenerator2D.create_polygon_mesh(square, sheet_rho=-5.0)
