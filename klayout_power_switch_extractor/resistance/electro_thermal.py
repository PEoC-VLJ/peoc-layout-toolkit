"""Electro-Thermal Coupled Resistance Solver with Self-Heating Feedback.

Simulates Joule heating, temperature-dependent sheet resistance updates,
and self-heating resistance degradation on arbitrary 2D conductor meshes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

try:
    import numpy as np
except ImportError:
    np = None  # Advanced FEM, EM and electro-thermal solvers require NumPy.

from klayout_power_switch_extractor.geometry.mesh import PolygonMesh2D
from klayout_power_switch_extractor.resistance.solvers import (
    solve_unstructured_mesh_resistance,
    UnstructuredMeshSolveResult,
)


@dataclass
class ElectroThermalResult:
    """Coupled electro-thermal solution containing cold vs. hot resistance and temperature metrics."""
    r_cold_ohm: float
    r_hot_ohm: float
    delta_r_ohm: float
    delta_r_percent: float
    t_peak_c: float
    t_avg_c: float
    t_ambient_c: float
    power_total_w: float
    iterations: int
    converged: bool
    thermal_runaway: bool = False
    current_A: float = 0.0
    v_ds: float = 1.0
    element_temperatures_c: List[float] = field(default_factory=list)
    voltages: Dict[int, float] = field(default_factory=dict)

    def summary_text(self) -> str:
        """Format an electro-thermal self-heating report."""
        status = "CONVERGED" if self.converged else ("THERMAL RUNAWAY" if self.thermal_runaway else "FAILED TO CONVERGE")
        lines = [
            "=" * 64,
            "ELECTRO-THERMAL COUPLED RESISTANCE & SELF-HEATING REPORT",
            "=" * 64,
            f"Convergence Status          : {status}",
            f"Iterations Completed        : {self.iterations}",
            f"Operating Bias Vds          : {self.v_ds:.3f} V",
            f"Total Dissipated Power      : {self.power_total_w * 1e3:.3f} mW ({self.power_total_w:.6f} W)",
            f"Total Current               : {self.current_A * 1e3:.3f} mA",
            "-" * 64,
            "RESISTANCE DEGRADATION (SELF-HEATING PENALTY):",
            f"  Cold Resistance R_cold    : {self.r_cold_ohm:.4f} Ω (at T_amb = {self.t_ambient_c:.1f} °C)",
            f"  Hot Resistance R_hot      : {self.r_hot_ohm:.4f} Ω",
            f"  Thermal Delta R (R_hot-R) : {self.delta_r_ohm:+.4f} Ω",
            f"  Thermal Penalty           : {self.delta_r_percent:+.2f}%",
            "-" * 64,
            "TEMPERATURE PROFILE:",
            f"  Ambient Temperature       : {self.t_ambient_c:.1f} °C",
            f"  Peak Conductor Temp Tpeak : {self.t_peak_c:.1f} °C (ΔT = {self.t_peak_c - self.t_ambient_c:+.1f} °C)",
            f"  Average Conductor Temp    : {self.t_avg_c:.1f} °C (ΔT = {self.t_avg_c - self.t_ambient_c:+.1f} °C)",
            "=" * 64,
        ]
        return "\n".join(lines)


class ElectroThermalSolver:
    """Iterative non-linear solver coupling electrical conduction and Joule self-heating."""

    @classmethod
    def solve(
        cls,
        mesh: PolygonMesh2D,
        source_nodes: Sequence[int],
        drain_nodes: Sequence[int],
        v_ds: float = 1.0,
        t_ambient_c: float = 20.0,
        alpha: float = 0.0039,
        r_th_area: Optional[float] = None,
        r_th_lumped: Optional[float] = None,
        tol: float = 1e-4,
        max_iter: int = 50,
        runaway_temp_c: float = 500.0,
        relaxation: float = 0.85,
    ) -> ElectroThermalResult:
        """Solve coupled electro-thermal conduction with self-heating feedback.
        
        Args:
            mesh: PolygonMesh2D geometry mesh.
            source_nodes: Node indices connected to Source potential (0.0 V).
            drain_nodes: Node indices connected to Drain potential (v_ds).
            v_ds: Applied Drain-Source voltage bias in Volts.
            t_ambient_c: Ambient reference temperature in degrees Celsius (default: 20 C).
            alpha: Temperature coefficient of resistance in 1/K (default: 0.0039 1/K for copper/aluminum).
            r_th_area: Area-specific thermal resistance in K*um^2/W.
            r_th_lumped: Lumped thermal resistance in K/W (converted to r_th_area = r_th_lumped * Area).
            tol: Convergence tolerance for relative resistance change (|R_new - R_old| / R_old).
            max_iter: Maximum electro-thermal iterations.
            runaway_temp_c: Temperature threshold flagging thermal runaway in degrees Celsius.
            relaxation: Under-relaxation damping factor for convergence stability (0.5 to 1.0).
            
        Returns:
            ElectroThermalResult containing cold vs. hot resistances and thermal metrics.
        """
        if v_ds < 0:
            raise ValueError(f"v_ds must be non-negative: {v_ds}")
        if alpha < 0:
            raise ValueError(f"alpha must be non-negative: {alpha}")

        nodes = mesh.nodes
        triangles = mesh.triangles
        num_triangles = len(triangles)
        r_sq_0 = float(mesh.sheet_rho)

        # 1. Precompute geometric triangle quantities (area, cotangents)
        # These are purely geometric and do not change with temperature
        tri_data = []
        total_mesh_area = 0.0

        for k in range(num_triangles):
            iA, iB, iC = int(triangles[k][0]), int(triangles[k][1]), int(triangles[k][2])
            pA = nodes[iA]
            pB = nodes[iB]
            pC = nodes[iC]

            vAB = pB - pA
            vBC = pC - pB
            vCA = pA - pC

            two_area = (pB[0] - pA[0]) * (pC[1] - pA[1]) - (pC[0] - pA[0]) * (pB[1] - pA[1])
            area = 0.5 * abs(two_area)
            if area < 1e-14:
                area = 1e-14
                two_area = 2e-14

            dot_A = -vAB[0] * vCA[0] - vAB[1] * vCA[1]
            dot_B = -vBC[0] * vAB[0] - vBC[1] * vAB[1]
            dot_C = -vCA[0] * vBC[0] - vCA[1] * vBC[1]

            cot_A = dot_A / two_area
            cot_B = dot_B / two_area
            cot_C = dot_C / two_area

            tri_data.append({
                "nodes": (iA, iB, iC),
                "area": area,
                "two_area": two_area,
                "cot": (cot_A, cot_B, cot_C),
            })
            total_mesh_area += area

        # 2. Resolve thermal resistance parameter
        # If neither is specified, default to typical silicon-on-insulator / oxide stack:
        # R_th,area ~ 5.0e5 K*um^2/W
        if r_th_area is not None:
            eff_r_th_area = float(r_th_area)
        elif r_th_lumped is not None:
            eff_r_th_area = float(r_th_lumped) * total_mesh_area
        else:
            eff_r_th_area = 5.0e5

        if eff_r_th_area <= 0:
            raise ValueError(f"Thermal resistance must be positive: {eff_r_th_area}")

        # 3. Initial Baseline ("Cold") Electrical Solve at T = T_ambient
        solve_cold = solve_unstructured_mesh_resistance(
            mesh,
            source_nodes=source_nodes,
            drain_nodes=drain_nodes,
            v_ds=max(v_ds, 1e-6),  # Non-zero for numerical solve
        )
        r_cold = solve_cold.resistance_ohm

        if v_ds == 0.0:
            # Zero applied bias: zero power dissipation, exact cold resistance
            return ElectroThermalResult(
                r_cold_ohm=r_cold,
                r_hot_ohm=r_cold,
                delta_r_ohm=0.0,
                delta_r_percent=0.0,
                t_peak_c=t_ambient_c,
                t_avg_c=t_ambient_c,
                t_ambient_c=t_ambient_c,
                power_total_w=0.0,
                iterations=0,
                converged=True,
                thermal_runaway=False,
                current_A=0.0,
                v_ds=0.0,
                element_temperatures_c=[t_ambient_c] * num_triangles,
                voltages=solve_cold.voltages,
            )

        # 4. Iterative Electro-Thermal Coupling Loop
        current_r_sq = np.full(num_triangles, r_sq_0, dtype=np.float64)
        current_temp_c = np.full(num_triangles, t_ambient_c, dtype=np.float64)
        r_prev = r_cold
        voltages = solve_cold.voltages
        converged = False
        runaway = False
        iteration = 0
        p_total = 0.0

        for it in range(1, max_iter + 1):
            iteration = it

            # A. Calculate element electric field and power dissipation
            element_powers = np.zeros(num_triangles, dtype=np.float64)
            p_total = 0.0

            for k in range(num_triangles):
                i1, i2, i3 = tri_data[k]["nodes"]
                v1 = voltages.get(i1, 0.0)
                v2 = voltages.get(i2, 0.0)
                v3 = voltages.get(i3, 0.0)
                two_a = tri_data[k]["two_area"]
                p1 = nodes[i1]
                p2 = nodes[i2]
                p3 = nodes[i3]

                dv_dx = ((p2[1] - p3[1]) * v1 + (p3[1] - p1[1]) * v2 + (p1[1] - p2[1]) * v3) / two_a
                dv_dy = ((p3[0] - p2[0]) * v1 + (p1[0] - p3[0]) * v2 + (p2[0] - p1[0]) * v3) / two_a

                # E magnitude in V/um
                e_sq = dv_dx * dv_dx + dv_dy * dv_dy

                # Power in Watts: P_k = (|E|^2 / R_sq) * Area
                # (V^2 / um^2) / Ohm * um^2 = V^2 / Ohm = Watts
                p_k = (e_sq / current_r_sq[k]) * tri_data[k]["area"]
                element_powers[k] = p_k
                p_total += p_k

            # B. Calculate temperature rise Delta_T_k
            # Delta_T_k = R_th_area * (P_k / Area_k)
            delta_t = np.zeros(num_triangles, dtype=np.float64)
            for k in range(num_triangles):
                p_density = element_powers[k] / tri_data[k]["area"]
                delta_t[k] = eff_r_th_area * p_density

            new_temp_c = t_ambient_c + delta_t

            # Thermal runaway detection: peak temperature exceeds runaway threshold
            if np.max(new_temp_c) > runaway_temp_c:
                runaway = True
                current_temp_c = new_temp_c
                break

            # Under-relaxation for temperature update
            current_temp_c = (1.0 - relaxation) * current_temp_c + relaxation * new_temp_c

            # C. Update sheet resistance with temperature coefficient alpha
            # R_sq(T) = R_sq_0 * [1 + alpha * (T - T_ambient)]
            target_r_sq = r_sq_0 * (1.0 + alpha * (current_temp_c - t_ambient_c))
            current_r_sq = (1.0 - relaxation) * current_r_sq + relaxation * target_r_sq

            # D. Reassemble mesh edge conductances
            updated_edges: Dict[Tuple[int, int], float] = {}
            for k in range(num_triangles):
                iA, iB, iC = tri_data[k]["nodes"]
                cot_A, cot_B, cot_C = tri_data[k]["cot"]
                inv_two_r = 0.5 / current_r_sq[k]

                g_BC = cot_A * inv_two_r
                g_CA = cot_B * inv_two_r
                g_AB = cot_C * inv_two_r

                for (u, v, g) in [(iB, iC, g_BC), (iC, iA, g_CA), (iA, iB, g_AB)]:
                    ek = (min(u, v), max(u, v))
                    updated_edges[ek] = updated_edges.get(ek, 0.0) + g

            # Preserve signed FEM cotangent weights; no topology-altering epsilon clamps.

            # E. Solve electrical potential field with updated conductances
            solve_step = solve_unstructured_mesh_resistance(
                mesh,
                edges_with_conductance=updated_edges,
                source_nodes=source_nodes,
                drain_nodes=drain_nodes,
                v_ds=v_ds,
            )
            voltages = solve_step.voltages
            r_new = solve_step.resistance_ohm

            # F. Check convergence
            rel_change = abs(r_new - r_prev) / r_prev
            r_prev = r_new

            if rel_change < tol:
                converged = True
                break

        r_hot = r_prev
        delta_r = r_hot - r_cold
        delta_r_pct = (delta_r / r_cold) * 100.0 if r_cold > 0 else 0.0

        # Area-weighted average temperature
        t_peak = float(np.max(current_temp_c))
        weighted_t_sum = sum(tri_data[k]["area"] * current_temp_c[k] for k in range(num_triangles))
        t_avg = float(weighted_t_sum / total_mesh_area) if total_mesh_area > 0 else t_ambient_c

        i_total = v_ds / r_hot if r_hot > 0 else 0.0

        return ElectroThermalResult(
            r_cold_ohm=r_cold,
            r_hot_ohm=r_hot,
            delta_r_ohm=delta_r,
            delta_r_percent=delta_r_pct,
            t_peak_c=t_peak,
            t_avg_c=t_avg,
            t_ambient_c=t_ambient_c,
            power_total_w=p_total,
            iterations=iteration,
            converged=converged and not runaway,
            thermal_runaway=runaway,
            current_A=i_total,
            v_ds=v_ds,
            element_temperatures_c=list(current_temp_c),
            voltages=voltages,
        )


def solve_electro_thermal_mesh(
    mesh: PolygonMesh2D,
    source_nodes: Sequence[int],
    drain_nodes: Sequence[int],
    v_ds: float = 1.0,
    t_ambient_c: float = 20.0,
    alpha: float = 0.0039,
    r_th_area: Optional[float] = None,
    r_th_lumped: Optional[float] = None,
    tol: float = 1e-4,
    max_iter: int = 50,
    runaway_temp_c: float = 500.0,
) -> ElectroThermalResult:
    """Convenience functional wrapper for ElectroThermalSolver.solve()."""
    return ElectroThermalSolver.solve(
        mesh=mesh,
        source_nodes=source_nodes,
        drain_nodes=drain_nodes,
        v_ds=v_ds,
        t_ambient_c=t_ambient_c,
        alpha=alpha,
        r_th_area=r_th_area,
        r_th_lumped=r_th_lumped,
        tol=tol,
        max_iter=max_iter,
        runaway_temp_c=runaway_temp_c,
    )
