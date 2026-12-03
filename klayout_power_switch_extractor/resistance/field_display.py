"""Display mapping for SA-004 field maps (no Qt, no pya: testable).

Separation of numerics and display: every function here READS a FieldSolution and
returns display values; nothing is written back. Colours come from a deterministic bin
mapping that is documented in the result (bin edges, colours, units), so a rendered map
can be traced to physical values. Raw element quantities (K, J, q) are piecewise
constant P1 values; the potential is a P1 nodal field shown at the element centroid
(mean of its three nodes), which is labelled as a display evaluation.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import math

import numpy as np

from .field_analysis import IDEAL, EQUIPOTENTIAL, FLOATING, SINGULAR

MODES = {
    'potential': dict(label='Potential', unit='V', scale=1.0, signed=True, raw='P1 nodal potential at the element centroid (display evaluation)'),
    'voltage_drop': dict(label='Voltage relative to reference terminal', unit='mV', scale=1e3, signed=True,
                         raw='phi - V(reference terminal), P1 nodal at the element centroid'),
    'sheet_current': dict(label='Sheet current |K|', unit='mA/um', scale=1e3, signed=False, raw='raw piecewise-constant element value'),
    'volume_current': dict(label='Thickness-averaged current density |J|', unit='MA/cm2', scale=100.0, signed=False,
                           raw='raw element |K| / published thickness (1 A/um^2 = 100 MA/cm^2)'),
    'power_density': dict(label='Joule power density q = R_s |K|^2', unit='uW/um2', scale=1e6, signed=False,
                          raw='raw piecewise-constant element value'),
    'em_utilisation': dict(label='EM utilisation (screening, published limits)', unit='-', scale=1.0, signed=False,
                           raw='utilisation of the identified straight conductor piece (max over its cross-sections); '
                               'UNKNOWN outside identified pieces'),
}

# viridis anchors (perceptually uniform sequential, matplotlib's _viridis_data sampled at 9 points)
_VIRIDIS = [(0.267004, 0.004874, 0.329415), (0.282327, 0.140926, 0.457517), (0.253935, 0.265254, 0.529983),
            (0.206756, 0.371758, 0.553117), (0.163625, 0.471133, 0.558148), (0.127568, 0.566949, 0.550556),
            (0.134692, 0.658636, 0.517649), (0.266941, 0.748751, 0.440573), (0.477504, 0.821444, 0.318195),
            (0.741388, 0.873449, 0.149561), (0.993248, 0.906157, 0.143936)]
# diverging, centred (ColorBrewer RdBu reversed: blue = negative, white = 0, red = positive)
_DIVERGING = [(0.019608, 0.188235, 0.380392), (0.129412, 0.400000, 0.674510), (0.262745, 0.576471, 0.764706),
              (0.572549, 0.772549, 0.870588), (0.819608, 0.898039, 0.941176), (0.968627, 0.968627, 0.968627),
              (0.992157, 0.858824, 0.780392), (0.956863, 0.647059, 0.509804), (0.839216, 0.376471, 0.301961),
              (0.698039, 0.094118, 0.168627), (0.403922, 0.000000, 0.121569)]
UNRESOLVED_RGB = 0x9a9a9a      # grey + hatch: model-constrained / unknown
ZERO_RGB = 0xd9d9d9            # light grey, solid: exactly zero / below the logarithmic range (log scale only)
CLIP_FRAME_RGB = 0xff00ff      # magenta frame: clipped display value


def _interp(anchors, t):
    t = min(max(float(t), 0.0), 1.0) * (len(anchors) - 1)
    i = min(int(t), len(anchors) - 2); f = t - i
    return tuple(anchors[i][k] + f * (anchors[i + 1][k] - anchors[i][k]) for k in range(3))


def rgb_int(c):
    return (int(round(c[0] * 255)) << 16) | (int(round(c[1] * 255)) << 8) | int(round(c[2] * 255))


def colour(cmap, t):
    return rgb_int(_interp(_VIRIDIS if cmap == 'viridis' else _DIVERGING, t))


@dataclass
class ColourScale:
    """Deterministic binned mapping value -> colour. For signed quantities the diverging
    map is centred at 0 (range symmetric unless fixed by the user)."""
    vmin: float
    vmax: float
    signed: bool
    nbins: int = 16
    unit: str = ''
    fixed: bool = False                  # user-fixed (comparison between simulations)
    log: bool = False                    # logarithmic bins (unsigned quantities, vmin > 0); zero handled separately

    @property
    def cmap(self):
        return 'diverging' if self.signed else 'viridis'

    @property
    def edges(self):
        if self.log:
            return np.geomspace(self.vmin, self.vmax, self.nbins + 1)
        return np.linspace(self.vmin, self.vmax, self.nbins + 1)

    def bin_of(self, values):
        v = np.asarray(values, float)
        if self.log:
            lv = np.log10(np.maximum(v, 1e-300)); l0, l1 = math.log10(self.vmin), math.log10(self.vmax)
            b = np.floor((lv - l0) / ((l1 - l0) or 1.0) * self.nbins).astype(int)
            clipped_hi = v > self.vmax; clipped_lo = v < self.vmin
            return np.clip(b, 0, self.nbins - 1), clipped_lo, clipped_hi
        span = (self.vmax - self.vmin) or 1.0
        b = np.floor((v - self.vmin) / span * self.nbins).astype(int)
        clipped_hi = v > self.vmax; clipped_lo = v < self.vmin
        b = np.clip(b, 0, self.nbins - 1)
        return b, clipped_lo, clipped_hi

    def bin_colours(self):
        return [colour(self.cmap, (b + 0.5) / self.nbins) for b in range(self.nbins)]

    def legend(self):
        e = self.edges
        return dict(unit=self.unit, cmap=self.cmap, nbins=self.nbins, fixed=self.fixed, log=self.log,
                    bins=[dict(index=b, lo=float(e[b]), hi=float(e[b + 1]), rgb=f'#{c:06x}') for b, c in enumerate(self.bin_colours())],
                    clipped='values outside [vmin, vmax] use the end bin colour with a magenta frame and are counted',
                    unresolved=f'#{UNRESOLVED_RGB:06x} hatched: model-constrained (ideal patch / equipotential) or UNKNOWN')


def element_values(fs, mode, *, reference=None, em_report=None):
    """Per block: (values (M,), status (M,) in {'ok','unresolved','unknown','floating'}).
    Values are in display units (MODES[mode]['unit'])."""
    if mode not in MODES:
        raise ValueError(f'Unknown display mode {mode!r}')
    m = MODES[mode]
    util_piece = {}
    if mode == 'em_utilisation':
        if em_report is None or not em_report.get('sections'):
            util_piece = None
        else:
            for s in em_report['sections']:
                if s['utilisation'] is not None and s['status'] in ('PASS', 'FAIL'):
                    key = tuple(s['piece']) if s.get('piece') else None
                    util_piece[key] = max(util_piece.get(key, 0.0), s['utilisation'])
    vref = None
    if mode == 'voltage_drop':
        if reference not in fs.terminals:
            raise ValueError(f'Reference terminal {reference!r} not among {sorted(fs.terminals)}')
        vref = float(fs.v[fs.terminals[reference]])
    out = []
    for e in fs.elements():
        n = len(e['area'])
        status = np.array(['ok'] * n, dtype=object)
        status[(e['flags'] & (IDEAL | EQUIPOTENTIAL)) != 0] = 'unresolved'
        status[(e['flags'] & FLOATING) != 0] = 'floating'
        if mode == 'potential':
            val = np.nanmean(e['phi'], axis=1)
            status[(e['flags'] & (IDEAL | EQUIPOTENTIAL)) != 0] = 'ok'   # the potential of an ideal patch IS defined
        elif mode == 'voltage_drop':
            val = (np.nanmean(e['phi'], axis=1) - vref) * m['scale']
            status[(e['flags'] & (IDEAL | EQUIPOTENTIAL)) != 0] = 'ok'
        elif mode == 'sheet_current':
            val = e['Kmag'] * m['scale']
        elif mode == 'volume_current':
            if e['J'] is None:
                val = np.full(n, np.nan); status[:] = 'unknown'
            else:
                val = e['Kmag'] / e['thickness_um'] * m['scale']
        elif mode == 'power_density':
            val = e['q'] * m['scale']
        else:
            val = np.full(n, np.nan); status[status == 'ok'] = 'unknown'
            if util_piece:
                for key, u in util_piece.items():
                    if key is None or key[0] != e['pid']:
                        continue
                    x0, y0, x1, y1 = key[1:]
                    c = e['centroid']
                    inside = (c[:, 0] >= x0) & (c[:, 0] <= x1) & (c[:, 1] >= y0) & (c[:, 1] <= y1)
                    sel = inside & (status != 'unresolved') & (status != 'floating')
                    val[sel] = np.fmax(np.nan_to_num(val[sel], nan=-1.0), u)
                    status[sel] = 'ok'
        out.append((e, np.asarray(val, float), status))
    return out


def auto_scale(values, mode, *, nbins=16, percentile=None):
    m = MODES[mode]
    if mode == 'em_utilisation':      # fixed: the published limit is utilisation 1; above it = over limit (magenta), never rescaled
        return ColourScale(0.0, 1.0, False, nbins, m['unit'], fixed=True)
    ok = np.concatenate([v[s == 'ok'] for _, v, s in values]) if values else np.zeros(0)
    ok = ok[np.isfinite(ok)]
    if not len(ok):
        return ColourScale(0.0, 1.0, m['signed'], nbins, m['unit'])
    if m['signed']:
        a = float(np.max(np.abs(ok))) or 1.0
        lo, hi = (float(ok.min()), float(ok.max())) if ok.min() >= 0 or ok.max() <= 0 else (-a, a)
        if ok.min() >= 0 or ok.max() <= 0:
            return ColourScale(lo, hi if hi > lo else lo + 1.0, False, nbins, m['unit'])
        return ColourScale(lo, hi, True, nbins, m['unit'])
    hi = float(np.percentile(ok, percentile)) if percentile else float(ok.max())
    return ColourScale(0.0, hi if hi > 0 else 1.0, False, nbins, m['unit'])


def display_records(fs, mode, scale=None, *, reference=None, em_report=None, nbins=16):
    """Everything a renderer needs: per triangle (polygon, colour, style) + legend + counts."""
    vals = element_values(fs, mode, reference=reference, em_report=em_report)
    sc = scale or auto_scale(vals, mode, nbins=nbins)
    recs, counts = [], dict(ok=0, unresolved=0, unknown=0, floating=0, clipped_high=0, clipped_low=0, zero=0)
    area = dict(clipped_high=0.0, total=0.0)
    by_layer = {}                                       # the same counts per conductor / via layer (a single-layer legend)
    cols = sc.bin_colours()
    for e, v, s in vals:
        b, lo, hi = sc.bin_of(np.nan_to_num(v))
        for t in range(len(v)):
            st = s[t]
            counts[st] += 1
            by_layer.setdefault(e['layer'], {k: 0 for k in counts})[st] += 1
            area['total'] += float(e['area'][t])
            if st != 'ok' or not math.isfinite(v[t]):
                recs.append(dict(xy=e['xy'][t], layer=e['layer'], value=None, status=st, rgb=UNRESOLVED_RGB, hatched=True, clipped=None))
                continue
            if sc.log and v[t] <= 0:                    # log scale: exactly zero is shown distinctly, never as 'small'
                counts['zero'] += 1; by_layer[e['layer']]['zero'] += 1
                recs.append(dict(xy=e['xy'][t], layer=e['layer'], value=float(v[t]), status='ok', rgb=ZERO_RGB, hatched=False,
                                 clipped='zero', bin=-1))
                continue
            clip = 'high' if hi[t] else ('low' if lo[t] else None)
            if clip:
                counts['clipped_' + clip] += 1
                by_layer[e['layer']]['clipped_' + clip] += 1
                if clip == 'high':
                    area['clipped_high'] += float(e['area'][t])
            rgb = CLIP_FRAME_RGB if (clip == 'high' and mode == 'em_utilisation') else cols[int(b[t])]
            recs.append(dict(xy=e['xy'][t], layer=e['layer'], value=float(v[t]), status='ok', rgb=rgb, hatched=False,
                             clipped=clip, bin=int(b[t])))
    return dict(mode=mode, meta=dict(MODES[mode]), legend=sc.legend(), scale=sc, records=recs, counts=counts, counts_by_layer=by_layer, area_um2=area,
                field_id=fs.field_id, excitation=fs.excitation, reference=reference)


def sample_arrows(fs, *, pitch_um=0.5, layer=None, length_fraction=0.8):
    """Sheet-current arrows on a fixed physical grid (mesh independent sampling points).
    Returns list of (layer, x, y, dx, dy, |K|). Points in ideal / equipotential / floating
    triangles are skipped (no resolved field there)."""
    pts = []
    kmax = 0.0
    for e in fs.elements():
        if layer and e['layer'] != layer:
            continue
        xy = e['xy']
        x0, y0 = xy[:, :, 0].min(), xy[:, :, 1].min(); x1, y1 = xy[:, :, 0].max(), xy[:, :, 1].max()
        gx = np.arange(math.ceil(x0 / pitch_um), math.floor(x1 / pitch_um) + 1) * pitch_um
        gy = np.arange(math.ceil(y0 / pitch_um), math.floor(y1 / pitch_um) + 1) * pitch_um
        if not len(gx) or not len(gy):
            continue
        X, Y = np.meshgrid(gx, gy); P = np.stack([X.ravel(), Y.ravel()], axis=1)
        a, b, c = xy[:, 0, :], xy[:, 1, :], xy[:, 2, :]
        for p in P:
            d = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
            l1 = ((b[:, 0] - p[0]) * (c[:, 1] - p[1]) - (b[:, 1] - p[1]) * (c[:, 0] - p[0])) / d
            l2 = ((c[:, 0] - p[0]) * (a[:, 1] - p[1]) - (c[:, 1] - p[1]) * (a[:, 0] - p[0])) / d
            l3 = 1 - l1 - l2
            hit = np.where((l1 >= -1e-12) & (l2 >= -1e-12) & (l3 >= -1e-12))[0]
            if not len(hit):
                continue
            t = hit[0]
            if e['flags'][t] & (IDEAL | EQUIPOTENTIAL | FLOATING):
                continue
            k = e['K'][t]; km = float(np.hypot(*k))
            kmax = max(kmax, km)
            pts.append((e['layer'], float(p[0]), float(p[1]), float(k[0]), float(k[1]), km))
    out = []
    for lay, x, y, kx, ky, km in pts:
        if km <= 0 or kmax <= 0:
            continue
        s = length_fraction * pitch_um * km / kmax / km
        out.append(dict(layer=lay, x=x, y=y, dx=kx * s, dy=ky * s, K_a_per_um=km))
    return out


@dataclass
class OverlayState:
    """Ties a drawn overlay to the field it shows. Inspection and redraw are refused when
    the layout file, the field or the extraction inputs changed (stale overlay)."""
    field_id: str
    gds_sha256: str | None
    inputs_key: str
    mode: str
    created: float = field(default=0.0)

    def check(self, *, field_id, gds_sha256, inputs_key, layout_dirty=False, geometry_changed=False):
        reasons = []
        if geometry_changed:
            reasons.append('layout geometry changed or could not be verified since the extraction')
        if field_id != self.field_id:
            reasons.append('field changed (new solution)')
        if gds_sha256 != self.gds_sha256:
            reasons.append('layout file changed on disk')
        if inputs_key != self.inputs_key:
            reasons.append('extraction inputs changed since the overlay was drawn')
        if layout_dirty:
            reasons.append('layout has unsaved edits')
        return ('VALID', []) if not reasons else ('STALE', reasons)


def inspect_point(fs, layer, x, y):
    for e in fs.elements():
        if e['layer'] != layer:
            continue
        xy = e['xy']; a, b, c = xy[:, 0, :], xy[:, 1, :], xy[:, 2, :]
        d = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
        l1 = ((b[:, 0] - x) * (c[:, 1] - y) - (b[:, 1] - y) * (c[:, 0] - x)) / d
        l2 = ((c[:, 0] - x) * (a[:, 1] - y) - (c[:, 1] - y) * (a[:, 0] - x)) / d
        l3 = 1 - l1 - l2
        hit = np.where((l1 >= -1e-12) & (l2 >= -1e-12) & (l3 >= -1e-12))[0]
        if len(hit):
            t = hit[0]; lam = np.array([l1[t], l2[t], l3[t]])
            from .field_analysis import flag_names
            return dict(layer=layer, layer_name=e['layer_name'], net=e['net'], pid=e['pid'], point_um=[x, y],
                        phi_v=float(lam @ np.nan_to_num(e['phi'][t])), E_v_per_um=e['E'][t].tolist(), K_a_per_um=e['K'][t].tolist(),
                        K_mag_mA_per_um=float(e['Kmag'][t] * 1e3),
                        J_MA_per_cm2=None if e['J'] is None else float(e['Kmag'][t] / e['thickness_um'] * 100.0),
                        q_w_per_um2=float(e['q'][t]), element_area_um2=float(e['area'][t]), flags=flag_names(e['flags'][t]),
                        representation='raw element value (phi linearly interpolated inside the element)')
    return None


# ------------------------------------------------------------------------------------- SA-008 final delivery additions
def auto_scale_log(values, mode, *, nbins=12, decades=4.0):
    """Logarithmic automatic range for unsigned quantities: vmax = maximum, vmin = max(1st percentile of the positive
    values, vmax / 10**decades). Values <= 0 are shown as ZERO (light grey), values in (0, vmin) as clipped low."""
    m = MODES[mode]
    if m['signed'] or mode == 'em_utilisation':
        raise ValueError(f'logarithmic scale not available for {m["label"]}')
    ok = np.concatenate([v[s == 'ok'] for _, v, s in values]) if values else np.zeros(0)
    pos = ok[np.isfinite(ok) & (ok > 0)]
    if not len(pos):
        return ColourScale(1e-6, 1.0, False, nbins, m['unit'], log=True)
    hi = float(pos.max()); lo = max(float(np.percentile(pos, 1)), hi / 10 ** decades)
    return ColourScale(lo, hi if hi > lo else lo * 10, False, nbins, m['unit'], log=True)


def layer_summary(fs):
    """Per conductor layer: Joule power share and maximum |K| (resolved elements only)."""
    out = {}
    for e in fs.elements():
        ok = (e['flags'] & (IDEAL | EQUIPOTENTIAL | FLOATING)) == 0
        r = out.setdefault(e['layer'], dict(layer=e['layer'], name=e['layer_name'], power_w=0.0, kmax_a_per_um=0.0, elements=0))
        r['power_w'] += float(e['P'].sum()); r['elements'] += int(len(e['area']))
        if ok.any():
            r['kmax_a_per_um'] = max(r['kmax_a_per_um'], float(e['Kmag'][ok].max()))
    tot = sum(r['power_w'] for r in out.values()) or 1.0
    for r in out.values():
        r['power_share'] = r['power_w'] / tot
    return out


VECTOR_THRESHOLD_REL = 0.02        # no arrow where |K| < 2 % of the layer maximum (direction not meaningful there)


def _point_in_triangles(tri, pts, cell=None):
    """Boolean per point: inside (or on) any triangle of tri (n, 3, 2). Candidates from a KD-tree of the triangle
    centroids within the largest centroid-to-vertex distance (exact barycentric test on those)."""
    from scipy.spatial import cKDTree
    pts = np.asarray(pts, float).reshape(-1, 2)
    out = np.zeros(len(pts), bool)
    if not len(tri) or not len(pts):
        return out
    cen = tri.mean(axis=1)
    rad = float(np.sqrt(((tri - cen[:, None, :]) ** 2).sum(axis=2)).max()) * (1 + 1e-9)
    tree = cKDTree(cen)
    a, b, c = tri[:, 0, :], tri[:, 1, :], tri[:, 2, :]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    for k, cand in enumerate(tree.query_ball_point(pts, rad)):
        if not cand:
            continue
        cand = np.asarray(cand); px, py = pts[k]
        dd = d[cand]
        l1 = ((b[cand, 0] - px) * (c[cand, 1] - py) - (b[cand, 1] - py) * (c[cand, 0] - px)) / dd
        l2 = ((c[cand, 0] - px) * (a[cand, 1] - py) - (c[cand, 1] - py) * (a[cand, 0] - px)) / dd
        out[k] = bool(np.any((l1 >= -1e-9) & (l2 >= -1e-9) & (1 - l1 - l2 >= -1e-9)))
    return out


def current_vectors(fs, layer, *, pitch_um, rel_threshold=VECTOR_THRESHOLD_REL, length_fraction=0.85, box=None,
                    length_ref='max', sampling='grid', keep_inside=False):
    """Sheet-current vectors K (conventional current, A/um) of ONE conductor layer.

    sampling='grid': regular grid of pitch `pitch_um`; a sample is drawn only if it lies inside a meshed triangle of that
      layer that is a resolved field element (not an ideal / equipotential / floating patch). Narrow conductors can fall
      between grid points when the pitch exceeds their width.
    sampling='cells' (element aware): the layer's resolved elements are grouped by the grid cell (size pitch_um) that holds
      their centroid. Per cell the arrow is the AREA-WEIGHTED MEAN K of those elements (a coarse-grained value of the
      computed field, never extrapolated), anchored at the centroid of the element closest to the cells' area-weighted
      centre, so it lies inside resolved metal. Every cell that contains current-carrying metal is represented, however
      narrow the conductor.
    In both modes no arrow is drawn where |K| < rel_threshold * max|K| of the layer (max over resolved elements).
    length_ref='max': full arrow length (length_fraction * pitch) at the layer maximum (strictly linear).
    length_ref='p95': full length at the 95th percentile of the drawn arrows; stronger ones are capped and marked capped=True.
    length_ref=<float A/um>: a fixed reference (shared scale for comparisons); stronger arrows capped.
    keep_inside=True: an arrow whose tail or tip leaves the layer's metal is shortened (halved up to 4 times) and marked
      shortened=True; if it still leaves the metal it is dropped (counted in skipped['outside']).
    Returns dict(arrows=[dict(x, y, dx, dy, K_a_per_um, capped, shortened)], kmax_a_per_um, kref_a_per_um, n_capped,
    n_shortened, threshold_a_per_um, pitch_um, sampling, length_rule, skipped=dict(...))."""
    if sampling not in ('grid', 'cells'):
        raise ValueError(f'sampling must be grid or cells, not {sampling!r}')
    kmax = 0.0; samples = []; skipped = dict(ideal_or_equipotential=0, below_threshold=0, outside=0)
    tris = []
    cells = {}
    for e in fs.elements():
        if e['layer'] != layer:
            continue
        ok = (e['flags'] & (IDEAL | EQUIPOTENTIAL | FLOATING)) == 0
        if ok.any():
            kmax = max(kmax, float(e['Kmag'][ok].max()))
        xy = e['xy']
        tris.append(xy)
        if sampling == 'cells':
            cen = e['centroid']; area = e['area']; K = e['K']
            sel = np.ones(len(cen), bool)
            if box is not None:
                sel = (cen[:, 0] >= box[0]) & (cen[:, 0] <= box[2]) & (cen[:, 1] >= box[1]) & (cen[:, 1] <= box[3])
            skipped['ideal_or_equipotential'] += int(np.count_nonzero(sel & ~ok))
            sel &= ok
            for t in np.flatnonzero(sel):
                key = (int(math.floor(cen[t, 0] / pitch_um)), int(math.floor(cen[t, 1] / pitch_um)))
                cells.setdefault(key, []).append((float(area[t]), float(K[t][0]), float(K[t][1]), float(cen[t, 0]), float(cen[t, 1])))
            continue
        x0, y0 = xy[:, :, 0].min(), xy[:, :, 1].min(); x1, y1 = xy[:, :, 0].max(), xy[:, :, 1].max()
        if box is not None:
            x0, y0, x1, y1 = max(x0, box[0]), max(y0, box[1]), min(x1, box[2]), min(y1, box[3])
            if x0 > x1 or y0 > y1:
                continue
        gx = (np.arange(math.ceil(x0 / pitch_um - 0.5), math.floor(x1 / pitch_um - 0.5) + 1) + 0.5) * pitch_um
        gy = (np.arange(math.ceil(y0 / pitch_um - 0.5), math.floor(y1 / pitch_um - 0.5) + 1) + 0.5) * pitch_um
        if not len(gx) or not len(gy):
            continue
        a, b, c = xy[:, 0, :], xy[:, 1, :], xy[:, 2, :]
        d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        tx0, tx1 = xy[:, :, 0].min(axis=1), xy[:, :, 0].max(axis=1); ty0, ty1 = xy[:, :, 1].min(axis=1), xy[:, :, 1].max(axis=1)
        for px in gx:
            colsel = np.flatnonzero((tx0 <= px + 1e-12) & (tx1 >= px - 1e-12))
            if not len(colsel):
                continue
            for py in gy:
                cand = colsel[(ty0[colsel] <= py + 1e-12) & (ty1[colsel] >= py - 1e-12)]
                if not len(cand):
                    continue
                l1 = ((b[cand, 0] - px) * (c[cand, 1] - py) - (b[cand, 1] - py) * (c[cand, 0] - px)) / d[cand]
                l2 = ((c[cand, 0] - px) * (a[cand, 1] - py) - (c[cand, 1] - py) * (a[cand, 0] - px)) / d[cand]
                inside = np.flatnonzero((l1 >= -1e-12) & (l2 >= -1e-12) & (1 - l1 - l2 >= -1e-12))
                if not len(inside):
                    continue
                t = cand[inside[0]]
                if not ok[t]:
                    skipped['ideal_or_equipotential'] += 1; continue
                samples.append((float(px), float(py), float(e['K'][t][0]), float(e['K'][t][1]), float(e['Kmag'][t])))
    if sampling == 'cells':
        for key, rows in cells.items():
            r = np.asarray(rows); w = r[:, 0]; W = float(w.sum())
            if W <= 0:
                continue
            kx = float((w * r[:, 1]).sum() / W); ky = float((w * r[:, 2]).sum() / W)
            cx = float((w * r[:, 3]).sum() / W); cy = float((w * r[:, 4]).sum() / W)
            j = int(np.argmin((r[:, 3] - cx) ** 2 + (r[:, 4] - cy) ** 2))       # anchor: an element centroid (inside metal)
            samples.append((float(r[j, 3]), float(r[j, 4]), kx, ky, math.hypot(kx, ky)))
    thr = rel_threshold * kmax
    arrows = []
    drawn = [s for s in samples if s[4] > 0 and s[4] >= thr]
    skipped['below_threshold'] += len(samples) - len(drawn)
    if isinstance(length_ref, (int, float)) and not isinstance(length_ref, bool):
        if not length_ref > 0:
            raise ValueError('a numeric length_ref must be > 0 (A/um)')
        kref = float(length_ref); ref_name = f'fixed {kref * 1e3:.4g} mA/um'
    elif length_ref == 'p95':
        kref = (float(np.percentile([s[4] for s in drawn], 95.0)) if drawn else kmax) or kmax; ref_name = 'p95|K|'
    elif length_ref == 'max':
        kref = kmax; ref_name = 'max|K|'
    else:
        raise ValueError(f'length_ref must be max, p95 or a number, not {length_ref!r}')
    scale = length_fraction * pitch_um / kref if kref > 0 else 0.0      # um of arrow per (A/um) of K
    tri = np.concatenate(tris) if (keep_inside and tris) else None
    if tri is not None and box is not None:                # only metal near the view takes part in the inside test
        m = pitch_um
        cx = tri[:, :, 0]; cy = tri[:, :, 1]
        sel = (cx.max(axis=1) >= box[0] - m) & (cx.min(axis=1) <= box[2] + m) & (cy.max(axis=1) >= box[1] - m) & (cy.min(axis=1) <= box[3] + m)
        tri = tri[sel]
    n_capped = n_short = 0
    f = np.array([scale if s[4] <= kref else scale * kref / s[4] for s in drawn], float)
    short = np.zeros(len(drawn), bool); keep = np.ones(len(drawn), bool)
    if tri is not None and len(drawn):
        X = np.array([s[0] for s in drawn]); Y = np.array([s[1] for s in drawn])
        KX = np.array([s[2] for s in drawn]); KY = np.array([s[3] for s in drawn])
        todo = np.arange(len(drawn))
        for it in range(5):                                   # all arrows at once; halve the ones that leave the metal
            if not len(todo):
                break
            dx, dy = KX[todo] * f[todo] / 2, KY[todo] * f[todo] / 2
            ins = _point_in_triangles(tri, np.concatenate([np.c_[X[todo] - dx, Y[todo] - dy], np.c_[X[todo] + dx, Y[todo] + dy]]))
            ok = ins[:len(todo)] & ins[len(todo):]
            bad = todo[~ok]
            if it == 4:
                keep[bad] = False
            else:
                f[bad] *= 0.5; short[bad] = True
            todo = bad
        skipped['outside'] += int((~keep).sum())
    for k, (x, y, kx, ky, km) in enumerate(drawn):
        if not keep[k]:
            continue
        capped = bool(km > kref)
        n_capped += capped; n_short += bool(short[k])
        arrows.append(dict(x=x, y=y, dx=kx * f[k], dy=ky * f[k], K_a_per_um=km, capped=capped, shortened=bool(short[k])))
    rule = (f'arrow length = {length_fraction:g} x pitch x |K| / {ref_name} (linear)'
            + ('' if length_ref == 'max' else f', capped at {length_fraction:g} x pitch above the reference')
            + ('; arrows that would leave the metal are shortened (flagged)' if keep_inside else ''))
    return dict(layer=layer, arrows=arrows, kmax_a_per_um=kmax, kref_a_per_um=kref, n_capped=int(n_capped), n_shortened=int(n_short),
                length_ref=length_ref, sampling=sampling, threshold_a_per_um=thr, pitch_um=pitch_um, length_rule=rule, skipped=skipped,
                direction='conventional current (positive charge flow, + to -); electrons flow in the opposite direction')
