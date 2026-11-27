"""Single conductor sheet DC resistance calculation."""
from __future__ import annotations
import math
from typing import Dict, List, Set, Tuple

from klayout_power_switch_extractor.core.models import ConductorGrid, ExtractionResult
from klayout_power_switch_extractor.core.physics import validate_physics
from klayout_power_switch_extractor.geometry.rasterizer import extract_boundary_nodes
from klayout_power_switch_extractor.resistance.solvers import solve_weighted_laplacian_cg


def solve_sheet_resistance(
    grid: ConductorGrid,
    resistivity_ohm_m: float,
    thickness_um: float,
    positive_electrode: str = "left",
    negative_electrode: str = "right",
    voltage: float = 1.0,
) -> ExtractionResult:
    """Solve DC sheet resistance between opposing boundary electrodes."""
    rho, thick, v_app = validate_physics(resistivity_ohm_m, thickness_um, voltage)
    mask = grid.mask
    nodes = {(x, y) for y, row in enumerate(mask) for x, active in enumerate(row) if active}
    if not nodes:
        raise ValueError("Grid contains no active conductor cells.")

    pos_nodes = extract_boundary_nodes(mask, positive_electrode)
    neg_nodes = extract_boundary_nodes(mask, negative_electrode)

    if pos_nodes & neg_nodes:
        raise ValueError("Positive and negative electrodes overlap on the same grid nodes.")

    # Uniform square grid conductance between adjacent occupied pixels:
    # G = sigma * Area / Length = (1/rho) * (thickness * step) / step = thickness / rho
    # with thickness in meters: thickness_um * 1e-6 / rho
    sheet_conductance = (thick * 1e-6) / rho

    adjacency: Dict[Tuple[int, int], List[Tuple[Tuple[int, int], float]]] = {p: [] for p in nodes}
    for x, y in nodes:
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) in nodes:
                adjacency[(x, y)].append(((nx, ny), sheet_conductance))

    fixed_voltages = {p: v_app for p in pos_nodes}
    fixed_voltages.update({p: 0.0 for p in neg_nodes})

    voltages, iters = solve_weighted_laplacian_cg(nodes, adjacency, fixed_voltages)

    # Calculate total current exiting the positive electrode boundary:
    # I_total = sum(G * (V_pos - V_neighbor))
    total_current = 0.0
    for pos_node in pos_nodes:
        for neighbor, g in adjacency[pos_node]:
            if neighbor not in pos_nodes:
                dv = voltages[pos_node] - voltages[neighbor]
                total_current += g * dv

    if total_current <= 0:
        raise ArithmeticError("Total current calculated is zero or negative; check electrode connectivity.")

    r_eff = v_app / total_current
    power = v_app * total_current

    return ExtractionResult(
        r_total_ohm=r_eff,
        current_A=total_current,
        voltage_applied_V=v_app,
        power_W=power,
        iterations=iters,
        node_count=len(nodes),
        volts=voltages,
        summary_notes=[
            f"Conductor grid: {grid.width_cells}x{grid.height_cells} ({len(nodes)} occupied nodes)",
            f"Electrode boundary: {positive_electrode} (+{v_app}V) -> {negative_electrode} (0V)",
            f"Calculated R_sheet_eff: {r_eff:.4e} Ohm, I_total: {total_current:.4e} A",
        ],
    )
