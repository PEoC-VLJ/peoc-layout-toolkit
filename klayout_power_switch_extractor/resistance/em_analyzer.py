"""Automated Current Density & Electromigration (EM) Hotspot Analyzer.

Computes element-wise linear P1 current density vectors on 2D triangular meshes,
identifies current crowding around geometric corners and necking, detects hotspots,
and evaluates electromigration risk limits against PDK technology rules.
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


class EMRiskTier:
    """Risk classification tiers for electromigration current density."""
    SAFE = "SAFE"
    WARNING = "WARNING"
    VIOLATION = "VIOLATION"


@dataclass
class EMElementResult:
    """Electrical field, current density, and EM risk evaluation for a single mesh element."""
    element_index: int
    centroid: Tuple[float, float]
    area_um2: float
    grad_v: Tuple[float, float]  # (dV/dx, dV/dy) in V/um
    e_field: Tuple[float, float]  # (Ex, Ey) = -grad(V) in V/um
    e_mag_v_um: float
    j_sheet: Tuple[float, float]  # (Jx, Jy) in mA/um
    j_sheet_mag_ma_um: float
    j_vol_ma_cm2: float  # Volumetric current density in MA/cm^2
    j_vol_a_cm2: float   # Volumetric current density in A/cm^2
    risk_tier: str       # SAFE, WARNING, or VIOLATION
    ratio_to_jmax: float


@dataclass
class HotspotCluster:
    """Localized geometric cluster of elements with elevated current density."""
    cluster_id: int
    peak_j_vol_ma_cm2: float
    peak_j_sheet_ma_um: float
    peak_location: Tuple[float, float]
    element_indices: List[int]
    total_area_um2: float
    risk_tier: str


@dataclass
class EMAnalysisReport:
    """Comprehensive Electromigration and Current Crowding Analysis Report."""
    total_elements: int
    safe_count: int
    warning_count: int
    violation_count: int
    j_peak_vol_ma_cm2: float
    j_avg_vol_ma_cm2: float
    j_peak_sheet_ma_um: float
    j_avg_sheet_ma_um: float
    current_crowding_factor: float
    j_max_limit_ma_cm2: float
    metal_thickness_um: float
    sheet_rho_ohm_sq: float
    total_area_um2: float
    element_results: List[EMElementResult] = field(default_factory=list)
    hotspots: List[HotspotCluster] = field(default_factory=list)
    passed_em: bool = True

    def summary_text(self) -> str:
        """Format a detailed human-readable audit report."""
        status = "PASS" if self.passed_em else "VIOLATION DETECTED"
        lines = [
            "=" * 64,
            "ELECTROMIGRATION (EM) & CURRENT DENSITY ANALYSIS REPORT",
            "=" * 64,
            f"Overall Status              : {status}",
            f"Electromigration Limit Jmax : {self.j_max_limit_ma_cm2:.2f} MA/cm²",
            f"Metal Thickness             : {self.metal_thickness_um:.3f} µm",
            f"Sheet Resistance            : {self.sheet_rho_ohm_sq:.4f} Ω/□",
            f"Total Conductor Area        : {self.total_area_um2:.2f} µm²",
            f"Mesh Elements Analyzed      : {self.total_elements}",
            "-" * 64,
            "CURRENT DENSITY METRICS:",
            f"  Peak Volumetric Jpeak     : {self.j_peak_vol_ma_cm2:.3f} MA/cm²",
            f"  Area-Weighted Average Javg: {self.j_avg_vol_ma_cm2:.3f} MA/cm²",
            f"  Current Crowding Factor   : {self.current_crowding_factor:.2f}x (Peak / Avg)",
            f"  Peak Sheet Current Density: {self.j_peak_sheet_ma_um:.3f} mA/µm",
            f"  Avg Sheet Current Density : {self.j_avg_sheet_ma_um:.3f} mA/µm",
            "-" * 64,
            "ELEMENT RISK BREAKDOWN:",
            f"  SAFE      (<= 80% Jmax)   : {self.safe_count} elements ({self.safe_count / max(self.total_elements, 1) * 100:.1f}%)",
            f"  WARNING   (80% - 100% Jmax): {self.warning_count} elements ({self.warning_count / max(self.total_elements, 1) * 100:.1f}%)",
            f"  VIOLATION (> 100% Jmax)   : {self.violation_count} elements ({self.violation_count / max(self.total_elements, 1) * 100:.1f}%)",
            "-" * 64,
            f"HOTSPOT CLUSTERS DETECTED   : {len(self.hotspots)}",
        ]

        for h in self.hotspots:
            lines.append(
                f"  Cluster #{h.cluster_id:02d} [{h.risk_tier}]: "
                f"Peak = {h.peak_j_vol_ma_cm2:.2f} MA/cm² at ({h.peak_location[0]:.2f}, {h.peak_location[1]:.2f}) µm, "
                f"Area = {h.total_area_um2:.2f} µm² ({len(h.element_indices)} elements)"
            )

        lines.append("=" * 64)
        return "\n".join(lines)


class ElectromigrationAnalyzer:
    """Performs element-wise current density extraction, crowding evaluation, and EM auditing."""

    @classmethod
    def analyze_mesh(
        cls,
        mesh: PolygonMesh2D,
        solution_voltages: Union[Dict[int, float], Any],
        j_max_ma_cm2: float = 1.5,
        metal_thickness_um: Optional[float] = None,
        sheet_rho: Optional[float] = None,
        cluster_radius_um: Optional[float] = None,
    ) -> EMAnalysisReport:
        """Analyze current density and electromigration hotspots on a solved 2D mesh.
        
        Args:
            mesh: PolygonMesh2D instance containing nodes, triangles, and geometry.
            solution_voltages: Dict mapping node index to potential V, or UnstructuredMeshSolveResult.
            j_max_ma_cm2: Maximum allowed volumetric current density in MA/cm^2.
            metal_thickness_um: Conductor thickness in um (default: 0.3 um).
            sheet_rho: Sheet resistance in Ohm/sq (defaults to mesh.sheet_rho).
            cluster_radius_um: Proximity distance for spatial grouping of hotspot elements.
            
        Returns:
            EMAnalysisReport containing metrics, risk tiers, and hotspot clusters.
        """
        # 1. Unpack voltages
        if hasattr(solution_voltages, "voltages"):
            v_dict: Dict[int, float] = solution_voltages.voltages
        elif isinstance(solution_voltages, dict):
            v_dict = solution_voltages
        else:
            raise ValueError(f"Unsupported solution_voltages type: {type(solution_voltages)}")

        rho = sheet_rho if sheet_rho is not None else getattr(mesh, "sheet_rho", 1.0)
        thick_um = metal_thickness_um if metal_thickness_um is not None else 0.3
        if thick_um <= 0 or not math.isfinite(thick_um):
            raise ValueError(f"metal_thickness_um must be positive: {thick_um}")
        if rho <= 0 or not math.isfinite(rho):
            raise ValueError(f"sheet_rho must be positive: {rho}")

        nodes = mesh.nodes
        triangles = mesh.triangles
        num_triangles = len(triangles)

        element_results: List[EMElementResult] = []
        safe_count = 0
        warning_count = 0
        violation_count = 0

        weighted_j_vol_sum = 0.0
        weighted_j_sheet_sum = 0.0
        total_area = 0.0
        peak_j_vol = 0.0
        peak_j_sheet = 0.0

        for idx, tri in enumerate(triangles):
            i1, i2, i3 = int(tri[0]), int(tri[1]), int(tri[2])
            p1 = nodes[i1]
            p2 = nodes[i2]
            p3 = nodes[i3]

            v1 = v_dict.get(i1, 0.0)
            v2 = v_dict.get(i2, 0.0)
            v3 = v_dict.get(i3, 0.0)

            # Element centroid
            cx = (p1[0] + p2[0] + p3[0]) / 3.0
            cy = (p1[1] + p2[1] + p3[1]) / 3.0

            # Double area from 2D cross product:
            # 2A = (x2 - x1)(y3 - y1) - (x3 - x1)(y2 - y1)
            two_area = (p2[0] - p1[0]) * (p3[1] - p1[1]) - (p3[0] - p1[0]) * (p2[1] - p1[1])
            area = 0.5 * abs(two_area)
            if area < 1e-14:
                continue

            # Linear P1 shape function potential gradients:
            # V(x, y) = a*x + b*y + c
            # [dv/dx] = (1 / 2A) * [(y2 - y3)V1 + (y3 - y1)V2 + (y1 - y2)V3]
            # [dv/dy] = (1 / 2A) * [(x3 - x2)V1 + (x1 - x3)V2 + (x2 - x1)V3]
            dv_dx = ((p2[1] - p3[1]) * v1 + (p3[1] - p1[1]) * v2 + (p1[1] - p2[1]) * v3) / two_area
            dv_dy = ((p3[0] - p2[0]) * v1 + (p1[0] - p3[0]) * v2 + (p2[0] - p1[0]) * v3) / two_area

            # Electric field E = -grad(V)
            ex = -dv_dx
            ey = -dv_dy
            e_mag = math.hypot(ex, ey)

            # Sheet current density: J_sheet = (1 / R_sq) * E (in A/um)
            # Converted to mA/um: J_sheet_mA = (1000 / R_sq) * E
            jx_sheet_ma = (1000.0 / rho) * ex
            jy_sheet_ma = (1000.0 / rho) * ey
            j_sheet_mag_ma = math.hypot(jx_sheet_ma, jy_sheet_ma)

            # Volumetric current density:
            # J_vol [MA/cm^2] = (J_sheet [mA/um] * 1e-3 A/um) / (thick_um um) * 1e8 cm^2/um^2 * 1e-6 MA/A
            # J_vol [MA/cm^2] = 0.1 * J_sheet [mA/um] / thick_um
            j_vol_ma_cm2 = 0.1 * j_sheet_mag_ma / thick_um
            j_vol_a_cm2 = j_vol_ma_cm2 * 1e6

            # Evaluate EM risk tier
            ratio = j_vol_ma_cm2 / j_max_ma_cm2 if j_max_ma_cm2 > 0 else 0.0
            if ratio > 1.0:
                tier = EMRiskTier.VIOLATION
                violation_count += 1
            elif ratio > 0.8:
                tier = EMRiskTier.WARNING
                warning_count += 1
            else:
                tier = EMRiskTier.SAFE
                safe_count += 1

            element_results.append(EMElementResult(
                element_index=idx,
                centroid=(cx, cy),
                area_um2=area,
                grad_v=(dv_dx, dv_dy),
                e_field=(ex, ey),
                e_mag_v_um=e_mag,
                j_sheet=(jx_sheet_ma, jy_sheet_ma),
                j_sheet_mag_ma_um=j_sheet_mag_ma,
                j_vol_ma_cm2=j_vol_ma_cm2,
                j_vol_a_cm2=j_vol_a_cm2,
                risk_tier=tier,
                ratio_to_jmax=ratio,
            ))

            total_area += area
            weighted_j_vol_sum += area * j_vol_ma_cm2
            weighted_j_sheet_sum += area * j_sheet_mag_ma
            peak_j_vol = max(peak_j_vol, j_vol_ma_cm2)
            peak_j_sheet = max(peak_j_sheet, j_sheet_mag_ma)

        avg_j_vol = weighted_j_vol_sum / total_area if total_area > 0 else 0.0
        avg_j_sheet = weighted_j_sheet_sum / total_area if total_area > 0 else 0.0
        ccf = (peak_j_vol / avg_j_vol) if avg_j_vol > 0 else 1.0

        # 2. Cluster Hotspots
        hotspots = cls._cluster_hotspots(
            element_results,
            cluster_radius_um=cluster_radius_um,
            j_threshold_ma_cm2=0.8 * j_max_ma_cm2,
        )

        passed = (violation_count == 0)

        return EMAnalysisReport(
            total_elements=len(element_results),
            safe_count=safe_count,
            warning_count=warning_count,
            violation_count=violation_count,
            j_peak_vol_ma_cm2=peak_j_vol,
            j_avg_vol_ma_cm2=avg_j_vol,
            j_peak_sheet_ma_um=peak_j_sheet,
            j_avg_sheet_ma_um=avg_j_sheet,
            current_crowding_factor=ccf,
            j_max_limit_ma_cm2=j_max_ma_cm2,
            metal_thickness_um=thick_um,
            sheet_rho_ohm_sq=rho,
            total_area_um2=total_area,
            element_results=element_results,
            hotspots=hotspots,
            passed_em=passed,
        )

    @classmethod
    def _cluster_hotspots(
        cls,
        elements: List[EMElementResult],
        cluster_radius_um: Optional[float] = None,
        j_threshold_ma_cm2: float = 1.0,
    ) -> List[HotspotCluster]:
        """Group contiguous or nearby high-current elements into spatial hotspot clusters."""
        # Candidates: elements with WARNING or VIOLATION, or exceeding threshold
        candidates = [el for el in elements if el.j_vol_ma_cm2 >= j_threshold_ma_cm2]
        if not candidates:
            return []

        # Determine clustering radius
        if cluster_radius_um is None or cluster_radius_um <= 0:
            avg_elem_size = math.sqrt(sum(el.area_um2 for el in candidates) / len(candidates))
            cluster_radius_um = max(1.5 * avg_elem_size, 1.0)

        visited: Set[int] = set()
        clusters: List[HotspotCluster] = []
        cluster_counter = 1

        for el in candidates:
            if el.element_index in visited:
                continue

            # Breadth-first spatial search
            queue = [el]
            visited.add(el.element_index)
            cluster_elements = [el]

            while queue:
                curr = queue.pop(0)
                cx, cy = curr.centroid

                for other in candidates:
                    if other.element_index in visited:
                        continue
                    ox, oy = other.centroid
                    if math.hypot(cx - ox, cy - oy) <= cluster_radius_um:
                        visited.add(other.element_index)
                        queue.append(other)
                        cluster_elements.append(other)

            # Summarize cluster
            peak_elem = max(cluster_elements, key=lambda e: e.j_vol_ma_cm2)
            c_area = sum(e.area_um2 for e in cluster_elements)
            any_violation = any(e.risk_tier == EMRiskTier.VIOLATION for e in cluster_elements)
            tier = EMRiskTier.VIOLATION if any_violation else EMRiskTier.WARNING

            clusters.append(HotspotCluster(
                cluster_id=cluster_counter,
                peak_j_vol_ma_cm2=peak_elem.j_vol_ma_cm2,
                peak_j_sheet_ma_um=peak_elem.j_sheet_mag_ma_um,
                peak_location=peak_elem.centroid,
                element_indices=[e.element_index for e in cluster_elements],
                total_area_um2=c_area,
                risk_tier=tier,
            ))
            cluster_counter += 1

        # Sort clusters by peak volumetric current density descending
        return sorted(clusters, key=lambda c: c.peak_j_vol_ma_cm2, reverse=True)
