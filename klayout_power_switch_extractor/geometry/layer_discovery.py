"""Layer inspection and hierarchy discovery using KLayout Python API (pya) with headless fallback."""
from __future__ import annotations
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore


def is_klayout_available() -> bool:
    """Return True if KLayout's pya or klayout.db module is present."""
    return pya is not None


def discover_cell_layers(layout: Any, cell: Any) -> Dict[str, str]:
    """Inspect hierarchy and return a dictionary mapping 'layer/datatype' to layer names."""
    if layout is None or cell is None:
        raise ValueError("Valid layout and cell handles must be provided.")

    found: Dict[str, str] = {}
    for idx in layout.layer_indexes():
        info = layout.get_info(idx)
        layer, datatype = int(info.layer), int(info.datatype)
        if layer < 0 or datatype < 0:
            continue
        shapes = cell.begin_shapes_rec(idx)
        if shapes.at_end():
            continue
        key = f"{layer}/{datatype}"
        name = str(info.name or "").strip() or f"Layer {key}"
        found[key] = name

    # Sort numerically by (layer, datatype)
    return dict(sorted(found.items(), key=lambda item: tuple(map(int, item[0].split("/")))))


def audit_layout(
    found: Dict[str, str],
    profile: Dict[str, Any],
    cell_name: str = "TOP",
) -> Dict[str, Any]:
    """Audit layout mask inventory against a PDK technology profile.

    Directly adapted from PEoC Layout Toolkit for technology-agnostic mask role analysis.
    """
    present = set(found.keys())
    specs = profile.get("layers", {})
    groups = defaultdict(list)
    for lid in sorted(present, key=lambda s: tuple(map(int, s.split("/")))):
        cfg = specs.get(lid)
        kind = str(cfg.get("kind", "unmapped") if cfg else "unmapped").lower()
        label = str(cfg.get("name") or found[lid]) if cfg else str(found[lid])
        groups[kind].append({"id": lid, "name": label})

    return {
        "cell": str(cell_name),
        "technology": str(profile.get("technology", "Unspecified")),
        "profile_id": str(profile.get("profile_id", "")),
        "present_layers": len(present),
        "mapped_layers": len(present.intersection(specs)),
        "unmapped": sorted(present.difference(specs)),
        "groups": dict(groups),
        "layers": sorted(present),
        "scope": "mask inventory only; no connectivity, LVS, transistor identification or DC solution",
    }


def format_audit_report(audit: Dict[str, Any]) -> str:
    """Format an audit dictionary into a human-readable text summary."""
    lines = [
        "Layout Geometry & Mask Coverage Audit:",
        f"  Cell: {audit.get('cell', 'UNKNOWN')}",
        f"  Technology: {audit.get('technology', 'Unspecified')}",
        f"  Recognized Masks: {audit.get('mapped_layers', 0)}/{audit.get('present_layers', 0)}",
        "  Mask Roles:",
    ]
    for kind, entries in sorted(audit.get("groups", {}).items()):
        formatted_entries = ", ".join(f"{e['name']} [{e['id']}]" for e in entries)
        lines.append(f"    {kind.capitalize()}: {formatted_entries}")
    unmapped = audit.get("unmapped", [])
    lines.append(f"  Unmapped Masks: {', '.join(unmapped) if unmapped else 'None'}")
    return "\n".join(lines)

