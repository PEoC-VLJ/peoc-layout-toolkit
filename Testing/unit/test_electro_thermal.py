"""Unit tests for Electro-Thermal Coupled Resistance Solver with Self-Heating Feedback (Task 6.4)."""

from __future__ import annotations

import math
import pytest
import numpy as np

from klayout_power_switch_extractor.geometry.mesh import MeshGenerator2D
from klayout_power_switch_extractor.resistance.electro_thermal import (
    ElectroThermalResult,
    ElectroThermalSolver,
    solve_electro_thermal_mesh,
)


def test_vanishing_self_heating_at_low_bias():
    """Verify that as V_ds -> 0, self-heating vanishes and R_hot ~= R_cold."""
    rect = [(0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.0, sheet_rho=1.0)
    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((20.0, 0.0), (20.0, 10.0), tol=1e-4)

    # 1. Zero bias
    res_zero = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=0.0,
        t_ambient_c=25.0,
        alpha=0.0039,
    )
    assert res_zero.converged is True
    assert res_zero.thermal_runaway is False
    assert abs(res_zero.r_hot_ohm - res_zero.r_cold_ohm) < 1e-12
    assert res_zero.delta_r_percent == 0.0
    assert abs(res_zero.t_peak_c - 25.0) < 1e-12

    # 2. Near-zero bias (100 uV)
    res_micro = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=1e-4,
        t_ambient_c=25.0,
        alpha=0.0039,
    )
    assert res_micro.converged is True
    assert abs(res_micro.r_hot_ohm - res_micro.r_cold_ohm) / res_micro.r_cold_ohm < 1e-5
    assert abs(res_micro.t_peak_c - 25.0) < 0.01


def test_monotonic_resistance_rise_with_voltage():
    """Verify that R_hot increases monotonically with applied voltage due to self-heating."""
    rect = [(0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.0, sheet_rho=0.5)
    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((20.0, 0.0), (20.0, 10.0), tol=1e-4)

    voltages = [0.2, 0.6, 1.2, 1.8]
    r_hots = []
    t_peaks = []
    powers = []

    for v in voltages:
        res = solve_electro_thermal_mesh(
            mesh=mesh,
            source_nodes=src,
            drain_nodes=drn,
            v_ds=v,
            t_ambient_c=20.0,
            alpha=0.0039,
            r_th_area=2500.0,  # 2,500 K*um^2/W (physically realistic on-chip thermal impedance)
        )
        assert res.converged is True
        r_hots.append(res.r_hot_ohm)
        t_peaks.append(res.t_peak_c)
        powers.append(res.power_total_w)

    # Monotonic rise in hot resistance
    for i in range(len(r_hots) - 1):
        assert r_hots[i + 1] > r_hots[i], f"Non-monotonic R_hot: {r_hots[i+1]} <= {r_hots[i]}"
        assert t_peaks[i + 1] > t_peaks[i], f"Non-monotonic T_peak: {t_peaks[i+1]} <= {t_peaks[i]}"
        assert powers[i + 1] > powers[i], f"Non-monotonic Power: {powers[i+1]} <= {powers[i]}"


def test_convergence_stability_and_summary():
    """Verify convergence stability within 10 iterations on standard test conductors."""
    rect = [(0.0, 0.0), (30.0, 0.0), (30.0, 15.0), (0.0, 15.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.5, sheet_rho=0.1)
    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 15.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((30.0, 0.0), (30.0, 15.0), tol=1e-4)

    res = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=0.8,
        t_ambient_c=20.0,
        alpha=0.0039,
        r_th_area=2500.0,
        tol=1e-4,
    )

    assert res.converged is True
    assert res.thermal_runaway is False
    assert res.iterations <= 10, f"Expected convergence <= 10 iterations, took {res.iterations}"
    assert res.r_hot_ohm > res.r_cold_ohm
    assert res.delta_r_percent > 0

    # Summary formatting
    summary = res.summary_text()
    assert "ELECTRO-THERMAL COUPLED RESISTANCE & SELF-HEATING REPORT" in summary
    assert "CONVERGED" in summary
    assert "RESISTANCE DEGRADATION" in summary
    assert "Cold Resistance" in summary
    assert "Hot Resistance" in summary


def test_thermal_runaway_detection():
    """Verify that extreme power density and thermal resistance triggers thermal runaway."""
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.5, sheet_rho=0.05)
    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((10.0, 0.0), (10.0, 10.0), tol=1e-4)

    # 10 V across 0.05 Ohm resistor -> 200 A -> 2000 W!
    # With large R_th_area = 1e9, temperature exceeds 500 C runaway limit
    res = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=10.0,
        t_ambient_c=25.0,
        alpha=0.0039,
        r_th_area=1.0e9,
        runaway_temp_c=400.0,
    )

    assert res.thermal_runaway is True
    assert res.converged is False
    assert res.t_peak_c > 400.0
    assert "THERMAL RUNAWAY" in res.summary_text()


def test_lumped_vs_area_thermal_resistance():
    """Verify that specifying lumped thermal resistance scales appropriately with area."""
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.5, sheet_rho=1.0)
    src = mesh.find_nodes_near_segment((0.0, 0.0), (0.0, 10.0), tol=1e-4)
    drn = mesh.find_nodes_near_segment((10.0, 0.0), (10.0, 10.0), tol=1e-4)

    # Area is 100 um^2. If r_th_lumped = 50 K/W, then r_th_area = 50 * 100 = 5000.0 K*um^2/W
    res_lumped = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=0.5,
        r_th_lumped=50.0,
    )

    res_area = solve_electro_thermal_mesh(
        mesh=mesh,
        source_nodes=src,
        drain_nodes=drn,
        v_ds=0.5,
        r_th_area=5000.0,
    )

    assert res_lumped.converged is True
    assert res_area.converged is True
    assert abs(res_lumped.r_hot_ohm - res_area.r_hot_ohm) / res_area.r_hot_ohm < 1e-4
    assert abs(res_lumped.t_peak_c - res_area.t_peak_c) < 0.1


def test_electro_thermal_error_handling():
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    mesh = MeshGenerator2D.create_polygon_mesh(rect, max_edge_length=2.5, sheet_rho=1.0)
    src = [0, 1]
    drn = [2, 3]

    with pytest.raises(ValueError, match="v_ds must be non-negative"):
        solve_electro_thermal_mesh(mesh, src, drn, v_ds=-2.0)

    with pytest.raises(ValueError, match="alpha must be non-negative"):
        solve_electro_thermal_mesh(mesh, src, drn, alpha=-0.001)

    with pytest.raises(ValueError, match="Thermal resistance must be positive"):
        solve_electro_thermal_mesh(mesh, src, drn, r_th_area=-500.0)
