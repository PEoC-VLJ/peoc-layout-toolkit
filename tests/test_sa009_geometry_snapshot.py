"""SA-009 WP4: the geometry snapshot detects every solve-relevant change (including moves inside a layer's bounding box
and hierarchy transforms) and ignores unrelated layers. It closes the rc5 limitation of the bounding-box signature."""
import klayout.db as db

from klayout_power_switch_extractor.ui.geometry_snapshot import snapshot, relevant_layers
from klayout_power_switch_extractor.profiles.registry import make_stack

ST = make_stack('sg13g2:target')
LAYERS = relevant_layers(ST, ['9000/0', '9001/0'])


def build():
    ly = db.Layout(); ly.dbu = 0.001
    top = ly.create_cell('TOP'); sub = ly.create_cell('SUB')
    m1 = ly.layer(8, 0)
    top.shapes(m1).insert(db.DBox(0, 0, 20, 2)); top.shapes(m1).insert(db.DBox(5, 0.5, 6, 1.5))     # second shape inside the bbox
    sub.shapes(m1).insert(db.DBox(0, 0, 1, 1))
    inst = top.insert(db.DCellInstArray(sub.cell_index(), db.DTrans(db.DVector(10, 0))))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(0, 0, 1, 2)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(19, 0, 20, 2))
    return ly, top, sub, inst


def test_move_inside_the_bounding_box_is_detected():
    ly, top, _, _ = build(); ref = snapshot(ly, top, LAYERS)
    shapes = list(top.shapes(ly.find_layer(8, 0)).each())
    inner = next(s for s in shapes if s.box.width() == 1000)
    inner.transform(db.Trans(1, 0))            # 1 dbu move, bounding box of Metal1 unchanged
    assert snapshot(ly, top, LAYERS) != ref


def test_hierarchy_transform_is_part_of_the_snapshot():
    ly, top, _, inst = build(); ref = snapshot(ly, top, LAYERS)
    inst.transform(db.Trans(0, 1))              # move the sub-cell instance by 1 dbu
    assert snapshot(ly, top, LAYERS) != ref


def test_marker_edit_is_detected_and_unrelated_layers_are_ignored():
    ly, top, _, _ = build(); ref = snapshot(ly, top, LAYERS)
    top.shapes(ly.layer(1234, 0)).insert(db.DBox(0, 0, 3, 3))       # unrelated layer (not in the profile, not a marker)
    assert snapshot(ly, top, LAYERS) == ref
    top.shapes(ly.find_layer(9000, 0)).insert(db.DBox(2, 0, 3, 1))  # extra marker shape
    assert snapshot(ly, top, LAYERS) != ref


def test_identical_geometry_gives_identical_snapshot():
    a = build(); b = build()
    assert snapshot(a[0], a[1], LAYERS) == snapshot(b[0], b[1], LAYERS)
