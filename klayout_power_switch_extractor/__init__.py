"""PEoC research toolkit: passive layout PEX and classified educational MOS estimates."""

import sys as _sys
from pathlib import Path as _Path
_source_ui = _Path(__file__).resolve().parents[1] / "src"
if _source_ui.is_dir() and str(_source_ui) not in _sys.path:
    _sys.path.insert(0,str(_source_ui))

__version__ = "0.5.0rc7.post1"
__author__ = "PEoC Development Team"

from klayout_power_switch_extractor.core.models import (
    ConductorGrid,
    DeviceTopology,
    ExtractionResult,
    BenchmarkComparison,
    ExtractionPipelineResult,
)
from klayout_power_switch_extractor.geometry.layout_loader import (
    LayoutLoader,
    LayoutMetadata,
)
from klayout_power_switch_extractor.geometry.device_extractor import (
    DeviceExtractor,
    TransistorGeometry,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore, validate_profile
from klayout_power_switch_extractor.resistance.sheet import solve_sheet_resistance
from klayout_power_switch_extractor.resistance.transistor import solve_device_ron
from klayout_power_switch_extractor.resistance.benchmark import compare_benchmark_ron
from klayout_power_switch_extractor.resistance.pipeline import (
    PowerSwitchPipeline,
    extract_and_solve_switch,
    run_extraction_pipeline,
)
from klayout_power_switch_extractor.reporting.report_generator import (
    SignOffReportData,
    SignOffReportGenerator,
)

__all__ = [
    "__version__",
    "ConductorGrid",
    "DeviceTopology",
    "ExtractionResult",
    "BenchmarkComparison",
    "ExtractionPipelineResult",
    "LayoutLoader",
    "LayoutMetadata",
    "DeviceExtractor",
    "TransistorGeometry",
    "ProfileStore",
    "validate_profile",
    "solve_sheet_resistance",
    "solve_device_ron",
    "compare_benchmark_ron",
    "PowerSwitchPipeline",
    "extract_and_solve_switch",
    "run_extraction_pipeline",
    "SignOffReportData",
    "SignOffReportGenerator",
]
