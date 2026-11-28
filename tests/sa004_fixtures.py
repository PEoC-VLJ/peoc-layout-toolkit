"""SA-004 analytical fixtures: GDS polygons + probe markers, passive field solutions."""
from pathlib import Path
import math

import klayout.db as db
import numpy as np

from klayout_power_switch_extractor.profiles.canonical import load_canonical, illustrative_stack
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec

M1, M2, V1 = '8/0', '10/0', '19/0'
PA, PB = '9000/0', '9001/0'


def write_polys(path, shapes, *, dbu=0.001):
    """shapes: {'l/d': [polygon (list of (x, y)) or box (x0, y0, x1, y1)]} in um."""
    ly = db.Layout(); ly.dbu = dbu
    top = ly.create_cell('TOP')
    for ld, items in shapes.items():
        li = ly.layer(*map(int, ld.split('/')))
        for it in items:
            if len(it) == 4 and not isinstance(it[0], (tuple, list)):
                top.shapes(li).insert(db.DBox(*it))
            else:
                top.shapes(li).insert(db.DPolygon([db.DPoint(x, y) for x, y in it]))
    ly.write(str(path))
    return Path(path)


def canonical():
    return load_canonical()


def no_data_stack():
    """Metal1/Metal2/Via1 with values but NO thickness and NO EM limits (robustness)."""
    return illustrative_stack('no_thickness_no_limits', {'Metal1': (M1, 0.11), 'Metal2': (M2, 0.088)}, {'Via1': (V1, 'Metal1', 'Metal2', 9.0)},
                              note='robustness fixture: thickness and EM limits deliberately absent')


def rectangle(tmp, L, W, *, layer=M1, pad=0.5, name='rect'):
    """Straight conductor [0, L] x [0, W]; probe A = right end (full width, length pad), B = left end."""
    return write_polys(Path(tmp) / f'{name}.gds', {layer: [(0, 0, L, W)], PA: [(L - pad, -0.5, L + 0.5, W + 0.5)],
                                                  PB: [(-0.5, -0.5, pad, W + 0.5)]})


def solve(gds, stack, *, h, excitation=None, a=None, b=None):
    r = extract_probe_resistance(str(gds), stack, a or ProbeSpec(PA), b or ProbeSpec(PB), mesh_size_um=h, excitation=excitation,
                                 keep_fields=True)
    assert r['status'] == 'OK', r['diagnostics']
    return r, r['_field']


def ladder_reference(gaps_um, w_um, rs, r_via, v_a):
    """Independent circuit: node 0 = probe B (0 V); nodes 1..N = via landings on the strip;
    R_k = rs * gap_k / w between node k-1 and k; each via R between node k and A (v_a)."""
    n = len(gaps_um)
    g = np.zeros((n, n)); rhs = np.zeros(n)
    for k in range(n):
        gs = w_um / (rs * gaps_um[k])
        g[k, k] += gs + 1.0 / r_via; rhs[k] += v_a / r_via
        if k > 0:
            g[k, k - 1] -= gs; g[k - 1, k] -= gs; g[k - 1, k - 1] += gs
    v = np.linalg.solve(g, rhs)
    i_via = (v_a - v) / r_via
    seg = [(0.0 if k == 0 else v[k - 1]) for k in range(n)]
    i_seg = [(v[k] - seg[k]) * w_um / (rs * gaps_um[k]) for k in range(n)]
    return v, i_via, np.array(i_seg)


def via_strip(tmp, *, n=6, gap=4.0, w=0.19, cut=0.19, name='strip'):
    """M1 strip of width w; probe B at its left end (full width, length 0.5); n Via1 cuts of
    full strip width at pitch gap + cut; an M2 plate over the via region, probe A covering the
    whole M2 plate (explicit layer). Returns gds, gaps between ideal patch edges."""
    x = 0.5
    cuts, gaps = [], []
    for k in range(n):
        x0 = x + gap; cuts.append((x0, 0.0, x0 + cut, w)); gaps.append(gap); x = x0 + cut
    L = x + 0.2
    m2 = (cuts[0][0] - 0.3, -0.3, L + 0.3, w + 0.3)
    gds = write_polys(Path(tmp) / f'{name}.gds', {M1: [(0.0, 0.0, L, w)], V1: cuts, M2: [m2],
                                                  PA: [(m2[0] - 0.1, m2[1] - 0.1, m2[2] + 0.1, m2[3] + 0.1)],
                                                  PB: [(-0.5, -0.5, 0.5, w + 0.5)]})
    return gds, gaps, cuts


def l_shape(tmp, *, arm=4.0, w=1.0, fillet=None, name='lshape', nseg=24):
    """L conductor with re-entrant corner at (w, w); fillet radius rounds that corner."""
    if fillet:
        r = fillet
        cx, cy = w + r, w + r
        arc = [(cx - r * math.cos(t), cy - r * math.sin(t)) for t in np.linspace(0, math.pi / 2, nseg)]
        pts = [(0, 0), (arm, 0), (arm, w)] + [(w + r, w)] + list(reversed(arc))[1:-1] + [(w, w + r), (w, arm), (0, arm)]
    else:
        pts = [(0, 0), (arm, 0), (arm, w), (w, w), (w, arm), (0, arm)]
    return write_polys(Path(tmp) / f'{name}.gds', {M1: [pts], PA: [(arm - 0.5, -0.5, arm + 0.5, w + 0.5)],
                                                  PB: [(-0.5, arm - 0.5, w + 0.5, arm + 0.5)]})
