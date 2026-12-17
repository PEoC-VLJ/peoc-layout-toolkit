"""SA-012 corrective contract: exact per-net Metal3 area matching with independent S/D header profiles
(docs/directives/SA-012_pilot_assessment.md s.3).

Exact means equal canonical polygon area in integer DBU^2 (1 DBU = 1 nm), per net, union of the net's Metal3 polygons
connected to its pad, against a target recovered from the anchor GDS (never a rounded report value).

Only the Metal3 headers change (stage 1: piecewise-constant heights on equal pad-relative stations). Pads, comb
stripes, Via2 and every non-Metal3 layer are copied unchanged from the organisation's source (geometry.generate
semantics). Because station widths L and heights h are multiples of the 5 nm grid, sum(h_i L_i) moves in steps of
5 * L; exact targets are reached by splitting the repair station into two grid-width sub-steps whose heights differ
by one grid step (a 5 nm jog). The residual is then 0 DBU^2 or the construction is refused.

Via-landing constraint (pre-generation): every Via2 cut lying (partly) in a header band must stay enclosed by the
header: for each station whose x-range meets the cut extended by Vn.c1, the height must reach the cut's far edge plus
Vn.c1 (end-cap rule, applied in the band direction; Vn.c is then implied). This is the condition the pilot's Method B
proposals violated (docs/SA-012/pilot/search_rejections.json)."""
from __future__ import annotations

import math

import klayout.db as db

from . import geometry as G
from . import analytic

FAMILY_EXACT = G.Family(stations=20, groups=(), symmetric=False)
G_DBU = G.G                                            # 5 DBU grid


def _net_regions(region, struct):
    out = {}
    for net, pad in struct.pads.items():
        p = db.Region(G._box(*pad))
        out[net] = db.Region([q for q in region.each() if not (db.Region(q) & p).is_empty()])
    return out


def net_area_dbu2(region, struct):
    """Exact per-net union area (DBU^2, int) of a merged Metal3 region (components touching each pad)."""
    m = region.merged()
    return {net: int(r.area()) for net, r in _net_regions(m, struct).items()}


def source_metal3_region(struct):
    ly = db.Layout(); ly.read(struct.gds)
    return db.Region(ly.top_cell().begin_shapes_rec(ly.layer(*G.M3))).merged()


def exact_targets(anchor_struct):
    """Per-net Metal3 targets of the anchor layout, DBU^2 (int), from its actual polygons."""
    return net_area_dbu2(source_metal3_region(anchor_struct), anchor_struct)


def _fixed_region(struct):
    r = db.Region()
    for b in [struct.pads['S'], struct.pads['D']] + [(s.x0, s.y0, s.x1, s.y1) for s in struct.stripes]:
        r.insert(G._box(*b))
    return r.merged()


def fixed_area_dbu2(struct):
    """Exact union area (DBU^2) of each net's protected Metal3 (pad + its comb stripes), assigned by net identity (the
    stripes reach the pad only through the header)."""
    out = {}
    for net in ('S', 'D'):
        r = db.Region(G._box(*struct.pads[net]))
        for s in struct.stripes_of(net):
            r.insert(G._box(s.x0, s.y0, s.x1, s.y1))
        out[net] = int(r.merged().area())
    return out


def header_targets_dbu2(struct, targets):
    """Header area per net = target - (pad + stripes of that net), DBU^2."""
    fixed = fixed_area_dbu2(struct)
    return {net: targets[net] - fixed[net] for net in ('S', 'D')}


def via_landing_floor(struct, family=FAMILY_EXACT):
    """Minimum header height (um) per net and pad-relative station from the Via2 cuts inside the header bands."""
    ly = db.Layout(); ly.read(struct.gds)
    v2 = db.Region(ly.top_cell().begin_shapes_rec(ly.layer(*G.V2)))
    edges = G.station_edges(struct, family)
    c1 = G.RULES['Vn_c1']
    floor = {net: [0.0] * family.stations for net in ('S', 'D')}
    cuts = dict(S=[], D=[])
    for p in v2.each():
        b = p.bbox()
        x0, y0, x1, y1 = b.left * G.DBU, b.bottom * G.DBU, b.right * G.DBU, b.top * G.DBU
        if y1 > struct.y_dh + 1e-9:
            cuts['D'].append((x0, x1, y1 - struct.y_dh + c1))
        if y0 < struct.y_sh - 1e-9:
            cuts['S'].append((x0, x1, struct.y_sh - y0 + c1))
    for net in ('S', 'D'):
        for x0, x1, need in cuts[net]:
            for i in range(family.stations):
                sa, sb = edges[i], edges[i + 1]
                xa, xb = sorted((G._x_of(struct, net, sa), G._x_of(struct, net, sb)))
                if xb > x0 - c1 and xa < x1 + c1:
                    floor[net][i] = max(floor[net][i], math.ceil(need / G.GRID_UM - 1e-9) * G.GRID_UM)
    return dict(floor_um=floor, cuts_in_band={k: len(v) for k, v in cuts.items()})


def build(struct, targets, h, *, family=FAMILY_EXACT, floors=None, label=''):
    """Pad-relative station heights h = {'S': [...], 'D': [...]} (um) -> Candidate with per-net Metal3 exactly equal to
    targets (DBU^2), or status REJECTED with the failed feasibility conditions."""
    edges = G.station_edges(struct, family)
    Ld = [G.to_dbu(b) - G.to_dbu(a) for a, b in zip(edges, edges[1:])]
    hdr_t = header_targets_dbu2(struct, targets)
    reasons, steps, drawn, jog = [], {}, {}, {}
    region = _fixed_region(struct)
    lo_floor = floors or {net: [0.0] * family.stations for net in ('S', 'D')}
    for net in ('S', 'D'):
        lo = [max(G.H_MIN_UM, lo_floor[net][i]) for i in range(family.stations)]
        lo_d = [int(round(v / G.DBU)) for v in lo]
        hi_d = int(round(G.H_MAX_UM / G.DBU))
        # error-diffusion snapping (cumulative area kept within one grid step), never below the floor / above H_MAX
        hd, carry = [], 0.0
        for i, v in enumerate(h[net]):
            ideal = v / G.DBU + carry / Ld[i]
            q = int(round(ideal / G_DBU)) * G_DBU
            q = min(max(q, lo_d[i]), hi_d)
            carry += (v / G.DBU - q) * Ld[i]
            hd.append(q)
        # repair station: farthest (pad-relative) station with one grid step of slack on both sides
        cand_r = [i for i in range(family.stations) if lo_d[i] + G_DBU <= hd[i] <= hi_d - 2 * G_DBU]
        if family.repair_station % family.stations in cand_r and len(set(hd)) == 1:
            r = family.repair_station % family.stations
        elif cand_r:
            r = cand_r[-1]
        else:
            r = family.repair_station % family.stations
            reasons.append(f'{net}: no station with grid slack for the exact area repair')
        rest = sum(a * b for i, (a, b) in enumerate(zip(hd, Ld)) if i != r)
        need = hdr_t[net] - rest                                        # area the repair station must carry
        base = (need // (G_DBU * Ld[r])) * G_DBU                        # largest grid height with base * L_r <= need
        rem = need - base * Ld[r]                                       # 0 <= rem < 5 * L_r
        if rem % (G_DBU * G_DBU):
            reasons.append(f'{net}: residual {rem} DBU^2 is not a multiple of the 25 DBU^2 grid cell; exact matching not representable')
            a = 0
        else:
            a = rem // G_DBU                                            # sub-step width (DBU, multiple of 5) at base + 5
        hd[r] = base
        jog[net] = dict(station=r + 1, width_dbu=int(a), base_height_dbu=int(base), high_height_dbu=int(base + G_DBU) if a else None)
        for i, v in enumerate(hd):
            hv = v * G.DBU
            top = hv + (G.GRID_UM if (i == r and a) else 0.0)
            if hv < lo[i] - 1e-12 or top > G.H_MAX_UM + 1e-12:
                reasons.append(f'header {net} station {i + 1} height {hv:.3f} um outside [{lo[i]:.3f}, {G.H_MAX_UM}] um'
                               + (' (Via2 landing floor)' if lo[i] > G.H_MIN_UM else ''))
        st = []
        for i, v in enumerate(hd):
            sa, sb = edges[i], edges[i + 1]
            pieces = [(sa, sb, v)]
            if i == r and a:
                cut = sb - a * G.DBU                                    # high sub-step at the far end of the station
                pieces = [(sa, cut, v), (cut, sb, v + G_DBU)]
            for pa, pb, hv in pieces:
                if pb - pa <= 1e-12:
                    continue
                xa, xb = sorted((G._x_of(struct, net, pa), G._x_of(struct, net, pb)))
                hu = hv * G.DBU
                st.append((round(xa, 6), round(xb, 6), round(hu, 6)))
                if net == 'S':
                    region.insert(G._box(xa, struct.y_sh - hu, xb, struct.y_sh))
                else:
                    region.insert(G._box(xa, struct.y_dh, xb, struct.y_dh + hu))
        steps[net] = sorted(st)
        drawn[net] = tuple(round(v * G.DBU, 6) for v in hd)
    region.merge()
    areas = net_area_dbu2(region, struct)
    err = {n: areas[n] - targets[n] for n in ('S', 'D')}
    if any(err.values()):
        reasons.append(f'per-net area error {err} DBU^2 (exact matching required)')
    req = G.Design({k: tuple(v) for k, v in h.items()}, {}, label)
    cand = G.Candidate('GENERATED' if not reasons else 'REJECTED', reasons, G.Design(drawn, {}, label), req, region, [], steps,
                       area_tol_um2=0.0, snapping=dict(repair_jog=jog))
    cand.area_by_net = {n: areas[n] * 1e-6 for n in areas}
    cand.area_error_by_net = {n: err[n] * 1e-6 for n in err}
    cand.geometry_hash = G.region_hash(region)
    return cand


def matched_struct(struct, targets):
    """Structure whose per-net Metal3 budget is the exact anchor target (for the evaluator's invariant checks)."""
    from dataclasses import replace
    hdr = header_targets_dbu2(struct, targets)
    return replace(struct, metal3_area_by_net={n: targets[n] * 1e-6 for n in ('S', 'D')},
                   header_area_by_net={n: hdr[n] * 1e-6 for n in ('S', 'D')})


def uniform_heights(struct, targets, family=FAMILY_EXACT):
    hdr = header_targets_dbu2(struct, targets)
    return {net: [hdr[net] * 1e-6 / struct.wa] * family.stations for net in ('S', 'D')}


def taper_heights(struct, targets, floors, family=FAMILY_EXACT):
    """Legal analytical taper per net: KKT optimum of the separable header loss sum Q_i / h_i for a uniformly loaded
    one-ended collector (current (WA - s)/WA, pad at s = 0), h_i in [max(H_MIN, Via2 floor_i), H_MAX], header area =
    target (analytic.station_optimum; exact before grid snapping)."""
    edges = G.station_edges(struct, family)
    q = analytic.station_q(edges, lambda s: (struct.wa - s) / struct.wa, n_sub=401)
    hdr = header_targets_dbu2(struct, targets)
    out, info = {}, {}
    for net in ('S', 'D'):
        lo = [max(G.H_MIN_UM, f) for f in floors[net]]
        w, inf = analytic.station_optimum(edges, q, hdr[net] * 1e-6, lo, G.H_MAX_UM)
        info[net] = inf
        out[net] = None if w is None else [float(v) for v in w]
    return out, info
