"""Geometry snapshot of everything an extraction depends on (SA-009 WP4).

SHA-256 over the cell name, the database unit and, for every solve-relevant layer (conductors, vias, recorded
semiconductor/contact layers and the terminal markers), the sorted list of its polygons in top-cell coordinates
(hierarchy flattened with each instance's full transformation). Display attributes (colours, visibility, labels on other
layers) are not part of it. Unlike the cheap bounding-box signature it detects moves and resizes inside a layer's bounding
box. Works with pya (GUI) and klayout.db (tests, worker)."""
from __future__ import annotations

import hashlib
import re

GDS = re.compile(r'^\s*(\d+)\s*/\s*(\d+)\s*$')


def relevant_layers(stack, markers):
    out = {c.gds for c in stack.conductors.values()} | {k.gds for k in stack.cuts.values()}
    out |= set(stack.semiconductor.values()) | set(stack.semiconductor_cuts.values())
    out |= {m.strip() for m in markers if m and GDS.match(m)}
    return sorted(out)


def snapshot(layout, cell, layers):
    """Hex digest, or None if the layout cannot be read."""
    try:
        h = hashlib.sha256(f'{cell.name}|{layout.dbu:.12g}'.encode())
        for t in layers:
            m = GDS.match(t)
            h.update(b'\x00' + t.encode())
            if not m:
                continue
            li = layout.find_layer(int(m.group(1)), int(m.group(2)))
            if li is None:
                continue
            items = []
            it = cell.begin_shapes_rec(li)
            while not it.at_end():
                sh = it.shape()
                if sh.is_box() or sh.is_polygon() or sh.is_path() or sh.is_simple_polygon():
                    items.append(str(sh.polygon.transformed(it.trans())))
                it.next()
            items.sort()
            h.update(str(len(items)).encode()); h.update('\n'.join(items).encode())
        return h.hexdigest()
    except Exception:
        return None
