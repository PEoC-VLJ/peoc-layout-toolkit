# KLayout batch script (run through tools/sa003/pcell_runtime.py).
# Builds a routed SG13G2 LV NMOS test cell around the UNMODIFIED official `nmos`
# PCell (library SG13_dev) and the official `ptap1` substrate tie PCell.
#
#   -rd out=...gds  -rd cdl=...cdl  -rd w_um=50  -rd l_um=0.13  -rd ng=10
#   -rd cell=NMOS_RON  -rd route_um=8
#
# Added routing (all Metal1/Via1/Metal2, drawn on the 5 nm grid):
#   * Metal1 S/D stripes widened to 0.25 um; Via1 columns on every stripe of the PCell; Metal2 source bus on the
#     lower half of the active area, drain bus on the upper half, each continued to a
#     4 x 4 um Metal2 pad (source left, drain right).
#   * GatPoly bar joining the gate fingers above the active area, Cont + Metal1 strap,
#     Via1 + Metal2 to a gate pad.
#   * ptap1 strip below the device, Metal1 -> Via1 -> Metal2 to a body pad.
#   * Probe markers 9000/0 (D pad), 9001/0 (S pad), 9002/0 (G pad), 9003/0 (B pad);
#     LVS labels D/S/G on Metal2 text (10/25) and sub! on Metal1 text (8/25).
import os, sys
os.environ.pop('PYTHONHOME', None)   # for the PCell callback child python (see pcell_runtime.py)
for s in os.environ['PEOC_PYCELL'].split(os.pathsep):
    sys.path.insert(0, s)
import pya
import sg13g2_pycell_lib

g = globals()
OUT = g['out']; CDL = g.get('cdl'); CELL = g.get('cell', 'NMOS_RON')
W = float(g.get('w_um', '50')); L = float(g.get('l_um', '0.13')); NG = int(g.get('ng', '10'))
ROUTE = float(g.get('route_um', '8'))
TECH = sg13g2_pycell_lib.SG13_Tech.TECH_NAME

ly = pya.Layout(); ly.dbu = 0.001; ly.technology_name = TECH
top = ly.create_cell(CELL)
L_ = lambda l, d=0: ly.layer(l, d)
ACT, POLY, CONT, M1, V1, M2 = L_(1), L_(5), L_(6), L_(8), L_(19), L_(10)
M1T, M2T = L_(8, 25), L_(10, 25)
MK = {k: L_(9000 + i) for i, k in enumerate('DSGB')}


def snap(x):  # 5 nm grid
    return round(x / 0.005) * 0.005


def box(layer, x0, y0, x1, y1):
    top.shapes(layer).insert(pya.DBox(snap(x0), snap(y0), snap(x1), snap(y1)))


fmt = lambda v: f'{v:g}u'
nm = ly.create_cell('nmos', 'SG13_dev', {'w': fmt(W), 'l': fmt(L), 'ng': str(NG)})
if nm is None or nm.bbox().empty():
    raise RuntimeError('nmos PCell produced no geometry')
top.insert(pya.DCellInstArray(nm.cell_index(), pya.DTrans()))
wf = W / NG
reg = lambda c, lay: pya.Region(c.begin_shapes_rec(lay))
stripes = sorted((p.bbox().to_dtype(ly.dbu) for p in reg(nm, M1).merged().each()), key=lambda b: b.left)
gates = sorted((p.bbox().to_dtype(ly.dbu) for p in reg(nm, POLY).merged().each()), key=lambda b: b.left)
act = reg(nm, ACT).bbox().to_dtype(ly.dbu)
if len(stripes) != NG + 1 or len(gates) != NG:
    raise RuntimeError(f'unexpected PCell structure: {len(stripes)} Metal1 stripes, {len(gates)} gates')
y0, y1 = act.bottom, act.top
gap = 0.30
s_bus = (y0, (y0 + y1) / 2 - gap / 2)
d_bus = ((y0 + y1) / 2 + gap / 2, y1)
VIA, VSP = 0.19, 0.22


def via_column(xc, ya, yb):
    n = int((yb - ya - 2 * 0.06 + VSP) / (VIA + VSP))
    if n < 1:
        raise RuntimeError('bus too narrow for Via1')
    h = n * VIA + (n - 1) * VSP
    yy = (ya + yb - h) / 2
    for k in range(n):
        yv = yy + k * (VIA + VSP)
        box(V1, xc - VIA / 2, yv, xc + VIA / 2, yv + VIA)
    return n


nvia = dict(S=0, D=0)
for i, s in enumerate(stripes):
    role = 'S' if i % 2 == 0 else 'D'
    # PCell stripes are Cont-width (M1.c = 0); widen to 0.25 um (routing metal) so a
    # Via1 has the 0.01 um Metal1 enclosure. Neighbour spacing stays >= 0.18 um.
    if s.width() < 0.25:
        xc = s.center().x
        box(M1, xc - 0.125, s.bottom, xc + 0.125, s.top)
    ya, yb = s_bus if role == 'S' else d_bus
    nvia[role] += via_column(s.center().x, ya, yb)
xl, xr = stripes[0].left, stripes[-1].right
PAD = 4.0
# source bus + pad (left), drain bus + pad (right); pads centred on their bus
box(M2, xl - ROUTE, s_bus[0], xr, s_bus[1])
sc = (s_bus[0] + s_bus[1]) / 2
spad = pya.DBox(snap(xl - ROUTE - PAD), snap(sc - PAD / 2), snap(xl - ROUTE), snap(sc + PAD / 2))
box(M2, xl, d_bus[0], xr + ROUTE, d_bus[1])
dc = (d_bus[0] + d_bus[1]) / 2
dpad = pya.DBox(snap(xr + ROUTE), snap(dc - PAD / 2), snap(xr + ROUTE + PAD), snap(dc + PAD / 2))
for pad in (spad, dpad):
    box(M2, pad.left, pad.bottom, pad.right, pad.top)
# gate: poly bar, contacts, Metal1 strap, Via1, Metal2 riser and pad
gl, gr = gates[0].left, gates[-1].right
gx = (gl + gr) / 2
gl, gr = min(gl, gx - 0.45), max(gr, gx + 0.45)   # room for gate contacts when ng is small
pb0, pb1 = y1 + 0.18, y1 + 0.58
for gt in gates:
    box(POLY, gt.left, gt.top - 0.005, gt.right, pb0 + 0.005)
box(POLY, gl, pb0, gr, pb1)
ncont = 0
x = gl + 0.10
while x + 0.16 <= gr - 0.10 + 1e-9:
    box(CONT, x, pb0 + 0.12, x + 0.16, pb0 + 0.28); ncont += 1; x += 0.34
box(M1, gl, pb0 + 0.07, gr, pb0 + 0.33)
gx = (gl + gr) / 2
box(V1, gx - VIA / 2, pb0 + 0.105, gx + VIA / 2, pb0 + 0.295)
box(M2, gx - 0.6, pb0 + 0.055, gx + 0.6, pb0 + 3.0)
gpad = pya.DBox(gx - PAD / 2, pb0 + 3.0, gx + PAD / 2, pb0 + 3.0 + PAD)
box(M2, gpad.left, gpad.bottom, gpad.right, gpad.top)
# body: official ptap1 strip below the device
tap_w = snap(xr - xl)
pt = ly.create_cell('ptap1', 'SG13_dev', {'w': fmt(tap_w), 'l': '0.78u'})
if pt is None or pt.bbox().empty():
    raise RuntimeError('ptap1 PCell produced no geometry')
ptb = pt.bbox().to_dtype(ly.dbu)
ty = snap(y0 - 1.2 - ptb.top)
tx = snap(xl - ptb.left)
top.insert(pya.DCellInstArray(pt.cell_index(), pya.DTrans(tx, ty)))
ptm1 = reg(pt, M1).bbox().to_dtype(ly.dbu).moved(tx, ty)
bx = ptm1.center().x
box(V1, bx - VIA / 2, ptm1.center().y - VIA / 2, bx + VIA / 2, ptm1.center().y + VIA / 2)
box(M2, bx - 0.6, ptm1.center().y - 0.3, bx + 0.6, ptm1.center().y + 0.3)
box(M2, bx - 0.6, ptm1.center().y - 3.0, bx + 0.6, ptm1.center().y)
bpad = pya.DBox(bx - PAD / 2, ptm1.center().y - 3.0 - PAD, bx + PAD / 2, ptm1.center().y - 3.0)
box(M2, bpad.left, bpad.bottom, bpad.right, bpad.top)
# markers (inside pads) and LVS labels
for k, pad in (('D', dpad), ('S', spad), ('G', gpad), ('B', bpad)):
    c = pad.center()
    box(MK[k], c.x - 1.0, c.y - 1.0, c.x + 1.0, c.y + 1.0)
    if k != 'B':
        top.shapes(M2T).insert(pya.DText(k, pya.DTrans(c.x, c.y)))
top.shapes(M1T).insert(pya.DText('sub!', pya.DTrans(ptm1.center().x, ptm1.center().y)))   # on the tap Metal1
if str(g.get('extra_pmos', '0')) == '1':
    # Robustness fixture: an official pmos PCell, unconnected, beside the routed NMOS
    pm = ly.create_cell('pmos', 'SG13_dev', {'w': '1u', 'l': '0.13u', 'ng': '1'})
    top.insert(pya.DCellInstArray(pm.cell_index(), pya.DTrans(snap(xr + ROUTE + PAD + 6.0), snap(y1 + 6.0))))
opts = pya.SaveLayoutOptions(); opts.gds2_write_timestamps = False   # reproducible bytes
ly.write(OUT, opts)
if CDL:
    with open(CDL, 'w') as f:
        f.write(f'* Reference netlist for {CELL}: official sg13_lv_nmos PCell w={W}u l={L}u ng={NG}\n'
                f'.SUBCKT {CELL} D G S sub!\n'
                f'MN1 D G S sub! sg13_lv_nmos w={W}u l={L}u ng={NG} m=1\n'
                f'.ENDS\n')
print('PEOC_LAYOUT', dict(cell=CELL, w_um=W, l_um=L, ng=NG, finger_w_um=wf, stripes=len(stripes), vias_S=nvia['S'], vias_D=nvia['D'],
                          gate_contacts=ncont, bbox=str(top.bbox().to_dtype(ly.dbu))))
