"""Unit tests for PDK Profiles and Multi-PDK Profile Expansion (Task 6.5)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from klayout_power_switch_extractor.profiles.manager import ProfileStore, validate_profile
from klayout_power_switch_extractor.geometry.tech_generator import (
    TechnologyLayerExtractor,
    XSectionGenerator,
    AutoStackGenerator,
)


def test_validate_profile_schema(tmp_path):
    valid_doc = {
        "profile_id": "test_tech",
        "technology": "TEST_TECH",
        "z_unit": "um",
        "layers": {
            "1/0": {
                "name": "Metal1",
                "kind": "metal",
                "z_start_um": 0.0,
                "height_um": 0.3,
                "color": "0x123456",
            }
        },
    }
    validated = validate_profile(valid_doc)
    assert validated["technology"] == "TEST_TECH"

    # Missing z_unit
    invalid_doc = dict(valid_doc)
    del invalid_doc["z_unit"]
    with pytest.raises(ValueError):
        validate_profile(invalid_doc)


def test_profile_store_seed_and_load(tmp_path):
    store = ProfileStore(directory=tmp_path)
    profiles = store.list()
    assert len(profiles) >= 6  # IHP, GF180, Sky130, Generic CMOS 65nm

    # Load IHP SG13G2 profile
    ihp_keys = [p["key"] for p in profiles if "ihp" in p["key"].lower()]
    assert len(ihp_keys) > 0
    ihp_data = store.load(ihp_keys[0])
    assert "layers" in ihp_data
    assert "8/0" in ihp_data["layers"]  # Metal1 in IHP SG13G2


def test_shipped_profiles_schema_validity():
    """Verify that all JSON profiles shipped in profiles/data strictly adhere to schema."""
    data_dir = Path(__file__).resolve().parent.parent.parent / "klayout_power_switch_extractor" / "profiles" / "data"
    assert data_dir.is_dir(), f"Profiles data dir not found: {data_dir}"

    profile_files = list(data_dir.glob("*.json"))
    assert len(profile_files) >= 5

    for p_file in profile_files:
        content = json.loads(p_file.read_text(encoding="utf-8"))
        validated = validate_profile(content)
        assert "profile_id" in validated
        assert "technology" in validated
        assert validated["z_unit"] == "um"
        assert len(validated["layers"]) > 0


@pytest.mark.parametrize(
    "profile_id,min_metals,min_vias,expected_tech",
    [
        ("sky130_reference_v01", 6, 5, "SkyWater 130nm"),  # li1 + 5 metals = 6 metal layers
        ("gf180mcu_reference_v01", 5, 4, "GF180MCU"),
        ("generic_cmos65_reference_v01", 6, 5, "Generic CMOS 65nm"),
        ("ihp_sg13g2_reference_v0204", 5, 4, "IHP SG13G2"),
    ],
)
def test_reference_profiles_completeness(profile_id, min_metals, min_vias, expected_tech, tmp_path):
    """Verify physical completeness, DRM parameters, and layer hierarchy across reference profiles."""
    store = ProfileStore(directory=tmp_path)
    prof = store.load(profile_id)

    assert prof["technology"] == expected_tech
    assert prof.get("schema_version") == "1.0.0"

    # 1. Physical parameters
    phys = prof.get("physical_parameters", {})
    assert phys.get("metal_resistivity_ohm_m", 0.0) > 0.0
    assert phys.get("metal_thickness_um", 0.0) > 0.0
    assert phys.get("alpha_metal", 0.0) > 0.0
    assert phys.get("contact_resistance_ohm", 0.0) > 0.0
    assert phys.get("j_max_ma_per_um", 0.0) > 0.0
    assert isinstance(phys.get("sheet_resistances_ohm_per_sq"), dict)
    assert isinstance(phys.get("via_resistances_ohm"), dict)
    assert isinstance(phys.get("em_limits_ma_per_um"), dict)
    assert isinstance(phys.get("source_citations"), dict)

    # 2. Empirical calibration parameters
    calib = prof.get("empirical_calibration", {})
    assert calib.get("channel_sheet_rho_ohm_sq", 0.0) > 0.0
    assert calib.get("vth_V", 0.0) > 0.0
    assert calib.get("vref_V", 0.0) > 0.0
    assert calib.get("alpha_device", 0.0) > 0.0
    assert "calibration_notice" in calib

    # 3. Structural Technology Stack Extraction
    stack = TechnologyLayerExtractor.extract(prof)
    assert stack.name == expected_tech
    assert stack.get_active() is not None, f"Active layer not found in {profile_id}"
    assert stack.get_poly() is not None, f"Poly layer not found in {profile_id}"
    assert stack.get_contact() is not None, f"Contact layer not found in {profile_id}"

    metals = stack.get_metal_stack()
    assert len(metals) >= min_metals, f"Expected >= {min_metals} metals in {profile_id}, found {len(metals)}"

    vias = stack.get_via_stack()
    assert len(vias) >= min_vias, f"Expected >= {min_vias} vias in {profile_id}, found {len(vias)}"

    # Check vertical ordering monotonicity
    for i in range(len(metals) - 1):
        assert metals[i + 1].z_start_um >= metals[i].z_start_um

    for i in range(len(vias) - 1):
        assert vias[i + 1].z_start_um >= vias[i].z_start_um

    # 4. Process Recipe & Visualization Generation
    xs_code = XSectionGenerator.generate(stack)
    assert "NOT A FOUNDRY PROCESS RECIPE" in xs_code
    assert "substrate = bulk" in xs_code
    assert "activ" in xs_code.lower()
    assert "poly" in xs_code.lower()
    assert "cont" in xs_code.lower()
    assert "metal1" in xs_code.lower()

    ruby_25d = AutoStackGenerator.generate_25d_script(stack)
    assert "KLayout 2.5D View Script" in ruby_25d
    assert "z(input(" in ruby_25d

    autostack_json = AutoStackGenerator.generate_json_config(stack)
    parsed_json = json.loads(autostack_json)
    assert parsed_json["technology"] == expected_tech
    assert len(parsed_json["layers"]) > 0
