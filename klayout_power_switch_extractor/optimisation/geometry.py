"""SA-006 Metal3 parameterisation of the PS_NG comb/header benchmark family.

Recognition (recognise): the source GDS must contain, on Metal3 (30/0) of the top cell only,
  - two pads carrying the 30/25 labels 'S' (left of the array) and 'D' (right of the array),
  - a source header below and a drain header above the array (box or Manhattan staircase,
    one flat inner edge on which the stripes end, spanning x = [0, WA]),
  - 2*NC vertical comb stripes, alternating S, D from x = 0, S stripes ending on the source
    header, D stripes on the drain header.
Anything else is UNSUPPORTED_LAYOUT (never silently optimised).

Parameterisation (pad-relative coordinate s: s = x for the source net, s = WA - x for the drain
net, so station 1 / group 'near' is always next to the net's own pad):
  Stage 1  header heights on N equal stations (piecewise constant, Manhattan staircase).
  Stage 2  + extension e_g (per side, um) of the stripes of group g into the half of the
           neighbouring opposite-net column that is vacant over the stripe's lead zone
           (between the header and the first opposite-net stripe end). Groups: near = the
           pad-adjacent stripe, mid = the next ceil((n-1)/2), far = the rest.
Per-net Metal3 area (union of physical polygons) is frozen to the source value: the header
absorbs the extension area. Comb stripes, pads, vias and all non-Metal3 layers are never
modified; generated metal stays inside the declared routing envelope x in [0, WA].

Grid: every generated coordinate is on the 5 nm manufacturing grid (pinned SG13G2 DRC deck,
grid check), in integer DBU (0.001 um). Heights/extensions are rounded half-away-from-zero to
the grid; the area mismatch is repaired on ONE declared header station by rounding; the
residual is bounded by 0.5 * grid * L_station per net (AREA_TOL).
"""
from __future__ import annotations
import hashlib
import json
import math
from dataclasses import dataclass, field, asdict, replace
from pathlib import Path

import klayout.db as db

M3, M3_TEXT, V2 = (30, 0), (30, 25), (29, 0)
DBU = 0.001
GRID_UM = 0.005
G = 5                                         # grid in DBU
# pinned rule values (third_party/ihp_sg13g2_drc/tech/drc/rule_decks/sg13g2_tech_default.json)
RULES = dict(Mn_a=0.20, Mn_b=0.21, Mn_d=0.144, Mn_e=0.24, Mn_e_w=0.39, Mn_e_cr=1.0, Mn_f=0.60, Mn_f_w=10.0, Mn_f_cr=10.0,
             Vn_c=0.005, Vn_c1=0.05)
SPACE_GEN_UM = 0.24                           # every generated Metal3 spacing >= Mn.e (conservative: wide-line rule everywhere)
H_MIN_UM, H_MAX_UM = 1.0, 9.0                 # header height bounds (SA-005 taper bounds; < 10 um keeps Mn.f inapplicable)
GENERATOR_VERSION = 'sa006-geometry/1'


class UnsupportedLayout(ValueError):
    pass


def snap(v):
    """um -> nearest grid point (half away from zero), returned in um."""
    q = v / GRID_UM
    return math.copysign(math.floor(abs(q) + 0.5), q) * GRID_UM


def to_dbu(v):
    return int(round(v / DBU))


def _box(x0, y0, x1, y1):
    return db.Box(to_dbu(x0), to_dbu(y0), to_dbu(x1), to_dbu(y1))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ----------------------------------------------------------------------------- recognised structure
@dataclass
class Stripe:
    index: int                 # left-to-right
    net: str                   # 'S' | 'D'
    x0: float
    x1: float
    y0: float
    y1: float
    via_rows: list             # [(y0, y1)] of the Via2 arrays on this stripe
    lead: tuple = None         # (y_lo, y_hi) zone where the neighbouring opposite-net columns are vacant
    pad_rank: int = 0          # 0 = next to the net's own pad
    group: str = ''


@dataclass
class Structure:
    name: str
    gds: str
    gds_sha256: str
    top: str
    wa: float
    y_sh: float                # top edge of the source header (stripes S end here)
    y_dh: float                # bottom edge of the drain header
    pads: dict                 # net -> (x0, y0, x1, y1)
    headers: dict              # net -> [(x0, x1, h)] steps in x (source geometry)
    stripes: list
    stripe_w: float
    gap: float
    n_via2: int
    metal3_area_by_net: dict   # union area per net of the SOURCE (um^2)
    header_area_by_net: dict
    rows: int = 1

    def stripes_of(self, net):
        return [s for s in self.stripes if s.net == net]

    def to_json(self):
        return asdict(self)


def _region(ly, top, ld, rec=True):
    li = ly.find_layer(*ld)
    if li is None:
        return db.Region()
    return db.Region(top.begin_shapes_rec(li)) if rec else db.Region(top.shapes(li))


def _contains(region, x, y):
    """Point (DBU) inside the region (1-DBU probe box fully covered)."""
    return (db.Region(db.Box(x, y, x + 1, y + 1)) - region).is_empty()


def _texts(ly, top, ld):
    li = ly.find_layer(*ld)
    if li is None:
        return []
    out = []
    for s in top.shapes(li).each():
        if s.is_text():
            t = s.text
            out.append((t.string, t.x, t.y))
    return sorted(out)


def _profile(poly_region, x0, x1, y_inner, sign):
    """Staircase profile of a header region: [(xa, xb, h)] with h measured from y_inner
    (sign -1: header below y_inner; +1: above). Raises if not a single Manhattan staircase."""
    xs = sorted({p.x for poly in poly_region.each() for p in poly.each_point_hull()})
    steps = []
    for a, b in zip(xs, xs[1:]):
        xm = (a + b) // 2
        probe = db.Region(db.Box(xm, -10 ** 9, xm + 1, 10 ** 9)) & poly_region
        if probe.is_empty():
            raise UnsupportedLayout('header has a gap')
        bb = probe.bbox()
        if probe.count() != 1 or abs(probe.area() - bb.width() * bb.height()) > 0:
            raise UnsupportedLayout('header is not a single Manhattan staircase')
        if sign < 0:
            if bb.top != y_inner:
                raise UnsupportedLayout('source header inner edge is not flat')
            h = bb.top - bb.bottom
        else:
            if bb.bottom != y_inner:
                raise UnsupportedLayout('drain header inner edge is not flat')
            h = bb.top - bb.bottom
        if steps and steps[-1][2] == h * DBU and abs(steps[-1][1] - a * DBU) < 1e-12:
            steps[-1] = (steps[-1][0], b * DBU, h * DBU)
        else:
            steps.append((a * DBU, b * DBU, h * DBU))
    if abs(steps[0][0] - x0 * DBU) > 1e-9 or abs(steps[-1][1] - x1 * DBU) > 1e-9:
        raise UnsupportedLayout('header does not span the array')
    return steps


def recognise(gds, name=None):
    gds = Path(gds)
    ly = db.Layout(); ly.read(str(gds))
    if abs(ly.dbu - DBU) > 1e-15:
        raise UnsupportedLayout(f'DBU {ly.dbu} != {DBU}')
    tops = ly.top_cells()
    if len(tops) != 1:
        raise UnsupportedLayout('exactly one top cell required')
    top = tops[0]
    li = ly.find_layer(*M3)
    if li is None:
        raise UnsupportedLayout('no Metal3 (30/0)')
    if sum(1 for _ in top.begin_shapes_rec(li)) != top.shapes(li).size():
        raise UnsupportedLayout('Metal3 below the top cell (hierarchical Metal3 is not supported)')
    labels = {t[0]: (t[1], t[2]) for t in _texts(ly, top, M3_TEXT)}
    if set(labels) != {'S', 'D'}:
        raise UnsupportedLayout(f'Metal3 labels must be exactly S and D, found {sorted(labels)}')
    shapes = [db.Region(s.polygon) for s in top.shapes(li).each() if s.is_box() or s.is_polygon()]
    pads = {}
    rest = []
    for r in shapes:
        hit = [n for n, (x, y) in labels.items() if _contains(r, x, y)]
        if hit and r.count() == 1 and r.bbox().width() * r.bbox().height() == r.area():
            pads[hit[0]] = r.bbox()
        else:
            rest.append(r)
    if set(pads) != {'S', 'D'}:
        raise UnsupportedLayout('S and D pads (rectangles carrying the labels) not found')
    sp, dp = pads['S'], pads['D']
    # headers: shapes touching a pad side, extending over the array
    headers = {}
    for net, pad in pads.items():
        cand = [r for r in rest if not (r & db.Region(pad.enlarged(1, 1))).is_empty() and r.bbox().width() > 4 * r.bbox().height() / 10]
        cand = [r for r in cand if ((r.bbox().left == pad.right and r.bbox().top == pad.top) if net == 'S'
                                    else (r.bbox().right == pad.left and r.bbox().bottom == pad.bottom))
                and r.bbox().width() > r.bbox().height()]
        if len(cand) != 1:
            raise UnsupportedLayout(f'{net} header attached to the pad side not identified ({len(cand)} candidates)')
        headers[net] = cand[0]
    rest = [r for r in rest if all(r is not h for h in headers.values())]
    hs, hd = headers['S'].bbox(), headers['D'].bbox()
    x0, x1 = hs.left, hs.right
    if (hd.left, hd.right) != (x0, x1) or x0 != 0:
        raise UnsupportedLayout('headers must both span x = [0, WA]')
    y_sh, y_dh = hs.top, hd.bottom
    if sp.top != y_sh or dp.bottom != y_dh or sp.right != 0 or dp.left != x1:
        raise UnsupportedLayout('pads not at the expected header corners (S bottom-left, D top-right)')
    stripes = []
    for r in rest:
        b = r.bbox()
        if r.count() != 1 or b.width() * b.height() != r.area() or b.height() <= b.width():
            raise UnsupportedLayout(f'unexpected Metal3 shape {b}')
        net = 'S' if b.bottom == y_sh else ('D' if b.top == y_dh else None)
        if net is None:
            raise UnsupportedLayout(f'stripe {b} touches no header')
        stripes.append((b, net))
    stripes.sort(key=lambda t: t[0].left)
    nets = [n for _, n in stripes]
    if len(stripes) < 2 or len(stripes) % 2 or nets != ['S', 'D'] * (len(stripes) // 2):
        raise UnsupportedLayout(f'comb stripes must alternate S, D from x = 0: {nets}')
    widths = {b.width() for b, _ in stripes[:-1]}
    gaps = {b2.left - b1.right for (b1, _), (b2, _) in zip(stripes, stripes[1:])}
    if len(gaps) != 1 or stripes[0][0].left != 0 or stripes[-1][0].right != x1:
        raise UnsupportedLayout('comb stripes must have one gap and span the array')
    gap = gaps.pop() * DBU
    w3 = min(widths) * DBU
    vias = _region(ly, top, V2)
    out = []
    for k, (b, net) in enumerate(stripes):
        on = vias & db.Region(b)
        rows = sorted({(p.bbox().bottom, p.bbox().top) for p in on.each()})
        merged = []
        for a, c in rows:                                   # merge cuts of one array row band (gap <= 0.5 um)
            if merged and a - merged[-1][1] <= 500:
                merged[-1] = (merged[-1][0], max(merged[-1][1], c))
            else:
                merged.append((a, c))
        out.append(Stripe(k, net, b.left * DBU, b.right * DBU, b.bottom * DBU, b.top * DBU,
                          [(a * DBU, c * DBU) for a, c in merged]))
    # lead zones: neighbouring opposite-net columns vacant
    for s in out:
        nb = [t for t in out if abs(t.index - s.index) == 1]
        if s.net == 'S':
            lo = s.y0
            hi = min([s.y1] + [t.y0 - SPACE_GEN_UM for t in nb])
        else:
            hi = s.y1
            lo = max([s.y0] + [t.y1 + SPACE_GEN_UM for t in nb])
        s.lead = (round(lo, 6), round(hi, 6))
    for net, key in (('S', lambda t: t.x0), ('D', lambda t: -t.x1)):
        own = sorted([s for s in out if s.net == net], key=key)
        n = len(own); n_mid = math.ceil((n - 1) / 2)
        for rank, s in enumerate(own):
            s.pad_rank = rank
            s.group = 'near' if rank == 0 else ('mid' if rank <= n_mid else 'far')
    m3 = _region(ly, top, M3).merged()
    comps = list(m3.each())
    area = {}
    for net, pad in pads.items():
        c = [p for p in comps if not (db.Region(p) & db.Region(pad)).is_empty()]
        if len(c) != 1:
            raise UnsupportedLayout(f'{net} pad not in exactly one Metal3 component')
        area[net] = c[0].area() * DBU ** 2
    if len(comps) != 2:
        raise UnsupportedLayout(f'Metal3 must form exactly two nets, found {len(comps)} components')
    prof = {'S': _profile(headers['S'], x0, x1, y_sh, -1), 'D': _profile(headers['D'], x0, x1, y_dh, +1)}
    return Structure(name or top.name, str(gds), sha256(gds), top.name, x1 * DBU, y_sh * DBU, y_dh * DBU,
                     {n: (b.left * DBU, b.bottom * DBU, b.right * DBU, b.top * DBU) for n, b in pads.items()}, prof, out, w3, gap,
                     vias.count(), area, {n: headers[n].area() * DBU ** 2 for n in headers},
                     rows=max(len(s.via_rows) for s in out))


# ----------------------------------------------------------------------------- design and family
@dataclass(frozen=True)
class Family:
    stations: int = 4
    groups: tuple = ()                 # () = stage 1 (header only); ('near', 'mid', 'far') = stage 2
    symmetric: bool = True             # same pad-relative profile for S and D (180-degree symmetric layout)
    repair_station: int = -1           # station absorbing the rounding residual (default: farthest from the pad)

    @property
    def stage(self):
        return 2 if self.groups else 1


@dataclass(frozen=True)
class Design:
    h: dict                            # net -> tuple of station heights (pad-relative order), um
    e: dict = field(default_factory=dict)   # net -> {group: extension per side, um}
    label: str = ''

    def key(self):
        return json.dumps(dict(h={k: [round(v, 6) for v in self.h[k]] for k in sorted(self.h)},
                               e={k: {g: round(v, 6) for g, v in sorted(self.e.get(k, {}).items())} for k in sorted(self.e)}),
                          sort_keys=True)

    def to_json(self):
        return dict(h={k: list(v) for k, v in self.h.items()}, e={k: dict(v) for k, v in self.e.items()}, label=self.label)


def station_edges(struct, family):
    """Pad-relative station edges, snapped to the grid."""
    n = family.stations
    return [snap(struct.wa * j / n) for j in range(n + 1)]


def e_max(struct):
    """Largest per-side extension that keeps SPACE_GEN_UM to the symmetric neighbour in the vacant column."""
    v = (2 * struct.gap + struct.stripe_w - SPACE_GEN_UM) / 2
    return math.floor(v / GRID_UM + 1e-9) * GRID_UM


def uniform_design(struct, family, label='uniform'):
    hs = {}
    for net in ('S', 'D'):
        steps = struct.headers[net]
        if len(steps) != 1:
            raise UnsupportedLayout('source header is not uniform')
        hs[net] = tuple([round(steps[0][2], 6)] * family.stations)
    e = {net: {g: 0.0 for g in family.groups} for net in ('S', 'D')} if family.groups else {}
    return Design(hs, e, label)


def design_from_vector(struct, family, vec, label=''):
    """Optimisation vector -> Design. Symmetric: vec = [h_1..h_N, e_g...]; else S block then D block."""
    n, ng = family.stations, len(family.groups)
    blk = n + ng
    out_h, out_e = {}, {}
    for i, net in enumerate(('S', 'D')):
        v = vec[:blk] if family.symmetric else vec[i * blk:(i + 1) * blk]
        out_h[net] = tuple(float(x) for x in v[:n])
        if ng:
            out_e[net] = {g: float(x) for g, x in zip(family.groups, v[n:])}
    return Design(out_h, out_e, label)


def vector_from_design(family, d):
    v = []
    for net in (('S',) if family.symmetric else ('S', 'D')):
        v += list(d.h[net]) + [d.e.get(net, {}).get(g, 0.0) for g in family.groups]
    return v


# ----------------------------------------------------------------------------- generation
@dataclass
class Candidate:
    status: str                        # GENERATED | REJECTED
    reasons: list
    design: Design                     # snapped + repaired design actually drawn
    requested: Design
    region: object = None              # db.Region (DBU) of the full Metal3
    ext_boxes: list = field(default_factory=list)    # [(stripe index, side, (x0, y0, x1, y1))]
    header_steps: dict = field(default_factory=dict) # net -> [(x0, x1, h)] in x
    area_by_net: dict = field(default_factory=dict)
    area_error_by_net: dict = field(default_factory=dict)
    area_tol_um2: float = 0.0
    snapping: dict = field(default_factory=dict)
    geometry_hash: str = ''

    def summary(self):
        return dict(status=self.status, reasons=self.reasons, design=self.design.to_json() if self.design else None,
                    requested=self.requested.to_json(), area_by_net_um2=self.area_by_net, area_error_by_net_um2=self.area_error_by_net,
                    area_tol_um2=self.area_tol_um2, snapping=self.snapping, geometry_hash=self.geometry_hash,
                    header_steps=self.header_steps, n_extension_boxes=len(self.ext_boxes))


def _x_of(struct, net, s):
    return s if net == 'S' else struct.wa - s


def generate(struct, family, design):
    """Design -> Candidate (Metal3 region on the grid, per-net area frozen within AREA_TOL)."""
    reasons, snapping = [], {}
    edges = station_edges(struct, family)
    L = [b - a for a, b in zip(edges, edges[1:])]
    r = family.repair_station % family.stations
    tol = 0.5 * GRID_UM * L[r] + 1e-9
    h_out, e_out, steps, exts = {}, {}, {}, []
    emax = e_max(struct)
    region = db.Region()
    for b in [struct.pads['S'], struct.pads['D']] + [(s.x0, s.y0, s.x1, s.y1) for s in struct.stripes]:
        region.insert(_box(*b))
    area_ext = {}
    for net in ('S', 'D'):
        e_req = dict(design.e.get(net, {}))
        e_s = {}
        for g in family.groups:
            v = e_req.get(g, 0.0)
            sv = snap(v)
            if abs(sv - v) > 1e-12:
                snapping[f'e_{net}_{g}'] = [v, sv]
            if sv < -1e-12 or sv > emax + 1e-12:
                reasons.append(f'extension {net}/{g} = {sv:.4f} um outside [0, {emax:.3f}] um (spacing {SPACE_GEN_UM} um to the neighbour)')
            e_s[g] = sv
        e_out[net] = e_s
        a_ext = 0.0
        for s in struct.stripes_of(net):
            e = e_s.get(s.group, 0.0)
            if e <= 0 or s.lead is None or s.lead[1] - s.lead[0] <= 0:
                continue
            for side, (xa, xb) in (('L', (s.x0 - e, s.x0)), ('R', (s.x1, s.x1 + e))):
                if xa < -1e-9 or xb > struct.wa + 1e-9:
                    continue                                  # outside the routing envelope x in [0, WA]
                bx = (snap(xa), s.lead[0], snap(xb), s.lead[1])
                exts.append((s.index, side, bx))
                region.insert(_box(*bx))
                a_ext += (bx[2] - bx[0]) * (bx[3] - bx[1])
        area_ext[net] = a_ext
        # header heights, snapped, area repair on station r
        h_req = list(design.h[net])
        if len(h_req) != family.stations:
            raise ValueError('station count mismatch')
        hs = []
        for i, v in enumerate(h_req):
            sv = snap(v)
            if abs(sv - v) > 1e-12:
                snapping[f'h_{net}_{i + 1}'] = [v, sv]
            hs.append(sv)
        target = struct.header_area_by_net[net] - a_ext
        delta = target - sum(h * l for h, l in zip(hs, L))
        hs[r] = snap(hs[r] + delta / L[r])
        for i, h in enumerate(hs):
            if h < H_MIN_UM - 1e-12 or h > H_MAX_UM + 1e-12:
                reasons.append(f'header {net} station {i + 1} height {h:.4f} um outside [{H_MIN_UM}, {H_MAX_UM}] um'
                               + (' (after area repair)' if i == r else ''))
        h_out[net] = tuple(round(h, 6) for h in hs)
        st = []
        for i, h in enumerate(hs):
            sa, sb = edges[i], edges[i + 1]
            xa, xb = sorted((_x_of(struct, net, sa), _x_of(struct, net, sb)))
            st.append((round(xa, 6), round(xb, 6), round(h, 6)))
            if net == 'S':
                region.insert(_box(xa, struct.y_sh - h, xb, struct.y_sh))
            else:
                region.insert(_box(xa, struct.y_dh, xb, struct.y_dh + h))
        steps[net] = sorted(st)
    region.merge()
    d_out = Design(h_out, e_out if family.groups else {}, design.label)
    cand = Candidate('GENERATED', reasons, d_out, design, region, exts, steps, area_tol_um2=tol, snapping=snapping)
    # union area per net
    for net, pad in struct.pads.items():
        comps = [p for p in region.each() if not (db.Region(p) & db.Region(_box(*pad))).is_empty()]
        cand.area_by_net[net] = sum(p.area() for p in comps) * DBU ** 2
        err = cand.area_by_net[net] - struct.metal3_area_by_net[net]
        cand.area_error_by_net[net] = err
        if abs(err) > tol:
            reasons.append(f'{net} Metal3 area {cand.area_by_net[net]:.5f} um^2 differs from the budget '
                           f'{struct.metal3_area_by_net[net]:.5f} um^2 by {err:+.5f} > {tol:.5f} um^2')
    cand.geometry_hash = region_hash(region)
    if reasons:
        cand.status = 'REJECTED'
    return cand


def region_hash(region):
    polys = sorted(tuple((p.x, p.y) for p in poly.each_point_hull()) + tuple(('h', tuple((q.x, q.y) for q in poly.each_point_hole(k)))
                                                                         for k in range(poly.holes()))
                   for poly in region.each())
    return hashlib.sha256(json.dumps(polys).encode()).hexdigest()


def write_gds(struct, cand, path, provenance=None):
    """Copy of the source layout with Metal3 (30/0) of the top cell replaced by the candidate.
    Every other layer, text, instance and cell is untouched. Never writes the source file."""
    path = Path(path)
    if path.resolve() == Path(struct.gds).resolve():
        raise ValueError('refusing to overwrite the source GDS')
    if sha256(struct.gds) != struct.gds_sha256:
        raise ValueError('source GDS changed since recognition')
    ly = db.Layout(); ly.read(struct.gds)
    top = ly.top_cell()
    li = ly.find_layer(*M3)
    top.shapes(li).clear()
    top.shapes(li).insert(cand.region)
    path.parent.mkdir(parents=True, exist_ok=True)
    opts = db.SaveLayoutOptions(); opts.gds2_write_timestamps = False
    ly.write(str(path), opts)
    rec = dict(schema='peoc.sa006.candidate_gds/1', generator=GENERATOR_VERSION, source_gds=struct.gds, source_sha256=struct.gds_sha256,
               gds_sha256=sha256(path), geometry_hash=cand.geometry_hash, candidate=cand.summary(), provenance=provenance or {})
    path.with_suffix('.json').write_text(json.dumps(rec, indent=1, default=str), encoding='utf8')
    return rec


# ----------------------------------------------------------------------------- invariants (Test C)
def check_invariants(struct, gds, *, family=None):
    """Independent checks on a written candidate GDS against the source. -> dict(ok, checks)."""
    src = db.Layout(); src.read(struct.gds); st = src.top_cell()
    cnd = db.Layout(); cnd.read(str(gds)); ct = cnd.top_cell()
    checks = {}
    ok = lambda name, cond, detail=None: checks.__setitem__(name, dict(ok=bool(cond), detail=detail))
    ok('source_unchanged', sha256(struct.gds) == struct.gds_sha256)
    ok('dbu', abs(cnd.dbu - DBU) < 1e-15, cnd.dbu)
    ok('single_top_cell', len(cnd.top_cells()) == 1 and ct.name == st.name, ct.name)
    layers = sorted({(src.get_info(i).layer, src.get_info(i).datatype) for i in src.layer_indexes()} |
                    {(cnd.get_info(i).layer, cnd.get_info(i).datatype) for i in cnd.layer_indexes()})
    diff = {}
    for ld in layers:
        if ld == M3:
            continue
        a, b = _region(src, st, ld), _region(cnd, ct, ld)
        x = a ^ b
        if not x.is_empty():
            diff[f'{ld[0]}/{ld[1]}'] = x.area() * DBU ** 2
        if _texts(src, st, ld) != _texts(cnd, ct, ld):
            diff[f'{ld[0]}/{ld[1]}_texts'] = 'texts differ'
    ok('non_metal3_xor_empty', not diff, diff or 'all non-Metal3 layers and texts identical')
    inst = lambda ly, c: sorted((ly.cell(i.cell_index).name, str(i.trans), i.size()) for i in c.each_inst())
    ok('instances_identical', inst(src, st) == inst(cnd, ct), len(inst(cnd, ct)))
    m3 = _region(cnd, ct, M3).merged()
    off = [(p.x, p.y) for poly in m3.each() for p in poly.each_point_hull() if p.x % G or p.y % G]
    ok('grid_5nm', not off, off[:5])
    manh = all(e.dx() == 0 or e.dy() == 0 for e in m3.edges().each())
    ok('manhattan', manh)
    # via2: identical (part of XOR) + enclosure by Metal3 on every cut
    v2 = _region(cnd, ct, V2)
    bad_c = (v2.sized(to_dbu(RULES['Vn_c'])) - m3)
    bad_c1 = 0
    for p in v2.each():
        r = db.Region(p)
        if not ((r.sized(to_dbu(RULES['Vn_c1']), 0) - m3).is_empty() or (r.sized(0, to_dbu(RULES['Vn_c1'])) - m3).is_empty()):
            bad_c1 += 1
    ok('via2_count', v2.count() == struct.n_via2, v2.count())
    ok('via2_enclosure_Vn.c', bad_c.is_empty(), bad_c.count())
    ok('via2_endcap_Vn.c1', bad_c1 == 0, bad_c1)
    # protected geometry
    prot = db.Region()
    for b in [struct.pads['S'], struct.pads['D']] + [(s.x0, s.y0, s.x1, s.y1) for s in struct.stripes]:
        prot.insert(_box(*b))
    ok('protected_pads_and_stripes_present', (prot - m3).is_empty())
    env = db.Region(_box(0, struct.y_sh - H_MAX_UM, struct.wa, struct.y_dh + H_MAX_UM))
    env.insert(_box(*struct.pads['S'])); env.insert(_box(*struct.pads['D']))
    outside = m3 - env
    ok('inside_routing_envelope', outside.is_empty(), outside.area() * DBU ** 2)
    pad_zone = db.Region()
    for net in ('S', 'D'):
        pz = _box(*struct.pads[net])
        pad_zone.insert(pz)
    ok('pads_unchanged', ((m3 & pad_zone) ^ pad_zone).is_empty())
    # connectivity / net identity
    comps = list(m3.each())
    labels = {t[0]: (t[1], t[2]) for t in _texts(cnd, ct, M3_TEXT)}
    def comp_of(x, y):
        hit = [i for i, p in enumerate(comps) if _contains(db.Region(p), x, y)]
        return hit[0] if len(hit) == 1 else None
    nets = {n: comp_of(*labels[n]) for n in ('S', 'D')} if set(labels) >= {'S', 'D'} else {}
    stripe_ok = all(comp_of(to_dbu((s.x0 + s.x1) / 2), to_dbu((s.y0 + s.y1) / 2)) == nets.get(s.net) for s in struct.stripes)
    ok('two_nets_no_floating_metal', len(comps) == 2, len(comps))
    ok('no_short', len(nets) == 2 and nets['S'] is not None and nets['D'] is not None and nets['S'] != nets['D'], nets)
    ok('stripes_on_own_net', stripe_ok)
    # DRC prefilter (Metal3); the official deck is run separately on finalists
    w = m3.width_check(to_dbu(RULES['Mn_a']))
    s_ = m3.space_check(to_dbu(SPACE_GEN_UM))
    n_ = m3.notch_check(to_dbu(RULES['Mn_b']))
    wide10 = m3.sized(-to_dbu(RULES['Mn_f_w'] / 2) - 1)
    small = [p.area() * DBU ** 2 for p in comps if p.area() * DBU ** 2 < RULES['Mn_d']]
    ok('prefilter_Mn.a_width', w.is_empty(), w.count())
    ok('prefilter_space_0.24_(>=Mn.b,Mn.e)', s_.is_empty(), s_.count())
    ok('prefilter_notch_Mn.b', n_.is_empty(), n_.count())
    ok('prefilter_no_width_above_10um_(Mn.f)', wide10.is_empty(), wide10.area() * DBU ** 2)
    ok('prefilter_Mn.d_area', not small, small)
    # per-net union area against the frozen budget
    if family is not None:
        edges = station_edges(struct, family)
        L = [b - a for a, b in zip(edges, edges[1:])]
        tol = 0.5 * GRID_UM * L[family.repair_station % family.stations] + 1e-9
        areas = {}
        for net, pad in struct.pads.items():
            c = [p for p in comps if not (db.Region(p) & db.Region(_box(*pad))).is_empty()]
            areas[net] = sum(p.area() for p in c) * DBU ** 2
        errs = {n: areas[n] - struct.metal3_area_by_net[n] for n in areas}
        ok('per_net_area_budget', all(abs(e) <= tol for e in errs.values()) and all(e <= tol for e in errs.values()),
           dict(area_um2=areas, error_um2=errs, tol_um2=tol))
    return dict(ok=all(c['ok'] for c in checks.values()), checks=checks, gds=str(gds), gds_sha256=sha256(gds))
