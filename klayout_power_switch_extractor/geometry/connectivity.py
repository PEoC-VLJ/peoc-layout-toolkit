"""Rule-based physical interconnect connectivity models and probe pin parsers."""
from __future__ import annotations
import copy
import re
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore

ID_PATTERN = re.compile(r"^\d+/\d+$")
NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")

# Official Starter Connectivity Rules
GF180_METAL_RULES: Dict[str, Any] = {
    "schema": 1,
    "name": "GF180MCU — metal routing only",
    "technology": "GF180MCU",
    "scope": "DC metal/via connectivity; no device conduction, no contact-to-semiconductor extraction",
    "conductors": ["34/0", "36/0", "42/0", "46/0", "81/0"],
    "bridges": [
        {"via": "35/0", "lower": "34/0", "upper": "36/0"},
        {"via": "38/0", "lower": "36/0", "upper": "42/0"},
        {"via": "40/0", "lower": "42/0", "upper": "46/0"},
        {"via": "41/0", "lower": "46/0", "upper": "81/0"},
    ],
    "notes": [
        "Contact 33/0, COMP 22/0, Poly2 30/0 and implant masks are intentionally excluded.",
        "A missing Via mask never implicitly connects overlapping metals.",
        "Probe points must lie on a configured conductor; terminal names are user-defined.",
    ],
}

IHP_METAL_RULES: Dict[str, Any] = {
    "schema": 1,
    "name": "IHP SG13G2 — metal routing only",
    "technology": "IHP SG13G2",
    "scope": "DC metal/via connectivity only; no contact or transistor conduction",
    "conductors": ["8/0", "10/0", "30/0", "50/0", "67/0", "126/0", "134/0"],
    "bridges": [
        {"lower": "8/0", "via": "19/0", "upper": "10/0"},
        {"lower": "10/0", "via": "29/0", "upper": "30/0"},
        {"lower": "30/0", "via": "49/0", "upper": "50/0"},
        {"lower": "50/0", "via": "66/0", "upper": "67/0"},
        {"lower": "67/0", "via": "125/0", "upper": "126/0"},
        {"lower": "126/0", "via": "133/0", "upper": "134/0"},
    ],
    "notes": [
        "Official SG13G2 layer IDs; topology only, not resistive.",
        "Contact 6/0, active 1/0 and gate poly 5/0 are excluded from metal network.",
    ],
}

SKY130_METAL_RULES: Dict[str, Any] = {
    "schema": 1,
    "name": "SKY130 — metal routing only",
    "technology": "SKY130",
    "scope": "DC metal/via connectivity only; no contact or transistor conduction",
    "conductors": ["67/20", "68/20", "69/20", "70/20", "71/20", "72/20"],
    "bridges": [
        {"lower": "67/20", "via": "67/44", "upper": "68/20"},
        {"lower": "68/20", "via": "68/44", "upper": "69/20"},
        {"lower": "69/20", "via": "69/44", "upper": "70/20"},
        {"lower": "70/20", "via": "70/44", "upper": "71/20"},
        {"lower": "71/20", "via": "71/44", "upper": "72/20"},
    ],
    "notes": [
        "Contact 66/44 from active/poly to li1 is excluded.",
        "Mcon 67/44 connects li1 to Metal1.",
    ],
}


def get_starter_rules(technology: str) -> Optional[Dict[str, Any]]:
    """Retrieve default baseline metal connectivity rules for a technology."""
    tech = str(technology).upper()
    if "GF180" in tech:
        return copy.deepcopy(GF180_METAL_RULES)
    if "IHP" in tech or "SG13" in tech:
        return copy.deepcopy(IHP_METAL_RULES)
    if "SKY130" in tech:
        return copy.deepcopy(SKY130_METAL_RULES)
    return None


def validate_connectivity_rules(rules: Dict[str, Any]) -> Dict[str, Any]:
    """Validate schema and consistency of technology connectivity rules."""
    if not isinstance(rules, dict) or rules.get("schema") != 1:
        raise ValueError("Connectivity rules must specify 'schema: 1'.")
    conductors = rules.get("conductors")
    bridges = rules.get("bridges")
    if not isinstance(conductors, list) or not conductors:
        raise ValueError("'conductors' must be a non-empty list of GDS layer/datatype strings.")
    if len(conductors) != len(set(conductors)) or any(not isinstance(x, str) or not ID_PATTERN.fullmatch(x) for x in conductors):
        raise ValueError("Conductor layers must be unique and formatted as 'layer/datatype'.")
    if not isinstance(bridges, list):
        raise ValueError("'bridges' must be a list of via transition dictionaries.")

    via_ids: Set[str] = set()
    for bridge in bridges:
        if not isinstance(bridge, dict) or not all(k in bridge for k in ("lower", "via", "upper")):
            raise ValueError("Each bridge definition requires 'lower', 'via', and 'upper' layer keys.")
        lower, via, upper = bridge["lower"], bridge["via"], bridge["upper"]
        for k in (lower, via, upper):
            if not isinstance(k, str) or not ID_PATTERN.fullmatch(k):
                raise ValueError(f"Invalid GDS layer ID in bridge: {k}")
        if lower == upper or via in (lower, upper):
            raise ValueError("Bridge must connect distinct lower and upper conductors through a distinct via layer.")
        if lower not in conductors or upper not in conductors:
            raise ValueError(f"Bridge endpoints {lower} and {upper} must be declared conductors.")
        if via in conductors or via in via_ids:
            raise ValueError(f"Via layer {via} cannot be a conductor or shared across multiple bridge definitions.")
        via_ids.add(via)

    return rules


def parse_probes(text: str) -> List[Dict[str, Any]]:
    """Parse probe terminal declarations: NAME LAYER/DATATYPE X_UM Y_UM."""
    probes: List[Dict[str, Any]] = []
    names: Set[str] = set()
    for lineno, line in enumerate(str(text).splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [s for s in re.split(r"[\s,;]+", line) if s]
        if len(fields) != 4:
            raise ValueError(f"Line {lineno}: expected 'NAME LAYER/DATATYPE X_um Y_um'")
        name, layer_id, x_str, y_str = fields
        if not NAME_PATTERN.fullmatch(name):
            raise ValueError(f"Line {lineno}: invalid terminal identifier '{name}'")
        if name in names:
            raise ValueError(f"Line {lineno}: duplicate terminal identifier '{name}'")
        if not ID_PATTERN.fullmatch(layer_id):
            raise ValueError(f"Line {lineno}: invalid layer ID '{layer_id}'")
        try:
            x_val, y_val = float(x_str), float(y_str)
        except ValueError:
            raise ValueError(f"Line {lineno}: invalid numeric coordinates '{x_str}, {y_str}'")
        names.add(name)
        probes.append({"name": name, "layer": layer_id, "x_um": x_val, "y_um": y_val})
    return probes


def rule_coverage(
    found: Dict[str, Any] | Set[str] | List[str],
    rules: Dict[str, Any],
) -> Dict[str, Any]:
    """Calculate rule coverage of found layout layers vs declared conductors and bridges."""
    validate_connectivity_rules(rules)
    seen = set(found.keys()) if isinstance(found, dict) else set(found)
    conductors = [key for key in rules["conductors"] if key in seen]
    bridges = [dict(br) for br in rules["bridges"] if all(br[k] in seen for k in ("via", "lower", "upper"))]

    incomplete: List[Dict[str, Any]] = []
    for br in rules["bridges"]:
        present = [k for k in ("via", "lower", "upper") if br[k] in seen]
        if present and len(present) < 3:
            incomplete.append({
                "bridge": dict(br),
                "missing": [br[k] for k in ("via", "lower", "upper") if br[k] not in seen],
            })

    via_set = {b["via"] for b in rules["bridges"]}
    ignored = sorted(seen - set(rules["conductors"]) - via_set)
    return {
        "conductors": conductors,
        "bridges": bridges,
        "incomplete_bridges": incomplete,
        "ignored": ignored,
    }


def classify_probes(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Pairwise net comparison for resolved connectivity probes."""
    good = [row for row in results if row.get("status") == "resolved"]
    pairs: List[Dict[str, Any]] = []
    for i, a in enumerate(good):
        for b in good[i + 1:]:
            pairs.append({
                "a": a["name"],
                "b": b["name"],
                "same_metal_net": a.get("net") is not None and a.get("net") == b.get("net"),
            })
    return pairs


def extract_connectivity(
    layout: Any,
    cell: Any,
    found: Dict[str, Any] | Set[str] | List[str],
    rules: Dict[str, Any],
    probes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Extract physical DC metal/via connectivity using KLayout's native LayoutToNetlist engine.

    Directly adapted from PEoC Layout Toolkit for high-precision net continuity verification.
    """
    if pya is None:
        raise RuntimeError("KLayout pya or klayout.db module is required for extract_connectivity.")

    coverage = rule_coverage(found, rules)
    for p in probes:
        if p["layer"] not in rules["conductors"]:
            raise ValueError(f"Probe {p['name']} uses unconfigured conductor layer {p['layer']}")
    if not coverage["conductors"]:
        raise ValueError("No configured metal conductor is present in the selected cell")

    shape_iter = pya.RecursiveShapeIterator(layout, cell, [])
    l2n = pya.LayoutToNetlist(shape_iter)
    shapes: Dict[str, Any] = {}

    for key in coverage["conductors"]:
        no, typ = map(int, key.split("/"))
        index = layout.find_layer(no, typ)
        if index is None:
            continue
        region = l2n.make_polygon_layer(index, "PEOC_METAL_" + key.replace("/", "_"))
        l2n.connect(region)
        shapes[key] = region

    active_bridges: List[Dict[str, Any]] = []
    for br in coverage["bridges"]:
        key = br["via"]
        no, typ = map(int, key.split("/"))
        index = layout.find_layer(no, typ)
        if index is None or br["lower"] not in shapes or br["upper"] not in shapes:
            continue
        via = l2n.make_polygon_layer(index, "PEOC_VIA_" + key.replace("/", "_"))
        l2n.connect(via)
        l2n.connect(shapes[br["lower"]], via)
        l2n.connect(via, shapes[br["upper"]])
        active_bridges.append(br)

    l2n.extract_netlist()
    observations: List[Dict[str, Any]] = []
    for p in probes:
        row = dict(p)
        if p["layer"] not in shapes:
            row.update(status="layer_absent", net=None)
        else:
            net = l2n.probe_net(shapes[p["layer"]], pya.DPoint(p["x_um"], p["y_um"]))
            if net is None:
                row.update(status="no_metal_at_point", net=None)
            else:
                value = getattr(net, "qname", None)
                net_name = str(value() if callable(value) else value if value is not None else getattr(net, "name", "net"))
                row.update(status="resolved", net=net_name)
        observations.append(row)

    return {
        "schema": 1,
        "engine": "KLayout LayoutToNetlist",
        "mode": "metal_only",
        "cell": str(cell.name),
        "technology": rules.get("technology", "unassigned"),
        "coverage": coverage,
        "probes": observations,
        "pairs": classify_probes(observations),
        "applied_bridges": active_bridges,
        "limitations": [
            "This checks DC topological connectivity of selected metals and via masks only.",
            "Contact-to-diffusion/gate and MOS channel conduction are NOT included.",
            "Net names are topological extraction identifiers, not physical terminal names.",
        ],
    }


def format_connectivity_report(report: Dict[str, Any]) -> str:
    """Format an extraction report dictionary into human-readable text."""
    cc = report.get("coverage", {})
    lines = [
        f"Cell: {report.get('cell', 'UNKNOWN')}",
        f"Technology: {report.get('technology', 'unassigned')}",
        f"Metal layers: {', '.join(cc.get('conductors', [])) or '-'}",
        f"Metal-to-metal via bridges applied: {len(report.get('applied_bridges', []))}",
        f"Ignored layers: {', '.join(cc.get('ignored', [])) or '-'}",
    ]
    incomplete = cc.get("incomplete_bridges", [])
    if incomplete:
        lines.append("Incomplete higher-layer bridges:")
        for row in incomplete:
            br = row.get("bridge", {})
            lines.append(f"  {br.get('lower')} -> {br.get('via')} -> {br.get('upper')} (missing {', '.join(row.get('missing', []))})")

    lines.append("\nProbe points:")
    probes = report.get("probes", [])
    if not probes:
        lines.append("  No probe points defined.")
    for item in probes:
        lines.append(f"  {item['name']} @ {item['layer']} ({item['x_um']:g}, {item['y_um']:g}) -> {item.get('status')} {item.get('net') or ''}")

    pairs = report.get("pairs", [])
    for pair in pairs:
        status_str = "SAME METAL NET" if pair.get("same_metal_net") else "DISCONNECTED METAL NETS"
        lines.append(f"  {pair['a']} <-> {pair['b']}: {status_str}")

    return "\n".join(lines)

