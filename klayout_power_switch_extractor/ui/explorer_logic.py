"""Resistance Explorer GUI logic without Qt (SA-011 Checkpoint 3, WP4): text parsing of the configuration fields, the
discrete resistance-map colour scale, the freshness rules and the export bundle. Kept free of pya so it is tested
headless; explorer_panel.py binds it to the widgets."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from ..explorer import service as sv

GDS = re.compile(r'^\s*(\d+)\s*/\s*(\d+)\s*$')
STATE_COLOURS = dict(REFERENCE=0xffffff, OPEN=0x7f7f7f, OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH=0x5b3a8c, TRIVIAL_ZERO=0x00a0a0,
                     REFUSED_OVERLAP=0xd03b3b, REFUSED_INVALID=0xd03b3b, REFUSED_INACCESSIBLE=0xd03b3b, FAILED=0xd03b3b,
                     CANCELLED=0xc0c0c0, NOT_EVALUATED=0xc0c0c0)
STATE_LEGEND = [('REFERENCE', 'reference candidate (white, thick frame)'), ('OPEN', 'OPEN: passive DISCONNECTED (grey, hatched)'),
                ('OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH', 'OPEN, semiconductor path only (violet, hatched)'),
                ('TRIVIAL_ZERO', 'electrically equivalent (teal)'), ('REFUSED_INVALID', 'refused / invalid / failed (red frame, no fill)'),
                ('CANCELLED', 'requested, not evaluated (light grey frame)')]
LIMITATIONS = [
    'PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL effective resistance only; not R_DS(on), not a differential or device on-resistance.',
    'Contact-interface resistance: NOT_MODELLED (footprints are ideal equipotential patches).',
    'Passive connectivity is not semiconductor connectivity; OPEN means passively disconnected.',
    'Rankings apply only to the declared finite candidate set, footprint convention and electrical scope; groups with '
    'different footprint area, layer or access set are ranked separately.',
    'Near-tie tolerance: empirical comparison threshold, not a certified uncertainty interval.',
    'Common-mesh vs production differences are measured differences, not proven discretisation errors.',
    'No EM, DRC/LVS or manufacturability conclusion follows from a valid candidate or a low resistance.',
    'Silicon validation: not established. Profile values are traceable to the selected profile only.',
]


# ================================================================================================ parsing
def explorer_capability_text(stack):
    """SA-011 final acceptance s.5: what the Resistance Explorer itself implements, kept apart from the general
    capabilities of the selected profile (which belong to other workflows of the extractor)."""
    from ..profiles.technology import capability_report
    rep = capability_report(stack)
    c = rep['capabilities']
    word = dict(AVAILABLE='yes', PARTIAL='partial', NOT_AVAILABLE='no')
    vol = c['volume_current']
    j = ('volume current J where the profile gives a thickness' + (f" (missing: {', '.join(vol.get('missing') or [])})"
                                                                   if vol.get('missing') else '')) if vol['status'] != 'NOT_AVAILABLE'         else 'no volume current J (the profile gives no thickness)'
    general = (f"EM rules {word[c['em_screening']['status']]}, MOSFET model {word[c['nonlinear_device']['status']]}, "
               f"native 2.5D {word[c['native_2p5d']['status']]}, optimisation {word[c['optimisation']['status']]}")
    return (f"Profile {stack.profile_id} ({stack.classification}; {stack.value_set} values; digest {str(rep['digest'])[:12]}). "
            'Silicon validation: not established.<br><b>Implemented in the Resistance Explorer:</b> passive R '
            f'(PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL); sheet current K and {j} for a verified selected pair. '
            '<b>Not implemented in the Explorer:</b> EM screening or signoff, MOSFET or semiconductor conduction, native 2.5D, '
            f'optimisation.<br><i>General profile capabilities, used only by the other workflows:</i> {general}.')


EXPLORER_SCOPE_LINE = ('<span style="color:#2e7d32"><b>Explorer scope:</b> PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL; R does not depend '
                       'on the excitation. Selected-pair fields: {fields}. No device operating point, no semiconductor conduction '
                       'and no EM evaluation in this workflow.</span>')


def explorer_scope_line(current_ma):
    f = (f'physical current {current_ma:.4g} mA from A to B' if current_ma and current_ma > 0 else
         'normalised (1 V between A and B; not a physical operating point)')
    return EXPLORER_SCOPE_LINE.format(fields=f)


def _nums(part):
    return [float(x) for x in re.split(r'[,\s]+', part.strip()) if x]


def parse_rects(text, what='rectangles'):
    """'x0,y0,x1,y1; ...' (um) -> [[x0,y0,x1,y1]] with x0<x1, y0<y1 (corners may be given in any order)."""
    out = []
    for part in (text or '').split(';'):
        if not part.strip():
            continue
        try:
            v = _nums(part)
        except ValueError:
            raise ValueError(f'{what}: {part.strip()!r} is not four numbers x0, y0, x1, y1 (um)')
        if len(v) != 4 or not all(math.isfinite(x) for x in v):
            raise ValueError(f'{what}: {part.strip()!r} is not four numbers x0, y0, x1, y1 (um)')
        x0, x1 = sorted(v[0::2]); y0, y1 = sorted(v[1::2])
        if x1 <= x0 or y1 <= y0:
            raise ValueError(f'{what}: {part.strip()!r} has zero width or height')
        out.append([x0, y0, x1, y1])
    return out


def format_rects(rects):
    return '; '.join(', '.join(f'{v:g}' for v in r) for r in rects or [])


def parse_markers(text, conductors):
    """'9000/0:Metal3; 9001/0:Metal1' -> [[gds, conductor]]."""
    out = []
    for part in (text or '').split(';'):
        if not part.strip():
            continue
        bits = [b.strip() for b in part.split(':')]
        if len(bits) != 2 or not GDS.match(bits[0]) or bits[1] not in conductors:
            raise ValueError(f'markers: {part.strip()!r} must be "layer/datatype:Conductor" (conductors: {", ".join(conductors)})')
        out.append([bits[0], bits[1]])
    return out


def parse_labels(text, conductors):
    """'63/25:Metal3:0.5; ...' -> [[label gds, conductor, side_um]]."""
    out = []
    for part in (text or '').split(';'):
        if not part.strip():
            continue
        bits = [b.strip() for b in part.split(':')]
        try:
            side = float(bits[2]) if len(bits) == 3 else None
        except ValueError:
            side = None
        if len(bits) != 3 or not GDS.match(bits[0]) or bits[1] not in conductors or not side or side <= 0:
            raise ValueError(f'labels: {part.strip()!r} must be "layer/datatype:Conductor:side_um"')
        out.append([bits[0], bits[1], side])
    return out


def parse_manual(text, conductors):
    """'Metal3:10,5,0.5; ...' -> [[conductor, x, y, side]] (square footprint centred at x, y)."""
    out = []
    for part in (text or '').split(';'):
        if not part.strip():
            continue
        if ':' not in part:
            raise ValueError(f'manual candidates: {part.strip()!r} must be "Conductor:x,y,side" (um)')
        c, rest = part.split(':', 1)
        c = c.strip()
        try:
            v = _nums(rest)
        except ValueError:
            v = []
        if c not in conductors or len(v) != 3 or v[2] <= 0 or not all(math.isfinite(x) for x in v):
            raise ValueError(f'manual candidates: {part.strip()!r} must be "Conductor:x,y,side" (um)')
        out.append([c] + v)
    return out


def format_markers(items):
    return '; '.join(':'.join(str(x) if not isinstance(x, float) else f'{x:g}' for x in it) for it in items or [])


def format_manual(items):
    return '; '.join(f'{c}:{x:g},{y:g},{s:g}' for c, x, y, s in items or [])


# ================================================================================================ map colours
def _ramp(t):
    """Perceptually ordered blue -> yellow ramp (low R = dark blue, high R = yellow); t in [0, 1]."""
    stops = [(0.0, (0x30, 0x12, 0x8a)), (0.33, (0x21, 0x91, 0x8c)), (0.66, (0x5e, 0xc9, 0x62)), (1.0, (0xfd, 0xe7, 0x25))]
    t = min(max(t, 0.0), 1.0)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            r, g, b = (int(round(a + u * (b_ - a))) for a, b_ in zip(c0, c1))
            return (r << 16) | (g << 8) | b
    return 0xfde725


def map_scale(values, nbins=8, log=False):
    """Bins over the OK values only (discrete footprints; no interpolation). Returns dict(edges, colours, unit, log)."""
    vals = [v for v in values if v is not None and math.isfinite(v) and v > 0]
    if not vals:
        return dict(edges=[], colours=[], unit='ohm', log=False, n=0)
    lo, hi = min(vals), max(vals)
    if hi <= lo * (1 + 1e-12):
        hi = lo * (1 + 1e-6) if lo > 0 else lo + 1e-12
    if log and lo > 0:
        a, b = math.log10(lo), math.log10(hi)
        edges = [10 ** (a + (b - a) * k / nbins) for k in range(nbins + 1)]
    else:
        log = False
        edges = [lo + (hi - lo) * k / nbins for k in range(nbins + 1)]
    colours = [_ramp((k + 0.5) / nbins) for k in range(nbins)]
    return dict(edges=edges, colours=colours, unit='ohm', log=log, n=len(vals))


def colour_of(scale, value):
    e = scale['edges']
    if not e or value is None:
        return None
    for k in range(len(e) - 1):
        if value <= e[k + 1] or k == len(e) - 2:
            return scale['colours'][k]
    return scale['colours'][-1]


def legend_html(scale, layer_text, reference_text):
    rows = [f'<b>Resistance map</b> (PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL; reference {reference_text}; layer {layer_text}); '
            f'discrete values on evaluated footprints only, no interpolation. Scale {"log" if scale.get("log") else "linear"}, '
            f'{scale.get("n", 0)} OK values:']
    e = scale.get('edges') or []
    cells = []
    for k, c in enumerate(scale.get('colours') or []):
        cells.append(f'<span style="background:#{c:06x}">&nbsp;&nbsp;&nbsp;&nbsp;</span> {e[k]:.4g} - {e[k + 1]:.4g} Ω')
    rows.append('<br>'.join(cells) if cells else '(no OK value on this layer)')
    rows.append('<br>'.join(f'<span style="background:#{STATE_COLOURS[s]:06x}">&nbsp;&nbsp;&nbsp;&nbsp;</span> {t}' for s, t in STATE_LEGEND))
    return '<br>'.join(rows)


# ================================================================================================ freshness
def stale_reasons(frozen, current):
    """frozen / current: dict(layout_key, snapshot, file_sha256, profile_digest, operator_digest). Every difference and every
    missing value (cannot be verified) is a reason (fail closed)."""
    if not frozen:
        return ['no analysis input is frozen']
    why = []
    names = dict(layout_key='another layout or cell is selected', snapshot='the solve-relevant geometry changed (incl. unsaved edits) '
                 'or cannot be verified', file_sha256='the layout file on disk changed', profile_digest='the technology profile '
                 'or value set changed', operator_digest='mesh, footprint, layer, ROI, marker, label or candidate settings changed')
    for k, text in names.items():
        a, b = frozen.get(k), (current or {}).get(k)
        if k == 'snapshot' and (a is None or b is None):
            why.append(text); continue
        if a != b:
            why.append(text)
    return why


# ================================================================================================ text
def short_of(disc):
    return dict((disc or {}).get('short_ids') or {})


def result_text(res, short):
    s = lambda i: short.get(i, i[:9])
    lines = [f"RESISTANCE EXPLORER - {' / '.join(sv.LABELS)} - backend {sv.BACKEND}", sv.SCOPE_STATEMENT]
    if res.get('completion') == 'REFUSED_PREFLIGHT':
        lines.append('REFUSED by the preflight (nothing was assembled or solved):')
        lines += [f' - {x}' for x in res.get('refusals', [])]
        return '\n'.join(lines)
    cov = res.get('coverage') or {}
    m = res.get('model') or {}
    lines.append(f"Completion: {res.get('completion')}" + (f" ({res.get('cancel_reason')})" if res.get('cancel_reason') else ''))
    lines.append(f"Coverage: {cov.get('requested_pairs')} requested pairs; {cov.get('attempted_classifications')} classified; "
                 f"{cov.get('electrical_solves')} electrical solves (M); {cov.get('reused_from_earlier_run', 0)} reused from an "
                 f"earlier run on the same operator; {cov.get('cancelled', 0)} CANCELLED (not attempted)")
    lines.append('By status: ' + ', '.join(f'{k} {v}' for k, v in sorted((cov.get('by_status') or {}).items())))
    if m:
        lines.append(f"Common mesh: {m.get('nodes')} rows, {m.get('triangles')} triangles, {m.get('vias')} vias, h {m.get('mesh', {}).get('mesh_size_um')} um; "
                     f"{'operator reused from the session cache (identity verified)' if m.get('cache_hit') else 'assembled'} "
                     f"({m.get('build_s', 0):.1f} s); preflight estimate {res['preflight']['estimate']['rows']} rows")
    for g in res.get('rankings') or []:
        comp = '; '.join(f'{x[0]} {x[1]:g} um2' + (f' set {x[2]}' if x[2] else '') for x in (g['comparability'] or []))
        lines.append(f"Ranking ({g['n']} OK pairs; footprints {comp}; {g['near_tie_groups']} near-tie group(s), tol {res.get('tie_rel_tolerance'):g}):")
        for r in g['ranked'][:40]:
            lines.append(f"  {r['rank']:3d}. {s(r['a'])}-{s(r['b'])}  R = {r['R']:.6g} ohm" + ('' if r['order_resolved'] else f"  [near tie {r['tie_group']}]"))
        if len(g['ranked']) > 40:
            lines.append(f"  ... {len(g['ranked']) - 40} more (see the pair table / export)")
    nr = {}
    for r in res.get('records') or []:
        if r['status'] != 'OK':
            nr.setdefault(r['status'], []).append(f"{s(r['a'])}-{s(r['b'])}")
    for k, v in sorted(nr.items()):
        lines.append(f"Not ranked - {k} ({sv.STATUS_TEXT.get(k, k)}): {', '.join(v[:20])}" + (' ...' if len(v) > 20 else ''))
    lines.append('Tie basis: ' + sv.TIE_BASIS)
    lines.append('Limitations: ' + ' '.join(LIMITATIONS))
    return '\n'.join(lines)


def pair_text(rec, short):
    s = lambda i: short.get(i, i[:9])
    lines = [f"SELECTED PAIR {s(rec['a'])}-{s(rec['b'])}: {rec['pair_class']} / {rec['status']}"]
    cm = rec.get('common_mesh')
    if cm:
        lines.append(f"Common mesh (Explorer, M): R = {cm['R_ohm']:.6g} ohm; residual {cm['residual']:.1e}, KCL {cm['kcl_free_rows_normalised']:.1e}, "
                     f"terminal balance {cm['terminal_balance']:.1e}, energy {cm['energy_residual_relative']:.1e}; {cm['rows']} rows, h {cm['mesh_um']} um")
    p = rec.get('production')
    if p:
        if p.get('status') == 'OK':
            lines.append(f"Production manual extraction (derived copy {p['derived_copy']['path']}, sha {p['derived_copy']['sha256'][:12]}): "
                         f"R = {p['R_ohm']:.6g} ohm on its own mesh ({p['triangles']} triangles)")
            lines.append(f"Measured relative difference (common mesh - production) / production = {p['measured_relative_difference']:+.3e}. "
                         + p['difference_note'])
        else:
            lines.append(f"Production manual extraction: {p.get('status')} {'; '.join(p.get('diagnostics') or [])}")
    lc = rec.get('loss_contributions')
    if lc:
        lines.append('Loss contributions of this excitation: ' + ', '.join(f'{g} {100 * v:.1f} %' for g, v in lc['per_layer'].items())
                     + f", vias {100 * lc['vias']:.1f} % ({lc['note']})")
    f = rec.get('fields')
    if f:
        lines.append(f"Fields: {'physical current' if f['physical'] else '1 V NORMALISATION (set a current for physical fields)'}; "
                     f"volume current J: {f['volume_current']}. Raw element maxima are not converged at singular points "
                     f"(flags shown by the field viewer).")
    return '\n'.join(lines)


# ================================================================================================ export bundle
def write_bundle(directory, *, config, discovery, result=None, pair=None, provenance=None):
    """Writes the machine-readable bundle; returns {name: sha256}. Never writes into a GDS file."""
    d = Path(directory); d.mkdir(parents=True, exist_ok=True)
    files = {}

    def put(name, obj, text=False):
        p = d / name
        data = obj if text else json.dumps(obj, indent=1, default=str) + '\n'
        p.write_text(data, encoding='utf8', newline='\n')
        files[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    common = dict(labels=list(sv.LABELS), scope_statement=sv.SCOPE_STATEMENT, limitations=LIMITATIONS, provenance=provenance or {})
    put('explorer_settings.json', config)
    if discovery is not None:
        put('candidates.json', dict(sv.candidates_table(discovery), **common))
    if result is not None:
        short = short_of(discovery)
        put('result.json', dict(result, **common, short_ids=short))
        put('pairs.csv', sv.pair_table_csv(result, short), text=True)
        ids = [c['stable_id'] for c in (discovery or {}).get('candidates', []) if any(c['stable_id'] in (r['a'], r['b']) for r in result.get('records', []))]
        if result.get('mode') in ('exhaustive', 'role'):
            put('resistance_matrix.json', dict(sv.resistance_matrix(result, ids), short_ids=short, **common))
        if result.get('mode') == 'map':
            put('resistance_map.json', dict(sv.resistance_map(result, discovery), **common))
    if pair is not None:
        put('selected_pair.json', dict(pair, **common))
    put('MANIFEST.json', dict(schema='peoc.explorer_export/1', files=files, verification_status=dict(
        coverage=(result or {}).get('coverage'), completion=(result or {}).get('completion'),
        selected_pair_production=((pair or {}).get('production') or {}).get('status')), **common))
    return files
