from pathlib import Path
import pytest
from klayout_power_switch_extractor.resistance.pipeline import (
    PowerSwitchPipeline,
    extract_and_solve_switch,
)

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "Examples"
GDS_1 = EXAMPLES_DIR / "1.gds"
MDM_PATH = Path(__file__).resolve().parents[1] / "PEoC_IHP_S542_RON_Benchmark" / "sample_excerpt.mdm"


def test_pipeline_end_to_end_extraction():
    pipeline = PowerSwitchPipeline()
    result = pipeline.run(
        layout_input=GDS_1,
        technology_profile="ihp_sg13g2_reference_v0204",
        vgs=1.35,
        vds=0.1,
        temp_c=20.0,
        benchmark_mdm_path=MDM_PATH,
        normalize_benchmark_by_width=True,
    )

    # Geometry verification
    assert result.geometry.finger_count == 10
    assert result.geometry.drawn_width_um == pytest.approx(100.0)
    assert result.geometry.drawn_length_um == pytest.approx(0.13, rel=1e-2)

    # Resistance decomposition
    assert result.r_on_total_ohm > 0.0
    assert result.r_channel_ohm > 0.0
    assert result.r_parasitic_ohm >= 0.0
    assert result.r_on_total_ohm > result.r_channel_ohm
    assert result.current_id_A > 0.0
    assert result.power_W == pytest.approx(result.current_id_A * result.voltage_vds_V)

    # Benchmark correlation verification
    assert result.benchmark_comparison is not None
    assert result.benchmark_comparison.is_within_tolerance is True
    assert abs(result.benchmark_comparison.error_percent) < 5.0
    assert result.benchmark_comparison.r_measured_ohm == pytest.approx(124.44, rel=1e-2)


def test_pipeline_temperature_dependency():
    pipeline = PowerSwitchPipeline()
    r_20 = pipeline.run(GDS_1, temp_c=20.0).r_on_total_ohm
    r_60 = pipeline.run(GDS_1, temp_c=60.0).r_on_total_ohm
    r_100 = pipeline.run(GDS_1, temp_c=100.0).r_on_total_ohm

    # Confirm monotonically increasing resistance with temperature
    assert r_20 < r_60 < r_100
    # At +80 C (20 C -> 100 C), expect ~20-35% resistance rise due to mobility degradation & metal TCR
    relative_increase = (r_100 - r_20) / r_20
    assert 0.20 <= relative_increase <= 0.35


def test_pipeline_bias_sweep_vs_measured_benchmark():
    # Sweep across all three VGS operating points in sample_excerpt.mdm
    test_points = [
        (0.918, 233.90),
        (1.134, 156.04),
        (1.350, 124.44),
    ]

    for vgs_val, expected_r_meas in test_points:
        res = extract_and_solve_switch(
            layout_input=GDS_1,
            technology_profile="ihp_sg13g2_reference_v0204",
            vgs=vgs_val,
            vds=0.1,
            temp_c=20.0,
            benchmark_mdm_path=MDM_PATH,
            normalize_benchmark_by_width=True,
            relative_tolerance=0.05,
        )

        assert res.benchmark_comparison is not None
        assert res.benchmark_comparison.r_measured_ohm == pytest.approx(expected_r_meas, rel=1e-2)
        assert res.benchmark_comparison.is_within_tolerance is True
        assert abs(res.benchmark_comparison.error_percent) < 5.0


def test_pipeline_invalid_bias_cutoff():
    # Vgs <= Vth (0.40V) yields infinite channel resistance (OFF state)
    with pytest.raises(ValueError, match="must be finite and positive"):
        extract_and_solve_switch(
            layout_input=GDS_1,
            technology_profile="ihp_sg13g2_reference_v0204",
            vgs=0.30,
            vds=0.1,
        )


def test_pipeline_missing_parameters_raises_rule5_error():
    # Profile missing physical_parameters or empirical_calibration must fail explicitly
    incomplete_profile = {
        "profile_id": "incomplete_test",
        "technology": "INCOMPLETE",
        "z_unit": "um",
        "layers": {
            "1/0": {"name": "Activ", "kind": "active", "z_start_um": 0.0, "height_um": 0.1, "color": "0x123456"},
            "5/0": {"name": "Poly", "kind": "poly", "z_start_um": 0.1, "height_um": 0.1, "color": "0x654321"},
            "8/0": {"name": "Metal1", "kind": "metal", "z_start_um": 0.2, "height_um": 0.3, "color": "0x112233"},
        },
    }
    pipeline = PowerSwitchPipeline()
    with pytest.raises(ValueError, match="missing required 'metal_resistivity_ohm_m'"):
        pipeline.run(
            layout_input=GDS_1,
            technology_profile=incomplete_profile,
        )

