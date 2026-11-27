from pathlib import Path
import pytest
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.geometry.layer_discovery import (
    discover_cell_layers,
    audit_layout,
    format_audit_report,
)
from klayout_power_switch_extractor.profiles.manager import ProfileStore

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "Examples"
GDS_1 = EXAMPLES_DIR / "1.gds"


def test_layout_loader_metadata():
    assert GDS_1.is_file(), f"Expected test layout not found: {GDS_1}"
    loader = LayoutLoader(GDS_1)
    meta = loader.metadata()

    assert meta.dbu == pytest.approx(0.001)
    assert meta.top_cell_name == "TOP"
    assert meta.total_cells == 3
    assert "sg13g2_lv_nmos$fingers" in meta.cell_names
    assert "Via1_Metal1$T_Metal2$T" in meta.cell_names


def test_layout_loader_find_cells():
    loader = LayoutLoader(GDS_1)
    nmos_cells = loader.find_cells("*nmos*")
    assert len(nmos_cells) == 1
    assert nmos_cells[0] == "sg13g2_lv_nmos$fingers"


def test_layout_loader_get_region():
    loader = LayoutLoader(GDS_1)
    cell = loader.get_cell("sg13g2_lv_nmos$fingers")
    
    # In IHP SG13G2:
    # 1/0 is Activ
    # 5/0 is GatPoly
    active_reg = loader.get_region(cell, 1, 0)
    poly_reg = loader.get_region(cell, 5, 0)

    assert not active_reg.is_empty()
    assert not poly_reg.is_empty()
    assert active_reg.area() > 0
    assert poly_reg.area() > 0


def test_layout_loader_missing_file():
    with pytest.raises(FileNotFoundError):
        LayoutLoader("non_existent_file.gds")


def test_audit_layout_on_ihp(tmp_path: Path):
    loader = LayoutLoader(GDS_1)
    cell = loader.get_cell("TOP")
    found = discover_cell_layers(loader.layout, cell)
    
    store = ProfileStore(directory=tmp_path)
    profile = store.load("ihp_sg13g2_reference_v0204")
    assert profile is not None

    audit = audit_layout(found, profile, cell_name="TOP")
    assert audit["cell"] == "TOP"
    assert audit["mapped_layers"] > 0
    assert "metal" in audit["groups"]

    report_str = format_audit_report(audit)
    assert "Layout Geometry & Mask Coverage Audit:" in report_str
    assert "TOP" in report_str

