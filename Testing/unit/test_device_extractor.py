from pathlib import Path
import pytest
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.geometry.device_extractor import DeviceExtractor
from klayout_power_switch_extractor.profiles.manager import ProfileStore

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "Examples"
GDS_1 = EXAMPLES_DIR / "1.gds"


def test_device_extractor_ihp_switch(tmp_path):
    store = ProfileStore(directory=tmp_path)
    # Load official seeded IHP SG13G2 profile
    profiles = [p["key"] for p in store.list() if "ihp" in p["key"].lower()]
    assert len(profiles) > 0
    ihp_profile = store.load(profiles[0])

    loader = LayoutLoader(GDS_1)
    extractor = DeviceExtractor(loader, ihp_profile)

    geom = extractor.extract_switch(cell_name="sg13g2_lv_nmos$fingers")

    assert geom.cell_name == "sg13g2_lv_nmos$fingers"
    assert "IHP" in geom.technology.upper()
    assert geom.channel_area_um2 > 0.0
    assert geom.active_area_um2 > geom.channel_area_um2
    assert geom.finger_count >= 1
    assert geom.drawn_width_um > 0.0
    assert geom.drawn_length_um > 0.0
    assert geom.source_islands_count >= 1
    assert geom.drain_islands_count >= 1
    assert geom.contacts_source_count >= 1
    assert geom.contacts_drain_count >= 1
    assert "DRAIN" in geom.probe_points
    assert "SOURCE" in geom.probe_points
    assert "GATE" in geom.probe_points


def test_device_extractor_missing_layer_error(tmp_path):
    # Dummy profile without active layer
    dummy_profile = {
        "profile_id": "dummy",
        "technology": "DUMMY",
        "z_unit": "um",
        "layers": {
            "99/0": {
                "name": "Dummy",
                "kind": "other",
                "z_start_um": 0.0,
                "height_um": 0.1,
                "color": "0x123456",
            }
        },
    }
    loader = LayoutLoader(GDS_1)
    extractor = DeviceExtractor(loader, dummy_profile)
    with pytest.raises(ValueError, match="No active layer geometry found"):
        extractor.extract_switch()
