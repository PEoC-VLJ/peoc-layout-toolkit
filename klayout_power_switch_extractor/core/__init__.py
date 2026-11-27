"""Core data models and physical validation utilities."""
from klayout_power_switch_extractor.core.models import (
    ConductorGrid,
    DeviceTopology,
    ExtractionResult,
    BenchmarkComparison,
)
from klayout_power_switch_extractor.core.physics import (
    validate_physics,
    calculate_temperature_adjusted_rho,
    effective_channel_resistance,
)

__all__ = [
    "ConductorGrid",
    "DeviceTopology",
    "ExtractionResult",
    "BenchmarkComparison",
    "validate_physics",
    "calculate_temperature_adjusted_rho",
    "effective_channel_resistance",
]
