"""SA-013 WP1 helper: measure the per-structure geometry of a PS_NG-family layout (straps, buses, via sites, comb).

Usage: python tools/sa013/geometry_probe.py <gds> -> JSON on stdout. Read-only.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import klayout.db as db  # noqa: E402

from klayout_power_switch_extractor.multilayer import resources as R  # noqa: E402


def boxes(region, dbu):
    return [(b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu) for b in (p.bbox() for p in region.each())]


def probe(gds):
    ly, top, l2n, nets, lay = R.extract_nets(gds)
    dbu = ly.dbu
    out = dict(gds=str(gds), sha256=R.sha256(gds))
    act = R._region(ly, top, R.DEVICE['Activ']).merged()
    pcell_m1 = R._pcell_region(ly, top, R.ROUTING['Metal1'])
    out['active_boxes_um'] = sorted(boxes(act, dbu))
    per = {}
    for net in ('S', 'D'):
        n = nets[net]
        m1 = l2n.shapes_of_net(n, lay['Metal1'], True).merged()
        m2 = l2n.shapes_of_net(n, lay['Metal2'], True).merged()
        m3 = l2n.shapes_of_net(n, lay['Metal3'], True).merged()
        v1 = l2n.shapes_of_net(n, lay['Via1'], True).merged()
        v2 = l2n.shapes_of_net(n, lay['Via2'], True).merged()
        # straps: Metal1 polygons of this net that overlap active (device straps), PCell part and full width
        straps = []
        for p in m1.each():
            b = p.bbox()
            if (db.Region(p) & act).is_empty():
                continue
            pc = db.Region(p) & pcell_m1
            pcb = pc.bbox()
            cuts = [q for q in v1.each() if not (db.Region(q) & db.Region(p)).is_empty()]
            straps.append(dict(x_centre_um=round((b.left + b.right) / 2 * dbu, 4), width_um=round(b.width() * dbu, 4),
                               y_um=[b.bottom * dbu, b.top * dbu], pcell_width_um=round(pcb.width() * dbu, 4),
                               via1_cuts=len(cuts),
                               via1_y_um=[min(q.bbox().bottom for q in cuts) * dbu, max(q.bbox().top for q in cuts) * dbu] if cuts else None))
        straps.sort(key=lambda s: s['x_centre_um'])
        buses = [b for b in boxes(m2, dbu)]
        m3b = boxes(m3, dbu)
        # Via2 per crossing: group cuts by the Metal3 polygon above them
        cross = []
        for p in m3.each():
            cuts = [q for q in v2.each() if not (db.Region(q) & db.Region(p)).is_empty()]
            if cuts:
                xs = sorted({q.bbox().left for q in cuts}); ys = sorted({q.bbox().bottom for q in cuts})
                cross.append(dict(m3_bbox_um=[v * dbu for v in (p.bbox().left, p.bbox().bottom, p.bbox().right, p.bbox().top)],
                                  cuts=len(cuts), columns=len(xs), rows=len(ys)))
        per[net] = dict(straps=straps, metal2_polygons_um=buses, metal3_polygon_bboxes_um=m3b, via2_groups=cross,
                        strap_width_hist=dict(Counter(s['width_um'] for s in straps)),
                        pcell_width_hist=dict(Counter(s['pcell_width_um'] for s in straps)),
                        via1_per_strap_hist=dict(Counter(s['via1_cuts'] for s in straps)))
    xs = sorted(s['x_centre_um'] for net in per for s in per[net]['straps'])
    pitches = Counter(round(b - a, 4) for a, b in zip(xs, xs[1:]))
    out['strap_pitch_hist_um'] = dict(pitches)
    out['nets'] = per
    return out


if __name__ == '__main__':
    print(json.dumps(probe(sys.argv[1]), indent=1, default=str))
