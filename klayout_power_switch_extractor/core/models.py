"""Data classes and structures representing physical extraction states."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Any

@dataclass
class ConductorGrid:
    """Represents a 2D sampled raster grid for conductor sheet modeling."""
    mask: List[List[bool]]
    step_um: float
    origin_um: Tuple[float, float] = (0.0, 0.0)

    @property
    def width_cells(self) -> int:
        return len(self.mask[0]) if self.mask else 0

    @property
    def height_cells(self) -> int:
        return len(self.mask)

    @property
    def occupied_cells(self) -> int:
        return sum(sum(1 for cell in row if cell) for row in self.mask)


@dataclass
class DeviceTopology:
    """Represents the multi-finger power switch layout connectivity."""
    islands: List[Set[Tuple[int, int]]]
    source_pins: List[Tuple[int, int]]
    drain_pins: List[Tuple[int, int]]
    device_links: List[Tuple[Tuple[int, int], Tuple[int, int]]]
    island_pins: List[Tuple[int, int]]
    fingers: int
    source_island_ids: List[int]
    drain_island_ids: List[int]
    gate_pin: Optional[Tuple[int, int]] = None
    body_pin: Optional[Tuple[int, int]] = None


@dataclass
class ExtractionResult:
    """Outcome of an electrical RON or sheet resistance extraction run."""
    r_total_ohm: float
    current_A: float
    voltage_applied_V: float
    power_W: float
    iterations: int
    node_count: int
    volts: Dict[Tuple[int, int], float] = field(default_factory=dict)
    current_density: Dict[Tuple[int, int], float] = field(default_factory=dict)
    summary_notes: List[str] = field(default_factory=list)


@dataclass
class BenchmarkComparison:
    """Comparative correlation against measured device reference data."""
    device_id: str
    vgs_V: float
    vds_V: float
    r_measured_ohm: float
    r_extracted_ohm: float
    delta_ohm: float
    error_percent: float
    is_within_tolerance: bool
    reference_source: str


@dataclass
class ExtractionPipelineResult:
    """Consolidated end-to-end outcome of layout extraction, resistance solving, and benchmark correlation."""
    geometry: Any  # TransistorGeometry
    r_on_total_ohm: float
    r_channel_ohm: float
    r_parasitic_ohm: float
    current_id_A: float
    voltage_vds_V: float
    power_W: float
    vgs_applied_V: float
    temperature_c: float
    resistance_result: ExtractionResult
    benchmark_comparison: Optional[BenchmarkComparison] = None
    summary: List[str] = field(default_factory=list)
    classification: str = "calibrated_legacy_educational_estimate"
    terminal_ron_ohm: None = None
    provenance: Dict[str, Any] = field(default_factory=dict)

