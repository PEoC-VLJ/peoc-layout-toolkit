"""Find a safe internal probing location for a captured metal electrode.

The point belongs to the selected polygon footprint. Bounding box centres alone
are not reliable for concave polygons with holes. Coordinates are top-cell um.
"""
from __future__ import annotations
from typing import Any, Dict
import math
from .terminal_ports import TerminalPort, prop


def _polygon_point(poly: Any, pya: Any):
    bbox = prop(poly, 'bbox')
    xmin, ymin = int(prop(bbox,'left')), int(prop(bbox,'bottom'))
    xmax, ymax = int(prop(bbox,'right')), int(prop(bbox,'top'))
    if xmin >= xmax or ymin >= ymax:
        return None
    predicate = getattr(poly, 'inside', None)
    if not callable(predicate):
        raise RuntimeError('KLayout Polygon.inside(Point) is required for safe probing')
    # Try the centre, then increasing grid resolution to resolve thin or concave shapes.
    for divisions in (1, 3, 7, 15, 31):
        for j in range(divisions):
            for i in range(divisions):
                x = round(xmin + (i + 0.5) * (xmax-xmin)/divisions)
                y = round(ymin + (j + 0.5) * (ymax-ymin)/divisions)
                pt = pya.Point(x, y)
                on_edge = False
                if hasattr(poly, 'each_point_hull'):
                    contours = [list(poly.each_point_hull())]
                    contours.extend(list(poly.each_point_hole(h)) for h in range(int(prop(poly, 'holes', 0))))
                    for contour in contours:
                        for a, b in zip(contour, contour[1:] + contour[:1]):
                            ax, ay = prop(a, 'x'), prop(a, 'y')
                            bx, by = prop(b, 'x'), prop(b, 'y')
                            if ((x-ax)*(by-ay) == (y-ay)*(bx-ax) and
                                    min(ax,bx) <= x <= max(ax,bx) and min(ay,by) <= y <= max(ay,by)):
                                on_edge = True
                                break
                        if on_edge:
                            break
                if bool(predicate(pt)) and not on_edge:
                    return pt
    return None


def probe_for_port(port: TerminalPort, layout: Any, pya: Any) -> Dict[str, Any]:
    dbu = float(prop(layout, 'dbu'))
    if not math.isfinite(dbu) or not dbu > 0:
        raise ValueError('Invalid database unit')
    for polygon in port.polygons:
        pt = _polygon_point(polygon, pya)
        if pt is not None:
            return {'name': port.terminal, 'layer': port.layer_id,
                    'x_um': float(prop(pt, 'x'))*dbu,
                    'y_um': float(prop(pt, 'y'))*dbu}
    raise ValueError(f'No probe point can be placed inside the selected {port.terminal} polygon(s)')


def probes_for_port(port: TerminalPort, layout: Any, pya: Any) -> list[dict]:
    """Probe every patch; a single lucky polygon cannot stand for a whole group."""
    dbu = float(prop(layout, 'dbu'))
    if not math.isfinite(dbu) or dbu <= 0:
        raise ValueError('Invalid database unit')
    if not port.polygons:
        raise ValueError('Empty terminal electrode')
    probes = []
    for index, poly in enumerate(port.polygons):
        point = _polygon_point(poly, pya)
        if point is None:
            raise ValueError(f'Cannot resolve interior of {port.terminal} patch {index}')
        probes.append(dict(name=f'{port.terminal}_{index}', terminal=port.terminal,
                           patch_index=index, layer=port.layer_id,
                           x_um=float(prop(point, 'x')) * dbu,
                           y_um=float(prop(point, 'y')) * dbu))
    return probes


def summarize_port_nets(report: dict) -> str:
    observations = report.get('probes', [])
    if not observations or any(p.get('status') != 'resolved' or p.get('net') is None for p in observations):
        return 'Metal net probing INCOMPLETE; no MOS channel or passive OPEN conclusion.'
    nets = {t: {p['net'] for p in observations if p.get('terminal', p['name'].split('_')[0]) == t}
            for t in ('D', 'S')}
    if not all(nets.values()):
        return 'Metal net probing INCOMPLETE; both terminal groups must be resolved.'
    if nets['D'] & nets['S']:
        return 'METAL PATH / BYPASS between D and S patches; not an ideal zero-ohm short or MOS R_ON.'
    suffix = ' Multiple nets within one electrode: external equipotential grouping is an explicit model assumption.' if any(len(v) > 1 for v in nets.values()) else ''
    return 'D and S have DIFFERENT metal nets; MOS channel not assessed.' + suffix
