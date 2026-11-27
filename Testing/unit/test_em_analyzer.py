"""Unit tests for Automated Current Density & Electromigration (EM) Hotspot Analyzer (Task 6.3)."""

from __future__ import annotations

import math
import pytest
import numpy as np

from klayout_power_switch_extractor.geometry.mesh import MeshGenerator2D
from klayout_power_switch_extractor.resistance.solvers import solve_unstructured_mesh_resistance
from klayout_power_switch_extractor.resistance.em_analyzer import (
    EMRiskTier,
    EMElementResult,
    HotspotCluster,
    EMAnalysisReport,
    ElectromigrationAnalyzer,
)


def test_uniform_rectangular_strip_em():
    """Verify that a uniform rectangular strip exhibits J = I / W +/- 1% and CCF ~= 1.0."""
    width = 10.0   # Y: 0 to 10 um
    length = 20.0  # X: 0 to 20 um
    sheet_rho = 1.0  # 1.0 Ohm/sq
    metal_thick = 0.5  # 0.5 um
    v_ds = 1.0  # 1.0 V

    rect = [(0.0, 0.0), (length, 0.0), (length, width), (0.0, width)]
    mesh = MeshGenerator2D.create_polygon_mesh(
        rect,
        max_edge_length=1.0,
        sheet_rho=sheet_rho,
    )

    src_nodes = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, width), tol=1e-4)
    drn_nodes = mesh.find_nodes_near_segment((length, 0.0), (length, width), tol=1e-4)

    solve_res = solve_unstructured_mesh_resistance(
        mesh,
        source_nodes=src_nodes,
        drain_nodes=drn_nodes,
        v_ds=v_ds,
    )

    # Theoretical current: I = V / R = 1.0 / (1.0 * 20 / 10) = 0.5 A = 500 mA
    # Theoretical sheet current density: J_sheet = I / W = 500 mA / 10 um = 50.0 mA/um
    # Theoretical volumetric current density: J_vol = (0.1 * 50) / 0.5 = 10.0 MA/cm^2
    report = ElectromigrationAnalyzer.analyze_mesh(
        mesh=mesh,
        solution_voltages=solve_res,
        j_max_ma_cm2=15.0,  # Above 10 MA/cm^2 so SAFE
        metal_thickness_um=metal_thick,
        sheet_rho=sheet_rho,
    )

    expected_j_sheet = 50.0  # mA/um
    expected_j_vol = 10.0    # MA/cm^2

    # Average and peak current density match theoretical value within 1%
    assert abs(report.j_avg_sheet_ma_um - expected_j_sheet) / expected_j_sheet < 0.01
    assert abs(report.j_peak_sheet_ma_um - expected_j_sheet) / expected_j_sheet < 0.01
    assert abs(report.j_avg_vol_ma_cm2 - expected_j_vol) / expected_j_vol < 0.01

    # Current Crowding Factor on uniform strip must be ~1.0
    assert abs(report.current_crowding_factor - 1.0) < 0.02
    assert report.passed_em is True
    assert report.safe_count == report.total_elements
    assert report.violation_count == 0


def test_l_shaped_conductor_bend_crowding():
    """Verify that current crowding occurs at the re-entrant inside corner of an L-shaped bend (CCF > 1.5)."""
    l_shape = [
        (0.0, 0.0), (20.0, 0.0), (20.0, 10.0),
        (10.0, 10.0), (10.0, 20.0), (0.0, 20.0)
    ]
    mesh = MeshGenerator2D.create_polygon_mesh(
        l_shape,
        max_edge_length=1.5,
        sheet_rho=0.5,
    )

    # Source on bottom (y=0), Drain on top (y=20, x in [0, 10])
    src_nodes = mesh.find_nodes_near_segment((0.0, 0.0), (20.0, 0.0), tol=1e-4)
    drn_nodes = mesh.find_nodes_near_segment((0.0, 20.0), (10.0, 20.0), tol=1e-4)

    solve_res = solve_unstructured_mesh_resistance(
        mesh,
        source_nodes=src_nodes,
        drain_nodes=drn_nodes,
        v_ds=1.0,
    )

    report = ElectromigrationAnalyzer.analyze_mesh(
        mesh=mesh,
        solution_voltages=solve_res,
        j_max_ma_cm2=2.0,
        metal_thickness_um=0.3,
        sheet_rho=0.5,
    )

    # Current crowds around the inside 90-degree corner at (10.0, 10.0)
    assert report.current_crowding_factor > 1.5, (
        f"Expected CCF > 1.5 at L-corner, got {report.current_crowding_factor:.2f}"
    )

    # Check that hotspot is detected near the inside corner (10, 10)
    assert len(report.hotspots) > 0
    top_hotspot = report.hotspots[0]
    hx, hy = top_hotspot.peak_location
    dist_to_corner = math.hypot(hx - 10.0, hy - 10.0)
    assert dist_to_corner < 3.5, f"Hotspot peak ({hx:.2f}, {hy:.2f}) not near re-entrant corner (10, 10)!"


def test_em_violation_and_threshold_classification():
    """Verify that exceeding J_max flags VIOLATION and passed_em == False."""
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.0, sheet_rho=1.0)

    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((10.0, 0.0), (10.0, 10.0), tol=1e-4)

    # Applied voltage 1.0 V on 1.0 Ohm resistor -> 1.0 A -> 100 mA/um -> 20 MA/cm^2 (for t=0.5 um)
    solve_high = solve_unstructured_mesh_resistance(mesh, source_nodes=src, drain_nodes=drn, v_ds=1.0)

    # Set J_max to 5.0 MA/cm^2 (below 20 MA/cm^2) -> Must trigger VIOLATION
    rep_high = ElectromigrationAnalyzer.analyze_mesh(
        mesh=mesh,
        solution_voltages=solve_high,
        j_max_ma_cm2=5.0,
        metal_thickness_um=0.5,
    )
    assert rep_high.passed_em is False
    assert rep_high.violation_count > 0
    assert len(rep_high.hotspots) > 0

    # Lower applied voltage to 0.05 V -> current is 20x smaller (J_vol = 1.0 MA/cm^2)
    # With J_max = 5.0 MA/cm^2, J_vol / J_max = 0.20 <= 0.8 -> SAFE
    solve_low = solve_unstructured_mesh_resistance(mesh, source_nodes=src, drain_nodes=drn, v_ds=0.05)
    rep_low = ElectromigrationAnalyzer.analyze_mesh(
        mesh=mesh,
        solution_voltages=solve_low,
        j_max_ma_cm2=5.0,
        metal_thickness_um=0.5,
    )
    assert rep_low.passed_em is True
    assert rep_low.violation_count == 0
    assert rep_low.safe_count == rep_low.total_elements

    # Verify summary report text formatting
    summary = rep_high.summary_text()
    assert "ELECTROMIGRATION (EM) & CURRENT DENSITY ANALYSIS REPORT" in summary
    assert "VIOLATION DETECTED" in summary
    assert "Current Crowding Factor" in summary


def test_analyzer_error_handling():
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.0, sheet_rho=1.0)
    v_dict = {i: 1.0 for i in range(mesh.node_count)}

    with pytest.raises(ValueError, match="metal_thickness_um must be positive"):
        ElectromigrationAnalyzer.analyze_mesh(mesh, v_dict, metal_thickness_um=-0.2)

    with pytest.raises(ValueError, match="sheet_rho must be positive"):
        ElectromigrationAnalyzer.analyze_mesh(mesh, v_dict, sheet_rho=0.0)

    with pytest.raises(ValueError, match="Unsupported solution_voltages type"):
        ElectromigrationAnalyzer.analyze_mesh(mesh, "invalid_solution_string")
