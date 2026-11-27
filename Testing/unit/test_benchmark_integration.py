from pathlib import Path
import pytest
from klayout_power_switch_extractor.resistance.benchmark import compare_benchmark_ron

def test_benchmark_comparison_s542():
    mdm_file = Path(__file__).resolve().parents[1] / "PEoC_IHP_S542_RON_Benchmark" / "sample_excerpt.mdm"
    assert mdm_file.is_file()

    # At VGS=1.35V, VDS=0.1V, the measured secant resistance is 0.1 / 0.00080360 ~= 124.44 Ohm
    expected_r = 0.1 / 0.00080360
    extracted_r = 125.0  # Simulated test extraction near measured

    comp = compare_benchmark_ron(
        measured_mdm_path=mdm_file,
        r_extracted_ohm=extracted_r,
        vgs_target=1.35,
        vds_target=0.1,
        relative_tolerance=0.05,
    )

    assert comp.device_id == "S542_1"
    assert comp.r_measured_ohm == pytest.approx(expected_r, rel=1e-4)
    assert comp.is_within_tolerance is True
    assert abs(comp.error_percent) < 1.0
