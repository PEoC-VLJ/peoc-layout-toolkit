"""Coupled multi-finger channel and metal interconnect RON solver."""
from __future__ import annotations
import math
from typing import Dict, List, Optional, Set, Tuple

from klayout_power_switch_extractor.core.models import ConductorGrid, DeviceTopology, ExtractionResult
from klayout_power_switch_extractor.core.physics import (
    calculate_temperature_adjusted_rho,
    effective_channel_resistance,
    validate_physics,
)
from klayout_power_switch_extractor.resistance.solvers import solve_weighted_laplacian_cg


def solve_device_ron(
    grid: ConductorGrid,
    topology: DeviceTopology,
    resistivity_ohm_m: float,
    thickness_um: float,
    ron_finger_ohm: float,
    vds: float = 0.1,
    temp_c: float = 20.0,
    temp_coeff_metal: float = 0.0039,
) -> ExtractionResult:
    """Solve overall on-state resistance (RON) across coupled metal routing and channel fingers.
    
    Drain pins are held at Vds; Source pins are held at ground (0 V).
    """
    rho0, thickness, v_app = validate_physics(resistivity_ohm_m, thickness_um, vds)
    rho_t = calculate_temperature_adjusted_rho(rho0, temp_c, temp_coeff_metal)

    r_finger = float(ron_finger_ohm)
    if not math.isfinite(r_finger) or r_finger <= 0:
        raise ValueError(f"ron_finger_ohm must be finite and positive: {ron_finger_ohm}")

    nodes = {(x, y) for y, row in enumerate(grid.mask) for x, active in enumerate(row) if active}
    if not nodes:
        raise ValueError("Grid contains no active conductor pixels.")

    # Guard: verify each island has at least one modeled device link
    for island in topology.islands:
        if not any(a in island or b in island for a, b in topology.device_links):
            raise ValueError("Floating metal island detected without a connecting channel link.")

    sheet_conductance = (thickness * 1e-6) / rho_t
    channel_conductance = 1.0 / r_finger

    # Graph adjacency setup
    adjacency: Dict[Tuple[int, int], List[Tuple[Tuple[int, int], float]]] = {p: [] for p in nodes}

    # 1. 2D Sheet metal conductances
    for x, y in nodes:
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) in nodes:
                adjacency[(x, y)].append(((nx, ny), sheet_conductance))

    # 2. Coupled channel finger conductances between adjacent islands
    for node_a, node_b in topology.device_links:
        adjacency[node_a].append((node_b, channel_conductance))
        adjacency[node_b].append((node_a, channel_conductance))

    # 3. Boundary potentials: Drain = Vds, Source = 0V
    drain_pins = set(topology.drain_pins)
    source_pins = set(topology.source_pins)
    if not drain_pins or not source_pins:
        raise ValueError("Device topology must specify non-empty source and drain landing pin sets.")
    if drain_pins & source_pins:
        raise ValueError("Drain and source terminal pin sets cannot overlap.")

    fixed_voltages = {p: v_app for p in drain_pins}
    fixed_voltages.update({p: 0.0 for p in source_pins})

    voltages, iters = solve_weighted_laplacian_cg(nodes, adjacency, fixed_voltages)

    # Compute net current injected into the Drain pins
    total_drain_current = 0.0
    for d_pin in drain_pins:
        for neighbor, g in adjacency[d_pin]:
            if neighbor not in drain_pins:
                dv = voltages[d_pin] - voltages[neighbor]
                total_drain_current += g * dv

    if total_drain_current <= 0:
        raise ArithmeticError("Calculated device drain current is non-positive; check terminal connectivity.")

    r_on_eff = v_app / total_drain_current
    power_w = v_app * total_drain_current

    return ExtractionResult(
        r_total_ohm=r_on_eff,
        current_A=total_drain_current,
        voltage_applied_V=v_app,
        power_W=power_w,
        iterations=iters,
        node_count=len(nodes),
        volts=voltages,
        summary_notes=[
            f"Power switch fingers: {topology.fingers}",
            f"Operating conditions: Vds={v_app:.4f}V, Temp={temp_c:.1f}C",
            f"Extracted RON: {r_on_eff:.4f} Ohm, Id: {total_drain_current * 1e3:.4f} mA",
        ],
    )
