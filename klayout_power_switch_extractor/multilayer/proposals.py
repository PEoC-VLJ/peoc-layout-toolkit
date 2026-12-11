"""SA-013 WP3.3: legal, budget-checked geometry proposals for the SA-012 single-row PS_NG family (O50, O25), on copies.

A proposal is a deterministic edit of a reference layout:
  metal1_width   discretionary strap widening per strap (PCell straps untouched)                 Metal1
  split          S/D Metal2 bus boundary per x-interval (gap kept), Via1/Via2 sites regenerated     Metal2 + Via1 + Via2
  extend         Contract B: S bus grown downwards / D bus upwards into the free corridor          Metal2 + Via2
  counts         per-net Via1/Via2 cut-count targets (Contract A: the reference counts); cuts are removed deterministically
                 from the most populated groups first (frozen equal-current model: the least valuable cut first)
Legality is built into generation (grid, via size/spacing/enclosure, bus gap) and then checked independently by
check_rules (construction-level checks of the rules used; the pinned KLayout DRC deck is NOT run here). Every proposal
records its resource vector, contract compliance, frozen device identity, connectivity, the frozen-current 1-D prediction
and the reasons for rejection.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import klayout.db as db
import numpy as np

from . import allocation as A, resources as R

GRID = 0.005
TECH = Path(__file__).resolve().parents[2] / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json'
RU = json.loads(TECH.read_text())['drc_rules']
VIA, V1SP, V2SP, ENC = 0.19, RU['V1_b'], RU['Vn_b1'], 0.06        # recipe values (tools/sa012/klayout_make_org.py)
GAP2 = 0.30
RS = dict(Metal1=0.11, Metal2=0.088, Metal3=0.088); R_CUT = 9.0
L = dict(M1=(8, 0), V1=(19, 0), M2=(10, 0), V2=(29, 0), M3=(30, 0), ACT=(1, 0))


def snap(v):
    return math.floor(v / GRID + 0.5) * GRID


def _reg(ly, top, ld):
    return db.Region(top.begin_shapes_rec(ly.layer(*ld)))


def _um(b, dbu):
    return (b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu)


# ----------------------------------------------------------------------------------------------------------- rule checks
def check_rules(gds):
    """Construction-level checks of the SG13G2 rules the generator relies on. -> dict(rule: violation count)."""
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell(); d = lambda um: int(round(um / ly.dbu))
    m1, m2, m3 = (_reg(ly, top, L[k]).merged() for k in ('M1', 'M2', 'M3'))
    v1, v2 = _reg(ly, top, L['V1']).merged(), _reg(ly, top, L['V2']).merged()
    out = {}
    out['M1.a width'] = m1.width_check(d(RU['M1_a'])).count()
    out['M1.b space'] = m1.space_check(d(RU['M1_b'])).count()
    for nm, r in (('M2', m2), ('M3', m3)):
        out[f'{nm} Mn.a width'] = r.width_check(d(RU['Mn_a'])).count()
        out[f'{nm} Mn.b space'] = r.space_check(d(RU['Mn_b'])).count()
        wide = r.sized(-d(RU['Mn_e_w'] / 2)).sized(d(RU['Mn_e_w'] / 2)) & r
        out[f'{nm} Mn.e wide space'] = r.space_check(d(RU['Mn_e'])).polygons(1).interacting(wide).count() if not wide.is_empty() else 0
    wide1 = m1.sized(-d(RU['M1_e_w'] / 2)).sized(d(RU['M1_e_w'] / 2)) & m1
    out['M1.e wide space'] = m1.space_check(d(RU['M1_e'])).polygons(1).interacting(wide1).count() if not wide1.is_empty() else 0
    for nm, v, lo, hi, c_lo, c1_lo, sp in (('Via1', v1, m1, m2, RU['V1_c'], RU['V1_c1'], RU['V1_b']),
                                           ('Via2', v2, m2, m3, RU['Vn_c'], RU['Vn_c1'], RU['Vn_b1'])):
        sizes = {(p.bbox().width(), p.bbox().height()) for p in v.each()}
        out[f'{nm} size'] = sum(1 for s in sizes if s != (d(VIA), d(VIA)))
        out[f'{nm} space'] = v.space_check(d(sp)).count()
        out[f'{nm} lower enclosure'] = (v.sized(d(c_lo)) - lo).count()
        out[f'{nm} upper enclosure'] = (v.sized(d(RU['Mn_c'])) - hi).count()
        bad = 0
        for p in v.each():
            c = db.Region(p)
            if not ((c.sized(d(c1_lo), 0) - lo).is_empty() or (c.sized(0, d(c1_lo)) - lo).is_empty()):
                bad += 1
        out[f'{nm} lower end-cap'] = bad
        bad = 0
        for p in v.each():
            c = db.Region(p)
            if not ((c.sized(d(0.05), 0) - hi).is_empty() or (c.sized(0, d(0.05)) - hi).is_empty()):
                bad += 1
        out[f'{nm} upper end-cap'] = bad
    off = []
    for k in ('M1', 'M2', 'M3', 'V1', 'V2'):
        r = _reg(ly, top, L[k])
        off += [p for p in r.each() if any((pt.x % d(GRID)) or (pt.y % d(GRID)) for pt in p.each_point_hull())]
    out['grid'] = len(off)
    return out


# -------------------------------------------------------------------------------------------------------------- structure
@dataclass
class Family:
    gds: str
    active: tuple                  # (x0, y0, x1, y1) of the device row (union of unit-cell actives)
    straps: dict                   # net -> list of (x_centre, pcell_width, y0, y1)
    bus_x: tuple                   # (x0, x1) of the S/D buses
    bus_y: dict                    # net -> (y0, y1)
    m3_stripes: dict               # net -> list of (x0, x1)
    strap_width: float
    envelope: tuple
    m3_reg: dict = field(default_factory=dict)      # net -> own-net Metal3 region (DBU)
    info: dict = field(default_factory=dict)


def recognise(gds):
    ly, top, l2n, nets, lay = R.extract_nets(gds)
    dbu = ly.dbu
    act = _reg(ly, top, L['ACT']).merged()
    dev = [b for b in (p.bbox() for p in act.each()) if b.height() * dbu > 3.0]
    ax0, ay0 = min(b.left for b in dev) * dbu, min(b.bottom for b in dev) * dbu
    ax1, ay1 = max(b.right for b in dev) * dbu, max(b.top for b in dev) * dbu
    pc = R._pcell_region(ly, top, R.ROUTING['Metal1'])
    straps, bus_y, m3s, m3r = {}, {}, {}, {}
    bus_x = None
    for net in ('S', 'D'):
        n = nets[net]
        m1 = l2n.shapes_of_net(n, lay['Metal1'], True).merged()
        st = []
        widths = set()
        for p in m1.each():
            b = p.bbox()
            if b.bottom * dbu < ay0 - 1e-9 or b.top * dbu > ay1 + 1e-9 or b.height() * dbu < 3.0:
                continue
            pcb = (db.Region(p) & pc).bbox()
            st.append(((b.left + b.right) / 2 * dbu, pcb.width() * dbu, b.bottom * dbu, b.top * dbu)); widths.add(b.width() * dbu)
        straps[net] = sorted(st)
        m2 = l2n.shapes_of_net(n, lay['Metal2'], True).merged()
        bb = [p.bbox() for p in m2.each() if p.bbox().bottom * dbu >= ay0 - 1e-9 and p.bbox().top * dbu <= ay1 + 1e-9]
        b = bb[0]
        bus_y[net] = (b.bottom * dbu, b.top * dbu); bus_x = (b.left * dbu, b.right * dbu)
        # Metal3 comb stripes: x-intervals of own-net Metal3 over the bus
        m3 = l2n.shapes_of_net(n, lay['Metal3'], True).merged()
        # thin band next to the S/D gap (away from the headers, which may overlap a bus): the comb stripes only
        yb = (b.top * dbu - 0.2, b.top * dbu) if net == 'S' else (b.bottom * dbu, b.bottom * dbu + 0.2)
        band = db.Region(db.DBox(bus_x[0], yb[0], bus_x[1], yb[1]).to_itype(dbu))
        m3s[net] = sorted((q.bbox().left * dbu, q.bbox().right * dbu) for q in (m3 & band).each())
        m3r[net] = m3
    bbx = top.dbbox()
    w = sorted({round(e, 4) for e in widths})
    return Family(str(gds), (ax0, ay0, ax1, ay1), straps, bus_x, bus_y, m3s, w[0], (bbx.left, bbx.bottom, bbx.right, bbx.top),
                  m3r, dict(strap_widths=w))


# -------------------------------------------------------------------------------------------------------------- generation
def _cut(x0, y0, dbu):
    X, Y = int(round(x0 / dbu)), int(round(y0 / dbu)); s = int(round(VIA / dbu))
    return db.Box(X, Y, X + s, Y + s)


def _via_column(xc, ya, yb):
    n = int((yb - ya - 2 * ENC + V1SP) / (VIA + V1SP) + 1e-9)
    if n < 1:
        return []
    h = n * VIA + (n - 1) * V1SP
    yy = snap((ya + yb - h) / 2)
    return [(snap(xc - VIA / 2), snap(yy + k * (VIA + V1SP))) for k in range(n)]


def _via_lattice(xc, ya, yb, y_phase):
    """Via1 cuts on the reference column lattice (y = y_phase + k * pitch) that fit in [ya, yb] with end-cap ENC: keeps the
    reference via/contact overlap pattern (the production mesher's terminal-footprint conformity accepts that pattern)."""
    if y_phase is None:
        return []
    pitch = VIA + V1SP
    k0 = math.ceil((ya + ENC - y_phase) / pitch - 1e-9); k1 = math.floor((yb - ENC - VIA - y_phase) / pitch + 1e-9)
    return [(snap(xc - VIA / 2), snap(y_phase + k * pitch)) for k in range(k0, k1 + 1)]


def _via_array(x0, y0, x1, y1):
    nx = int((x1 - x0 - 2 * ENC + V2SP) / (VIA + V2SP) + 1e-9); ny = int((y1 - y0 - 2 * ENC + V2SP) / (VIA + V2SP) + 1e-9)
    if nx < 1 or ny < 1:
        return []
    wx, wy = nx * VIA + (nx - 1) * V2SP, ny * VIA + (ny - 1) * V2SP
    xs, ys = snap((x0 + x1 - wx) / 2), snap((y0 + y1 - wy) / 2)
    return [[(snap(xs + i * (VIA + V2SP)), snap(ys + j * (VIA + V2SP))) for i in range(nx)] for j in range(ny)]   # rows, bottom to top


def _ibox(dbu, x0, y0, x1, y1):
    return db.Box(*(int(round(v / dbu)) for v in (x0, y0, x1, y1)))


def bus_regions(fam, dbu, split=None, extend=None):
    """Metal2 buses as regions. split: list of (x0, x1, y_top_S) covering bus_x; the D bus is the corridor minus the S bus
    grown by the S/D gap (square Minkowski sum), so lateral steps keep the gap too. extend: dict(S=down_um, D=up_um)."""
    x0, x1 = fam.bus_x
    ys0, ys1 = fam.bus_y['S']; yd0, yd1 = fam.bus_y['D']
    ext = extend or {}
    segs = split or [(x0, x1, ys1)]
    S = db.Region()
    for a, b, y in segs:
        S.insert(_ibox(dbu, a, ys0 - ext.get('S', 0.0), b, y))
    S.merge()
    g = int(round(GAP2 / dbu))
    corridor = db.Region(_ibox(dbu, x0, ys0 - ext.get('S', 0.0), x1, yd1 + ext.get('D', 0.0)))
    D = (corridor - S.minkowski_sum(db.Box(-g, -g, g, g))).merged()
    return dict(S=S, D=D)


def restore_area(reg, target_dbu2, edge_y, x0, x1, direction, grid):
    """Add (or remove) a full-length strip plus one partial strip one grid high at the outer edge so that the region area
    equals target exactly (all coordinates on the grid). direction -1: grow downwards (S), +1: upwards (D)."""
    R = int(target_dbu2 - reg.area())
    if R == 0:
        return reg, 0
    Lx = x1 - x0
    sgn = 1 if R > 0 else -1; A = abs(R)
    h = (A // Lx) // grid * grid
    rem = A - h * Lx
    w = rem // grid
    w = (w // grid) * grid if rem % (grid * grid) == 0 else None
    if w is None or w > Lx:
        return reg, R
    boxes = db.Region()
    if direction < 0:      # outer edge at the bottom; adding goes below, removing cuts from the bottom
        e = edge_y
        if sgn > 0:
            boxes.insert(db.Box(x0, e - h, x1, e)) if h else None
            boxes.insert(db.Box(x0, e - h - grid, x0 + w, e - h)) if w else None
        else:
            boxes.insert(db.Box(x0, e, x1, e + h)) if h else None
            boxes.insert(db.Box(x0, e + h, x0 + w, e + h + grid)) if w else None
    else:
        e = edge_y
        if sgn > 0:
            boxes.insert(db.Box(x0, e, x1, e + h)) if h else None
            boxes.insert(db.Box(x0, e + h, x0 + w, e + h + grid)) if w else None
        else:
            boxes.insert(db.Box(x0, e - h, x1, e)) if h else None
            boxes.insert(db.Box(x0, e - h - grid, x0 + w, e - h)) if w else None
    out = (reg + boxes).merged() if sgn > 0 else (reg - boxes).merged()
    return out, int(target_dbu2 - out.area())


def _covered_intervals(reg, x0, x1, y0, y1):
    """y-intervals of [y0, y1] where the region covers the full x-range [x0, x1] (DBU)."""
    holes = (db.Region(db.Box(x0, y0, x1, y1)) - reg).merged()
    cuts = sorted((p.bbox().bottom, p.bbox().top) for p in holes.each())
    out, y = [], y0
    for a, b in cuts:
        if a > y:
            out.append((y, a))
        y = max(y, b)
    if y < y1:
        out.append((y, y1))
    return out


def _enclosed(cut, reg, c, c1, dbu):
    """Rule-level enclosure: c on all sides and the end-cap c1 on two opposite sides (either direction)."""
    c, c1 = int(round(c / dbu)), int(round(c1 / dbu))
    ok = lambda dx, dy: (db.Region(cut.enlarged(dx, dy)) - reg).is_empty()
    return ok(c, c) and (ok(c1, c) or ok(c, c1))


def build(fam, spec, out_gds):
    """Write the proposal layout (copy of the reference with the discretionary S/D routing regenerated). Legal Via1 sites:
    centred columns in every y-interval where Metal2 of the net covers the strap column with enclosure ENC; legal Via2 sites:
    the centred lattice per Metal3 stripe, keeping cuts enclosed by ENC in both own-net Metal2 and own-net Metal3."""
    ly = db.Layout(); ly.read(fam.gds); top = ly.top_cell(); dbu = ly.dbu
    li = {k: ly.layer(*v) for k, v in L.items()}
    act = fam.active
    inside = lambda b: b.left * dbu >= fam.bus_x[0] - 1e-9 and b.right * dbu <= fam.bus_x[1] + 1e-9
    for k in ('M1', 'V1', 'M2'):
        for s in list(top.shapes(li[k]).each()):
            b = s.bbox()
            if inside(b) and b.bottom * dbu >= act[1] - 1e-9 and b.top * dbu <= act[3] + 1e-9:
                top.shapes(li[k]).erase(s)
    top.shapes(li['V2']).clear()
    gr = int(round(GRID / dbu)); s = int(round(VIA / dbu))
    buses = bus_regions(fam, dbu, spec.get('split'), spec.get('extend'))
    area_residual = {}
    if spec.get('restore_area'):
        X0, X1 = int(round(fam.bus_x[0] / dbu)), int(round(fam.bus_x[1] / dbu))
        ref = bus_regions(fam, dbu)
        for net, dirn in (('S', -1), ('D', +1)):
            edge = buses[net].bbox().bottom if dirn < 0 else buses[net].bbox().top
            buses[net], area_residual[net] = restore_area(buses[net], ref[net].area(), edge, X0, X1, dirn, gr)
    for net in ('S', 'D'):
        top.shapes(li['M2']).insert(buses[net])
    widths = spec.get('metal1_width', {})
    sites = dict(Via1={}, Via2={})
    # reference Via1 column phase per net (first cut of the centred reference column; same for every strap of a net)
    phase = {}
    for net in ('S', 'D'):
        xc, _, y0, y1 = fam.straps[net][0]
        col = _via_column(xc, max(fam.bus_y[net][0], y0), min(fam.bus_y[net][1], y1))
        phase[net] = col[0][1] if col else None
    for net in ('S', 'D'):
        for k, (xc, pw, y0, y1) in enumerate(fam.straps[net]):
            wn = widths.get(net, fam.strap_width)
            w = wn.get(k, fam.strap_width) if isinstance(wn, dict) else wn
            if w > pw + 1e-9:
                top.shapes(li['M1']).insert(_ibox(dbu, snap(xc - w / 2), y0, snap(xc - w / 2) + snap(w), y1))
            cx0 = int(round(snap(xc - VIA / 2) / dbu)); ce = int(round(RU['Mn_c'] / dbu))   # x: Mn.c; y: end-cap via ENC
            iv = _covered_intervals(buses[net], cx0 - ce, cx0 + s + ce, int(round(y0 / dbu)), int(round(y1 / dbu)))
            if spec.get('via1_lattice'):
                sites['Via1'][(net, k)] = [c for a, b in iv for c in _via_lattice(xc, a * dbu, b * dbu, phase[net])]
            else:
                sites['Via1'][(net, k)] = [c for a, b in iv for c in _via_column(xc, a * dbu, b * dbu)]
        m3 = fam.m3_reg[net]
        for j, (xa, xb) in enumerate(fam.m3_stripes[net]):
            X0, X1 = int(round(xa / dbu)), int(round(xb / dbu)); bb = buses[net].bbox()
            rows = []
            for ya, yb in _covered_intervals(buses[net] & m3, X0, X1, bb.bottom, bb.top):
                for row in _via_array(xa, ya * dbu, xb, yb * dbu):
                    keep = [c for c in row if _enclosed(_cut(*c, dbu), buses[net], RU['Vn_c'], RU['Vn_c1'], dbu)
                            and _enclosed(_cut(*c, dbu), m3, RU['Mn_c'], 0.05, dbu)]
                    if keep:
                        rows.append(keep)
            sites['Via2'][(net, j)] = rows
    # count trimming (Contract A): least valuable cut first under the frozen equal-current model = most populated group
    targets = spec.get('counts', {})
    trimmed = dict(Via1={}, Via2={})
    for net in ('S', 'D'):
        t1 = targets.get(net, {}).get('Via1')
        g1 = {k: list(v) for (n, k), v in sites['Via1'].items() if n == net}
        while t1 is not None and sum(map(len, g1.values())) > t1:
            k = max(g1, key=lambda q: (len(g1[q]), -q)); c = g1[k]
            c.pop(0 if len(c) % 2 else -1)                                 # alternate ends: keeps the column centred
        for k, c in g1.items():
            trimmed['Via1'][(net, k)] = c
        t2 = targets.get(net, {}).get('Via2')
        g2 = {k: [list(r) for r in v] for (n, k), v in sites['Via2'].items() if n == net}
        yc = 0.5 * (fam.bus_y[net][0] + fam.bus_y[net][1])
        while t2 is not None and sum(len(r) for v in g2.values() for r in v) > t2:
            k = max(g2, key=lambda q: (sum(map(len, g2[q])), -q)); rows = g2[k]
            r = max((r for r in rows if r), key=lambda r: abs(r[0][1] + VIA / 2 - yc)); r.pop()
        for k, v in g2.items():
            trimmed['Via2'][(net, k)] = [r for r in v if r]
    for (net, k), cuts in trimmed['Via1'].items():
        for c in cuts:
            top.shapes(li['V1']).insert(_cut(*c, dbu))
    for (net, k), rows in trimmed['Via2'].items():
        for r in rows:
            for c in r:
                top.shapes(li['V2']).insert(_cut(*c, dbu))
    opts = db.SaveLayoutOptions(); opts.gds2_write_timestamps = False
    ly.write(str(out_gds), opts)
    cnt = lambda k, v: len(v) if k == 'Via1' else sum(map(len, v))
    return dict(sites={k: {f'{n}:{i}': cnt(k, v) for (n, i), v in d.items()} for k, d in sites.items()},
                placed={k: {f'{n}:{i}': cnt(k, v) for (n, i), v in d.items()} for k, d in trimmed.items()},
                buses=buses, dbu=dbu, area_residual_dbu2=area_residual)


# ------------------------------------------------------------------------------------------------- frozen 1-D prediction
def lateral_current(fam, net, x, I):
    """1-D frozen-current model of the bus current at segment midpoints of the grid x (A, signed, +x)."""
    sx = np.array([s[0] for s in fam.straps[net]]); ns = len(sx)
    stripes = fam.m3_stripes[net]
    ext = np.zeros(len(x) - 1)
    for xa, xb in stripes:
        ext += np.clip(np.minimum(x[1:], xb) - np.maximum(x[:-1], xa), 0, None) / (xb - xa) / len(stripes)
    inj = np.array([np.sum((sx >= a) & (sx < b)) for a, b in zip(x[:-1], x[1:])]) / ns
    return I * np.cumsum(inj - ext)


def heights(reg, dbu, mids):
    out = np.empty(len(mids))
    for i, m in enumerate(mids):
        X = int(round(m / dbu))
        out[i] = (reg & db.Region(db.Box(X - 1, -10 ** 9, X + 1, 10 ** 9))).area() / 2 * dbu
    return out


def predict(fam, gen, spec, recorded, ref_gen, n_seg=400):
    """Frozen-current 1-D estimate of the change of P_M1 + P_M2 + P_vias against the reference construction.
    Model: equal current per strap of a net, equal current per Metal3 stripe of a net, lateral bus current from strap
    injections to stripe extractions (uniform over the stripe width), cut resistance 9 ohm. Returned with its assumptions."""
    I = recorded['I_D_a']
    out = {}
    x = np.linspace(fam.bus_x[0], fam.bus_x[1], n_seg + 1); mids = 0.5 * (x[1:] + x[:-1]); dx = np.diff(x)
    for net in ('S', 'D'):
        ns = len(fam.straps[net]); nst = len(fam.m3_stripes[net])
        Ilat = lateral_current(fam, net, x, I)
        h_ref = heights(ref_gen['buses'][net], ref_gen['dbu'], mids); h_new = heights(gen['buses'][net], gen['dbu'], mids)
        P2_ref = RS['Metal2'] * np.sum(dx * Ilat ** 2 / h_ref); P2_new = RS['Metal2'] * np.sum(dx * Ilat ** 2 / np.maximum(h_new, 1e-300))
        cnt = lambda g, k: np.array([v for q, v in g['placed'][k].items() if q.startswith(net)], float)
        vp = lambda n, i: float(np.sum(R_CUT * i ** 2 / np.maximum(n, 1e-300)))
        dV1 = vp(cnt(gen, 'Via1'), I / ns) - vp(cnt(ref_gen, 'Via1'), I / ns)
        dV2 = vp(cnt(gen, 'Via2'), I / nst) - vp(cnt(ref_gen, 'Via2'), I / nst)
        w_ref = fam.strap_width
        wn = spec.get('metal1_width', {}).get(net, w_ref)
        wn = np.array([wn.get(k, w_ref) for k in range(ns)]) if isinstance(wn, dict) else np.full(ns, wn)
        P1_ref_net = recorded['P_metal_by_layer_w']['8/0'] * ns / (len(fam.straps['S']) + len(fam.straps['D']))
        dM1 = P1_ref_net * (float(np.mean(w_ref / wn)) - 1.0)
        out[net] = dict(dP_M2_w=P2_new - P2_ref, dP_Via1_w=dV1, dP_Via2_w=dV2, dP_M1_w=dM1, model_P_M2_ref_w=P2_ref)
    tot = sum(v[k] for v in out.values() for k in ('dP_M2_w', 'dP_Via1_w', 'dP_Via2_w', 'dP_M1_w'))
    model_m2 = sum(v['model_P_M2_ref_w'] for v in out.values())
    return dict(label='FROZEN_CURRENT_1D_MODEL', by_net=out, dR_predicted_ohm=tot / I ** 2,
                model_check=dict(model_P_M2_ref_w=model_m2, recorded_P_M2_w=recorded['P_metal_by_layer_w']['10/0'],
                                 ratio=model_m2 / recorded['P_metal_by_layer_w']['10/0']),
                assumptions=['currents frozen at the reference operating point (no redistribution)', 'equal current per strap and per Metal3 stripe of a net',
                             'lateral 1-D bus flow; vertical spreading and 2-D crowding ignored', 'equal sharing within each via group (exact bound s.WP2)',
                             'Metal1 loss split equally over straps and scaled by w_ref/w'])


def stripe_plateaus(fam):
    """Metal3 stripes of both nets in x order -> list of (x0, x1, net)."""
    return sorted([(a, b, 'S') for a, b in fam.m3_stripes['S']] + [(a, b, 'D') for a, b in fam.m3_stripes['D']])


def split_spec(fam, tops):
    """One S-bus top per stripe plateau -> split list. The D bus is the corridor minus S grown by the gap, so each step
    bites GAP2 into the D bus on the side where S is lower: the step is placed so that the bite stays outside D stripes."""
    iv = stripe_plateaus(fam)
    xs = [fam.bus_x[0]]
    for k in range(len(iv) - 1):
        a1, b0 = iv[k][1], iv[k + 1][0]
        mid = 0.5 * (a1 + b0)
        if tops[k] > tops[k + 1] and iv[k + 1][2] == 'D':
            xt = max(a1, b0 - GAP2) if b0 - a1 >= GAP2 else mid
        elif tops[k] < tops[k + 1] and iv[k][2] == 'D':
            xt = min(b0, a1 + GAP2) if b0 - a1 >= GAP2 else mid
        else:
            xt = mid
        xs.append(snap(xt))
    xs.append(fam.bus_x[1])
    return [(a, b, snap(t)) for a, b, t in zip(xs[:-1], xs[1:], tops)]


def via1_column_height(n):
    """Metal2 height a strap needs to hold a centred column of n Via1 cuts (spacing V1.b, end-cap ENC)."""
    return n * VIA + (n - 1) * V1SP + 2 * ENC


def via2_rows_height(n):
    return n * VIA + (n - 1) * V2SP + 2 * ENC


def capacity_h_min(fam):
    """Per-plateau minimum bus heights that keep the reference Via1 column of every strap and the reference Via2 rows of
    every Metal3 stripe (frozen site capacity; the exact Contract A cut counts then stay representable)."""
    out = {}
    for net in ('S', 'D'):
        y0, y1 = fam.bus_y[net]
        n1 = max(len(_via_column(xc, max(y0, a), min(y1, b))) for xc, _, a, b in fam.straps[net])
        h1 = via1_column_height(n1)
        n2 = max(len(_via_array(xa, y0, xb, y1)) for xa, xb in fam.m3_stripes[net])
        h2 = via2_rows_height(n2)
        out[net] = np.array([max(h1, h2) if n == net else h1 for _, _, n in stripe_plateaus(fam)])
        out[net + '_counts'] = dict(via1_per_strap=n1, via2_rows_per_stripe=n2, h_via1=h1, h_via2=h2)
    return out


def split_from_allocation(fam, recorded, h_min=0.6, n_sub=40):
    """S/D boundary from allocation.split_allocation on plateaus between Metal3 stripe midpoints (frozen 1-D currents).
    Returns (split list, allocation record)."""
    I = recorded['I_D_a']
    iv = sorted(fam.m3_stripes['S'] + fam.m3_stripes['D'])
    cuts = [fam.bus_x[0]] + [snap(0.5 * (iv[k][1] + iv[k + 1][0])) for k in range(len(iv) - 1)] + [fam.bus_x[1]]
    ys0, ys1 = fam.bus_y['S']; yd0, yd1 = fam.bus_y['D']
    H = (yd1 - ys0) - GAP2
    Ls, IS, ID = [], [], []
    for a, b in zip(cuts[:-1], cuts[1:]):
        x = np.linspace(a, b, n_sub + 1)
        # rms of the lateral current over the plateau, from a fine grid over the whole bus
        xf = np.linspace(fam.bus_x[0], fam.bus_x[1], 4001); mf = 0.5 * (xf[1:] + xf[:-1])
        sel = (mf >= a) & (mf < b)
        IS.append(np.sqrt(np.mean(lateral_current(fam, 'S', xf, I)[sel] ** 2)))
        ID.append(np.sqrt(np.mean(lateral_current(fam, 'D', xf, I)[sel] ** 2)))
        Ls.append(b - a)
    Ls, IS, ID = map(np.array, (Ls, IS, ID))
    area_S = float(np.sum(Ls)) * (ys1 - ys0)
    hm = h_min if isinstance(h_min, dict) else dict(S=h_min, D=h_min)
    hm = {k: v for k, v in hm.items() if k in ('S', 'D')}
    r = A.split_allocation(IS, ID, Ls, H, area_S, RS['Metal2'], hm['S'], hm['D'])
    if r['status'] != 'OK':
        return None, dict(status=r['status'], reason=r.get('reason'), h_min=hm)
    split = split_spec(fam, [ys0 + h for h in r['h_S']])
    return split, dict(status='OK', h_min=hm, plateaus=[(a, b) for a, b in zip(cuts[:-1], cuts[1:])], I_S_rms=IS, I_D_rms=ID, h_S=r['h_S'], h_D=r['h_D'],
                       P_model_w=r['P'], P_model_uniform_w=RS['Metal2'] * float(np.sum(Ls * (IS ** 2 / (ys1 - ys0) + ID ** 2 / (yd1 - yd0)))))


# ------------------------------------------------------------------------------------------------------------- evaluation
def evaluate(ref_gds, spec, out_gds, recorded, contract='A'):
    fam = recognise(ref_gds)
    ref_tmp = Path(out_gds).with_name(Path(out_gds).stem + '_refconstruction.gds')
    ref_gen = build(fam, {}, ref_tmp)
    gen = build(fam, spec, out_gds)
    ref_res, res = R.resource_table(ref_gds), R.resource_table(out_gds)
    recon = R.resource_table(ref_tmp)
    reasons = []
    rules = check_rules(out_gds)
    viol = {k: v for k, v in rules.items() if v}
    if viol:
        reasons.append(f'rule violations {viol}')
    if res['frozen_device_identity'] != ref_res['frozen_device_identity']:
        reasons.append('frozen device identity changed')
    if res['bbox_um'] != ref_res['bbox_um']:
        reasons.append('envelope changed')
    if set(res['nets']) != {'S', 'D', 'G', 'B'}:
        reasons.append(f"net set changed (short or open): {sorted(res['nets'])}")
    empty = [k for k, v in gen['placed']['Via1'].items() if v == 0]
    if empty:
        reasons.append(f'straps without Via1 (connectivity / required transfer path): {empty}')
    empty2 = [k for k, v in gen['placed']['Via2'].items() if v == 0]
    if empty2:
        reasons.append(f'Metal3 stripes without Via2: {empty2}')
    if any(gen['area_residual_dbu2'].values()):
        reasons.append(f"Metal2 area not restorable exactly on the grid: {gen['area_residual_dbu2']}")
    delta = R.compare(ref_res, res)['nets']
    if contract == 'A':
        bad = {n: {k: v for k, v in d.items() if v} for n, d in delta.items() if any(d.values())}
        if bad:
            reasons.append(f'Contract A resource mismatch (DBU^2 / cuts): {bad}')
    for net, t in spec.get('counts', {}).items():
        for k, n in t.items():
            got = res['nets'].get(net, {}).get(k, {}).get('cuts')
            if got != n:
                reasons.append(f'{net} {k}: {got} cuts, target {n} (not enough legal sites or net lost)')
    try:
        pred = predict(fam, gen, spec, recorded, ref_gen)
    except (ZeroDivisionError, ValueError, FloatingPointError, KeyError) as e:
        pred = dict(label='FROZEN_CURRENT_1D_MODEL', dR_predicted_ohm=float('nan'), error=repr(e))
    reconstruction_equal = R.compare(ref_res, recon)['nets']
    ref_tmp.unlink()
    return dict(spec=_jsonable(spec), contract=contract, gds=str(out_gds), gds_sha256=R.sha256(out_gds),
                status='LEGAL' if not reasons else 'REJECTED', reasons=reasons, rules=rules,
                resources=dict(delta_vs_reference=delta, nets={n: {k: (v.get('area_um2', v.get('cuts'))) for k, v in d.items()} for n, d in res['nets'].items()}),
                frozen_device_identity_equal=res['frozen_device_identity'] == ref_res['frozen_device_identity'],
                generator_reproduces_reference_resources=not any(any(d.values()) for d in reconstruction_equal.values()),
                via_sites=gen['sites'], via_groups=gen['placed'], prediction=pred)


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, np.generic):
        return o.item()
    return o


def landing_bridges(gds, cut=(19, 0), contact=(6, 0)):
    """Pre-mesh representability diagnostic (SA-013 s.5; detection only, never moves a via).

    The production network contracts a via landing and every finger contact-group patch (Cont footprint on Metal1) it
    touches into ONE ideal node (closed membership: overlap or a zero-width shared edge). A cut touching two or more
    Cont footprints therefore merges distinct PSP width-segment pins and the terminal-footprint conformity gate rejects
    the layout (FOOTPRINT_MISMATCH). Returns the offending cuts: [dict(cut_um, contacts_um, relation)]."""
    import klayout.db as kdb
    ly = kdb.Layout(); ly.read(str(gds)); top = ly.top_cell()
    cuts = kdb.Region(top.begin_shapes_rec(ly.layer(*cut))).merged()
    cons = [p.bbox() for p in kdb.Region(top.begin_shapes_rec(ly.layer(*contact))).merged().each()]
    tree = sorted(cons, key=lambda b: b.left)
    lefts = [b.left for b in tree]
    import bisect
    um = lambda b: [round(b.left * ly.dbu, 4), round(b.bottom * ly.dbu, 4), round(b.right * ly.dbu, 4), round(b.top * ly.dbu, 4)]
    out = []
    for p in cuts.each():
        b = p.bbox()
        hits = []
        for c in tree[:bisect.bisect_right(lefts, b.right)]:
            if c.right < b.left or c.top < b.bottom or c.bottom > b.top:
                continue
            ov = min(b.top, c.top) - max(b.bottom, c.bottom), min(b.right, c.right) - max(b.left, c.left)
            hits.append((c, 'abutting' if min(ov) == 0 else 'overlapping'))
        if len(hits) >= 2:
            out.append(dict(cut_um=um(b), contacts_um=[um(c) for c, _ in hits], relation=[r for _, r in hits]))
    return out
