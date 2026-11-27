"""Read-only snapshots of KLayout selected layout shapes for terminal-port definition.

The selected polygon is an *electrode footprint*, NOT a scalar conductor resistor.
Selecting Source and Drain is a geometric operation; extraction of an R network and
coupling it to MOS compact models is a separate, currently incomplete capability.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple


def prop(obj: Any, name: str, default=None):
    value = getattr(obj, name, default)
    return value() if callable(value) else value


@dataclass(frozen=True)
class TerminalPort:
    terminal: str
    layer_id: str
    cellview_index: int
    top_cell_index: int
    polygons: Tuple[Any, ...]  # KLayout integer-dbu polygons, in current top-cell coordinates
    boxes_um: Tuple[Tuple[float, float, float, float], ...]

    @property
    def description(self) -> str:
        return f"{self.terminal}: {len(self.polygons)} shape(s) on {self.layer_id}"


def shape_polygon_in_top(selection: Any, pya: Any):
    shape = prop(selection, "shape")
    if shape is None or prop(shape, "is_text", False):
        raise ValueError("Select only polygon or box conductor shapes (no labels or cell instances).")
    if prop(shape, "is_box", False):
        polygon = pya.Polygon(prop(shape, "box"))
    elif prop(shape, "is_polygon", False):
        polygon = prop(shape, "polygon")
    elif prop(shape, "is_path", False):
        polygon = prop(shape, "polygon")
    else:
        raise ValueError("Unsupported selected object. Select conductor polygons or boxes.")
    transform = prop(selection, "source_trans")
    if transform is None:
        raise ValueError("Selected shape lacks its hierarchical top-cell transformation")
    transformed=transform * polygon
    if not hasattr(transformed,'each_point_hull'):
        from copy import deepcopy
        return deepcopy(transformed)  # Compatibility for non-native value adapters.
    # Own the snapshot independently of native selection/iterator lifetimes.
    # Some GUI bindings return borrowed values from geometric operators.
    owned=pya.Polygon([pya.Point(int(p.x),int(p.y)) for p in transformed.each_point_hull()])
    for index in range(int(prop(transformed,'holes',0))):
        owned.insert_hole([pya.Point(int(p.x),int(p.y)) for p in transformed.each_point_hole(index)])
    return owned


def from_object_selection(terminal: str, selections: Sequence[Any], pya: Any,
                          allowed_layers: Optional[Sequence[str]] = None) -> TerminalPort:
    """Capture the entire current Shift-selection as ONE terminal footprint.

    Separate selection actions are needed for Drain and Source; selection order is
    not a reliable port assignment. Works with hierarchical shape selections.
    """
    if terminal not in ("D", "S"):
        raise ValueError("Terminal must be D or S")
    if not selections:
        raise ValueError(f"No selected polygons. Shift-select the {terminal} electrode in KLayout first.")
    layer_id, cv, top = None, None, None
    polys, boxes = [], []
    for selected in selections:
        if prop(selected, "is_cell_inst", False):
            raise ValueError("A cell instance is selected. Enter the cell or select the underlying metal shapes.")
        ly = prop(selected, "layout")
        index = prop(selected, "layer")
        if ly is None or index is None:
            raise ValueError("Selected object has no physical conductor layer")
        info = ly.get_info(int(index))
        lid = f"{int(prop(info,'layer'))}/{int(prop(info,'datatype'))}"
        scv, stop = int(prop(selected, "cv_index")), int(prop(selected, "top"))
        if layer_id is not None and (lid, scv, stop) != (layer_id, cv, top):
            raise ValueError("One terminal must use objects on one layer and in the same active cellview.")
        layer_id, cv, top = lid, scv, stop
        polygon = shape_polygon_in_top(selected, pya)
        box = prop(polygon, "bbox")
        dbu = float(prop(ly, "dbu"))
        boxes.append((float(prop(box,"left"))*dbu, float(prop(box,"bottom"))*dbu,
                      float(prop(box,"right"))*dbu, float(prop(box,"top"))*dbu))
        polys.append(polygon)
    if allowed_layers is not None and layer_id not in allowed_layers:
        raise ValueError(f"{layer_id} is not a configured metal conductor layer; choose a metal electrode.")
    return TerminalPort(terminal, layer_id, cv, top, tuple(polys), tuple(boxes))


def port_intersects_via(port: TerminalPort, layout: Any, pya: Any,
                        via_layer_id: str) -> Optional[bool]:
    """Does a *selected polygon* overlap an adjacent via mask in the same top cell?

    None means not evaluable. This is a localized diagnostic, NOT full connectivity
    extraction: same-layer continuation and upward/downward paths need net tracing.
    """
    try:
        no, dt = (int(v) for v in via_layer_id.split("/"))
        idx = layout.find_layer(no, dt)
        if idx is None:
            return False
        cell = layout.cell(port.top_cell_index)
        selected_region = pya.Region()
        for poly in port.polygons:
            selected_region.insert(poly)
        via_region = pya.Region(cell.begin_shapes_rec(idx))
        return not (selected_region & via_region).is_empty()
    except Exception:
        return None


def port_via_diagnostics(port: TerminalPort, layout: Any, pya: Any, rules: dict) -> dict:
    """Inspect lower and upper bridge cuts for the actual selected conductor shape."""
    bridge_layers = sorted({b["via"] for b in rules.get("bridges", [])
                           if port.layer_id in (b["lower"], b["upper"])})
    observations = {via: port_intersects_via(port, layout, pya, via) for via in bridge_layers}
    return {
        "terminal": port.terminal,
        "metal_layer": port.layer_id,
        "adjacent_vias": observations,
        "any_via_present": any(x is True for x in observations.values()),
        # Metal1 may connect straight down through contact cuts to diffusion.
        # A missing *metal-to-metal* via does not make that terminal floating.
        "direct_semiconductor_contact_possible": bool(rules.get("conductors")) and
            port.layer_id == rules["conductors"][0],
        "proven_no_direct_adjacent_via": bool(bridge_layers) and
            not (bool(rules.get("conductors")) and port.layer_id == rules["conductors"][0]) and
            all(x is False for x in observations.values()),
        "scope": "selected electrode shape only; not a complete multilayer netlist",
    }


def classify_port_pair(d: TerminalPort, s: TerminalPort, diag_d: dict, diag_s: dict) -> str:
    """Conservative status; never infers finite D/S R from geometry alone."""
    if (d.cellview_index, d.top_cell_index) != (s.cellview_index, s.top_cell_index):
        return "INCOMPATIBLE_CONTEXT"
    if d.layer_id == s.layer_id:
        # Reject an accidentally reused Shift-selection, but do not assume
        # intersecting bounding boxes imply the actual polygons touch.
        shapes_d = sorted(str(v) for v in d.polygons)
        shapes_s = sorted(str(v) for v in s.polygons)
        if shapes_d == shapes_s:
            return "SAME_GEOMETRY_SELECTED_FOR_D_AND_S"
    if diag_s.get("proven_no_direct_adjacent_via"):
        return "SOURCE_HAS_NO_DIRECT_VIAS"
    if diag_d.get("proven_no_direct_adjacent_via"):
        return "DRAIN_HAS_NO_DIRECT_VIAS"
    return "REQUIRES_FULL_DEVICE_NETLIST"
