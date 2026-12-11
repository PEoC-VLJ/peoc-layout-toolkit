"""WP1: physical resource audit of a PS_NG-family layout (exact DBU^2 areas, exact cut counts, per layer and per net).

Nets are extracted from the routing layers only (Metal1-Via1-Metal2-Via2-Metal3, no Cont/Activ/GatPoly, so the device
does not short S and D) and named from the pad labels (D, S on 30/25; G on 10/25; sub! on 8/25). Every polygon is
classified as
  intrinsic      shapes of the official PCell instances (nmos, ptap1): never changed in a fixed-device experiment
  discretionary  shapes drawn in the top cell by the organisation recipe (strap widening, buses, vias, comb, headers, pads)
Metal1 that overlaps the PCell straps (the 0.25 um widening) is counted once: intrinsic area = net region & PCell region,
discretionary area = the rest.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import klayout.db as db

ROUTING = dict(Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0))
DEVICE = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), pSD=(14, 0), nSD=(7, 0), ThickGateOx=(44, 0))
LABELS = dict(Metal1=(8, 25), Metal2=(10, 25), Metal3=(30, 25))
PCELLS = ('nmos', 'ptap1')
METALS = ('Metal1', 'Metal2', 'Metal3')
CUTS = ('Via1', 'Via2')


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _li(ly, ld):
    i = ly.find_layer(*ld)
    return i


def _region(ly, cell, ld, rec=True):
    i = _li(ly, ld)
    if i is None:
        return db.Region()
    return db.Region(cell.begin_shapes_rec(i) if rec else cell.shapes(i))


def _pcell_region(ly, top, ld):
    """Union of the layer's shapes that come from PCell instances (any depth), in top-cell coordinates."""
    i = _li(ly, ld)
    out = db.Region()
    if i is None:
        return out
    it = top.begin_shapes_rec(i)
    while not it.at_end():
        path = it.path()
        names = [ly.cell(e.cell_inst().cell_index).name for e in path]
        if any(n.split('$')[0] in PCELLS for n in names):
            out.insert(it.shape().polygon.transformed(it.trans()))
        it.next()
    return out.merged()


def region_hash(region):
    pts = sorted(str(p) for p in region.merged().each())
    return hashlib.sha256('\n'.join(pts).encode()).hexdigest()


def extract_nets(gds):
    """-> (layout, top, l2n, {net_name: db.Net}, layers {name: l2n layer})."""
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell()
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
    lay = {k: l2n.make_layer(ly.layer(*v), k) for k, v in ROUTING.items()}
    txt = {k: l2n.make_text_layer(ly.layer(*v), k + '_lbl') for k, v in LABELS.items()}
    for k in ROUTING:
        l2n.connect(lay[k])
    l2n.connect(lay['Metal1'], lay['Via1']); l2n.connect(lay['Via1'], lay['Metal2'])
    l2n.connect(lay['Metal2'], lay['Via2']); l2n.connect(lay['Via2'], lay['Metal3'])
    for k in LABELS:
        l2n.connect(lay[k], txt[k])
    l2n.extract_netlist()
    circ = l2n.netlist().circuit_by_name(top.name)
    nets = {}
    for n in circ.each_net():
        nm = n.expanded_name()
        if nm and not nm.startswith('$'):
            nets[{'sub!': 'B'}.get(nm, nm)] = n
    return ly, top, l2n, nets, lay


def resource_table(gds):
    """Exact per-layer / per-net resources with intrinsic vs discretionary split, plus the frozen device identity."""
    ly, top, l2n, nets, lay = extract_nets(gds)
    dbu2 = ly.dbu ** 2
    intr = {k: _pcell_region(ly, top, ROUTING[k]) for k in METALS}
    rows, total = {}, {}
    for net, n in sorted(nets.items()):
        row = {}
        for k in METALS:
            r = l2n.shapes_of_net(n, lay[k], True).merged()
            a = int(r.area()); ai = int((r & intr[k]).area())
            row[k] = dict(area_dbu2=a, area_um2=a * dbu2, intrinsic_dbu2=ai, discretionary_dbu2=a - ai,
                          polygons=r.count(), hash=region_hash(r))
        for k in CUTS:
            r = l2n.shapes_of_net(n, lay[k], True).merged()
            sizes = sorted({(p.bbox().width(), p.bbox().height()) for p in r.each()})
            row[k] = dict(cuts=r.count(), cut_sizes_nm=[list(s) for s in sizes], hash=region_hash(r))
        rows[net] = row
    for k in METALS + CUTS:
        reg = _region(ly, top, ROUTING[k]).merged()
        total[k] = dict(area_dbu2=int(reg.area())) if k in METALS else dict(cuts=reg.count())
        if k in METALS:
            assigned = sum(rows[n][k]['area_dbu2'] for n in rows)
            total[k]['unassigned_dbu2'] = int(reg.area()) - assigned
        else:
            total[k]['unassigned'] = reg.count() - sum(rows[n][k]['cuts'] for n in rows)
    device = {k: region_hash(_region(ly, top, v)) for k, v in DEVICE.items()}
    insts = []
    for inst in top.each_inst():
        c = ly.cell(inst.cell_index)
        params = {}
        if c.is_pcell_variant():
            params = {k: str(v) for k, v in sorted(c.pcell_parameters_by_name().items())}
        insts.append(dict(cell=c.name, trans=str(inst.dcplx_trans), params=params))
    insts.sort(key=lambda d: (d['cell'], d['trans']))
    ident = hashlib.sha256(repr((device, insts, {k: region_hash(intr[k]) for k in METALS})).encode()).hexdigest()
    bb = top.dbbox()
    return dict(gds=str(gds), gds_sha256=sha256(gds), cell=top.name, bbox_um=[bb.left, bb.bottom, bb.right, bb.top],
                nets=rows, totals=total, device_layer_hash=device, pcell_instances=len(insts),
                pcell_instances_by_cell={c: sum(1 for d in insts if d['cell'] == c) for c in sorted({d['cell'] for d in insts})},
                pcell_placements=[d['trans'] for d in insts],
                intrinsic_metal_hash={k: region_hash(intr[k]) for k in METALS}, frozen_device_identity=ident)


def compare(a, b):
    """Per-net, per-layer deltas b - a (area DBU^2, cut counts) and whether the frozen device identity matches."""
    out = dict(frozen_device_identity_equal=a['frozen_device_identity'] == b['frozen_device_identity'], nets={})
    for net in sorted(set(a['nets']) | set(b['nets'])):
        ra, rb = a['nets'].get(net, {}), b['nets'].get(net, {})
        d = {}
        for k in METALS:
            d[k] = (rb.get(k, {}).get('area_dbu2', 0) - ra.get(k, {}).get('area_dbu2', 0))
        for k in CUTS:
            d[k] = (rb.get(k, {}).get('cuts', 0) - ra.get(k, {}).get('cuts', 0))
        out['nets'][net] = d
    return out
