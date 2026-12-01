"""Terminal-footprint conformity gate (SA-008 WP2, finding F-C2).

Intended footprint: the exact boolean (marker AND bound conductor) of a terminal, per connected piece,
in um. Represented patch: the union of the mesh triangles whose three nodes are the terminal's ideal row,
i.e. the region where the P1 solution is exactly equipotential. The gate compares the two by area of the
symmetric difference (klayout.db boolean XOR on an integer grid of GRID_UM), per intended piece:

    pass(piece)  <=>  area(piece XOR represented component) <= GATE_REL * area(piece) + FLOOR_UM * perimeter(piece)

and the topology must match: every represented component overlaps exactly one intended piece and every
piece is covered by exactly one represented component. GATE_REL = 0.5 % is an engineering safeguard on
geometric conformity, declared before the SA-008 runs; it is not a bound on the error of R. The floor
covers grid rounding only (a missing or empty piece gives ~100 % and always fails)."""
from __future__ import annotations

import numpy as np
import klayout.db as db

GATE_REL = 5e-3
GRID_UM = 1e-5
FLOOR_UM = 2e-5
STATUS_OK = 'CONFORMING'


def _poly(outer, holes=()):
    q = lambda ring: [db.Point(int(round(x / GRID_UM)), int(round(y / GRID_UM))) for x, y in ring]
    p = db.Polygon(q(outer))
    for h in holes:
        p.insert_hole(q(h))
    return p


def _uniform_triangles(system, rows):
    """{row: [(3,2) arrays]} for the triangles whose three nodes all map to one of `rows`, per layer."""
    want = set(int(r) for r in rows)
    out = {}
    for blk in system.element_blocks:
        m = blk['map'][blk['tri']]
        same = (m[:, 0] == m[:, 1]) & (m[:, 1] == m[:, 2])
        if not same.any():
            continue
        idx = np.flatnonzero(same)
        r0 = m[idx, 0]
        sel = np.isin(r0, list(want))
        for t, r in zip(idx[sel], r0[sel]):
            out.setdefault((int(r), blk['layer']), []).append(blk['xy'][blk['tri'][t]])
    return out


def landing_patches(network, system):
    """Ideal via-landing patches by row: [dict(row, layer, outer, cut_id)] (model definition: a via landing
    footprint is an ideal patch; landings that touch a terminal patch are contracted into its node)."""
    out = []
    for rec in network.provenance.get('via_branches', []):
        for side in ('lower', 'upper'):
            node = rec.get(f'{side}_node'); lay = rec.get(f'{side}_layer')
            if node is None or not rec.get('outer') or int(node) not in system.index:
                continue
            out.append(dict(row=int(system.index[int(node)]), layer=lay, outer=[tuple(p) for p in rec['outer']], cut_id=rec.get('cut_id')))
    return out


def check(system, terminals, landings=()):
    """terminals: {name: dict(row=int, layer=gds str, pieces=[(outer, holes) in um])}; landings: output of
    landing_patches(). The intended patch of a terminal = its footprint pieces UNION the via-landing patches
    the model contracts into the same node on the same layer (recorded separately as model-merged
    landings, never added silently). Returns dict(status, gate, terminals={name: ...}, failures=[...])."""
    tris = _uniform_triangles(system, [t['row'] for t in terminals.values()])
    by_row = {}
    for l in landings:
        by_row.setdefault((l['row'], l['layer']), []).append(l)
    res, failures = {}, []
    for name, t in terminals.items():
        rep = db.Region()
        for tri in tris.get((int(t['row']), t['layer']), []):
            rep.insert(_poly([(float(x), float(y)) for x, y in tri]))
        rep.merge()
        comps = list(rep.each())
        a_grid = GRID_UM * GRID_UM
        fp = db.Region(); [fp.insert(_poly(o, h)) for o, h in t['pieces']]; fp.merge()
        merged = by_row.get((int(t['row']), t['layer']), [])
        intended = fp.dup(); [intended.insert(_poly(l['outer'])) for l in merged]; intended.merge()
        landing_only = (intended - fp).area() * a_grid
        pieces = list(intended.each())
        rows, topo = [], []
        owner = [[k for k, p in enumerate(pieces) if not (db.Region(c) & db.Region(p)).is_empty()] for c in comps]
        for c, own in zip(comps, owner):
            if len(own) != 1:
                topo.append(f'a represented patch component overlaps {len(own)} intended pieces')
        for k, p in enumerate(pieces):
            mine = db.Region(); [mine.insert(c) for c, own in zip(comps, owner) if own == [k]]
            pr = db.Region(p)
            xor = (pr ^ mine).area() * a_grid
            area = pr.area() * a_grid
            perim = pr.perimeter() * GRID_UM
            ncomp = sum(1 for own in owner if own == [k])
            allowed = GATE_REL * area + FLOOR_UM * perim
            ok = ncomp == 1 and xor <= allowed and area > 0
            if ncomp != 1:
                topo.append(f'intended piece {k} is represented by {ncomp} patch components')
            rows.append(dict(piece=k, intended_area_um2=area, represented_area_um2=mine.area() * a_grid,
                             symmetric_difference_um2=xor, symmetric_difference_relative=xor / area if area else None,
                             floor_um2=FLOOR_UM * perim, allowed_um2=allowed, represented_components=ncomp, conforming=ok))
        a_int = intended.area() * a_grid; a_rep = rep.area() * a_grid
        worst = max((r['symmetric_difference_relative'] or 0.0 for r in rows), default=None)
        ok = bool(rows) and all(r['conforming'] for r in rows) and not topo
        status = STATUS_OK if ok else ('FOOTPRINT_TOPOLOGY' if topo else 'FOOTPRINT_MISMATCH')
        res[name] = dict(status=status, layer=t['layer'], layer_name=t.get('layer_name'), intended_area_um2=a_int, represented_area_um2=a_rep,
                         footprint_area_um2=fp.area() * a_grid, model_merged_landings=len(merged),
                         model_merged_landing_area_um2=landing_only,
                         area_deficit_relative=(a_int - a_rep) / a_int if a_int else None,
                         max_piece_symmetric_difference_relative=worst, pieces=rows, topology_issues=topo)
        if not ok:
            failures.append(name)
    status = STATUS_OK if not failures else ('FOOTPRINT_TOPOLOGY' if any(res[f]['status'] == 'FOOTPRINT_TOPOLOGY' for f in failures)
                                              else 'FOOTPRINT_MISMATCH')
    return dict(status=status, failures=failures, terminals=res,
                gate=dict(max_relative_symmetric_difference=GATE_REL, grid_um=GRID_UM, floor_um_per_um_perimeter=FLOOR_UM,
                          definition='per intended piece: area(piece XOR represented patch) <= 0.5 % area + floor x perimeter; '
                                     'represented patch = mesh triangles whose three nodes are the terminal node; topology must match'))


def message(conf, terminal_label=lambda n: n):
    """One-paragraph user explanation of a failed gate (intended vs meshed area, next action)."""
    out = []
    for name in conf['failures']:
        t = conf['terminals'][name]
        head = f"Terminal {terminal_label(name)} on {t.get('layer_name') or t['layer']}: drawn {t['intended_area_um2']:.4g} µm², meshed {t['represented_area_um2']:.4g} µm²"
        if t['topology_issues']:
            out.append(head + f"; its {len(t['pieces'])} drawn piece(s) are not represented one-to-one by the mesh ("
                       + '; '.join(dict.fromkeys(t['topology_issues'])) + '), e.g. pieces closer than the mesh can resolve are bridged.')
        else:
            out.append(head + f", shape mismatch {100 * (t['max_piece_symmetric_difference_relative'] or 0):.2f} % (limit {100 * GATE_REL:.1f} %).")
    out.append('The mesh does not represent the terminal footprint, so the result is not quantitative. Use one axis-aligned '
               'marker box per terminal (merge or separate nearby pieces), or try a finer mesh; a finer mesh does not always '
               'help (resource limits, unsupported shapes).')
    return ' '.join(out)
