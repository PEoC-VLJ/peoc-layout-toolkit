from pathlib import Path
import pytest
from klayout_power_switch_extractor.geometry.connectivity import (
    get_starter_rules,
    validate_connectivity_rules,
    parse_probes,
    rule_coverage,
    classify_probes,
    extract_connectivity,
    format_connectivity_report,
)
from klayout_power_switch_extractor.geometry.rasterizer import (
    grid_from_mask,
    extract_boundary_nodes,
    find_connected_islands,
    build_finger_topology,
)
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.geometry.layer_discovery import discover_cell_layers

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "Examples"
GDS_1 = EXAMPLES_DIR / "1.gds"

def test_starter_rules_validation():
    for tech in ("IHP SG13G2", "GF180MCU", "SKY130"):
        rules = get_starter_rules(tech)
        assert rules is not None
        validated = validate_connectivity_rules(rules)
        assert "conductors" in validated
        assert "bridges" in validated

def test_parse_probes():
    text = """
    # Power Switch Terminals
    DRAIN 8/0 10.5 20.0
    SOURCE 8/0 15.5 20.0
    GATE 5/0 13.0 20.0
    """
    probes = parse_probes(text)
    assert len(probes) == 3
    assert probes[0]["name"] == "DRAIN"
    assert probes[0]["layer"] == "8/0"
    assert probes[0]["x_um"] == 10.5

def test_find_connected_islands_and_fingers():
    # 2 separate vertical stripes (Islands)
    # Island 1: x in [0, 1], y in [0..3]
    # Gap: x=2
    # Island 2: x in [3, 4], y in [0..3]
    mask = [
        [True, True, False, True, True],
        [True, True, False, True, True],
        [True, True, False, True, True],
        [True, True, False, True, True],
    ]
    islands = find_connected_islands(mask)
    assert len(islands) == 2

    topology = build_finger_topology(mask, source_parity=1)
    assert topology.fingers == 1
    assert len(topology.source_pins) == 1
    assert len(topology.drain_pins) == 1
    assert len(topology.device_links) == 1


def test_rule_coverage_and_classification():
    rules = get_starter_rules("IHP SG13G2")
    assert rules is not None
    found_layers = {"8/0": "Metal1", "10/0": "Metal2", "19/0": "Via1", "1/0": "Active"}
    cov = rule_coverage(found_layers, rules)

    assert "8/0" in cov["conductors"]
    assert "10/0" in cov["conductors"]
    assert len(cov["bridges"]) == 1
    assert cov["bridges"][0]["via"] == "19/0"
    assert "1/0" in cov["ignored"]

    observations = [
        {"name": "P1", "layer": "8/0", "status": "resolved", "net": "1"},
        {"name": "P2", "layer": "10/0", "status": "resolved", "net": "1"},
        {"name": "P3", "layer": "8/0", "status": "resolved", "net": "2"},
    ]
    pairs = classify_probes(observations)
    assert len(pairs) == 3
    assert pairs[0]["same_metal_net"] is True  # P1 and P2
    assert pairs[1]["same_metal_net"] is False  # P1 and P3


def test_extract_connectivity_on_layout():
    if not GDS_1.is_file():
        pytest.skip(f"Test layout not found at {GDS_1}")

    loader = LayoutLoader(GDS_1)
    cell = loader.get_cell("TOP")
    found = discover_cell_layers(loader.layout, cell)
    rules = get_starter_rules("IHP SG13G2")
    assert rules is not None

    probes = [
        {"name": "M1_Probe", "layer": "8/0", "x_um": 0.0, "y_um": 0.0},
    ]
    report = extract_connectivity(loader.layout, cell, found, rules, probes)
    assert report["schema"] == 1
    assert report["cell"] == "TOP"
    assert len(report["probes"]) == 1
    text = format_connectivity_report(report)
    assert "Cell: TOP" in text

