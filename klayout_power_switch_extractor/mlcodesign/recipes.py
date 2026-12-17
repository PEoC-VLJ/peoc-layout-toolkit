"""Deterministic candidate generation of the Multilayer & Via co-design workflow (SA-013 WP6 B).

Audited recipes only (SA-013 WP3, multilayer.proposals): the generator rebuilds the reference Metal1 straps, Via1, Metal2 S/D
buses and Via2 from the recognised reference; Metal3, pads, G/B routing and every device layer stay frozen.

  Contract A (fixed resources; every per-net per-layer area in DBU^2 and per-net per-type cut count equal to the reference)
    A0      generator reconstruction (consistency check)
    A6      analytic two-net S/D Metal2 split from the frozen 1-D current allocation (allocation.split_allocation) with
            per-plateau site-capacity minimum heights; area restored exactly, cut counts trimmed to the reference
    A2      heuristic interlock: S/D boundary moved by one Via2 row pitch (not allocation-derived; a heuristic)
  Contract B (expanded resources; increments within the configured per-net budgets <= the frozen SA-013 limit)
    B_M1    Metal1 straps widened to the legal maximum 0.30 um
    B_M2V2  Metal2 buses extended 1.0 um per net with the Via2 rows this creates
    B_COMB  B_M1 + B_M2V2

Per candidate, four statuses are kept apart (decision s.5): construction legality (rule check of the generator, NOT the
pinned DRC deck), contact/landing representability (multilayer.proposals.landing_bridges: a Via1 landing that touches two
finger contact groups merges distinct PSP pins in the production network -> NOT_REPRESENTABLE, evaluation unavailable),
budget conformity and the DRC/LVS verification status (verification.status_of, byte-exact)."""
from __future__ import annotations

import shutil
from pathlib import Path

RECIPES = dict(
    A0=dict(contract='A', text='A0 generator reconstruction of the reference (consistency check)', kind='reconstruction'),
    A6=dict(contract='A', text='A6 analytic S/D Metal2 split from the frozen-current allocation, site-capacity bounds, exact area',
            kind='analytic_allocation'),
    A2=dict(contract='A', text='A2 heuristic interlock (S/D boundary +/- one Via2 row pitch; heuristic, not allocation-derived)',
            kind='heuristic'),
    B_M1=dict(contract='B', text='B_M1 Metal1 straps at the legal maximum width 0.30 um', kind='expansion'),
    B_M2V2=dict(contract='B', text='B_M2V2 Metal2 buses +1.0 um per net with the Via2 rows created', kind='expansion'),
    B_COMB=dict(contract='B', text='B_COMB = B_M1 + B_M2V2', kind='expansion'))
ALL_LAYERS = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0))
TEXTS = [(8, 25), (10, 25), (30, 25)]


def _counts(ref_gds):
    from ..multilayer import resources as R
    res = R.resource_table(ref_gds)['nets']
    return {n: {k: res[n][k]['cuts'] for k in ('Via1', 'Via2')} for n in ('S', 'D')}


def spec_for(recipe, fam, ref_gds, recorded):
    """-> (spec, allocation info). spec None = the recipe has no feasible construction for this reference (UNSUPPORTED)."""
    from ..multilayer import proposals as P
    if recipe == 'A0':
        return {}, None
    if recipe == 'A6':
        split, alloc = P.split_from_allocation(fam, recorded, h_min=P.capacity_h_min(fam))
        return (None if split is None else {'split': split, 'counts': _counts(ref_gds), 'restore_area': True}), alloc
    if recipe == 'A2':
        row = P.VIA + P.V2SP
        base = fam.bus_y['S'][1]
        split = P.split_spec(fam, [base + (row if n == 'S' else -row) for _, _, n in P.stripe_plateaus(fam)])
        return {'split': split, 'counts': _counts(ref_gds), 'restore_area': True}, dict(delta_um=row)
    if recipe == 'B_M1':
        return {'metal1_width': {'S': 0.30, 'D': 0.30}}, None
    if recipe == 'B_M2V2':
        return {'extend': {'S': 1.0, 'D': 1.0}}, None
    if recipe == 'B_COMB':
        return {'extend': {'S': 1.0, 'D': 1.0}, 'metal1_width': {'S': 0.30, 'D': 0.30}}, None
    raise KeyError(recipe)


def external_preservation(ref, gds):
    """Metal3 (pads, headers, stripes), labels, all G/B routing and the device layers identical to the reference."""
    import klayout.db as db
    from ..multilayer import resources as R

    def load(g):
        ly = db.Layout(); ly.read(str(g)); t = ly.top_cell()
        reg = {k: db.Region(t.begin_shapes_rec(ly.layer(*v))).merged() for k, v in ALL_LAYERS.items()}
        tx = sorted((f'{a}/{b}', s.shape().text.string, s.shape().text.x, s.shape().text.y) for a, b in TEXTS
                    for s in t.begin_shapes_rec(ly.layer(a, b)) if s.shape().is_text())
        return reg, tx
    (ra, ta), (rb, tb) = load(ref), load(gds)
    rr, rc = R.resource_table(ref), R.resource_table(gds)
    gb = all(rr['nets'][n][k] == rc['nets'][n][k] for n in ('G', 'B') for k in rr['nets'][n])
    out = dict(metal3_xor_dbu2=int((ra['Metal3'] ^ rb['Metal3']).area()),
               device_layers_xor_dbu2={k: int((ra[k] ^ rb[k]).area()) for k in ('Activ', 'GatPoly', 'Cont')},
               labels_equal=ta == tb, gate_body_nets_identical=gb,
               frozen_device_identity_equal=rr['frozen_device_identity'] == rc['frozen_device_identity'])
    out['ok'] = (out['metal3_xor_dbu2'] == 0 and not any(out['device_layers_xor_dbu2'].values()) and out['labels_equal']
                 and out['gate_body_nets_identical'] and out['frozen_device_identity_equal'])
    return out


def budget_check(contract, delta, budgets):
    """delta: {net: {layer: DBU^2 | cuts}} vs the reference; budgets in um^2 / cuts. -> (status, reasons, increments)."""
    from .references import DBU2_PER_UM2
    from .scope import AREA_LAYERS, CUT_TYPES, NETS
    why, inc = [], {}
    for n in NETS:
        inc[n] = {}
        for k in AREA_LAYERS + CUT_TYPES:
            v = (delta.get(n) or {}).get(k, 0)
            u = v / DBU2_PER_UM2 if k in AREA_LAYERS else int(v)
            inc[n][k] = u
            b = float(((budgets or {}).get(n) or {}).get(k, 0))
            if contract == 'B' and u < 0:
                why.append(f'{n} {k} decreases by {-u:g} (Contract B adds resources only; no removal or cross-net transfer)')
            elif u > b + (1e-9 if k in AREA_LAYERS else 0):
                why.append(f"{n} {k} increment {u:g} {'um2' if k in AREA_LAYERS else 'cuts'} exceeds the budget {b:g}")
    tot = dict(metal_um2=sum(inc[n][k] for n in NETS for k in AREA_LAYERS), cuts=sum(inc[n][k] for n in NETS for k in CUT_TYPES))
    return ('WITHIN_BUDGET' if not why else 'OVER_BUDGET'), why, dict(per_net=inc, total=tot)


def make_candidate(cfg, recipe, workdir, reg=None):
    """One candidate of the frozen configuration cfg. -> public record (plain data)."""
    from ..codesign.job import candidate_snapshot
    from ..multilayer import proposals as P
    from ..multilayer.resources import sha256
    from . import references as REF
    from .verification import status_of
    org = cfg['organisation']
    meta = RECIPES[recipe]
    ref = REF.reference_gds(org)
    out_dir = Path(workdir) / 'candidates'; out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f'{org}_{recipe}.gds'
    name = f'{org}:{recipe}'
    base = dict(name=name, organisation=org, recipe=recipe, recipe_text=meta['text'], contract=meta['contract'],
                resource_class='fixed' if meta['contract'] == 'A' else 'expanded', evaluable=False)
    fam = P.recognise(ref)
    rec = REF.recorded_point(org)
    try:
        spec, alloc = spec_for(recipe, fam, ref, rec)
    except Exception as exc:
        return dict(base, status='UNSUPPORTED', reasons=[f'recipe construction failed: {type(exc).__name__}: {exc}'])
    if spec is None:
        return dict(base, status='UNSUPPORTED', reasons=[f'analytic allocation infeasible for this reference: {alloc}'])
    r = P.evaluate(ref, spec, dst, rec, contract=meta['contract'])
    d = dict(base, gds=str(dst), gds_sha256=r['gds_sha256'], spec=r['spec'], allocation=P._jsonable(alloc),
             construction=dict(status=r['status'], reasons=list(r['reasons']), rules=r['rules'],
                               scope='construction-level rule check of the generator (proposals.check_rules); NOT the pinned DRC deck'),
             generator_reproduces_reference_resources=r['generator_reproduces_reference_resources'],
             prediction=dict(r['prediction'], label='FROZEN_CURRENT_1D_MODEL (screening prediction; not a measurement)'),
             via_groups=r['via_groups'])
    reasons = list(r['reasons'])
    pres = external_preservation(ref, dst) if r['status'] == 'LEGAL' else None
    d['external_preservation'] = pres
    if pres is not None and not pres['ok']:
        reasons.append('external contact / G-B / device / Metal3 preservation failed')
    bst, bwhy, inc = budget_check(meta['contract'], r['resources']['delta_vs_reference'], cfg.get('budgets'))
    d['budget'] = dict(status=bst, reasons=bwhy, increments=inc)
    br = P.landing_bridges(dst)
    d['representability'] = dict(status='REPRESENTABLE' if not br else 'NOT_REPRESENTABLE', landing_bridges=len(br),
                                 examples=br[:3],
                                 reason=None if not br else f'{len(br)} Via1 landing(s) touch two finger contact groups: the '
                                 'production network would merge distinct PSP pins (terminal-footprint conformity, decision s.5); '
                                 'evaluation unavailable (documented fail-closed limitation)')
    if r['status'] != 'LEGAL' or reasons:
        status = 'REJECTED'
    elif bst != 'WITHIN_BUDGET':
        status = 'OVER_BUDGET'; reasons += bwhy
    elif br:
        status = 'NOT_REPRESENTABLE'; reasons.append(d['representability']['reason'])
    else:
        status = 'LEGAL'
    d.update(status=status, reasons=reasons, evaluable=status == 'LEGAL')
    d['verification'] = status_of(d['gds_sha256'], reg) if status in ('LEGAL', 'NOT_REPRESENTABLE', 'OVER_BUDGET') else \
        dict(status='NOT_VERIFIED', reason=f'candidate {status}')
    if status in ('LEGAL', 'NOT_REPRESENTABLE', 'OVER_BUDGET'):
        d['snapshot'] = candidate_snapshot(dst)
    else:
        dst.unlink(missing_ok=True); d['gds'] = None
    return P._jsonable(d)                               # plain JSON data (the evaluate job is written as JSON)


def reference_candidate(cfg, workdir, reg=None):
    """The pinned reference itself (byte copy): the comparison baseline of every measured delta."""
    from ..codesign.job import candidate_snapshot
    from ..multilayer.resources import sha256
    from . import references as REF
    from .verification import status_of
    org = cfg['organisation']
    src = REF.reference_gds(org)
    out_dir = Path(workdir) / 'candidates'; out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f'{org}_REF.gds'
    shutil.copyfile(src, dst)
    h = sha256(dst)
    return dict(name=f'{org}:REF', organisation=org, recipe='REF', recipe_text='reference (pinned bytes, unchanged)', contract='reference',
                resource_class='reference', gds=str(dst), gds_sha256=h, status='LEGAL' if h == REF.REFERENCES[org]['sha256'] else 'REJECTED',
                reasons=[] if h == REF.REFERENCES[org]['sha256'] else ['copy differs from the pinned reference'],
                evaluable=h == REF.REFERENCES[org]['sha256'], representability=dict(status='REPRESENTABLE', landing_bridges=0),
                budget=dict(status='WITHIN_BUDGET', reasons=[], increments=None), verification=status_of(h, reg),
                prediction=dict(dR_predicted_ohm=0.0, label='reference'), snapshot=candidate_snapshot(dst))
