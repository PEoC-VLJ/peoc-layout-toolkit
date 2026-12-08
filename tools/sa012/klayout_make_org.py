# KLayout batch script (run through tools/sa003/pcell_runtime.py) -- SA-012 finger-organisation generator.
#
# Copy of tools/sa005/klayout_make_array.py (SA-005 recipe, unchanged routing rules) with three added parameters:
#   -rd w_unit=50 -rd ng=10   official `nmos` PCell per unit cell (W_f = w_unit / ng)
#   -rd v2rows=5              optional cap on Via2 rows per Metal3 x Metal2 crossing (resource-matched variant)
#   -rd wa=31                 fixed array / routing width WA (um). Unit cells are placed at x_c = snap(c (WA - a) / (cols - 1)),
#                             a = PCell active width (one column: centred). Without `wa` the SA-005 pitch 6.4 um is used.
# With w_unit=50, ng=10, cols=5 (and with or without wa=31) the output is byte-identical to PS_NG50 (checked by
# tools/sa012/generate.py). Everything below this header is the SA-005 recipe; the SA-005 header comment follows.
#
#
# Builds an array power-switch test cell from UNMODIFIED official SG13G2 PCells:
#   unit cell  = one `nmos` PCell, w = 50 um, l = 0.13 um, ng = 10 (10 physical fingers, 5 um each;
#                shared diffusions inside the PCell, separate active regions between unit cells)
#   array      = cols x rows unit cells (pitch 6.4 um x 8.0 um); NGxx = 10 * cols * rows fingers
#   per row    = one official `ptap1` substrate tie strip below the row
#
#   -rd out=...gds -rd cdl=...cdl -rd cell=NAME -rd cols=5 -rd rows=4
#   -rd header_um=5 -rd profile=uniform|taper -rd hmin_um=1 -rd pad_um=10
#
# Routing (all Manhattan, 5 nm grid; DRC values from sg13g2_tech_mod.json):
#   Metal1  PCell S/D stripes widened to 0.25 um; Via1 column on every stripe (S stripes into the
#           lower M2 bus, D stripes into the upper M2 bus), as in the SA-003 NG10 cell.
#   Metal2  per row: source bus (lower half of the active area) and drain bus (upper half),
#           continuous over the row.
#   Via2    explicit arrays (0.19 um cuts, 0.29 um space) where a Metal3 stripe crosses a Metal2
#           bus of its own terminal.
#   Metal3  interdigitated comb: 2*cols vertical stripes (S, D, S, D, ...); S stripes end on a
#           source header below the array, D stripes on a drain header above it.
#           Header profile 'uniform' (height header_um) or 'taper' (staircase of the linear
#           taper h(x) = hmin + (hmax - hmin) * s/L towards the pad, hmax = 2*header_um - hmin;
#           midpoint values per step -> identical Metal3 area, verified and printed).
#   Pads    fixed pad_um x pad_um: D (Metal3, top right), S (Metal3, bottom left),
#           G (Metal2, top left), B (Metal2, bottom right). Probe markers 9000..9003/0 are
#           (pad_um - 2) squares centred in the pads. LVS labels D/S on 30/25, G on 10/25,
#           sub! on 8/25.
#   Gate    per unit: GatPoly bar + Contacts; per row: one Metal1 gate strap; Metal1 gate spine
#           on the left joining all rows; Via1 + Metal2 to the G pad.
#   Body    per row: ptap1 Metal1 extended to a Metal1 body spine on the right; Via1 + Metal2 to
#           the B pad.
import os, sys
os.environ.pop('PYTHONHOME', None)
for s in os.environ['PEOC_PYCELL'].split(os.pathsep):
    sys.path.insert(0, s)
import pya
import sg13g2_pycell_lib

g = globals()
OUT = g['out']; CDL = g.get('cdl'); CELL = g.get('cell', 'PS_ARRAY')
NC = int(g.get('cols', '1')); NR = int(g.get('rows', '1'))
HU = float(g.get('header_um', '5')); PROFILE = g.get('profile', 'uniform'); HMIN = float(g.get('hmin_um', '1'))
PAD = float(g.get('pad_um', '10'))
W_UNIT, L, NG = float(g.get('w_unit', '50')), 0.13, int(g.get('ng', '10'))
V2ROWS = int(g.get('v2rows', '0'))   # 0 = SA-005 rule (as many rows as fit)
XP, YP = 6.4, 8.0
TECH = sg13g2_pycell_lib.SG13_Tech.TECH_NAME

ly = pya.Layout(); ly.dbu = 0.001; ly.technology_name = TECH
top = ly.create_cell(CELL)
L_ = lambda l, d=0: ly.layer(l, d)
POLY, CONT, M1, V1, M2, V2, M3 = L_(5), L_(6), L_(8), L_(19), L_(10), L_(29), L_(30)
M1T, M2T, M3T = L_(8, 25), L_(10, 25), L_(30, 25)
MK = {k: L_(9000 + i) for i, k in enumerate('DSGB')}
snap = lambda x: round(x / 0.005) * 0.005
area = {'M3': 0.0}


def box(layer, x0, y0, x1, y1):
    b = pya.DBox(snap(x0), snap(y0), snap(x1), snap(y1))
    top.shapes(layer).insert(b)
    return b


fmt = lambda v: f'{v:g}u'
nm = ly.create_cell('nmos', 'SG13_dev', {'w': fmt(W_UNIT), 'l': fmt(L), 'ng': str(NG)})
if nm is None or nm.bbox().empty():
    raise RuntimeError('nmos PCell produced no geometry')
reg = lambda c, lay: pya.Region(c.begin_shapes_rec(lay))
stripes = sorted((p.bbox().to_dtype(ly.dbu) for p in reg(nm, M1).merged().each()), key=lambda b: b.left)
gates = sorted((p.bbox().to_dtype(ly.dbu) for p in reg(nm, POLY).merged().each()), key=lambda b: b.left)
act = reg(nm, L_(1)).bbox().to_dtype(ly.dbu)
if len(stripes) != NG + 1 or len(gates) != NG or abs(act.left) > 1e-9 or abs(act.bottom) > 1e-9:
    raise RuntimeError(f'unexpected PCell structure: {len(stripes)} stripes, {len(gates)} gates, active {act}')
y0, y1 = act.bottom, act.top
GAP2 = 0.30
s_bus = (y0, (y0 + y1) / 2 - GAP2 / 2)
d_bus = ((y0 + y1) / 2 + GAP2 / 2, y1)
VIA, VSP, VSP_ARR, ENC = 0.19, 0.22, 0.29, 0.06
WA = snap(float(g['wa'])) if g.get('wa') else (NC - 1) * XP + act.width()
if NC == 1:
    XS = [snap((WA - act.width()) / 2)]
else:
    XS = [snap(c * (WA - act.width()) / (NC - 1)) for c in range(NC)]
if g.get('wa') and (XS[-1] + act.width() > WA + 1e-9 or any(b - a < act.width() + 1.0 - 1e-9 for a, b in zip(XS, XS[1:]))):
    raise RuntimeError(f'organisation does not fit WA = {WA} um with >= 1 um between unit cells (active width {act.width()} um)')


def via_column(xc, ya, yb):
    n = int((yb - ya - 2 * ENC + VSP) / (VIA + VSP))
    h = n * VIA + (n - 1) * VSP
    yy = (ya + yb - h) / 2
    for k in range(n):
        yv = yy + k * (VIA + VSP)
        box(V1, xc - VIA / 2, yv, xc + VIA / 2, yv + VIA)
    return n


def via_array(layer, x0, y0_, x1, y1_):
    nx = int((x1 - x0 - 2 * ENC + VSP_ARR) / (VIA + VSP_ARR)); ny = int((y1_ - y0_ - 2 * ENC + VSP_ARR) / (VIA + VSP_ARR))
    if V2ROWS and layer == V2:
        ny = min(ny, V2ROWS)      # SA-012 resource-matched variant: at most V2ROWS Via2 rows per crossing (centred)
    if nx < 1 or ny < 1:
        raise RuntimeError('crossing too small for a Via2 array')
    wx, wy = nx * VIA + (nx - 1) * VSP_ARR, ny * VIA + (ny - 1) * VSP_ARR
    xs, ys = snap((x0 + x1 - wx) / 2), snap((y0_ + y1_ - wy) / 2)
    for i in range(nx):
        for j in range(ny):
            box(layer, xs + i * (VIA + VSP_ARR), ys + j * (VIA + VSP_ARR), xs + i * (VIA + VSP_ARR) + VIA, ys + j * (VIA + VSP_ARR) + VIA)
    return nx * ny


counts = dict(via1_S=0, via1_D=0, via2_S=0, via2_D=0, gate_contacts=0)
pt = None
for r in range(NR):
    oy = r * YP
    for c in range(NC):
        ox = XS[c]
        top.insert(pya.DCellInstArray(nm.cell_index(), pya.DTrans(ox, oy)))
        for i, s in enumerate(stripes):
            role = 'S' if i % 2 == 0 else 'D'
            xc = ox + s.center().x
            if s.width() < 0.25:
                box(M1, xc - 0.125, oy + s.bottom, xc + 0.125, oy + s.top)
            ya, yb = s_bus if role == 'S' else d_bus
            counts['via1_' + role] += via_column(xc, oy + ya, oy + yb)
        # gate poly bar + contacts (as SA-003)
        gl, gr = ox + gates[0].left, ox + gates[-1].right
        pb0, pb1 = oy + y1 + 0.18, oy + y1 + 0.58
        for gt in gates:
            box(POLY, ox + gt.left, oy + gt.top - 0.005, ox + gt.right, pb0 + 0.005)
        box(POLY, gl, pb0, gr, pb1)
        x = gl + 0.10
        while x + 0.16 <= gr - 0.10 + 1e-9:
            box(CONT, x, pb0 + 0.12, x + 0.16, pb0 + 0.28); counts['gate_contacts'] += 1; x += 0.34
    # Metal2 row buses
    box(M2, XS[0] + stripes[0].center().x - 0.125, oy + s_bus[0], XS[-1] + stripes[-1].center().x + 0.125, oy + s_bus[1])
    box(M2, XS[0] + stripes[0].center().x - 0.125, oy + d_bus[0], XS[-1] + stripes[-1].center().x + 0.125, oy + d_bus[1])
    # gate strap of the row (Metal1), from the gate spine to the last poly bar
    pb0 = oy + y1 + 0.18
    box(M1, -1.0, pb0 + 0.07, XS[-1] + gates[-1].right, pb0 + 0.33)
    # body tie strip of the row
    tap_w = snap(WA - 0.10)
    if pt is None:
        pt = ly.create_cell('ptap1', 'SG13_dev', {'w': fmt(tap_w), 'l': '0.78u'})
        if pt is None or pt.bbox().empty():
            raise RuntimeError('ptap1 PCell produced no geometry')
        ptb = pt.bbox().to_dtype(ly.dbu)
        ptm1_0 = reg(pt, M1).bbox().to_dtype(ly.dbu)
    tx = snap(0.05 - ptb.left); ty = snap(oy + y0 - 1.2 - ptb.top)
    top.insert(pya.DCellInstArray(pt.cell_index(), pya.DTrans(tx, ty)))
    m = ptm1_0.moved(tx, ty)
    box(M1, m.right - 0.10, m.bottom, WA + 1.0, m.top)
    if r == 0:
        tap0 = m
    tapN = m
# gate spine, via, riser and pad (top left)
pbN = (NR - 1) * YP + y1 + 0.18
box(M1, -1.0, y1 + 0.18 + 0.07, -0.5, pbN + 0.83)
yv = pbN + 0.63
box(V1, -0.75 - VIA / 2, yv - VIA / 2, -0.75 + VIA / 2, yv + VIA / 2)
yG = (NR - 1) * YP + 6.5
box(M2, -1.05, min(yv - 0.3, yG), -0.45, max(yv + 0.3, yG + 1.0))   # SA-012 fix: riser covers the gate Via1 also when yv > yG + 1 (tall fingers); identical box for PS_NG*
box(M2, -1.5, yG, -0.45, yG + 1.0)
gpad = box(M2, -1.5 - PAD, yG, -1.5, yG + PAD)
# body spine, via, riser and pad (bottom right)
box(M1, WA + 0.5, tap0.bottom, WA + 1.0, tapN.top)
yb_ = tap0.center().y
box(V1, WA + 0.75 - VIA / 2, yb_ - VIA / 2, WA + 0.75 + VIA / 2, yb_ + VIA / 2)
yBt = snap(tap0.bottom - 1.0)
box(M2, WA + 0.45, yBt - 1.0, WA + 1.05, yb_ + 0.3)
box(M2, WA + 0.45, yBt - 1.0, WA + 1.5, yBt)
bpad = box(M2, WA + 1.5, yBt - PAD, WA + 1.5 + PAD, yBt)
# Metal3 comb
G3 = 0.40
n3 = 2 * NC
w3 = snap((WA - (n3 - 1) * G3) / n3)
y_sh = -3.0                       # top edge of the source header
y_dh = (NR - 1) * YP + 8.0        # bottom edge of the drain header
m3_stripes = []
for k in range(n3):
    xa = snap(k * (w3 + G3)); xb = xa + w3 if k < n3 - 1 else snap(WA)
    role = 'S' if k % 2 == 0 else 'D'
    ya, yb = (y_sh, (NR - 1) * YP + s_bus[1]) if role == 'S' else (d_bus[0], y_dh)
    b = box(M3, xa, ya, xb, yb); area['M3'] += b.area(); m3_stripes.append((role, b))
    for r in range(NR):
        bus = s_bus if role == 'S' else d_bus
        counts['via2_' + role] += via_array(V2, xa, r * YP + bus[0], xb, r * YP + bus[1])


def header(inner_y, sign, pad_at_right):
    """Header between x = 0 and WA; inner edge on inner_y, grows by sign (+1 up, -1 down)."""
    if PROFILE == 'uniform':
        segs = [(0.0, WA, HU)]
    elif PROFILE == 'taper':
        hmax = 2 * HU - HMIN
        nseg = max(4, 2 * NC)
        segs = []
        for j in range(nseg):
            xa, xb = WA * j / nseg, WA * (j + 1) / nseg
            s_mid = ((xa + xb) / 2) if pad_at_right else (WA - (xa + xb) / 2)
            segs.append((xa, xb, HMIN + (hmax - HMIN) * s_mid / WA))
    else:
        raise RuntimeError(f'unknown header profile {PROFILE!r}')
    pts = []
    for xa, xb, h in segs:
        yo = snap(inner_y + sign * h)
        pts += [pya.DPoint(snap(xa), yo), pya.DPoint(snap(xb), yo)]
    poly = pya.DPolygon([pya.DPoint(0, inner_y)] + pts + [pya.DPoint(snap(WA), inner_y)])
    top.shapes(M3).insert(poly)
    return poly


hd = header(y_dh, +1, True)
hs = header(y_sh, -1, False)
area['M3'] += abs(hd.area()) + abs(hs.area())
area['header_D_um2'] = abs(hd.area()); area['header_S_um2'] = abs(hs.area())
dpad = box(M3, WA, y_dh, WA + PAD, y_dh + PAD)
spad = box(M3, -PAD, y_sh - PAD, 0.0, y_sh)
area['M3'] += dpad.area() + spad.area()
for k, pad in (('D', dpad), ('S', spad), ('G', gpad), ('B', bpad)):
    c = pad.center(); hm = (PAD - 2.0) / 2
    box(MK[k], c.x - hm, c.y - hm, c.x + hm, c.y + hm)
top.shapes(M3T).insert(pya.DText('D', pya.DTrans(dpad.center().x, dpad.center().y)))
top.shapes(M3T).insert(pya.DText('S', pya.DTrans(spad.center().x, spad.center().y)))
top.shapes(M2T).insert(pya.DText('G', pya.DTrans(gpad.center().x, gpad.center().y)))
top.shapes(M1T).insert(pya.DText('sub!', pya.DTrans(tap0.center().x, tap0.center().y)))
opts = pya.SaveLayoutOptions(); opts.gds2_write_timestamps = False
ly.write(OUT, opts)
n_unit = NC * NR
if CDL:
    with open(CDL, 'w') as f:
        f.write(f'* Reference netlist for {CELL}: {n_unit} official sg13_lv_nmos PCells w={W_UNIT}u l={L}u ng={NG} '
                f'({n_unit * NG} physical fingers)\n.SUBCKT {CELL} D G S sub!\n')
        for i in range(n_unit):
            f.write(f'MN{i + 1} D G S sub! sg13_lv_nmos w={W_UNIT}u l={L}u ng={NG} m=1\n')
        f.write('.ENDS\n')
flat = lambda lay: pya.Region(top.begin_shapes_rec(lay)).merged()
metal_area = {n: flat(l).area() * ly.dbu ** 2 for n, l in (('Metal1', M1), ('Metal2', M2), ('Metal3', M3))}
print('PEOC_LAYOUT', dict(cell=CELL, unit_x_um=XS, active_unit_w_um=act.width(), active_unit_h_um=act.height(), ng_per_unit=NG, w_unit_um=W_UNIT, cols=NC, rows=NR, units=n_unit, fingers=n_unit * NG, finger_w_um=W_UNIT / NG, l_um=L,
                          total_w_um=n_unit * W_UNIT, profile=PROFILE, header_um=HU, hmin_um=HMIN, pad_um=PAD,
                          m3_stripe_w_um=w3, m3_gap_um=G3, array_w_um=WA, **counts,
                          m3_area_drawn_um2=area['M3'], header_D_um2=area['header_D_um2'], header_S_um2=area['header_S_um2'],
                          metal_area_um2=metal_area, nmos_active_area_um2=reg(nm, L_(1)).merged().area() * ly.dbu ** 2 * n_unit,
                          tap_active_area_um2=flat(L_(1)).area() * ly.dbu ** 2 - reg(nm, L_(1)).merged().area() * ly.dbu ** 2 * n_unit,
                          bbox=str(top.bbox().to_dtype(ly.dbu))))
