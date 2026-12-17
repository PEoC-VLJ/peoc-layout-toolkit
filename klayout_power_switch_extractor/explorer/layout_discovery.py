"""Candidate discovery on real layout geometry (SA-011 Checkpoint 2, decision s.6).

Sources, in this order (a later source never removes an earlier record):
    MANUAL   user-declared footprints (kept even when generated candidates would collide with them)
    MARKER   one candidate per probe-marker layer (all shapes of the layer form the footprint, as in manual extraction),
             bound to an explicitly named conductor
    LABEL    text labels on a declared label layer: a square footprint of declared side centred on the label position,
             on a declared conductor (geometry around a label is NOT verified pad recognition)
    GRID     systematic sampling without any label: square footprints of side s centred on a pitch-p grid inside the
             search ROI, per selected conductor layer
Rules (KLayout Region booleans on the 1e-5 um grid, so containment is exact for holes and non-Manhattan polygons):
    * a GRID footprint must lie entirely inside the merged conductor of its layer: (footprint - conductor) empty;
    * exclusion masks: (footprint AND mask) must be empty (touching allowed);
    * minimum separation: a GRID footprint whose Minkowski-sized footprint (KLayout Region.sized, isotropic mode 2,
      by s_min) interacts with an already accepted footprint on the same layer is rejected; manual, marker and label
      candidates are never rejected by separation, only recorded;
    * access sets: a candidate whose footprint lies inside an 'A' (or 'B') access region gets access_set 'A' ('B');
    * the ROI restricts candidate POSITIONS only; the electrical domain is the whole cell (assembly.py).
Every evaluated grid position yields a candidate or a rejection record with a reason; positions outside the ROI are
UNSEARCHED. No semiconductor role or logical net is inferred.
"""
from __future__ import annotations

import math

from ..geometry.contact_footprints import QUANTUM_UM, region
from ..geometry.mesh import pya as db
from .assembly import gds_key, layer_tuple
from .contract import Candidate, ContactModel


def _sq(cx, cy, s):
    h = s / 2
    return ((round(cx - h, 9), round(cy - h, 9)), (round(cx + h, 9), round(cy - h, 9)),
            (round(cx + h, 9), round(cy + h, 9)), (round(cx - h, 9), round(cy + h, 9)))


def _rect_region(r):
    x0, y0, x1, y1 = r
    return region([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def _regions(items):
    out = db.Region()
    for it in items or ():
        out += _rect_region(it) if len(it) == 4 and not isinstance(it[0], (tuple, list)) else region(list(it))
    return out.merged()


def marker_candidates(scope, markers):
    """markers: [(marker_gds, conductor_name)]. One candidate per marker layer; footprint = the marker polygon (one
    shape) or every shape (several shapes are separate pieces; recorded)."""
    out, rej = [], []
    for marker, cname in markers:
        reg = scope.lay.region(marker)
        polys = list(reg.each())
        if not polys:
            rej.append(dict(source='MARKER', marker=marker, reason='NO_MARKER_SHAPES')); continue
        if len(polys) > 1:
            rej.append(dict(source='MARKER', marker=marker, reason='SEVERAL_MARKER_SHAPES_NOT_SUPPORTED_AS_ONE_CANDIDATE',
                            shapes=len(polys))); continue
        outer = [(p.x * QUANTUM_UM, p.y * QUANTUM_UM) for p in polys[0].each_point_hull()]
        outer = [(round(x, 9), round(y, 9)) for x, y in outer]
        out.append(Candidate(layer=layer_tuple(scope.stack.conductors[cname].gds), footprint=tuple(outer), origin='MANUAL',
                             cell=scope.cell_name, source_revision=scope.sha256,
                             notes=(f'marker {marker} bound to {cname}',)))
    return out, rej


def label_candidates(scope, labels):
    """labels: [(label_gds, conductor_name, side_um)]."""
    out, rej = [], []
    for lgds, cname, side in labels:
        cgds = scope.stack.conductors[cname].gds
        cond = scope.conductor_region(cgds)
        for text, x, y in scope.texts(lgds):
            fp = _sq(x, y, side)
            if not (region(list(fp)) - cond).is_empty():
                rej.append(dict(source='LABEL', label=text, centre=(x, y), reason='LABEL_FOOTPRINT_NOT_INSIDE_CONDUCTOR')); continue
            out.append(Candidate(layer=layer_tuple(cgds), footprint=fp, origin='LABEL', cell=scope.cell_name,
                                 source_revision=scope.sha256, notes=(f'label {text!r} on {lgds}',)))
    return out, rej


def discover(scope, *, layers, roi, pitch_um, side_um, exclusions=(), min_separation_um=0.0, manual=(), markers=(),
             labels=(), access_regions=None, max_positions=200_000):
    """Returns dict(candidates, rejected, searched, unsearched, counts)."""
    if not (pitch_um > 0 and side_um > 0):
        raise ValueError('pitch and footprint side must be positive (um)')
    excl = _regions(exclusions)
    acc = {k: _regions(v) for k, v in (access_regions or {}).items()}
    accepted, rejected, seen = [], [], {}

    def add(c, source):
        if c.stable_id in seen:
            rejected.append(dict(source=source, stable_id=c.stable_id, reason='DUPLICATE')); return False
        seen[c.stable_id] = c; accepted.append(c); return True

    mk, rj = marker_candidates(scope, markers); rejected += rj
    lb, rj = label_candidates(scope, labels); rejected += rj
    for c in list(manual) + mk + lb:
        add(c, c.origin)
    x0, y0, x1, y1 = roi
    nx = int(math.floor((x1 - x0) / pitch_um + 1e-9)); ny = int(math.floor((y1 - y0) / pitch_um + 1e-9))
    if (nx + 1) * (ny + 1) * len(layers) > max_positions:
        raise ValueError(f'{(nx + 1) * (ny + 1) * len(layers)} grid positions > {max_positions}: coarser pitch or smaller ROI')
    roi_r = _rect_region(roi)
    evaluated = 0
    sep_q = int(round(min_separation_um / QUANTUM_UM))
    by_layer = {}
    for c in accepted:
        by_layer[gds_key(c.layer)] = by_layer.get(gds_key(c.layer), db.Region()) + region(list(c.footprint))
    for cname in layers:
        gds = scope.stack.conductors[cname].gds if cname in scope.stack.conductors else None
        if gds is None:
            rejected.append(dict(source='GRID', layer=cname, reason='LAYER_NOT_CONDUCTOR_IN_PROFILE')); continue
        cond = scope.conductor_region(gds)
        acc_layer = by_layer.setdefault(gds, db.Region())
        for j in range(ny + 1):
            for i in range(nx + 1):
                cx, cy = round(x0 + i * pitch_um, 9), round(y0 + j * pitch_um, 9)
                fp = _sq(cx, cy, side_um); fr = region(list(fp))
                evaluated += 1
                rec = dict(source='GRID', layer=cname, centre=(cx, cy))
                if not (fr - roi_r).is_empty():
                    rejected.append(dict(rec, reason='FOOTPRINT_LEAVES_ROI')); continue
                if not (fr - cond).is_empty():
                    rejected.append(dict(rec, reason='NOT_INSIDE_CONDUCTOR')); continue
                if not (fr & excl).is_empty():
                    rejected.append(dict(rec, reason='EXCLUDED')); continue
                c = Candidate(layer=layer_tuple(gds), footprint=fp, origin='GRID', cell=scope.cell_name,
                              source_revision=scope.sha256, verification='EVALUATED')
                if c.stable_id in seen:
                    rejected.append(dict(rec, reason='DUPLICATE', stable_id=c.stable_id)); continue
                if sep_q > 0 and not acc_layer.is_empty() and not fr.sized(sep_q).interacting(acc_layer).is_empty():
                    rejected.append(dict(rec, reason='MIN_SEPARATION')); continue
                if sep_q == 0 and not (fr & acc_layer).is_empty():
                    rejected.append(dict(rec, reason='OVERLAPS_ACCEPTED')); continue
                add(c, 'GRID'); acc_layer += fr
    if acc:
        tagged = []
        for c in accepted:
            fr = region(list(c.footprint))
            sets = [k for k, r in acc.items() if (fr - r).is_empty()]
            if len(sets) == 1:
                from dataclasses import replace
                c = replace(c, access_set=sets[0])
            tagged.append(c)
        accepted = tagged
    counts = {}
    for r in rejected:
        counts[r['reason']] = counts.get(r['reason'], 0) + 1
    return dict(candidates=accepted, rejected=rejected,
                searched=dict(roi_um=list(roi), pitch_um=pitch_um, side_um=side_um, layers=list(layers),
                              positions_evaluated=evaluated, min_separation_um=min_separation_um,
                              separation_rule='Region.sized(s_min) interacting (KLayout isotropic sizing)',
                              exclusions=len(list(excl.each()))),
                unsearched='everything outside the ROI and every unselected layer (not evaluated; not evidence of absence)',
                counts=dict(accepted=len(accepted), rejected_by_reason=counts,
                            by_origin={o: sum(1 for c in accepted if c.origin == o) for o in {c.origin for c in accepted}}))
