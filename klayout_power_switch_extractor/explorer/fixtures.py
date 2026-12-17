"""Constructed synthetic fixtures for SA-011 Checkpoint 1 (not PDK data).

Sheet and via resistances here are CONSTRUCTED test values (provenance 'CONSTRUCTED_FIXTURE'), chosen for
well-conditioned arithmetic. They are not technology parameters and are never reported as such.
"""
from __future__ import annotations

import numpy as np

from .partition import build_discretisation, grid_layer

PROV = dict(source='CONSTRUCTED_FIXTURE', note='synthetic test geometry and values, not technology data')


def lines(lo, hi, h, extra=()):
    n = int(round((hi - lo) / h))
    return np.unique(np.round(np.concatenate([np.linspace(lo, hi, n + 1), np.asarray(extra, float)]), 9))


def strip(length=10.0, width=2.0, h=0.5, rs=0.1, extra_x=()):
    xy, tri = grid_layer(lines(0, length, h, extra_x), lines(0, width, h))
    return build_discretisation({'8/0': (xy, tri)}, {'8/0': rs}, provenance=PROV)


def two_layer_strip(h=0.5, rs1=0.11, rs2=0.088, r_via=4.5):
    """M1 strip 10 x 2 um; M2 overlay on 3 <= x <= 7; one via cut per M1/M2 node pair on the columns x = 3 and 7."""
    xs, ys = lines(0, 10, h), lines(0, 2, h)
    m1 = grid_layer(xs, ys)
    m2 = grid_layer(xs[(xs >= 3 - 1e-9) & (xs <= 7 + 1e-9)], ys)
    vias = [(x, y, '8/0', '10/0', r_via) for x in (3.0, 7.0) for y in ys]
    return build_discretisation({'8/0': m1, '10/0': m2}, {'8/0': rs1, '10/0': rs2}, vias, provenance=PROV)


def l_shape_with_hole(h=0.25, rs=0.1, island=False):
    """L: [0,6]x[0,2] u [4,6]x[0,6] with a 1x0.5 hole at [1.5,2.5]x[0.75,1.25]; optional floating island
    [1,2]x[4,5] (not connected)."""
    def keep(x, y):
        inside = (0 <= x <= 6 and 0 <= y <= 2) or (4 <= x <= 6 and 0 <= y <= 6)
        hole = 1.5 <= x <= 2.5 and 0.75 <= y <= 1.25
        isl = island and 1 <= x <= 2 and 4 <= y <= 5
        return (inside and not hole) or isl
    xy, tri = grid_layer(lines(0, 6, h), lines(0, 6, h), keep)
    return build_discretisation({'8/0': (xy, tri)}, {'8/0': rs}, provenance=PROV)


L_RING = [(0, 0), (6, 0), (6, 6), (4, 6), (4, 2), (0, 2)]


def annulus(h=0.25, rs=0.1, crop_x=None):
    """Square ring: outer [0,8]^2, inner hole [2,6]^2. crop_x keeps only x <= crop_x (a cropped DOMAIN)."""
    def keep(x, y):
        ok = (0 <= x <= 8 and 0 <= y <= 8) and not (2 <= x <= 6 and 2 <= y <= 6)
        return ok and (crop_x is None or x <= crop_x)
    xy, tri = grid_layer(lines(0, 8, h), lines(0, 8, h), keep)
    return build_discretisation({'8/0': (xy, tri)}, {'8/0': rs}, provenance=PROV)


ANNULUS_RINGS = [[(0, 0), (8, 0), (8, 2), (0, 2)], [(0, 6), (8, 6), (8, 8), (0, 8)],   # the annulus as four bars
                 [(0, 0), (2, 0), (2, 8), (0, 8)], [(6, 0), (8, 0), (8, 8), (6, 8)]]


def u_shape(h=0.25, rs=0.1):
    """U: two arms [0,8]x[0,1] and [0,8]x[2,3] joined at the right by [7,8]x[0,3]. A and B both sit at x = 0."""
    def keep(x, y):
        return (0 <= x <= 8 and (0 <= y <= 1 or 2 <= y <= 3)) or (7 <= x <= 8 and 0 <= y <= 3)
    xy, tri = grid_layer(lines(0, 8, h), lines(0, 3, h), keep)
    return build_discretisation({'8/0': (xy, tri)}, {'8/0': rs}, provenance=PROV)
