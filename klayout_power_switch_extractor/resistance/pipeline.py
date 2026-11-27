"""End-to-end power switch layout extraction, RON calculation, and benchmark validation pipeline."""
from __future__ import annotations
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from klayout_power_switch_extractor.core.models import (
    BenchmarkComparison,
    ExtractionPipelineResult,
    ExtractionResult,
)
from klayout_power_switch_extractor.core.physics import (
    calculate_geometry_scaled_channel_resistance,
    calculate_temperature_adjusted_rho,
    validate_physics,
)
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.geometry.device_extractor import (
    DeviceExtractor,
    TransistorGeometry,
)
from klayout_power_switch_extractor.geometry.rasterizer import (
    generate_finger_grid_and_topology,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore, validate_profile
from klayout_power_switch_extractor.resistance.transistor import solve_device_ron
from klayout_power_switch_extractor.resistance.benchmark import compare_benchmark_ron


class PowerSwitchPipeline:
    """Orchestrates layout ingestion, device extraction, coupled RON solving, and benchmark verification."""

    def __init__(self, profile_store_dir: Optional[Path | str] = None):
        self.profile_store = ProfileStore(
            directory=profile_store_dir or (Path(__file__).resolve().parents[1] / "profiles" / "data")
        )

    def run(self, *args, **kwargs):
        """Deprecated compatibility entry; returns classified educational results."""
        import warnings
        warnings.warn("PowerSwitchPipeline.run is a calibrated educational estimate, not terminal R_ON; "
                      "use legacy_educational_estimate explicitly or physical_network for passive PEX.",
                      FutureWarning, stacklevel=2)
        return self.legacy_educational_estimate(*args, **kwargs)

    def legacy_educational_estimate(
        self,
        layout_input: Union[Path, str, LayoutLoader],
        technology_profile: Union[str, Dict[str, Any]] = "ihp_sg13g2_reference_v0204",
        cell_name: Optional[str] = None,
        vgs: float = 1.35,
        vds: float = 0.1,
        temp_c: float = 20.0,
        benchmark_mdm_path: Optional[Union[Path, str]] = None,
        relative_tolerance: float = 0.05,
        normalize_benchmark_by_width: bool = False,
        terminal_ports=None,
    ) -> ExtractionPipelineResult:
        """Execute end-to-end extraction from GDS layout to calibrated RON and benchmark error metrics."""
        if terminal_ports is not None:
            raise NotImplementedError("MOS terminal R_ON requires explicit device model coupling; use physical_network for passive PEX")
        # 1. Resolve Layout Loader
        if isinstance(layout_input, LayoutLoader):
            loader = layout_input
        else:
            loader = LayoutLoader(layout_input)

        # 2. Resolve Technology Profile
        if isinstance(technology_profile, str):
            profile = self.profile_store.load(technology_profile)
        else:
            profile = validate_profile(technology_profile)

        tech_name = str(profile.get("technology", "UNKNOWN"))

        # 3. Layout Device Geometry Extraction
        extractor = DeviceExtractor(loader, profile)
        geom: TransistorGeometry = extractor.extract_switch(cell_name=cell_name)

        # 4. Resolve Dynamic Physical & Empirical Calibration Parameters from Profile
        phys_params = profile.get("physical_parameters", {})
        calib_params = profile.get("empirical_calibration", {})

        # Conductor physical parameters
        metal_layer = None
        for key, details in profile.get("layers", {}).items():
            if str(details.get("kind", "")).lower() == "metal":
                metal_layer = details
                break

        thick_metal = None
        if "metal_thickness_um" in phys_params:
            thick_metal = float(phys_params["metal_thickness_um"])
        elif metal_layer and "height_um" in metal_layer:
            thick_metal = float(metal_layer["height_um"])

        if thick_metal is None or thick_metal <= 0:
            raise ValueError(
                f"Technology profile '{tech_name}' lacks a valid metal thickness specification "
                f"(height_um in metal layer or metal_thickness_um in physical_parameters)."
            )

        if "metal_resistivity_ohm_m" not in phys_params:
            raise ValueError(
                f"Technology profile '{tech_name}' is missing required 'metal_resistivity_ohm_m' "
                f"in physical_parameters. Hardcoded fallbacks are prohibited by Rule 5."
            )
        rho_metal = float(phys_params["metal_resistivity_ohm_m"])
        alpha_metal = float(phys_params.get("alpha_metal", 0.0039))
        r_cut = float(phys_params.get("contact_resistance_ohm", 0.0))

        # Empirical calibration parameters (supporting empirical_calibration or physical_parameters blocks)
        combined_calib = {**phys_params, **calib_params}
        for req_key in ("channel_sheet_rho_ohm_sq", "vth_V", "vref_V"):
            if req_key not in combined_calib:
                raise ValueError(
                    f"Technology profile '{tech_name}' is missing required calibration parameter '{req_key}' "
                    f"in empirical_calibration. Hardcoded extraction constants are prohibited by Rule 5."
                )

        r_sheet_ref = float(combined_calib["channel_sheet_rho_ohm_sq"])
        vth = float(combined_calib["vth_V"])
        vref = float(combined_calib["vref_V"])
        alpha_device = float(combined_calib.get("alpha_device", 0.0))

        # 5. Calculate Transistor Intrinsic Channel Resistance
        r_finger, r_channel_total = calculate_geometry_scaled_channel_resistance(
            drawn_w_um=geom.drawn_width_um,
            drawn_l_um=geom.drawn_length_um,
            finger_count=geom.finger_count,
            vgs=vgs,
            temp_c=temp_c,
            r_sheet_channel_ref=r_sheet_ref,
            vth=vth,
            vref=vref,
            alpha_device=alpha_device,
        )

        # Contact resistance adjustment per finger
        contacts_per_source_finger = max(1, geom.contacts_source_count // max(1, geom.source_islands_count))
        contacts_per_drain_finger = max(1, geom.contacts_drain_count // max(1, geom.drain_islands_count))
        r_contact_finger = (r_cut / contacts_per_source_finger) + (r_cut / contacts_per_drain_finger)
        r_finger_effective = r_finger + r_contact_finger

        # 6. Build Multi-Finger Conductor Mesh & Coupled Topology
        grid, topology = generate_finger_grid_and_topology(
            finger_count=geom.finger_count,
            island_width_cells=3,
            island_height_cells=10,
            gap_cells=1,
            step_um=0.2,
            source_parity=1,
        )

        # 7. Solve Coupled 2D Electrical Network
        solver_result: ExtractionResult = solve_device_ron(
            grid=grid,
            topology=topology,
            resistivity_ohm_m=rho_metal,
            thickness_um=thick_metal,
            ron_finger_ohm=r_finger_effective,
            vds=vds,
            temp_c=temp_c,
            temp_coeff_metal=alpha_metal,
        )

        r_total = solver_result.r_total_ohm
        r_parasitic = max(0.0, r_total - r_channel_total)

        # 8. Benchmark Correlation (if requested)
        benchmark_comp: Optional[BenchmarkComparison] = None
        if benchmark_mdm_path:
            benchmark_comp = compare_benchmark_ron(
                measured_mdm_path=benchmark_mdm_path,
                r_extracted_ohm=r_total,
                vgs_target=vgs,
                vds_target=vds,
                device_id=geom.cell_name,
                relative_tolerance=relative_tolerance,
                drawn_w_um=geom.drawn_width_um,
                drawn_l_um=geom.drawn_length_um,
                normalize_by_width=normalize_benchmark_by_width,
            )

        summary = [
            "CALIBRATED LEGACY EDUCATIONAL ESTIMATE; SYNTHETIC METAL NETWORK; NOT TERMINAL R_ON / NOT SIGN-OFF",
            f"Extraction Pipeline: {geom.cell_name} ({tech_name})",
            f"Bias: Vgs={vgs:.3f}V, Vds={vds:.3f}V, Temp={temp_c:.1f}C",
            f"Extracted RON Total: {r_total:.4f} Ohm",
            f"  - Intrinsic Channel: {r_channel_total:.4f} Ohm ({(r_channel_total / r_total) * 100:.1f}%)",
            f"  - Parasitic (Metal+Via+Cont): {r_parasitic:.4f} Ohm ({(r_parasitic / r_total) * 100:.1f}%)",
            f"Drain Current: {solver_result.current_A * 1e3:.4f} mA, Power: {solver_result.power_W * 1e3:.4f} mW",
        ]

        if benchmark_comp:
            summary.append(
                f"Benchmark ({benchmark_comp.reference_source}): Measured={benchmark_comp.r_measured_ohm:.4f} Ohm, "
                f"Extracted={benchmark_comp.r_extracted_ohm:.4f} Ohm, Error={benchmark_comp.error_percent:+.2f}% "
                f"(Pass={benchmark_comp.is_within_tolerance})"
            )

        return ExtractionPipelineResult(
            geometry=geom,
            r_on_total_ohm=r_total,
            r_channel_ohm=r_channel_total,
            r_parasitic_ohm=r_parasitic,
            current_id_A=solver_result.current_A,
            voltage_vds_V=vds,
            power_W=solver_result.power_W,
            vgs_applied_V=vgs,
            temperature_c=temp_c,
            resistance_result=solver_result,
            benchmark_comparison=benchmark_comp,
            summary=summary,
            provenance={"source":"synthetic_finger_network","geometry_source":"GDS dimensions only",
                        "validation":"empirical calibration consistency; no independent silicon prediction",
                        "device_model":"empirical inverse overdrive; not PSP/BSIM"},
        )


def extract_and_solve_switch(
    layout_input: Union[Path, str, LayoutLoader],
    technology_profile: Union[str, Dict[str, Any]] = "ihp_sg13g2_reference_v0204",
    cell_name: Optional[str] = None,
    vgs: float = 1.35,
    vds: float = 0.1,
    temp_c: float = 20.0,
    benchmark_mdm_path: Optional[Union[Path, str]] = None,
    relative_tolerance: float = 0.05,
    normalize_benchmark_by_width: bool = False,
) -> ExtractionPipelineResult:
    """Convenience functional wrapper for PowerSwitchPipeline."""
    pipeline = PowerSwitchPipeline()
    return pipeline.run(
        layout_input=layout_input,
        technology_profile=technology_profile,
        cell_name=cell_name,
        vgs=vgs,
        vds=vds,
        temp_c=temp_c,
        benchmark_mdm_path=benchmark_mdm_path,
        relative_tolerance=relative_tolerance,
        normalize_benchmark_by_width=normalize_benchmark_by_width,
    )


# Alias for batch / scripted execution
run_extraction_pipeline = extract_and_solve_switch




def legacy_educational_estimate(*args, **kwargs):
    """Explicit empirical educational estimate; no terminal MOS extraction."""
    return PowerSwitchPipeline().legacy_educational_estimate(*args, **kwargs)
