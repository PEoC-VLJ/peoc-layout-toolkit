"""Per-net Metal3 budgets and physical resource tables of the co-design family (SA-012 corrective contract)."""
from __future__ import annotations

from pathlib import Path

import klayout.db as db

from ..optimisation import exact_area as X, geometry as G
from .family import FAMILY, ROOT, VERIFIED

LAYERS = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0))
CLASSIFICATION = dict(
    Cont='intrinsic (official PCell contacts, diffusion sharing)', Metal1='intrinsic (PCell finger straps)',
    Metal2='recipe-determined (S/D buses follow the device height)', Via1='recipe-determined (bus landing)',
    Via2='discretionary (rows under own-net comb stripes; capped in the V2CAP variant)',
    Metal3='budgeted per net (primary contract: equal to the O50 anchor, exact DBU^2)')


def anchor_struct():
    return G.recognise(ROOT / FAMILY['anchor'])


def budgets():
    """Exact per-net Metal3 targets (DBU^2 and um^2) from the anchor's polygons."""
    t = X.exact_targets(anchor_struct())
    return dict(per_net_dbu2=t, per_net_um2={k: v * 1e-6 for k, v in t.items()}, total_um2=sum(t.values()) * 1e-6,
                source=FAMILY['anchor'] + ' (union of Metal3 polygons connected to each pad)')


def resource_table(gds):
    """Measured resources of a layout: area per metal layer (um^2), cut counts, Metal3 per net, bbox."""
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell()
    reg = {}
    for k, (l, d) in LAYERS.items():
        li = ly.find_layer(l, d)
        reg[k] = db.Region(top.begin_shapes_rec(li)).merged() if li is not None else db.Region()
    st = G.recognise(gds) if _recognisable(gds) else None
    m3net = X.net_area_dbu2(reg['Metal3'], st) if st is not None else None
    return dict(gds=str(gds), bbox_um=str(top.dbbox()),
                area_um2={k: reg[k].area() * 1e-6 for k in ('Metal1', 'Metal2', 'Metal3')},
                counts={k: reg[k].count() for k in ('Cont', 'Via1', 'Via2')},
                metal3_by_net_um2={k: v * 1e-6 for k, v in m3net.items()} if m3net else None,
                gates=dict(stripes=(reg['GatPoly'] & reg['Activ']).count()))


def _recognisable(gds):
    try:
        G.recognise(gds); return True
    except G.UnsupportedLayout:
        return False


def organisation_resources():
    """Resource rows of every verified organisation source and deltas against the O50 anchor."""
    rows = {k: resource_table(ROOT / v['gds']) for k, v in VERIFIED.items()}
    a = rows['O50']
    for k, r in rows.items():
        r['delta_vs_O50'] = dict(area_um2={n: r['area_um2'][n] - a['area_um2'][n] for n in r['area_um2']},
                                 counts={n: r['counts'][n] - a['counts'][n] for n in r['counts']})
    return dict(rows=rows, classification=CLASSIFICATION,
                note='Metal3 is matched per net only in the corrected designs; the organisation sources keep total Metal3 '
                     '(per-net differs by +/-34.25 um^2 in O25). Lower-layer resources are frozen per organisation and disclosed; '
                     'strict equal-all-metal is NOT_REPRESENTABLE with this recipe.')
