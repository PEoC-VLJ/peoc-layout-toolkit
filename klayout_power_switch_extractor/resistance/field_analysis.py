"""Quantitative field recovery and current-density analysis on the ORIGINAL FEM (SA-004).

Input: the assembled physical operator (sparse_fem.SparseSystem, built from the meshed
GDS polygons and lumped via resistors) and a full nodal potential vector at physical
excitation. For the MOSFET mode this vector is the reconstruction of the eliminated
nodes from the solved port voltages, v_I = -K_II^-1 K_IR v_R, computed with the original
matrix; Schur-complement branches are never used as geometry.

Per physical metal triangle (piecewise-constant P1 quantities, raw, no smoothing):
    E = -grad(phi)               [V/um]
    K = E / R_sheet              [A/um]      sheet current (thickness-integrated)
    J = K / t                    [A/um^2]    thickness-AVERAGED volume current, t = published TMETx
    q = R_sheet |K|^2            [W/um^2]    Joule power per unit area
    P = A q                      [W]         integrated element power (exact for P1)
Per via (lumped resistor, NOT a resolved 3-D field):
    I = (V_lower - V_upper) / R_via (positive lower -> upper),  P = I^2 R_via.

Model-constrained regions are flagged per triangle (bit mask):
    IDEAL         all three nodes are one contracted ideal node (electrode / via landing
                  patch): zero gradient by construction, not a computed field.
    EQUIPOTENTIAL inside the convex hull of a multi-patch ideal electrode (e.g. the
                  union of a finger's Contact landings at width segmentation k): the
                  gradient there is suppressed by the terminal idealisation -> UNRESOLVED.
    SINGULAR      within r_singular (physical radius) of a re-entrant conductor corner or
                  of an ideal-patch corner: pointwise values are mesh dependent.
    FLOATING      no path to any terminal (no field defined).
"""
from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph

IDEAL, EQUIPOTENTIAL, SINGULAR, FLOATING = 1, 2, 4, 8
FLAG_NAMES = {IDEAL: 'IDEAL_PATCH', EQUIPOTENTIAL: 'EQUIPOTENTIAL_CONSTRAINED', SINGULAR: 'SINGULARITY_NEIGHBOURHOOD',
              FLOATING: 'FLOATING'}
R_SINGULAR_UM = 0.1
UNITS = dict(coordinates='um', area='um^2', potential='V', E='V/um', K='A/um', J='A/um^2', q_area='W/um^2', P='W',
             via_current='A', via_power='W')


class NonlinearScalingError(ValueError):
    """Raised when a nonlinear (MOSFET) field is asked to be linearly rescaled."""


def flag_names(mask):
    return [n for b, n in FLAG_NAMES.items() if int(mask) & b]


# ----------------------------------------------------------------------------- geometry helpers
def _ring_area(ring):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, list(ring[1:]) + [ring[0]]))


def reentrant_corners(outer, holes=()):
    """Vertices where the METAL has an interior angle > 180 degrees."""
    out = []
    for ring, is_hole in [(list(outer), False)] + [(list(h), True) for h in holes]:
        n = len(ring)
        if n < 3:
            continue
        sgn = 1.0 if _ring_area(ring) > 0 else -1.0
        for i in range(n):
            (x0, y0), (x1, y1), (x2, y2) = ring[i - 1], ring[i], ring[(i + 1) % n]
            cr = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
            if abs(cr) < 1e-18:
                continue
            if (not is_hole and cr * sgn < 0) or (is_hole and cr * sgn > 0):
                out.append((float(x1), float(y1)))
    return out


def convex_hull(points):
    pts = sorted(set((round(x, 12), round(y, 12)) for x, y in points))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _points_in_convex(px, py, hull, tol=1e-12):
    """Vectorised point-in-convex-polygon (CCW hull, boundary counts as inside)."""
    inside = np.ones(len(px), bool)
    n = len(hull)
    for i in range(n):
        (x0, y0), (x1, y1) = hull[i], hull[(i + 1) % n]
        inside &= (x1 - x0) * (py - y0) - (y1 - y0) * (px - x0) >= -tol
    return inside


def clip_polygon_convex(poly, clip):
    """Sutherland-Hodgman: subject polygon clipped by a CCW convex polygon."""
    out = list(poly)
    n = len(clip)
    for i in range(n):
        if not out:
            break
        (ax, ay), (bx, by) = clip[i], clip[(i + 1) % n]
        inp, out = out, []
        def side(p):
            return (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)
        for j in range(len(inp)):
            p, q = inp[j - 1], inp[j]
            sp, sq = side(p), side(q)
            if sq >= 0:
                if sp < 0:
                    t = sp / (sp - sq); out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
                out.append(q)
            elif sp >= 0:
                t = sp / (sp - sq); out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def ccw(poly):
    poly = [tuple(map(float, p)) for p in poly]
    return poly if _ring_area(poly) >= 0 else poly[::-1]


def rect(x0, y0, x1, y1):
    return [(min(x0, x1), min(y0, y1)), (max(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1)), (min(x0, x1), max(y0, y1))]


# ----------------------------------------------------------------------------- field solution
@dataclass
class FieldSolution:
    """Physical nodal potentials on the original assembled FEM + derived quantities.

    kind: 'passive_linear' (linear operator, fixed material values: scaling allowed) or
    'mos_nonlinear' (actual coupled PSP operating point: scaling refused).
    excitation: dict(kind='normalised'|'voltage'|'current'|'operating_point', ...).
    terminals: name -> system row of an external terminal (reference potentials)."""
    network: object
    system: object
    v: np.ndarray
    stack: object
    kind: str
    excitation: dict
    terminals: dict
    meta: dict = field(default_factory=dict)
    r_singular_um: float = R_SINGULAR_UM
    _elements: list | None = None

    # ---- identity / validity
    @property
    def field_id(self):
        h = hashlib.sha256(np.nan_to_num(self.v, nan=-1e300).tobytes())
        h.update(json.dumps(dict(kind=self.kind, excitation=self.excitation, meta=self.meta), sort_keys=True, default=str).encode())
        return h.hexdigest()[:16]

    @property
    def physical(self):
        return self.excitation.get('kind') in ('voltage', 'current', 'operating_point') and not self.zero_excitation

    @property
    def zero_excitation(self):
        v = np.nan_to_num(self.v)
        return bool(np.max(np.abs(v)) == 0.0) if len(v) else True

    def scaled(self, factor, *, excitation):
        """Linear rescaling: only for the linear passive operator with fixed material values."""
        if self.kind != 'passive_linear':
            raise NonlinearScalingError('Linear rescaling of a nonlinear (MOSFET) operating point is not valid; '
                                        'solve the coupled problem at the new operating point instead.')
        if not math.isfinite(factor):
            raise ValueError('Scale factor must be finite')
        return FieldSolution(self.network, self.system, self.v * factor, self.stack, self.kind, dict(excitation),
                             self.terminals, dict(self.meta, scaled_from=self.field_id, scale=factor), self.r_singular_um)

    # ---- per-node structure
    def _components(self):
        if not hasattr(self, '_comp'):
            m = self.system.matrix.copy(); m.data = np.abs(m.data); m.eliminate_zeros()
            _, self._comp = csgraph.connected_components(m, directed=False)
            names = {}
            for t, row in self.terminals.items():
                names.setdefault(int(self._comp[row]), []).append(t)
            self._net_names = {c: '+'.join(sorted(v)) for c, v in names.items()}
            given = self.meta.get('net_names') or {}
            for c, v in list(self._net_names.items()):
                key = v.split('+')[0]
                if key in given and given[key]:
                    self._net_names[c] = str(given[key])
        return self._comp

    def net_of_row(self, row):
        comp = self._components()
        return self._net_names.get(int(comp[row]), 'FLOATING')

    def _ideal_rows(self):
        rows = {}
        idx = self.system.index
        for name, (layer, patches, node) in getattr(self.network, 'electrodes', {}).items():
            rows[idx[int(node)]] = ('electrode', name)
        for i, j, g, rec in self.system.lumped:
            rows.setdefault(i, ('via_landing', rec.get('cut_id')))
            rows.setdefault(j, ('via_landing', rec.get('cut_id')))
        return rows

    def constrained_regions(self):
        """Ideal regions imposed by the model (not computed fields)."""
        regs = []
        for name, (layer, patches, node) in getattr(self.network, 'electrodes', {}).items():
            pts = [p for outer, _ in patches for p in outer]
            kind = 'EQUIPOTENTIAL_CONSTRAINED' if len(patches) > 1 else 'IDEAL_PATCH'
            regs.append(dict(name=name, layer=layer, kind=kind, patches=len(patches), hull=convex_hull(pts),
                             note=('ideal equipotential union of several patches: the metal between them carries no '
                                   'resolved gradient' if len(patches) > 1 else 'single ideal patch')))
        return regs

    def singular_points(self):
        pts = {}
        for pid, d in getattr(self.network, 'domains', {}).items():
            pts.setdefault(d['layer'], []).extend(('reentrant_corner', p) for p in reentrant_corners(d['outer'], d['holes']))
        for name, (layer, patches, node) in getattr(self.network, 'electrodes', {}).items():
            for outer, _ in patches:
                pts.setdefault(layer, []).extend(('ideal_patch_corner', tuple(p)) for p in outer)
        for i, j, g, rec in self.system.lumped:
            for lay in (rec.get('lower_layer'), rec.get('upper_layer')):
                pts.setdefault(lay, []).extend(('via_landing_corner', tuple(p)) for p in rec.get('outer', []))
        return pts

    # ---- element quantities
    def elements(self):
        if self._elements is not None:
            return self._elements
        v = self.v
        ideal = self._ideal_rows()
        regions = self.constrained_regions()
        spts = self.singular_points()
        # SA-005: per-layer indices (same decisions as the SA-004 loops, without O(blocks x regions) scans)
        from scipy.spatial import cKDTree
        eq_by_layer = {}
        for reg in regions:
            if reg['kind'] == 'EQUIPOTENTIAL_CONSTRAINED' and len(reg['hull']) >= 3:
                h = ccw(reg['hull']); hx = [q[0] for q in h]; hy = [q[1] for q in h]
                eq_by_layer.setdefault(reg['layer'], []).append((h, (min(hx), min(hy), max(hx), max(hy))))
        trees = {lay: cKDTree(np.array([q for _, q in pts], dtype=float)) for lay, pts in spts.items() if pts}
        out = []
        for blk in self.system.element_blocks:
            rows = blk['map'][blk['tri']]                      # (M,3) system rows
            ve = v[rows]
            floating = np.isnan(ve).any(axis=1)
            ve = np.nan_to_num(ve)
            ve = ve - ve[:, [0]]          # sum_i grad N_i = 0: differences avoid cancellation of the absolute potential
            gx = np.einsum('ij,ij->i', blk['bx'], ve); gy = np.einsum('ij,ij->i', blk['by'], ve)
            rs = blk['sheet_rho']
            ex, ey = -gx, -gy
            kx, ky = ex / rs, ey / rs
            cond = self.stack.conductor_by_gds(blk['layer'])
            t = cond.thickness_um if cond else None
            xy = blk['xy'][blk['tri']]                         # (M,3,2)
            cx, cy = xy[:, :, 0].mean(axis=1), xy[:, :, 1].mean(axis=1)
            flags = np.zeros(len(rows), np.int64)
            same = (rows[:, 0] == rows[:, 1]) & (rows[:, 1] == rows[:, 2])
            flags[same] |= IDEAL
            flags[floating] |= FLOATING
            if len(cx):
                bx0, by0, bx1, by1 = float(cx.min()), float(cy.min()), float(cx.max()), float(cy.max())
                for hull, (hx0, hy0, hx1, hy1) in eq_by_layer.get(blk['layer'], ()):
                    if hx1 < bx0 - 1e-9 or hx0 > bx1 + 1e-9 or hy1 < by0 - 1e-9 or hy0 > by1 + 1e-9:
                        continue          # no centroid can lie in this hull
                    flags[_points_in_convex(cx, cy, hull)] |= EQUIPOTENTIAL
            rad = np.sqrt(((xy - np.stack([cx, cy], axis=1)[:, None, :]) ** 2).sum(axis=2)).max(axis=1)
            tree = trees.get(blk['layer'])
            if tree is not None and len(cx):
                dmin, _ = tree.query(np.stack([cx, cy], axis=1), k=1)
                flags[dmin <= self.r_singular_um + rad] |= SINGULAR      # some singular point within r + element radius
            kmag = np.hypot(kx, ky)
            q = rs * kmag * kmag
            p = blk['area'] * q
            ideal_kind = [None] * len(rows)
            for t_ in np.flatnonzero(same).tolist():
                ideal_kind[t_] = ideal.get(int(rows[t_, 0]), (None,))[0]
            out.append(dict(pid=blk['pid'], layer=blk['layer'], layer_name=cond.name if cond else blk['layer'],
                            sheet_rho=rs, thickness_um=t, rows=rows, xy=xy, centroid=np.stack([cx, cy], axis=1),
                            area=blk['area'], phi=np.where(np.isnan(v[rows]), np.nan, v[rows]),
                            E=np.stack([ex, ey], axis=1), K=np.stack([kx, ky], axis=1), Kmag=kmag,
                            J=None if not t else np.stack([kx, ky], axis=1) / t, q=q, P=p, flags=flags,
                            net=self.net_of_row(int(rows[0, 0])) if len(rows) else None, ideal_kind=ideal_kind,
                            bx=blk['bx'], by=blk['by']))
        self._elements = out
        self._by_pid = {(e['layer'], e['pid']): e for e in out}
        return out

    def vias(self):
        v = np.nan_to_num(self.v)
        out = []
        for i, j, g, rec in self.system.lumped:
            dv = float(v[i] - v[j]); cur = g * dv
            out.append(dict(cut_id=rec.get('cut_id'), cut_layer=rec.get('cut_layer'), lower_layer=rec.get('lower_layer'),
                            upper_layer=rec.get('upper_layer'), center_um=list(rec.get('center_um', [])),
                            outer_um=[list(p) for p in rec.get('outer', [])], resistance_ohm=1.0 / g,
                            v_lower_v=float(v[i]), v_upper_v=float(v[j]), delta_v_v=dv, current_a=cur, power_w=cur * cur / g,
                            net=self.net_of_row(i), rows=(int(i), int(j)),
                            model='lumped cut resistor between ideal landing patches (no resolved 3-D field)'))
        return out

    def node_domain(self):
        if not hasattr(self, '_node_pid'):
            m = {}
            for blk in self.system.element_blocks:
                for r in np.unique(blk['map']):
                    m.setdefault(int(r), blk['pid'])
            self._node_pid = m
        return self._node_pid

    # ---- conservation / energy
    def energy_check(self):
        v = np.nan_to_num(self.v)
        el = self.elements()
        p_el = {}
        for e in el:
            p_el[e['layer']] = p_el.get(e['layer'], 0.0) + float(e['P'].sum())
        p_via = float(sum(x['power_w'] for x in self.vias()))
        k = self.system.matrix
        naive = float(v @ (k @ v))
        inj = nodal_injection(k, v)
        up = sp.triu(k, k=1).tocoo()
        quad = float(np.sum(-up.data * (v[up.row] - v[up.col]) ** 2))   # = v^T K v for symmetric K with zero row sums
        p_fields = sum(p_el.values()) + p_via
        terminal_rows = set(self.terminals.values()) | set(self.meta.get('port_rows', []))
        p_term = float(sum(v[r] * inj[r] for r in terminal_rows))
        free = np.ones(len(v), bool); free[list(terminal_rows)] = False; free &= ~np.isnan(self.v)
        kcl = float(np.max(np.abs(inj[free]))) if free.any() else 0.0
        scale = max(abs(quad), 1e-300)
        return dict(P_elements_by_layer_w=p_el, P_vias_w=p_via, P_field_integrated_w=p_fields, P_quadratic_form_w=quad,
                    P_quadratic_naive_w=naive, gauge_row_sum_max_rel=float(np.max(np.abs(np.asarray(k.sum(axis=1)).ravel())) /
                                                                           max(float(np.max(np.abs(k.diagonal()))), 1e-300)),
                    P_terminals_w=p_term, injection_form='(K v)_i = sum_j K_ij (v_j - v_i) (gauge-invariant difference form)', field_vs_quadratic_relative=abs(p_fields - quad) / scale,
                    terminals_vs_quadratic_relative=abs(p_term - quad) / scale, free_node_kcl_max_abs_a=kcl,
                    definition='P_field = sum_e A_e R_s|K_e|^2 + sum_vias I^2 R; P_quadratic = sum_{i<j} -K_ij (v_i - v_j)^2 = v^T K v '
                               '(original matrix, signed couplings, gauge-invariant pairwise form; the naive v^T (K v) is also given); '
                               'P_terminals = sum over terminal/port rows of V (K v)')

    # ---- integrals
    def _polygons_crossed(self, layer, p0, p1):
        """Element blocks of `layer` whose conductor polygon the closed segment p0-p1 enters."""
        lo, hi = np.minimum(p0, p1), np.maximum(p0, p1)
        out = []
        for e in self.elements():
            if e['layer'] != layer:
                continue
            bb = e.get('_bbox')
            if bb is None:
                bb = e['_bbox'] = (e['xy'][:, :, 0].min(), e['xy'][:, :, 1].min(), e['xy'][:, :, 0].max(), e['xy'][:, :, 1].max())
            if bb[2] < lo[0] - 1e-9 or bb[0] > hi[0] + 1e-9 or bb[3] < lo[1] - 1e-9 or bb[1] > hi[1] + 1e-9:
                continue
            if _chord_length(self.network.domains[e['pid']], p0, p1) > 1e-12:
                out.append(e)
        return out

    def cross_section(self, layer, p0, p1, *, pid=None, name=None):
        """Current through the segment p0 -> p1 on one conductor polygon. Positive = from the
        left to the right of the direction p0 -> p1 (unit normal n = (dy, -dx)/|d|). Units: A.

        I_line        = sum_e (K_e . n) * length(segment within e)      (finite-segment integral of the
                        raw element sheet current K in A/um over the segment in um; mesh dependent; a
                        segment on an element edge is shared 1/2 : 1/2 between the two elements)
        I_consistent  = sum over crossing elements of the element nodal currents of the
                        nodes on the left side (variationally consistent flux): equal, by
                        algebraic KCL, to the net injection on that side of the cut ONLY when the
                        cut is complete (SA-007 F-C1: 2-9 % wrong, non-convergent on partial cuts).

        SA-008 selection (I_selected_a, estimator, cut_status):
          COMPLETE            every interval of the segment inside the polygon ends on the polygon
                              boundary (outer ring or hole) and meshed coverage = chord: consistent flux
                              (`separating` False = a bypass exists around the cut; addendum A2)
          COMPLETE_UNRESOLVED as COMPLETE but crossing an ideal/equipotential patch: no selected current
                              (patch nodes on both sides; raw diagnostics kept; EM: UNRESOLVED)
          PARTIAL             an end lies inside the metal: line integral
          PARTIAL_UNRESOLVED  partial cut through an ideal patch: no selected current
          COVERAGE_MISMATCH   meshed coverage != geometric chord (e.g. along a boundary): none
        The ruler is never extended to the conductor width."""
        p0 = np.asarray(p0, float); p1 = np.asarray(p1, float)
        d = p1 - p0; length = float(np.hypot(*d))
        if length <= 0:
            raise ValueError('ZERO_LENGTH: the cross-section ruler has zero length')
        n = np.array([d[1], -d[0]]) / length
        mid = 0.5 * (p0 + p1)
        self.elements()
        if pid is not None and (layer, pid) in getattr(self, '_by_pid', {}):
            el = [self._by_pid[(layer, pid)]]
        else:
            el = [e for e in self.elements() if e['layer'] == layer and (pid is None or e['pid'] == pid)]
        if pid is None:
            hits = self._polygons_crossed(layer, p0, p1)
            if not hits:
                raise ValueError(f'NO_METAL: the ruler does not cross any meshed {layer} conductor of this solution')
            if len(hits) > 1:
                nets = sorted({str(h['net']) for h in hits})
                raise ValueError(f'AMBIGUOUS_CUT: the ruler crosses {len(hits)} separate {layer} polygons (nets {", ".join(nets)}); '
                                 'draw it across one conductor')
            el = hits
        if not el:
            raise ValueError(f'NO_METAL: no meshed {layer} polygon {pid!r}')
        e = el[0]
        xy = e['xy']
        lo, hi = np.minimum(p0, p1), np.maximum(p0, p1)
        cand = _bbox_candidates(e, lo, hi)
        cand = cand[(xy[cand, :, 0].max(axis=1) >= lo[0] - 1e-12) & (xy[cand, :, 0].min(axis=1) <= hi[0] + 1e-12) &
                    (xy[cand, :, 1].max(axis=1) >= lo[1] - 1e-12) & (xy[cand, :, 1].min(axis=1) <= hi[1] + 1e-12)]
        c = e['centroid'][cand]
        bx, by = e['bx'][cand], e['by'][cand]
        lam0 = 1.0 / 3 + bx * (p0[0] - c[:, [0]]) + by * (p0[1] - c[:, [1]])
        lam1 = 1.0 / 3 + bx * (p1[0] - c[:, [0]]) + by * (p1[1] - c[:, [1]])
        dl = lam1 - lam0
        t_lo = np.zeros(len(cand)); t_hi = np.ones(len(cand))
        with np.errstate(divide='ignore', invalid='ignore'):
            bound = -lam0 / dl
        tol = 1e-12
        for k in range(3):
            pos, neg, zer = dl[:, k] > tol, dl[:, k] < -tol, np.abs(dl[:, k]) <= tol
            t_lo = np.where(pos, np.maximum(t_lo, bound[:, k]), t_lo)
            t_hi = np.where(neg, np.minimum(t_hi, bound[:, k]), t_hi)
            t_hi = np.where(zer & (lam0[:, k] < -tol), -1.0, t_hi)
        seg = np.clip(t_hi - t_lo, 0.0, None) * length
        tm = 0.5 * (t_lo + t_hi)
        lam_m = lam0 + tm[:, None] * dl
        weight = np.where(lam_m.min(axis=1) < 1e-9, 0.5, 1.0)       # segment on a shared edge: split between neighbours
        use = seg > 1e-12
        k_n = e['K'][cand] @ n
        i_line = float(np.sum((k_n * seg * weight)[use]))
        # consistent flux
        side = (xy[cand, :, 0] - p0[0]) * n[0] + (xy[cand, :, 1] - p0[1]) * n[1]
        left = side < -1e-12
        # every element with nodes on both sides that meets the closed segment, including elements that
        # touch the cut line only at a node (they carry current to that node, which counts as the right side)
        touch = (t_hi - t_lo) >= -1e-9
        straddle = touch & left.any(axis=1) & (~left).any(axis=1)
        gx = -e['E'][cand, 0]; gy = -e['E'][cand, 1]
        nodal = (e['area'][cand] / e['sheet_rho'])[:, None] * (bx * gx[:, None] + by * gy[:, None])   # (G_e v_e)_i
        i_cons = float(np.sum(np.where(left, nodal, 0.0)[straddle]))
        dom = self.network.domains[e['pid']]
        width = _chord_length(dom, p0, p1)
        fl = np.bitwise_or.reduce(e['flags'][cand][use]) if use.any() else 0
        covered = float((seg * weight)[use].sum())
        if width <= 1e-12 or not use.any():
            raise ValueError(f'NO_METAL: the ruler does not cross the meshed {layer} polygon {e["pid"]}')
        unresolved = bool(fl & (IDEAL | EQUIPOTENTIAL | FLOATING))
        topo = cut_topology(dom, p0, p1)
        coverage_ok = abs(covered - width) <= 1e-6 * max(width, 1.0)
        if not coverage_ok:
            status, sel, est = 'COVERAGE_MISMATCH', None, None
            reason = (f'meshed coverage {covered:.9g} um != chord {width:.9g} um (ruler along a conductor or mesh boundary?); '
                      'no current is reported')
        elif topo['complete'] and unresolved:
            status, sel, est = 'COMPLETE_UNRESOLVED', None, None
            reason = ('complete cut, but it crosses an ideal/equipotential patch (terminal, via landing or contact group): the '
                      'patch nodes lie on both sides, so neither estimator is defined; no current is reported '
                      '(move the ruler off the patch)')
        elif topo['complete']:
            status, sel, est = 'COMPLETE', i_cons, 'consistent_flux'
            reason = 'complete cut: every interval ends on the conductor boundary; consistent (KCL) flux selected'
            if not topo['separating']:
                reason += ('. The cut does not separate the conductor (a hole or loop lets current bypass it): this is the '
                           'current through this cross-section, not the total terminal current')
        else:
            status = 'PARTIAL'
            why = f"{topo['interior_ends']} ruler end(s) inside the metal"
            if unresolved:
                status += '_UNRESOLVED'; sel = est = None
                reason = f'{why}; the segment crosses an ideal/equipotential patch, so the finite-segment integral is not defined'
            else:
                sel, est = i_line, 'line_integral'
                reason = (f'{why}: finite-segment line integral of the raw element K selected (mesh dependent; refine to check); '
                          'the consistent flux is NOT applicable to this cut')
        return dict(name=name, layer=layer, layer_name=e['layer_name'], pid=e['pid'], net=e['net'], p0_um=p0.tolist(), p1_um=p1.tolist(),
                    normal=n.tolist(), segment_length_um=length, conductor_width_um=width, I_line_a=i_line, I_consistent_a=i_cons,
                    I_selected_a=sel, estimator=est, cut_status=status, complete_cut=status in ('COMPLETE', 'COMPLETE_UNRESOLVED'),
                    I_consistent_applicable=status == 'COMPLETE', reason=reason,
                    intervals=topo['intervals'], interior_ends=topo['interior_ends'], separating=topo['separating'],
                    line_vs_consistent_relative=abs(i_line - i_cons) / max(abs(i_cons), 1e-300),
                    triangles_crossed=int(use.sum()), flags=flag_names(fl), unresolved=unresolved,
                    covered_length_um=covered, units=dict(I='A', K='A/um', length='um'),
                    definition='positive from the left to the right of p0->p1; I_line from raw element K, I_consistent from element '
                               'nodal currents; I_selected per cut_status (consistent only for complete cuts)')

    def region_average(self, layer, polygon, *, name=None, exclude_ideal=True):
        """Area-weighted averages over a physically specified CONVEX region (exact clipping)."""
        clip = ccw(polygon)
        cx0, cy0 = min(p[0] for p in clip), min(p[1] for p in clip)
        cx1, cy1 = max(p[0] for p in clip), max(p[1] for p in clip)
        a_tot = 0.0; kv = np.zeros(2); kmag = 0.0; p_reg = 0.0; a_flag = {}; kmax = 0.0; nt = 0
        for e in self.elements():
            if e['layer'] != layer:
                continue
            xy = e['xy']
            cand = np.where((xy[:, :, 0].max(axis=1) > cx0) & (xy[:, :, 0].min(axis=1) < cx1) &
                            (xy[:, :, 1].max(axis=1) > cy0) & (xy[:, :, 1].min(axis=1) < cy1))[0]
            for t in cand:
                tri = [tuple(p) for p in xy[t]]
                inside = _points_in_convex(xy[t, :, 0], xy[t, :, 1], clip)
                if inside.all():
                    a = float(e['area'][t])
                else:
                    poly = clip_polygon_convex(ccw(tri), clip)
                    a = abs(_ring_area(poly)) if len(poly) >= 3 else 0.0
                if a <= 1e-18:
                    continue
                f = int(e['flags'][t])
                for b in FLAG_NAMES:
                    if f & b:
                        a_flag[FLAG_NAMES[b]] = a_flag.get(FLAG_NAMES[b], 0.0) + a
                if exclude_ideal and f & (IDEAL | FLOATING):
                    continue
                nt += 1
                a_tot += a; kv += a * e['K'][t]; kmag += a * e['Kmag'][t]; p_reg += a * e['q'][t]
                kmax = max(kmax, float(e['Kmag'][t]))
        region_area = abs(_ring_area(clip))
        res = dict(name=name, layer=layer, polygon_um=[list(p) for p in clip], region_area_um2=region_area, metal_area_um2=a_tot,
                   flagged_area_um2=a_flag, triangles=nt, power_w=p_reg)
        if a_tot > 0:
            mk = kv / a_tot
            res.update(mean_K_vector_a_per_um=mk.tolist(), magnitude_of_mean_K_a_per_um=float(np.hypot(*mk)),
                       mean_of_magnitude_K_a_per_um=kmag / a_tot, raw_max_K_in_region_a_per_um=kmax)
            cond = self.stack.conductor_by_gds(layer)
            if cond and cond.thickness_um:
                res['mean_of_magnitude_J_a_per_um2'] = kmag / a_tot / cond.thickness_um
        res['definition'] = ('averages over the metal part of the region, exact triangle clipping; ideal patches '
                             + ('excluded' if exclude_ideal else 'included') + '; region fixed in physical coordinates')
        return res

    def percentiles(self, layer, q=(50, 90, 99, 99.9)):
        ks, aa = [], []
        for e in self.elements():
            if e['layer'] == layer:
                ok = (e['flags'] & (IDEAL | FLOATING)) == 0
                ks.append(e['Kmag'][ok]); aa.append(e['area'][ok])
        if not ks or not sum(len(x) for x in ks):
            return None
        k = np.concatenate(ks); a = np.concatenate(aa)
        o = np.argsort(k); k, a = k[o], a[o]
        cum = np.cumsum(a) / a.sum()
        return {f'p{p:g}': float(k[min(np.searchsorted(cum, p / 100.0), len(k) - 1)]) for p in q} | dict(max=float(k[-1]), area_um2=float(a.sum()))

    def raw_maxima(self):
        out = {}
        for e in self.elements():
            ok = (e['flags'] & (IDEAL | FLOATING)) == 0
            if not ok.any():
                continue
            i = int(np.argmax(np.where(ok, e['Kmag'], -1)))
            cur = out.get(e['layer'])
            if cur is None or e['Kmag'][i] > cur['K_a_per_um']:
                out[e['layer']] = dict(layer=e['layer'], layer_name=e['layer_name'], pid=e['pid'], K_a_per_um=float(e['Kmag'][i]),
                                       J_a_per_um2=None if e['J'] is None else float(e['Kmag'][i] / e['thickness_um']),
                                       q_w_per_um2=float(e['q'][i]), centroid_um=e['centroid'][i].tolist(),
                                       flags=flag_names(e['flags'][i]), area_um2=float(e['area'][i]),
                                       note='raw maximum of a piecewise-constant P1 element value; not converged at singular points')
        return out

    def layer_summary(self):
        en = self.energy_check()
        out = {}
        for e in self.elements():
            s = out.setdefault(e['layer'], dict(layer_name=e['layer_name'], thickness_um=e['thickness_um'], area_um2=0.0, power_w=0.0,
                                                triangles=0, flagged_area_um2={}))
            s['area_um2'] += float(e['area'].sum()); s['power_w'] += float(e['P'].sum()); s['triangles'] += len(e['area'])
            for b, nm in FLAG_NAMES.items():
                a = float(e['area'][(e['flags'] & b) != 0].sum())
                if a:
                    s['flagged_area_um2'][nm] = s['flagged_area_um2'].get(nm, 0.0) + a
        for lay, s in out.items():
            s['percentiles_K_a_per_um'] = self.percentiles(lay)
        s_max = self.raw_maxima()
        for lay in out:
            out[lay]['raw_max'] = s_max.get(lay)
        return dict(layers=out, energy=en)

    # ---- raw export
    def export_raw_npz(self, path):
        """Columnar raw export (SA-005, for meshes with millions of triangles): the same raw P1
        element values as export_raw, one array per quantity, compressed .npz, plus a JSON header
        (units, excitation, energy, vias)."""
        el = self.elements()
        cat = lambda key: np.concatenate([e[key] for e in el]) if el else np.zeros(0)
        lay = np.concatenate([np.full(len(e['area']), e['layer'], dtype=object) for e in el]).astype(str)
        pid = np.concatenate([np.full(len(e['area']), e['pid'], dtype=object) for e in el]).astype(str)
        np.savez_compressed(path, layer=lay, pid=pid, xy_um=cat('xy'), phi_v=cat('phi'), E_v_per_um=cat('E'), K_a_per_um=cat('K'),
                            q_w_per_um2=cat('q'), P_w=cat('P'), area_um2=cat('area'), flags=cat('flags'))
        head = dict(schema='peoc.field_raw_npz/1', field_id=self.field_id, units=UNITS, flag_bits=FLAG_NAMES,
                    excitation=self.excitation, physical_excitation=self.physical, energy=self.energy_check(),
                    meta={k: v for k, v in self.meta.items() if k != 'port_rows'},
                    vias=[{k: v for k, v in x.items() if k != 'rows'} for x in self.vias()],
                    note='raw piecewise-constant P1 element values (no display processing); arrays in the .npz')
        return head

    def export_raw(self, path=None, *, include_elements=True):
        el = []
        if include_elements:
            for e in self.elements():
                for t in range(len(e['area'])):
                    el.append(dict(layer=e['layer'], layer_name=e['layer_name'], pid=e['pid'], net=e['net'],
                                   xy_um=np.round(e['xy'][t], 9).tolist(), area_um2=float(e['area'][t]),
                                   phi_v=[None if math.isnan(x) else float(x) for x in e['phi'][t]],
                                   E_v_per_um=e['E'][t].tolist(), K_a_per_um=e['K'][t].tolist(),
                                   J_a_per_um2=None if e['J'] is None else e['J'][t].tolist(),
                                   q_w_per_um2=float(e['q'][t]), P_w=float(e['P'][t]), flags=flag_names(e['flags'][t])))
        doc = dict(schema='peoc.field_raw/1', field_id=self.field_id, kind=self.kind, excitation=self.excitation,
                   physical_excitation=self.physical, meta={k: v for k, v in self.meta.items() if k != 'port_rows'}, units=UNITS,
                   representation='raw piecewise-constant P1 element values on the original mesh (not interpolated, not binned)',
                   r_singular_um=self.r_singular_um, constrained_regions=self.constrained_regions(),
                   energy=self.energy_check(), elements=el, vias=[{k: v for k, v in x.items() if k != 'rows'} for x in self.vias()])
        text = json.dumps(_clean(doc))
        if path:
            Path(path).write_text(text, encoding='utf8')
        return doc


def _bbox_candidates(e, lo, hi):
    """Triangles of element block e whose bounding box may meet the box [lo, hi] (superset; the
    caller applies the exact SA-004 test). Index: triangles sorted by x_min, with the largest
    triangle width, built once per block (SA-005: avoids an O(block) scan per cross-section)."""
    idx = e.get('_xindex')
    if idx is None:
        xmin = e['xy'][:, :, 0].min(axis=1); xmax = e['xy'][:, :, 0].max(axis=1)
        order = np.argsort(xmin, kind='stable')
        idx = e['_xindex'] = (order, xmin[order], float((xmax - xmin).max()) if len(xmin) else 0.0)
    order, sx, wmax = idx
    a = np.searchsorted(sx, lo[0] - wmax - 1e-9, 'left'); b = np.searchsorted(sx, hi[0] + 1e-9, 'right')
    return np.sort(order[a:b])


def nodal_injection(k, v):
    """(K v)_i in the difference form sum_{j != i} K_ij (v_j - v_i); exact for zero row sums and free
    of the cancellation of the absolute potential level."""
    c = sp.coo_matrix(k)
    off = c.row != c.col
    out = np.zeros(len(v))
    np.add.at(out, c.row[off], c.data[off] * (v[c.col[off]] - v[c.row[off]]))
    return out


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return str(o)
    return o


def _point_in_domain(dom, p):
    from ..geometry.mesh import point_in_polygon_with_holes
    return point_in_polygon_with_holes(float(p[0]), float(p[1]), list(dom['outer']), [list(h) for h in dom['holes']])


def _ring_distance(ring, q):
    a = np.asarray(ring, float); b = np.roll(a, -1, axis=0); e = b - a
    t = np.clip(((q - a) * e).sum(axis=1) / np.maximum((e * e).sum(axis=1), 1e-300), 0.0, 1.0)
    return float(np.min(np.hypot(*(a + t[:, None] * e - q).T)))


def cut_topology(dom, p0, p1, tol_um=1e-7):
    """Intervals of the closed segment p0-p1 inside the conductor polygon (outer ring 0, holes 1..),
    with the ring on which each interval end lies (None = end strictly inside the metal), and the
    SA-008 completeness rule: every end on the boundary and no interval a bridge of the ring graph
    (vertices = rings, edges = intervals), i.e. every interval belongs to a separating cut."""
    p0 = np.asarray(p0, float); p1 = np.asarray(p1, float); d = p1 - p0; L = float(np.hypot(*d))
    rings = [list(dom['outer'])] + [list(h) for h in dom['holes']]
    ts = [0.0, 1.0]
    for ring in rings:
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            e = np.array([bx - ax, by - ay]); den = d[0] * e[1] - d[1] * e[0]
            if abs(den) < 1e-18:
                continue
            w = np.array([ax, ay]) - p0
            t = (w[0] * e[1] - w[1] * e[0]) / den; s = (w[0] * d[1] - w[1] * d[0]) / den
            if 0 <= t <= 1 and -1e-12 <= s <= 1 + 1e-12:
                ts.append(float(t))
    ts = sorted(set(round(t, 12) for t in ts))
    runs = []
    for a, b in zip(ts, ts[1:]):
        if b - a <= 1e-15:
            continue
        if _point_in_domain(dom, p0 + 0.5 * (a + b) * d):
            if runs and abs(runs[-1][1] - a) <= 1e-12:
                runs[-1][1] = b
            else:
                runs.append([a, b])

    def ring_of(t):
        q = p0 + t * d
        dist = [_ring_distance(r, q) for r in rings]
        k = int(np.argmin(dist))
        return k if dist[k] <= tol_um else None

    iv = [dict(t=[a, b], length_um=(b - a) * L, ends_on_ring=[ring_of(a), ring_of(b)]) for a, b in runs]
    interior = sum(1 for x in iv for r in x['ends_on_ring'] if r is None)
    edges = [tuple(x['ends_on_ring']) for x in iv]

    def connected(a, b, skip):
        parent = list(range(len(rings)))
        def find(u):
            while parent[u] != u:
                parent[u] = parent[parent[u]]; u = parent[u]
            return u
        for k, (u, v) in enumerate(edges):
            if k != skip:
                parent[find(u)] = find(v)
        return find(a) == find(b)

    for k, (u, v) in enumerate(edges):
        iv[k]['separating'] = None if (u is None or v is None) else (u == v or connected(u, v, k))
    separating = bool(iv) and interior == 0 and all(x['separating'] for x in iv)
    # SA-008 addendum A2: the consistent flux sum_{e straddling} sum_{i left} (G_e v)_i reduces (zero row sums,
    # antisymmetric pairs cancel) to the sum of edge currents between left and right nodes of the straddling
    # elements, i.e. the discrete flux across the dual path of the cut. It is exact whenever every interval ends
    # on the conductor boundary (no element extends the cut beyond its ends). Separation is NOT required; it is
    # reported because a non-separating cut does not carry the total current (bypass around a hole/loop).
    return dict(intervals=iv, interior_ends=interior, separating=separating, complete=bool(iv) and interior == 0)


def _chord_length(dom, p0, p1):
    """Length of the part of segment p0-p1 inside the conductor polygon (drawn width for a
    full-width cut)."""
    p0 = np.asarray(p0, float); p1 = np.asarray(p1, float); d = p1 - p0
    ts = [0.0, 1.0]
    for ring in [list(dom['outer'])] + [list(h) for h in dom['holes']]:
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            e = np.array([bx - ax, by - ay]); den = d[0] * e[1] - d[1] * e[0]
            if abs(den) < 1e-18:
                continue
            w = np.array([ax, ay]) - p0
            t = (w[0] * e[1] - w[1] * e[0]) / den; s = (w[0] * d[1] - w[1] * d[0]) / den
            if 0 <= t <= 1 and -1e-12 <= s <= 1 + 1e-12:
                ts.append(float(t))
    ts = sorted(set(round(t, 12) for t in ts))
    total = 0.0
    for a, b in zip(ts, ts[1:]):
        m = p0 + 0.5 * (a + b) * d
        if _point_in_domain(dom, m):
            total += (b - a)
    return total * float(np.hypot(*d))


# ----------------------------------------------------------------------------- automatic sections
def identify_sections(fs, *, pitch_um=0.1, min_aspect=2.0, layers=None):
    """Straight conductor pieces with a defined drawn width, from the exact trapezoid
    decompositions of each polygon (horizontal and vertical slabs). A piece qualifies when
    it is a rectangle with long/short >= min_aspect; cuts are placed perpendicular to its long
    axis on a global grid of pitch_um (physical, mesh independent), at least w/2 from its
    ends. A cut is kept only if the full chord of the polygon along it equals the piece width
    (a genuine cross-section of a straight conductor). Other regions are NOT identifiable for
    the width-based EM rules (reported UNKNOWN, not PASS)."""
    from ..geometry.mesh import pya as db
    q = 1e-5
    out, seen, pieces, piece_keys = [], set(), [], set()
    for pid, dom in fs.network.domains.items():
        if layers and dom['layer'] not in layers:
            continue
        poly = db.Polygon([db.Point(round(x / q), round(y / q)) for x, y in dom['outer']])
        for h in dom['holes']:
            poly.insert_hole([db.Point(round(x / q), round(y / q)) for x, y in h])
        for mode in (db.Polygon.TD_htrapezoids, db.Polygon.TD_vtrapezoids):
            for tz in poly.decompose_trapezoids(mode):
                if not tz.is_box():
                    continue
                b = tz.bbox()
                x0, y0, x1, y1 = b.left * q, b.bottom * q, b.right * q, b.top * q
                w, h = x1 - x0, y1 - y0
                if min(w, h) <= 0 or max(w, h) / min(w, h) < min_aspect:
                    continue
                horizontal = w >= h                       # long axis along x -> current along x -> vertical cuts
                width = h if horizontal else w
                a0, a1 = (x0, x1) if horizontal else (y0, y1)
                lo, hi = a0 + width / 2, a1 - width / 2
                grid = [k * pitch_um for k in range(math.ceil(lo / pitch_um - 1e-9), math.floor(hi / pitch_um + 1e-9) + 1)]
                if not grid:
                    grid = [round(0.5 * (a0 + a1), 9)]
                key_piece = (pid, round(x0, 6), round(y0, 6), round(x1, 6), round(y1, 6))
                if key_piece not in piece_keys:
                    piece_keys.add(key_piece)
                    pieces.append(dict(key=key_piece, pid=pid, layer=dom['layer'], box_um=[x0, y0, x1, y1], width_um=width,
                                       axis='x' if horizontal else 'y'))
                for c in grid:
                    eps = 1e-3
                    if horizontal:
                        p0, p1 = (c, y0 - eps), (c, y1 + eps)
                    else:
                        p0, p1 = (x1 + eps, c), (x0 - eps, c)
                    key = (pid, 'v' if horizontal else 'h', round(c, 9))
                    if key in seen:
                        continue
                    chord = _chord_length(dom, p0, p1)
                    if abs(chord - width) > 1e-6:
                        continue
                    seen.add(key)
                    out.append(dict(pid=pid, layer=dom['layer'], p0=p0, p1=p1, width_um=width, axis='x' if horizontal else 'y',
                                    position_um=c, piece=key_piece))
    return out, pieces


def tile_averages(fs, layer, *, tile_um=0.5, min_metal_fraction=0.25):
    """Fixed physical tiles (global grid anchored at 0, side tile_um) -> metal-area averages.
    Tiles are independent of the mesh; ideal patches are excluded from the average."""
    xs = [e['xy'][:, :, 0] for e in fs.elements() if e['layer'] == layer]
    ys = [e['xy'][:, :, 1] for e in fs.elements() if e['layer'] == layer]
    if not xs:
        return []
    x0, x1 = min(float(x.min()) for x in xs), max(float(x.max()) for x in xs)
    y0, y1 = min(float(y.min()) for y in ys), max(float(y.max()) for y in ys)
    acc = {}
    for e in fs.elements():
        if e['layer'] != layer:
            continue
        xy = e['xy']
        for t in range(len(e['area'])):
            f = int(e['flags'][t])
            tx0, tx1 = xy[t, :, 0].min(), xy[t, :, 0].max(); ty0, ty1 = xy[t, :, 1].min(), xy[t, :, 1].max()
            for i in range(int(math.floor(tx0 / tile_um)), int(math.floor((tx1 - 1e-12) / tile_um)) + 1):
                for j in range(int(math.floor(ty0 / tile_um)), int(math.floor((ty1 - 1e-12) / tile_um)) + 1):
                    clip = rect(i * tile_um, j * tile_um, (i + 1) * tile_um, (j + 1) * tile_um)
                    inside = _points_in_convex(xy[t, :, 0], xy[t, :, 1], clip)
                    if inside.all():
                        a = float(e['area'][t])
                    else:
                        poly = clip_polygon_convex(ccw([tuple(p) for p in xy[t]]), clip)
                        a = abs(_ring_area(poly)) if len(poly) >= 3 else 0.0
                    if a <= 1e-18:
                        continue
                    s = acc.setdefault((i, j, e['pid']), dict(a=0.0, a_all=0.0, kv=np.zeros(2), km=0.0, p=0.0, flags=0, net=e['net']))
                    s['a_all'] += a; s['flags'] |= f
                    if f & (IDEAL | FLOATING):
                        continue
                    s['a'] += a; s['kv'] += a * e['K'][t]; s['km'] += a * e['Kmag'][t]; s['p'] += a * e['q'][t]
    tiles = []
    for (i, j, pid), s in acc.items():
        if s['a'] <= 0 or s['a_all'] < min_metal_fraction * tile_um * tile_um:
            continue
        mk = s['kv'] / s['a']
        tiles.append(dict(layer=layer, pid=pid, net=s['net'], tile=[i, j], box_um=[i * tile_um, j * tile_um, (i + 1) * tile_um, (j + 1) * tile_um],
                          metal_area_um2=s['a'], mean_K_magnitude_a_per_um=s['km'] / s['a'], magnitude_mean_K_a_per_um=float(np.hypot(*mk)),
                          power_w=s['p'], flags=flag_names(s['flags']),
                          resolved=not (s['flags'] & (EQUIPOTENTIAL | FLOATING))))
    return tiles


def power_partition(fs, *, mode='htrapezoids'):
    """Partition of every conductor polygon into non-overlapping trapezoids (exact clipping
    of the element power) for physical-region power ranking."""
    from ..geometry.mesh import pya as db
    q = 1e-5
    regions = []
    for pid, dom in fs.network.domains.items():
        poly = db.Polygon([db.Point(round(x / q), round(y / q)) for x, y in dom['outer']])
        for h in dom['holes']:
            poly.insert_hole([db.Point(round(x / q), round(y / q)) for x, y in h])
        for tz in poly.decompose_trapezoids(db.Polygon.TD_htrapezoids):
            pts = [(p.x * q, p.y * q) for p in tz.each_point()]
            r = fs.region_average(dom['layer'], pts, exclude_ideal=False)
            b = tz.bbox()
            regions.append(dict(pid=pid, layer=dom['layer'], polygon_um=pts, box_um=[b.left * q, b.bottom * q, b.right * q, b.top * q],
                                power_w=r['power_w'], area_um2=r['metal_area_um2'],
                                mean_K_magnitude_a_per_um=r.get('mean_of_magnitude_K_a_per_um'), flagged_area_um2=r['flagged_area_um2']))
    return regions
