"""Uniform and legal analytical-taper Metal3 collectors with exact per-net matching (optimisation.exact_area).

A design is identified by (organisation, kind) and fully determined by the verified organisation source and the anchor
budgets, so the same inputs always give the same geometry hash and GDS bytes. Candidate GDS files are written only into a
work directory (never next to, or over, a source layout)."""
from __future__ import annotations

from pathlib import Path

from ..optimisation import exact_area as X, geometry as G
from . import contract
from .family import ROOT, VERIFIED, sha256

KINDS = ('uniform', 'taper')
KIND_TEXT = dict(uniform='uniform collectors (one 5 nm repair jog per net)',
                 taper='legal analytical taper (KKT optimum of the separable header loss, Via2 landing floor, H in [1, 9] um)')


def design_name(org, kind):
    return f'CM_{org}_{kind}'


def make(org, kind, workdir=None):
    """-> dict(name, organisation, kind, status, reasons, geometry_hash, gds, gds_sha256, identity, ...). Writes the GDS
    only when workdir is given and the design is GENERATED."""
    if org not in VERIFIED:
        raise ValueError(f'organisation {org!r} is not a verified organisation of the family')
    if kind not in KINDS:
        raise ValueError(f'kind {kind!r} not in {KINDS}')
    v = VERIFIED[org]
    src = ROOT / v['gds']
    src_sha = sha256(src)
    if src_sha != v['sha256']:
        return dict(name=design_name(org, kind), organisation=org, kind=kind, status='REFUSED',
                    reasons=[f'organisation source changed: {src_sha} != verified {v["sha256"]}'])
    anchor = contract.anchor_struct()
    T = X.exact_targets(anchor)
    s = G.recognise(src)
    fl = X.via_landing_floor(s)
    h = X.uniform_heights(s, T) if kind == 'uniform' else X.taper_heights(s, T, fl['floor_um'])[0]
    if h is None or any(x is None for x in h.values()):
        return dict(name=design_name(org, kind), organisation=org, kind=kind, status='REJECTED', reasons=['taper infeasible for the bounds'])
    cand = X.build(s, T, h, floors=fl['floor_um'], label=design_name(org, kind))
    matched = X.matched_struct(s, T)
    out = dict(name=design_name(org, kind), organisation=org, kind=kind, kind_text=KIND_TEXT[kind], status=cand.status, reasons=cand.reasons,
               geometry_hash=cand.geometry_hash, heights_um=cand.design.h, repair_jog=cand.snapping.get('repair_jog'),
               via2_floor_um=fl['floor_um'], area_error_dbu2={k: round(e * 1e6) for k, e in cand.area_error_by_net.items()},
               targets_dbu2=T, identity=dict(source=v['gds'], source_sha256=src_sha, anchor_sha256=anchor.gds_sha256,
                                             geometry_hash=cand.geometry_hash, contract='SA-012 corrective per-net matched (exact DBU^2)'),
               _struct=s, _matched=matched, _cand=cand)
    if workdir is not None and cand.status == 'GENERATED':
        wd = Path(workdir)
        gds = wd / f'{out["name"]}.gds'
        for p in (src, ROOT / VERIFIED['O50']['gds']):
            if gds.resolve() == p.resolve():
                raise ValueError('refusing to write over a source layout')
        G.write_gds(matched, cand, gds, provenance=dict(label=out['name'], contract=out['identity']['contract']))
        inv = G.check_invariants(matched, gds, family=X.FAMILY_EXACT)
        out.update(gds=str(gds), gds_sha256=sha256(gds), invariants_ok=inv['ok'],
                   invariants_failed=[k for k, c in inv['checks'].items() if not c['ok']])
        out['identity']['gds_sha256'] = out['gds_sha256']
        if not inv['ok']:
            out['status'] = 'REJECTED'; out['reasons'] = out['reasons'] + [f'invariant {k} failed' for k in out['invariants_failed']]
    return out


def public(d):
    """JSON-safe view of a design record (drops the in-memory geometry objects)."""
    return {k: v for k, v in d.items() if not k.startswith('_')}
