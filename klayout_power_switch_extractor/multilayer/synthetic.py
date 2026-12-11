"""SA-013 WP2/WP3: small synthetic reference networks (directive s.5.2). Each builder returns (net, source, sink, info).
Values are illustrative (ohm, ohm/sq from the SG13G2 target set where a layer is meant), never fitted."""
from __future__ import annotations

import numpy as np

from .sensitivity import Network

RS_M1, RS_M2 = 0.11, 0.088          # canonical profile targets RSMET1, RSMET2 (ohm/sq)
R_VIA = 9.0                          # RVIA1/RVIA2 target (ohm/cut)


def series(values=(1.0, 2.0, 3.0)):
    net = Network(len(values) + 1)
    for k, r in enumerate(values):
        net.add_resistor(k, k + 1, r, name=f'Rs{k}')
    return net, [0], [len(values)], dict(R_exact=sum(values), dR_dr_exact=[1.0] * len(values))


def parallel(values=(2.0, 3.0, 6.0)):
    net = Network(2)
    for k, r in enumerate(values):
        net.add_resistor(0, 1, r, name=f'Rp{k}')
    R = 1.0 / sum(1.0 / r for r in values)
    return net, [0], [1], dict(R_exact=R, dR_dr_exact=[(R / r) ** 2 for r in values])


def bridge(r=(1.0, 2.0, 5.0, 3.0, 4.5)):
    """Wheatstone bridge: 0=source, 3=sink; r = (R01, R02, R12 bridge, R13, R23). Asymmetric unless R01/R02 = R13/R23."""
    net = Network(4)
    for name, (i, j), v in zip(('R01', 'R02', 'R12', 'R13', 'R23'), ((0, 1), (0, 2), (1, 2), (1, 3), (2, 3)), r):
        net.add_resistor(i, j, v, name=name)
    return net, [0], [3], dict(balanced=abs(r[0] / r[1] - r[3] / r[4]) < 1e-15)


def via_ladder(n_vias=6, seg_lower=2.0, seg_upper=2.0, r_via=R_VIA, feed='opposite'):
    """Two parallel strips (lower, upper) as resistor ladders joined by n_vias identical vias. Current enters the lower strip
    at its left end and leaves the upper strip at its right end ('opposite') or left end ('same'): via currents are unequal."""
    n = 2 * n_vias
    net = Network(n)
    lo = list(range(n_vias)); up = list(range(n_vias, n))
    for k in range(n_vias - 1):
        net.add_resistor(lo[k], lo[k + 1], seg_lower, name=f'L{k}', layer='lower')
        net.add_resistor(up[k], up[k + 1], seg_upper, name=f'U{k}', layer='upper')
    for k in range(n_vias):
        net.add_resistor(lo[k], up[k], r_via, name=f'V{k}', kind='via', layer='via')
    sink = [up[-1]] if feed == 'opposite' else [up[0]]
    return net, [lo[0]], sink, dict(n_vias=n_vias)


def rect_mesh(nx, ny, lx, ly, x0=0.0, y0=0.0):
    """Structured P1 triangulation of [x0, x0+lx] x [y0, y0+ly]: (xy, triangles, node grid)."""
    xs = np.linspace(x0, x0 + lx, nx + 1); ys = np.linspace(y0, y0 + ly, ny + 1)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    xy = np.column_stack([X.ravel(), Y.ravel()])
    idx = np.arange((nx + 1) * (ny + 1)).reshape(nx + 1, ny + 1)
    tri = []
    for i in range(nx):
        for j in range(ny):
            a, b, c, d = idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]
            tri += [(a, b, c), (a, c, d)]
    return xy, np.array(tri), idx


def fem_sheet(nx=8, ny=4, lx=4.0, ly=1.0, rs=RS_M1, split=True, per_element=False):
    """Rectangular conducting sheet, electrodes on the left and right edges. R_exact = rs lx / ly.
    split=True: two region groups (left half, right half) with exact dR/dln rho = rs (lx/2) / ly each."""
    xy, tri, idx = rect_mesh(nx, ny, lx, ly)
    net = Network(len(xy))
    if per_element:
        net.add_sheet(xy, tri, np.arange(len(xy)), rs, name='sheet', layer='Metal1', per_element=True)
    elif split:
        cx = xy[tri].mean(axis=1)[:, 0]
        left = tri[cx < lx / 2]; right = tri[cx >= lx / 2]
        net.add_sheet(xy, left, np.arange(len(xy)), rs, name='left', layer='Metal1', kind='region')
        net.add_sheet(xy, right, np.arange(len(xy)), rs, name='right', layer='Metal1', kind='region')
    else:
        net.add_sheet(xy, tri, np.arange(len(xy)), rs, name='sheet', layer='Metal1')
    return net, list(idx[0, :]), list(idx[-1, :]), dict(R_exact=rs * lx / ly, xy=xy, tri=tri)


def multilayer(nx=10, ny=3, lx=5.0, ly=1.0, via_cols=(2, 5, 8), r_via=R_VIA):
    """Two P1 sheets (Metal1 lower, Metal2 upper, same footprint, separate nodes) joined by single-cut vias at mesh nodes of
    columns via_cols (all rows). Source: left edge of Metal1; sink: right edge of Metal2."""
    xy, tri, idx = rect_mesh(nx, ny, lx, ly)
    nn = len(xy)
    net = Network(2 * nn)
    net.add_sheet(xy, tri, np.arange(nn), RS_M1, name='Metal1', layer='Metal1')
    net.add_sheet(xy, tri, np.arange(nn) + nn, RS_M2, name='Metal2', layer='Metal2')
    for c in via_cols:
        for j in range(ny + 1):
            k = int(idx[c, j])
            net.add_resistor(k, k + nn, r_via, name=f'V1[{c},{j}]', kind='via', layer='Via1', column=c)
    return net, list(idx[0, :]), list(idx[-1, :] + nn), dict(nodes_per_sheet=nn)
