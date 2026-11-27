from pathlib import Path
import pytest
from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "Examples"
CHIP_GDS = EXAMPLES_DIR.parent / "IHP-Open-PDK-main" / "ihp-sg13g2" / "libs.doc" / "meas" / "MOS" / "test_structures" / "S540_S565.gds"


def test_chip_layout_loader():
    if not CHIP_GDS.is_file():
        pytest.skip(f"Benchmark chip layout not extracted at {CHIP_GDS}")

    loader = LayoutLoader(CHIP_GDS)
    meta = loader.metadata()

    assert meta.total_cells > 300
    assert meta.top_cell_name == "S540_S565"

    # Search for S542 structures
    s542_cells = loader.find_cells("*s542*")
    assert len(s542_cells) > 0
