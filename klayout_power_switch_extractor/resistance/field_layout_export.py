"""Non-destructive analysis layout + native KLayout 2.5D script for field maps (SA-004 s.9).

The ORIGINAL GDS is never written. A separate temporary layout receives, per physical
metal layer, the mesh triangles merged per deterministic colour bin (one layer per
(metal, bin)), model-constrained/unknown regions on their own layer, clipped values on
their own layer, and the via cuts binned by EM utilisation (or |I| without an EM report).
A .lyd25 script (official z(...) DSL) extrudes each layer between the elevations of its
metal. Elevations are the profile's DERIVED planar stack values (cumulative published
target thicknesses, s.2.16): reported as derived, never as measured heights. A layer
without elevation data is listed as UNRESOLVED_ELEVATION and not extruded.

The display is a 2.5D rendering of 2-D sheet fields; it is not a volumetric solution
(each sheet quantity is uniform through the metal thickness by construction) and vias
are lumped resistors drawn as prisms.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np

from .field_display import display_records, ColourScale, colour, UNRESOLVED_RGB, CLIP_FRAME_RGB

DBU_UM = 1e-5
METAL_BASE, VIA_BASE = 1000, 3000
UNRESOLVED_OFF, CLIPPED_OFF, OVER_LIMIT_OFF = 90, 91, 92



_SYM = {'sheet_current': '|K|', 'volume_current': '|J|', 'power_density': 'p', 'potential': 'V', 'voltage_drop': 'dV',
        'em_utilisation': 'EM util.'}


def _u(unit):
    """Display unit text (legend labels of the 2.5D layers)."""
    return {'mA/um': 'mA/\u00b5m', 'MA/cm2': 'MA/cm\u00b2', 'uW/um2': '\u00b5W/\u00b5m\u00b2'}.get(unit, unit)

def _stack_index(stack):
    metals = list(stack.conductors.values())
    return {c.gds: i for i, c in enumerate(metals)}, metals


def write_analysis_layout(fs, mode, gds_path, *, scale=None, nbins=12, reference=None, em_report=None, lyd25_path=None,
                          mapping_path=None, title=None, clip_box=None):
    """clip_box (x0, y0, x1, y1): display simplification - only elements whose centroid and vias whose
    centre lie in the box are drawn (recorded in the mapping). The colour scale is still computed from
    the whole field unless a scale is given."""
    import klayout.db as db
    rec = display_records(fs, mode, scale, reference=reference, em_report=em_report, nbins=nbins)
    sc = rec['scale']
    idx, metals = _stack_index(fs.stack)
    ly = db.Layout(); ly.dbu = DBU_UM
    top = ly.create_cell('FIELD_ANALYSIS')
    groups = {}
    area_in = {}
    def inside(x, y):
        return clip_box is None or (clip_box[0] <= x <= clip_box[2] and clip_box[1] <= y <= clip_box[3])
    for r in rec['records']:
        if not inside(float(np.mean(r['xy'][:, 0])), float(np.mean(r['xy'][:, 1]))):
            continue
        mi = idx.get(r['layer'])
        if mi is None:
            continue
        if r['status'] != 'ok':
            off = UNRESOLVED_OFF
        elif r['clipped'] == 'high':
            off = CLIPPED_OFF
        else:
            off = r['bin']
        key = (mi, off)
        groups.setdefault(key, db.Region()).insert(db.Polygon([db.Point(round(x / DBU_UM), round(y / DBU_UM)) for x, y in r['xy']]))
        (ax, ay), (bx, by), (cx, cy) = r['xy']
        area_in[key] = area_in.get(key, 0.0) + abs(0.5 * ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)))
    layers = []
    for (mi, off), reg in sorted(groups.items()):
        num = METAL_BASE + 100 * mi + off
        li = ly.layer(num, 0)
        merged = reg.merged()
        top.shapes(li).insert(merged)
        m = metals[mi]
        if off == UNRESOLVED_OFF:
            label, rgb = 'ideal patch (terminal / via landing, no field)', UNRESOLVED_RGB
            lo = hi = None
        elif off == CLIPPED_OFF:
            label, rgb, lo, hi = f'clipped > {sc.vmax:.4g} {_u(sc.unit)}', CLIP_FRAME_RGB, sc.vmax, None
        else:
            e = sc.edges; lo, hi = float(e[off]), float(e[off + 1])
            label, rgb = f'{_SYM.get(mode, "")} [{lo:.3g}, {hi:.3g}) {_u(sc.unit)}'.strip(), sc.bin_colours()[off]
        layers.append(dict(gds=f'{num}/0', metal=m.name, metal_gds=m.gds, bin=None if off >= UNRESOLVED_OFF else int(off),
                           kind='unresolved' if off == UNRESOLVED_OFF else ('clipped' if off == CLIPPED_OFF else 'bin'),
                           lo=lo, hi=hi, rgb=f'#{rgb:06x}', label=f'{m.name} {label}', mesh_area_um2=area_in[(mi, off)],
                           layout_area_um2=merged.area() * DBU_UM * DBU_UM,
                           elevation_um=m.elevation_um))
    # vias
    vias = em_report.get('vias') if em_report else fs.vias()
    vscale = ColourScale(0.0, 1.0, False, 10, '-') if em_report else None
    if not em_report:
        imax = max((abs(v['current_a']) for v in vias), default=0.0) or 1.0
        vscale = ColourScale(0.0, imax * 1e3, False, 10, 'mA')
    cut_idx = {c.gds: i for i, c in enumerate(fs.stack.cuts.values())}
    cut_of = {c.gds: c for c in fs.stack.cuts.values()}
    vgroups = {}
    for v in vias:
        ci = cut_idx.get(v['cut_layer'])
        if ci is None or not v.get('outer_um') or not inside(*v['center_um']):
            continue
        val = v.get('utilisation') if em_report else abs(v['current_a']) * 1e3
        if val is None:
            off = UNRESOLVED_OFF
        elif val > vscale.vmax:
            off = OVER_LIMIT_OFF
        else:
            off = int(vscale.bin_of([val])[0][0])
        vgroups.setdefault((ci, off), []).append(v)
    for (ci, off), vs in sorted(vgroups.items()):
        num = VIA_BASE + 100 * ci + off
        li = ly.layer(num, 0)
        for v in vs:
            top.shapes(li).insert(db.Polygon([db.Point(round(x / DBU_UM), round(y / DBU_UM)) for x, y in v['outer_um']]))
        cut = cut_of[vs[0]['cut_layer']]
        lo_m, up_m = fs.stack.conductors[cut.lower], fs.stack.conductors[cut.upper]
        z = None
        if lo_m.elevation_um and up_m.elevation_um:
            z = dict(bottom=lo_m.elevation_um['top'], top=up_m.elevation_um['bottom'], basis='between the DERIVED elevations of its metals')
        if off == OVER_LIMIT_OFF:
            label, rgb, lo, hi = ('over limit (utilisation > 1)' if em_report else f'> {vscale.vmax:.4g} mA'), CLIP_FRAME_RGB, vscale.vmax, None
        elif off == UNRESOLVED_OFF:
            label, rgb, lo, hi = 'no limit (UNKNOWN)', UNRESOLVED_RGB, None, None
        else:
            e = vscale.edges; lo, hi = float(e[off]), float(e[off + 1])
            label, rgb = (f'lumped, EM utilisation [{lo:.3g}, {hi:.3g})' if em_report else f'lumped, |I| [{lo:.3g}, {hi:.3g}) mA'), vscale.bin_colours()[off]
        layers.append(dict(gds=f'{num}/0', metal=cut.name, metal_gds=cut.gds, bin=None if off >= UNRESOLVED_OFF else int(off),
                           kind='via', lo=lo, hi=hi, rgb=f'#{rgb:06x}', label=f'{cut.name} {label}', n_cuts=len(vs), elevation_um=z,
                           cut_ids=[v['cut_id'] for v in vs]))
    ly.write(str(gds_path))
    unresolved_elev = [L['metal'] for L in layers if not L['elevation_um']]
    mapping = dict(schema='peoc.field_layout/1', field_id=fs.field_id, mode=mode, units=sc.unit, legend=sc.legend(),
                   via_legend=vscale.legend(), via_quantity='EM utilisation' if em_report else '|I| (mA)',
                   counts=rec['counts'], dbu_um=DBU_UM, layers=layers, unresolved_elevation=sorted(set(unresolved_elev)),
                   excitation=fs.excitation, title=title, clip_box_um=list(clip_box) if clip_box else None,
                   numerics='display only: values are read from the FieldSolution; binning and rounding to the 1e-5 um display grid do '
                            'not feed back into any computed quantity',
                   elevation_basis='DERIVED planar stack (profile elevation_um): cumulative published target thicknesses, not measured',
                   not_volumetric='2-D sheet fields extruded through the metal thickness; vias are lumped resistors, not 3-D fields')
    if lyd25_path:
        Path(lyd25_path).write_text(lyd25_script(layers, title or f'PEoC SA-004 {mode}'), encoding='utf8')
        mapping['lyd25'] = str(lyd25_path)
    if mapping_path:
        Path(mapping_path).write_text(json.dumps(mapping, indent=1, default=str), encoding='utf8')
    return mapping


def lyd25_script(layers, title):
    body = [f'# {title}', '# Generated by PEoC SA-004 (klayout_power_switch_extractor.resistance.field_layout_export).',
            '# One z() per (metal layer, colour bin); elevations = DERIVED planar stack of the canonical profile.',
            '# Display only - a 2.5D rendering of 2-D sheet fields, not a volumetric field solution.']
    for L in layers:
        z = L['elevation_um']
        l, d = L['gds'].split('/')
        if not z:
            body.append(f'# UNRESOLVED_ELEVATION: {L["label"]} ({L["gds"]}) not extruded')
            continue
        name = L['label'].replace('"', "'")
        body.append(f'z(input({l}, {d}), zstart: {z["bottom"]:.6g}, zstop: {z["top"]:.6g}, color: 0x{L["rgb"][1:]}, name: "{name}")')
    text = '\n'.join(body)
    return ('<?xml version="1.0" encoding="utf-8"?>\n<klayout-macro>\n <description>' + _xml(title) + '</description>\n <version/>\n'
            ' <category>d25</category>\n <prolog/>\n <epilog/>\n <doc/>\n <autorun>false</autorun>\n <autorun-early>false</autorun-early>\n'
            ' <shortcut/>\n <show-in-menu>false</show-in-menu>\n <group-name>d25_scripts</group-name>\n <menu-path>tools_menu.d25.end</menu-path>\n'
            ' <interpreter>dsl</interpreter>\n <dsl-interpreter-name>d25-dsl-xml</dsl-interpreter-name>\n <text>' + _xml(text) +
            '\n</text>\n</klayout-macro>\n')


def _xml(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
