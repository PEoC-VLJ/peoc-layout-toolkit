"""Live guide logic and lightweight KLayout layout observer.

The observer is deliberately *not* a full geometry diff. It detects active-cell
changes, changes of represented layers, and changes of per-layer bounding boxes.
Its limitations are explicit in the UI. No hidden background threads are used.
"""
from pathlib import Path


def layout_snapshot(layout, cell):
    """Read a lightweight signature of the selected cell including descendants.

    layout/cell are KLayout db API objects. Returns a portable dict.
    This method is called from the GUI thread, on a throttled timer.
    """
    from peoc_toolkit_core import discover_layers
    found = discover_layers(layout, cell)
    boxes = {}
    for index in layout.layer_indexes():
        info = layout.get_info(index)
        key = f"{int(info.layer)}/{int(info.datatype)}"
        if key in found:
            try:
                boxes[key] = str(cell.bbox(index))
            except Exception:
                boxes[key] = "bbox not available"
    signature = (str(cell.name), tuple((key, found[key], boxes.get(key, "")) for key in sorted(found)))
    return {"cell": str(cell.name), "found": found, "boxes": boxes, "signature": signature}


def next_step(snapshot, profile=None, generated_signature=None, universal=False):
    """Return a semantic instruction ID and counts; independent of localization."""
    if snapshot is None:
        return "open_cell", 0, 0
    found = snapshot['found']
    if not found:
        return "draw_shapes", 0, 0
    mapped = len(found) if universal else len(set(found) & set((profile or {}).get('layers', {})))
    if mapped == 0:
        return "choose_universal", len(found), 0
    if generated_signature == snapshot['signature']:
        return "view_25d", len(found), mapped
    return "generate", len(found), mapped


def compare_snapshots(previous, current):
    """What the app may safely infer from two snapshots."""
    if previous is None and current is not None:
        return "opened"
    if current is None and previous is not None:
        return "closed"
    if current is None or previous is None:
        return None
    if current['cell'] != previous['cell']:
        return "cell_changed"
    if set(current['found']) != set(previous['found']):
        return "layer_changed"
    if current['signature'] != previous['signature']:
        return "geometry_hint"
    return None


def status_from_dependencies(has_pex, xsection_paths):
    return {'pex': 'available' if has_pex else 'not_detected',
            'xsection': 'possibly_installed' if xsection_paths else 'not_detected'}
