"""Unit tests for Interactive HTML/PDF Sign-Off Report Generator (Task 6.6)."""

from __future__ import annotations

import os
from pathlib import Path
import pytest

from klayout_power_switch_extractor.core.models import (
    BenchmarkComparison,
    ExtractionPipelineResult,
    ExtractionResult,
)
from klayout_power_switch_extractor.geometry.device_extractor import TransistorGeometry
from klayout_power_switch_extractor.reporting.report_generator import (
    SignOffReportData,
    SignOffReportGenerator,
)
from klayout_power_switch_extractor.resistance.em_analyzer import (
    EMAnalysisReport,
    HotspotCluster,
)
from klayout_power_switch_extractor.resistance.electro_thermal import ElectroThermalResult
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog


def test_signoff_report_data_manual_construction():
    """Verify manual construction and property defaults of SignOffReportData."""
    data = SignOffReportData(
        title="Custom Switch Report",
        cell_name="NMOS_50U",
        technology="IHP SG13G2",
        vgs_v=1.35,
        vds_v=0.10,
        temperature_c=25.0,
        finger_count=10,
        drawn_width_um=5.0,
        drawn_length_um=0.13,
        total_width_um=50.0,
        r_on_total_ohm=12.5,
        r_channel_ohm=10.0,
        r_parasitic_ohm=2.5,
        current_id_a=0.008,
        power_w=0.0008,
    )
    assert data.cell_name == "NMOS_50U"
    assert data.r_on_total_ohm == 12.5
    assert data.total_width_um == 50.0


def test_signoff_report_html_generation():
    """Verify that SignOffReportGenerator produces valid, complete HTML with SVG charts and badges."""
    data = SignOffReportData(
        title="Comprehensive Power Switch Sign-Off",
        cell_name="POWER_FET_100",
        technology="SkyWater 130nm",
        vgs_v=1.80,
        vds_v=0.15,
        temperature_c=27.0,
        finger_count=20,
        drawn_width_um=5.0,
        drawn_length_um=0.15,
        total_width_um=100.0,
        channel_area_um2=15.0,
        active_area_um2=30.0,
        r_on_total_ohm=1.250,
        r_channel_ohm=1.000,
        r_parasitic_ohm=0.250,
        current_id_a=0.120,
        power_w=0.018,
        benchmark_enabled=True,
        benchmark_device_id="SKY130_S542_BENCH",
        r_measured_ohm=1.240,
        benchmark_error_percent=0.81,
        benchmark_tolerance_percent=5.0,
        benchmark_passed=True,
        benchmark_source="Characterization IC-CAP MDM",
        em_enabled=True,
        em_passed=True,
        j_peak_vol_ma_cm2=1.20,
        j_avg_vol_ma_cm2=0.60,
        j_max_limit_ma_cm2=1.50,
        current_crowding_factor=2.00,
        em_risk_tier="SAFE",
        hotspots=[{
            "cluster_id": 1,
            "peak_j_vol_ma_cm2": 1.20,
            "peak_location": (12.5, 3.4),
            "total_area_um2": 4.5,
            "risk_tier": "SAFE",
        }],
        thermal_enabled=True,
        r_cold_ohm=1.250,
        r_hot_ohm=1.310,
        delta_r_ohm=0.060,
        delta_r_percent=4.80,
        t_peak_c=42.5,
        t_avg_c=31.2,
        thermal_converged=True,
        thermal_runaway=False,
        thermal_iterations=5,
        notes=["Sign-off rule verification successful", "No electromigration violations detected"],
    )

    html_content = SignOffReportGenerator.generate_html(data)

    # 1. Structural HTML checks
    assert "<!DOCTYPE html>" in html_content
    assert "<html lang=\"en\">" in html_content
    assert "<title>Comprehensive Power Switch Sign-Off - POWER_FET_100</title>" in html_content
    assert "@media print" in html_content
    assert "window.print()" in html_content

    # 2. Key Metrics & Badges
    assert "POWER_FET_100" in html_content
    assert "SkyWater 130nm" in html_content
    assert "1.2500 &Omega;" in html_content
    assert "120.00 mA" in html_content
    assert "18.00 mW" in html_content
    assert "PASS" in html_content

    # 3. Inline Vector SVG Charts
    assert "<svg" in html_content
    assert "chGrad" in html_content
    assert "parGrad" in html_content
    assert "Intrinsic Channel:" in html_content
    assert "Parasitic Metal &amp; Vias:" in html_content

    # 4. Benchmark Section
    assert "Benchmark Validation Correlation" in html_content
    assert "SKY130_S542_BENCH" in html_content
    assert "+0.81%" in html_content

    # 5. Electromigration Section
    assert "Electromigration (EM) &amp; Current Crowding Analysis" in html_content
    assert "1.200 MA/cm²" in html_content
    assert "2.00x" in html_content
    assert "Cluster #1" in html_content

    # 6. Electro-Thermal Section
    assert "Electro-Thermal Coupled Resistance &amp; Self-Heating" in html_content
    assert "1.3100 Ω" in html_content
    assert "+4.80%" in html_content
    assert "42.5 °C" in html_content
    assert "CONVERGED" in html_content

    # 7. Diagnostic Notes
    assert "No electromigration violations detected" in html_content


def test_save_html_file(tmp_path):
    """Verify that SignOffReportGenerator.save_html writes a valid file to disk."""
    data = SignOffReportData(
        title="Test File Output",
        cell_name="TEST_SWITCH",
        technology="GF180MCU",
        r_on_total_ohm=5.0,
        r_channel_ohm=4.0,
        r_parasitic_ohm=1.0,
    )
    out_file = tmp_path / "test_report.html"
    saved_path = SignOffReportGenerator.save_html(data, out_file)

    assert saved_path.is_file()
    assert saved_path == out_file
    text = saved_path.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in text
    assert "TEST_SWITCH" in text
    assert "GF180MCU" in text


def test_from_pipeline_result_with_mock():
    """Verify SignOffReportData.from_pipeline_result factory method with simulated results."""
    geom = TransistorGeometry(
        cell_name="SW_CELL_MOCK",
        technology="Generic CMOS 65nm",
        channel_area_um2=10.0,
        active_area_um2=20.0,
        finger_count=8,
        drawn_width_um=4.0,
        drawn_length_um=0.065,
        source_islands_count=5,
        drain_islands_count=4,
        contacts_source_count=16,
        contacts_drain_count=16,
        contacts_gate_count=8,
        source_metal_area_um2=25.0,
        drain_metal_area_um2=25.0,
    )
    ext_res = ExtractionResult(
        r_total_ohm=2.50,
        current_A=0.040,
        voltage_applied_V=0.10,
        power_W=0.004,
        iterations=3,
        node_count=100,
    )
    bench_comp = BenchmarkComparison(
        device_id="REF_65NM_MOCK",
        vgs_V=1.20,
        vds_V=0.10,
        r_measured_ohm=2.45,
        r_extracted_ohm=2.50,
        delta_ohm=0.05,
        error_percent=2.04,
        is_within_tolerance=True,
        reference_source="65nm Foundry IC-CAP Test",
    )
    pipe_res = ExtractionPipelineResult(
        geometry=geom,
        r_on_total_ohm=2.50,
        r_channel_ohm=2.10,
        r_parasitic_ohm=0.40,
        current_id_A=0.040,
        voltage_vds_V=0.10,
        power_W=0.004,
        vgs_applied_V=1.20,
        temperature_c=25.0,
        resistance_result=ext_res,
        benchmark_comparison=bench_comp,
        summary=["Extracted 8 fingers successfully"],
    )

    data = SignOffReportData.from_pipeline_result(pipe_res)

    assert data.cell_name == "SW_CELL_MOCK"
    assert data.technology == "Generic CMOS 65nm"
    assert data.finger_count == 8
    assert data.drawn_width_um == 4.0
    assert data.total_width_um == 4.0  # drawn_width_um is already total W
    assert data.r_on_total_ohm == 2.50
    assert data.r_channel_ohm == 2.10
    assert data.r_parasitic_ohm == 0.40
    assert data.benchmark_enabled is True
    assert data.benchmark_passed is True
    assert data.benchmark_error_percent == 2.04


def test_dialog_export_signoff_report_headless(tmp_path):
    """Verify that PowerSwitchExtractionDialog.export_signoff_report executes in headless mode."""
    gds_path = Path(__file__).resolve().parent.parent.parent / "Examples" / "1.gds"
    if not gds_path.is_file():
        pytest.skip("Examples/1.gds not available for dialog extraction test.")

    dialog = PowerSwitchExtractionDialog(layout_input=gds_path)
    dialog._allow_legacy = True  # Explicit legacy-mode regression
    dialog.set_selected_profile("ihp_sg13g2_reference_v0204")
    dialog.set_vgs(1.35)
    dialog.set_vds(0.10)
    dialog.set_temperature(20.0)

    report_path = tmp_path / "signoff_report_dialog_test.html"
    saved = dialog.export_signoff_report(output_path=report_path)

    assert saved.is_file()
    assert saved == report_path
    html_text = saved.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in html_text
    assert "IHP SG13G2" in html_text
    assert "Intrinsic Channel:" in html_text
    assert "Parasitic Metal &amp; Vias:" in html_text
