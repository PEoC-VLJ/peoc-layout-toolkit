"""Unit tests for Universal Technology Layer Profile Generator (Task 6.1)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from klayout_power_switch_extractor.geometry.tech_generator import (
    LayerRole,
    LayerDefinition,
    TechnologyStack,
    TechnologyLayerExtractor,
    XSectionGenerator,
    AutoStackGenerator,
    normalize_color,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore


SAMPLE_LYP_XML = """<?xml version='1.0' encoding='UTF-8'?>
<layer-properties>
  <properties>
    <frame-color>#ffffff</frame-color>
    <fill-color>#ffffff</fill-color>
    <name>Substrate.drawing</name>
    <source>40/0</source>
  </properties>
  <properties>
    <frame-color>#39ac70</frame-color>
    <fill-color>#39ac70</fill-color>
    <name>Activ.drawing</name>
    <source>1/0</source>
  </properties>
  <properties>
    <frame-color>#378ad9</frame-color>
    <fill-color>#378ad9</fill-color>
    <name>GatPoly.drawing</name>
    <source>5/0</source>
  </properties>
  <properties>
    <frame-color>#d7a552</frame-color>
    <fill-color>#d7a552</fill-color>
    <name>Cont.drawing</name>
    <source>6/0</source>
  </properties>
  <properties>
    <frame-color>#bb55a4</frame-color>
    <fill-color>#bb55a4</fill-color>
    <name>Metal1.drawing</name>
    <source>8/0</source>
  </properties>
  <properties>
    <frame-color>#dd9933</frame-color>
    <fill-color>#dd9933</fill-color>
    <name>Via1.drawing</name>
    <source>19/0</source>
  </properties>
  <properties>
    <frame-color>#bb55a4</frame-color>
    <fill-color>#bb55a4</fill-color>
    <name>Metal2.drawing</name>
    <source>10/0@1</source>
  </properties>
  <properties>
    <frame-color>#888888</frame-color>
    <fill-color>#888888</fill-color>
    <name>Passivation.drawing</name>
    <source>99/0</source>
  </properties>
</layer-properties>
"""


def test_normalize_color():
    assert normalize_color("0x39ac70") == "#39ac70"
    assert normalize_color("#39AC70") == "#39ac70"
    assert normalize_color("ff00aa") == "#ff00aa"


def test_classify_role_and_indices():
    # Metals
    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("Metal1")
    assert role == LayerRole.METAL
    assert m_idx == 1
    assert v_idx is None

    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("M3")
    assert role == LayerRole.METAL
    assert m_idx == 3

    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("TopMetal2")
    assert role == LayerRole.METAL
    assert m_idx == 2

    # Vias
    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("Via1")
    assert role == LayerRole.VIA
    assert v_idx == 1
    assert m_idx is None

    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("TopVia4")
    assert role == LayerRole.VIA
    assert v_idx == 4

    # Contact, Poly, Active
    assert TechnologyLayerExtractor.classify_role("Cont")[0] == LayerRole.CONTACT
    assert TechnologyLayerExtractor.classify_role("GatPoly")[0] == LayerRole.POLY
    assert TechnologyLayerExtractor.classify_role("Activ")[0] == LayerRole.ACTIVE
    assert TechnologyLayerExtractor.classify_role("NWell")[0] == LayerRole.SUBSTRATE
    assert TechnologyLayerExtractor.classify_role("Passivation")[0] == LayerRole.PASSIVATION

    # Explicit kind override
    role, m_idx, v_idx = TechnologyLayerExtractor.classify_role("CustomBus", kind="metal")
    assert role == LayerRole.METAL


def test_parse_lyp_content_and_extract_from_lyp(tmp_path):
    lyp_file = tmp_path / "test_tech.lyp"
    lyp_file.write_text(SAMPLE_LYP_XML, encoding="utf-8")

    stack = TechnologyLayerExtractor.extract_from_lyp(lyp_file, tech_name="MockTech")
    assert stack.name == "MockTech"
    assert len(stack.layers) == 8

    # Query methods
    assert stack.get_active() is not None
    assert stack.get_active().layer == 1
    assert stack.get_poly() is not None
    assert stack.get_poly().layer == 5
    assert stack.get_contact() is not None
    assert stack.get_contact().layer == 6

    metals = stack.get_metal_stack()
    assert len(metals) == 2
    assert metals[0].layer == 8
    assert metals[1].layer == 10

    vias = stack.get_via_stack()
    assert len(vias) == 1
    assert vias[0].layer == 19


def test_extract_from_pdk_profiles():
    data_dir = Path(__file__).resolve().parent.parent.parent / "klayout_power_switch_extractor" / "profiles" / "data"
    ihp_file = data_dir / "ihp_sg13g2_reference_v0204.json"
    gf_file = data_dir / "gf180mcu_reference_v015.json"

    # IHP extraction
    ihp_stack = TechnologyLayerExtractor.extract_from_profile_file(ihp_file)
    assert "IHP" in ihp_stack.name
    metals = ihp_stack.get_metal_stack()
    assert len(metals) >= 5
    assert ihp_stack.get_contact() is not None
    assert ihp_stack.get_active() is not None

    # GF180 extraction
    gf_stack = TechnologyLayerExtractor.extract_from_profile_file(gf_file)
    assert "GF180" in gf_stack.name
    gf_metals = gf_stack.get_metal_stack()
    assert len(gf_metals) >= 4


def test_xsection_generator(tmp_path):
    data_dir = Path(__file__).resolve().parent.parent.parent / "klayout_power_switch_extractor" / "profiles" / "data"
    ihp_file = data_dir / "ihp_sg13g2_reference_v0204.json"
    stack = TechnologyLayerExtractor.extract_from_profile_file(ihp_file)

    xs_script = XSectionGenerator.generate(stack)
    assert "NOT A FOUNDRY PROCESS RECIPE" in xs_script
    assert "substrate = bulk" in xs_script
    assert 'output("300/0", substrate)' in xs_script
    assert "mask(" in xs_script
    assert ".grow(" in xs_script

    out_file = tmp_path / "sg13g2_generated.xs"
    saved = XSectionGenerator.write_file(stack, out_file)
    assert saved.is_file()
    assert saved.stat().st_size > 500


def test_autostack_generator(tmp_path):
    data_dir = Path(__file__).resolve().parent.parent.parent / "klayout_power_switch_extractor" / "profiles" / "data"
    ihp_file = data_dir / "ihp_sg13g2_reference_v0204.json"
    stack = TechnologyLayerExtractor.extract_from_profile_file(ihp_file)

    # 1. 2.5D View Script
    rb_script = AutoStackGenerator.generate_25d_script(stack)
    assert "z(input(" in rb_script
    assert "zstart:" in rb_script
    assert "height:" in rb_script
    assert "name:" in rb_script

    rb_file = tmp_path / "sg13g2_stack.lym"
    AutoStackGenerator.write_25d_script(stack, rb_file)
    assert rb_file.is_file()
    assert rb_file.stat().st_size > 200

    # 2. JSON configuration
    json_str = AutoStackGenerator.generate_json_config(stack)
    data = json.loads(json_str)
    assert data["technology"] == stack.name
    assert len(data["layers"]) > 0
    first_layer = data["layers"][0]
    for req in ("key", "name", "gds_layer", "gds_datatype", "role", "z_start_um", "height_um", "color"):
        assert req in first_layer

    json_file = tmp_path / "sg13g2_stack.json"
    AutoStackGenerator.write_json_config(stack, json_file)
    assert json_file.is_file()


def test_extractor_polymorphism_and_errors(tmp_path):
    # Dictionary source
    doc = {
        "technology": "MiniTech",
        "layers": {
            "1/0": {"name": "Active", "kind": "active", "z_start_um": 0, "height_um": 0.1, "color": "0x112233"},
            "2/0": {"name": "Metal1", "kind": "metal", "z_start_um": 0.5, "height_um": 0.3, "color": "0x445566"},
        }
    }
    stack = TechnologyLayerExtractor.extract(doc)
    assert stack.name == "MiniTech"
    assert len(stack.layers) == 2

    # Invalid source
    with pytest.raises(ValueError, match="Unable to extract technology stack"):
        TechnologyLayerExtractor.extract(12345)


def test_headless_safety_with_mock_technology():
    class MockTech:
        def __init__(self):
            self.name = "SimulatedTech"
            self.description = "Mock PDK"
            self.layer_properties_file = None

    mock_tech = MockTech()
    stack = TechnologyLayerExtractor.extract_from_pya_technology(mock_tech)
    assert stack.name == "SimulatedTech"
    assert stack.layers == []

    # get_installed_technologies does not throw
    techs = TechnologyLayerExtractor.get_installed_technologies()
    assert isinstance(techs, list)


def test_technology_stack_generator_dialog(tmp_path):
    from klayout_power_switch_extractor.ui.dialogs import TechnologyStackGeneratorDialog

    dlg = TechnologyStackGeneratorDialog(default_output_dir=tmp_path)
    assert dlg.is_headless or dlg.dialog is not None
    techs = dlg.query_technologies()
    assert len(techs) > 0

    dlg.set_selected_technology("ihp_sg13g2_reference_v0204")
    assert dlg.get_selected_technology() == "ihp_sg13g2_reference_v0204"

    dlg.set_options(emit_xs=True, emit_25d=True, emit_json=True)
    created = dlg.run_generation()
    assert len(created) == 3
    for f in created:
        assert f.is_file()
        assert f.stat().st_size > 0
    assert "Success" in dlg.status_message

