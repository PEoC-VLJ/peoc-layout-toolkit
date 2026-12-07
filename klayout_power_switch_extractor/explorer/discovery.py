"""Candidate discovery semantics on constructed fixtures (SA-011 s.3; Checkpoint 1 reference).

Scope of Checkpoint 1: the schema and the deterministic rules, exercised on small synthetic rectilinear layouts
given as polygon rings in top-cell micrometres. No GDS reading, no GUI, no MOS inference.

Rules
    * Hierarchy: a footprint defined in a cell is mapped to top-cell coordinates with a KLayout-style complex
      transform p' = d + m R(rot) M p (M = mirror at the x axis, applied first; rot in 90 degree steps).
    * Systematic sampling: square footprints of side s centred on a grid of pitch p inside the ROI. The ROI only
      restricts candidate POSITIONS; the electrical domain stays the whole conductor set (decision s.6).
    * A grid footprint is accepted on a layer only if it lies inside one conductor polygon of that layer (closed
      containment, checked at corners, edge midpoints, centre and against polygon vertices strictly inside the
      footprint, which is exact for the rectilinear fixtures used here), is outside every exclusion mask (touching
      allowed) and keeps the minimum separation (bbox gap) to every previously accepted candidate. Manual
      candidates are processed first and are never removed by generated ones.
    * Every evaluated position yields either a candidate or a rejection record with a reason; area outside the ROI
      is reported as UNSEARCHED, never as "no candidate".
    * Identities are stable_id (physical content); duplicates keep the first (manual) record.
    * Layer filter and profile capability: a candidate layer must be a conductor of the selected technology stack
      (SG13G2, GF180 or an imported profile); otherwise the pair is INVALID. Components are electrical connected
      components of the discretised operator; they are not logical nets and carry no semiconductor role.
"""
from __future__ import annotations

from dataclasses import replace
import math

import numpy as np

from .contract import Candidate, ContractError, PAIR_STATUS


# ---------------------------------------------------------------------------------------------------- geometry
def transform_points(points, rot=0, mirror=False, mag=1.0, dx=0.0, dy=0.0):
    if rot % 90:
        raise ContractError('Checkpoint 1 transforms are restricted to 90 degree rotations')
    c, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rot % 360]
    out = []
    for x, y in points:
        if mirror:
            y = -y
        out.append((round(dx + mag * (c * x - s * y), 9), round(dy + mag * (s * x + c * y), 9)))
    return tuple(out)


def _ccw(ring):
    a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))
    return tuple(ring) if a > 0 else tuple(reversed(ring))


def place(candidate_in_cell: Candidate, rot=0, mirror=False, mag=1.0, dx=0.0, dy=0.0, cell='TOP'):
    """Instantiate a cell-level candidate in the top cell (records the transform; footprint in top-cell um)."""
    fp = _ccw(list(transform_points(candidate_in_cell.footprint, rot, mirror, mag, dx, dy)))
    return replace(candidate_in_cell, footprint=fp, cell=cell, transform=(rot, mirror, mag, dx, dy))


def point_in_ring(x, y, ring, tol=1e-9):
    inside = False
    n = len(ring)
    for k in range(n):
        (x0, y0), (x1, y1) = ring[k], ring[(k + 1) % n]
        dxe, dye = x1 - x0, y1 - y0
        ln2 = dxe * dxe + dye * dye
        t = 0.0 if ln2 == 0 else max(0.0, min(1.0, ((x - x0) * dxe + (y - y0) * dye) / ln2))
        if (x - x0 - t * dxe) ** 2 + (y - y0 - t * dye) ** 2 <= tol * tol:
            return True                                   # closed membership: boundary counts as inside
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * dxe / dye:
            inside = not inside
    return inside


def square(cx, cy, side):
    h = side / 2
    return ((cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h))


def footprint_inside(fp, ring):
    xs = [p[0] for p in fp]; ys = [p[1] for p in fp]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    probes = list(fp) + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(fp, fp[1:] + fp[:1])]
    probes.append(((x0 + x1) / 2, (y0 + y1) / 2))
    if not all(point_in_ring(x, y, ring) for x, y in probes):
        return False
    return not any(x0 < vx < x1 and y0 < vy < y1 for vx, vy in ring)


def bbox_gap(a, b):
    """Gap between two bboxes (0 when touching, negative when overlapping)."""
    gx = max(a[0] - b[2], b[0] - a[2]); gy = max(a[1] - b[3], b[1] - a[3])
    if gx < 0 and gy < 0:
        return max(gx, gy)
    return math.hypot(max(gx, 0.0), max(gy, 0.0)) if gx >= 0 and gy >= 0 else max(gx, gy)


def _bbox(fp):
    xs = [p[0] for p in fp]; ys = [p[1] for p in fp]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------------------------------------------- generation
def layer_key(layer):
    return f'{int(layer[0])}/{int(layer[1])}'


def discover(conductors: dict, roi, pitch_um, side_um, *, layers=None, exclusions=(), min_separation_um=0.0,
             manual=(), stack=None, source_revision=None):
    """conductors: {(layer, datatype): [ring, ...]} in top-cell um (the WHOLE electrical domain).
    roi: (x0, y0, x1, y1) restricting positions only. Returns dict(candidates, rejected, searched, unsearched)."""
    if not (pitch_um > 0 and side_um > 0):
        raise ContractError('pitch and footprint side must be positive (um)')
    sel = sorted(conductors) if layers is None else [tuple(l) for l in layers]
    accepted, rejected, seen = [], [], {}
    for c in manual:                                               # manual first, always retained
        if c.stable_id in seen:
            rejected.append(dict(stable_id=c.stable_id, reason='DUPLICATE', origin=c.origin)); continue
        seen[c.stable_id] = c; accepted.append(c)
    x0, y0, x1, y1 = roi
    nx = int(math.floor((x1 - x0) / pitch_um + 1e-9)); ny = int(math.floor((y1 - y0) / pitch_um + 1e-9))
    evaluated = 0
    for layer in sel:
        if stack is not None and stack.conductor_by_gds(layer_key(layer)) is None:
            rejected.append(dict(layer=list(layer), reason='LAYER_NOT_CONDUCTOR_IN_PROFILE')); continue
        rings = conductors.get(layer, [])
        for j in range(ny + 1):
            for i in range(nx + 1):
                cx, cy = round(x0 + i * pitch_um, 9), round(y0 + j * pitch_um, 9)
                fp = square(cx, cy, side_um)
                bb = _bbox(fp)
                evaluated += 1
                rec = dict(layer=list(layer), centre=(cx, cy))
                if bb[0] < x0 - 1e-9 or bb[1] < y0 - 1e-9 or bb[2] > x1 + 1e-9 or bb[3] > y1 + 1e-9:
                    rejected.append(dict(rec, reason='FOOTPRINT_LEAVES_ROI')); continue
                if not any(footprint_inside(fp, r) for r in rings):
                    rejected.append(dict(rec, reason='NOT_INSIDE_CONDUCTOR')); continue
                if any(bbox_gap(bb, _bbox(e)) < 0 for e in exclusions):
                    rejected.append(dict(rec, reason='EXCLUDED')); continue
                c = Candidate(layer=tuple(layer), footprint=fp, origin='GRID', source_revision=source_revision,
                              verification='EVALUATED')
                if c.stable_id in seen:
                    rejected.append(dict(rec, reason='DUPLICATE', stable_id=c.stable_id)); continue
                near = [a for a in accepted if tuple(a.layer) == tuple(layer) and bbox_gap(bb, a.bbox) < min_separation_um]
                if near:
                    rejected.append(dict(rec, reason='MIN_SEPARATION', conflicts=[a.stable_id for a in near])); continue
                seen[c.stable_id] = c; accepted.append(c)
    return dict(candidates=accepted, rejected=rejected, searched=dict(roi=list(roi), positions_evaluated=evaluated,
                                                                       layers=[list(l) for l in sel]),
                unsearched='everything outside the ROI (positions not evaluated; not evidence of absence)')


# ---------------------------------------------------------------------------------------------------- pairs
def footprint_nodes(d, cand: Candidate):
    """Mesh nodes of the candidate's layer inside or on its footprint (common discretisation d)."""
    key = layer_key(cand.layer)
    if key not in d.layers:
        return []
    return d.nodes_in(key, list(cand.footprint))


def classify_pair(a: Candidate, b: Candidate, nodes_a, nodes_b, labels, *, stack=None, ideal_groups=()):
    """Pair class in the fixed order INVALID, INACCESSIBLE, OVERLAPPING, ELECTRICALLY_EQUIVALENT, DISCONNECTED,
    VALID_DISTINCT. Returns (class, status, reason)."""
    def out(cls, why):
        return cls, PAIR_STATUS[cls], why
    for c, nodes in ((a, nodes_a), (b, nodes_b)):
        if stack is not None and stack.conductor_by_gds(layer_key(c.layer)) is None:
            return out('INVALID', f'layer {layer_key(c.layer)} is not a conductor of profile {stack.profile_id}')
        if not len(nodes):
            return out('INVALID', 'footprint contains no mesh node of its layer')
        if len({int(labels[k]) for k in nodes}) != 1:
            return out('INVALID', 'footprint spans several connected components')
    if not (a.accessible and b.accessible):
        return out('INACCESSIBLE', 'candidate marked not accessible')
    if tuple(a.layer) == tuple(b.layer) and (bbox_gap(a.bbox, b.bbox) <= 0 or set(nodes_a) & set(nodes_b)):
        return out('OVERLAPPING', 'footprints on one layer overlap or touch')
    for grp in ideal_groups:
        if set(nodes_a) <= set(grp) and set(nodes_b) <= set(grp):
            return out('ELECTRICALLY_EQUIVALENT', 'both footprints lie in one ideal equipotential region')
    if int(labels[nodes_a[0]]) != int(labels[nodes_b[0]]):
        return out('DISCONNECTED', 'different connected components')
    return out('VALID_DISTINCT', '')
