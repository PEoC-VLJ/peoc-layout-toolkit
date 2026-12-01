"""Drain-side Metal3 cut-set capacity proof (SA-008 WP3; accepted argument SA-007 erratum E1).

The drain is the terminal whose external current I_D is prescribed (fixed-current solve), so KCL on the
drain-pad side region Omega needs no assumption on gate/body leakage:

    I_D = I_C1 + I_C2,     |I_D| <= |I_C1| + |I_C2| <= Ilim(C1) + Ilim(C2)    if both sections pass EM,

with C1 the chord through the lead of the pad-adjacent drain stripe (above its top Via2 row) and C2 the
chord through the drain header at the centre of the first source column. If |I_D| (lower bound, setpoint
tolerance) strictly exceeds the capacity Ilim(C1, w1_max) + Ilim(C2, H_MAX) for every design of the family,
at least one of the two sections fails the published Metal3 limit for EVERY design: INFEASIBLE_PROVEN.
A bound that is not exceeded proves nothing (NOT_DECIDED_BY_BOUND). Any failed precondition: UNSUPPORTED.

Preconditions are checked on the actual geometry (source GDS, the maximal admissible union U of the stage
and every given candidate GDS), never assumed from a benchmark name:
  T1 no stack conductor/cut above Metal3 is drawn (no alternative upper-metal path);
  T2 the drain marker lies inside the D pad and touches no lower conductor (injection into Metal3 only);
  T3 every Via2 cut lies inside a comb stripe, none under the pads or in the header bands; C1 lies above
     the top Via2 row of the pad-adjacent drain stripe and below the drain header;
  T4 cutting C1 and C2 separates the pad-side region Omega (contains the D pad) from every Via2 cut; C2
     meets the drain net in a single header chord;
  T5 chord widths are within [w_min, w_max] and the active technology's Metal3 rule is the same
     current-per-width rule at both widths (SG13G2: 2 mA/um, width > 0.30 um).
Scope: Metal3 sections only; not a reliability statement. Distinct from sampled EM_FAIL, EM_PASS_IN_
DECLARED_SCOPE, EM_UNKNOWN, NO_FEASIBLE_CANDIDATE_FOUND and search termination."""
from __future__ import annotations

from pathlib import Path

import klayout.db as db

from . import geometry as G

METHOD = 'drain-side Metal3 cut set C1 + C2 (KCL on the drain pad side; SA-007 E1)'
SETPOINT_REL_TOL = 1e-6
DRAIN_MARKER = '9000/0'
STATUSES = ('INFEASIBLE_PROVEN', 'NOT_DECIDED_BY_BOUND', 'UNSUPPORTED')


def _ld(s):
    a, b = s.split('/')
    return int(a), int(b)


def _region(ly, top, ld):
    li = ly.find_layer(*_ld(ld)) if isinstance(ld, str) else ly.find_layer(*ld)
    return db.Region() if li is None else db.Region(top.begin_shapes_rec(li))


def maximal_union(struct, family):
    """U: pads + stripes + both header bands at H_MAX over [0, WA] + (stage 2) every extension box the
    generator can draw at e_max inside the envelope. Every design d of the family has F <= M3(d) <= U."""
    U = db.Region()
    for b in [struct.pads['S'], struct.pads['D']] + [(s.x0, s.y0, s.x1, s.y1) for s in struct.stripes]:
        U.insert(G._box(*b))
    U.insert(G._box(0, struct.y_sh - G.H_MAX_UM, struct.wa, struct.y_sh)); U.insert(G._box(0, struct.y_dh, struct.wa, struct.y_dh + G.H_MAX_UM))
    if family.stage == 2:
        emax = G.e_max(struct)
        for s in struct.stripes:
            for xa, xb in ((s.x0 - emax, s.x0), (s.x1, s.x1 + emax)):
                if xa >= -1e-9 and xb <= struct.wa + 1e-9 and s.lead and s.lead[1] > s.lead[0]:
                    U.insert(G._box(G.snap(xa), s.lead[0], G.snap(xb), s.lead[1]))
    return U.merged()


def topology(m3, v2, struct, label):
    """Cut test on one Metal3 region (DBU): chords, separation of Omega from all Via2 cuts."""
    out = dict(layout=label, ok=False)
    dpad = db.Region(G._box(*struct.pads['D']))
    dnet = [p for p in m3.merged().each() if not (db.Region(p) & dpad).is_empty()]
    if len(dnet) != 1:
        out['reason'] = f'drain pad touches {len(dnet)} Metal3 components'
        return out
    net = db.Region(dnet[0])
    last, src = struct.stripes[-1], struct.stripes[-2]
    xc = G.to_dbu((src.x0 + src.x1) / 2)
    yc1 = G.to_dbu((last.lead[0] + last.lead[1]) / 2)
    BIG = 10 ** 9
    v_iv = sorted((p.bbox().bottom, p.bbox().top) for p in (net & db.Region(db.Box(xc, -BIG, xc + 1, BIG))).each())
    h_iv = sorted((p.bbox().left, p.bbox().right) for p in (net & db.Region(db.Box(-BIG, yc1, BIG, yc1 + 1))).each())
    c1 = [iv for iv in h_iv if iv[1] >= G.to_dbu(last.x1) - 1]
    if len(c1) != 1 or not v_iv:
        out['reason'] = f'chords not found (C1 candidates {len(c1)}, C2 intervals {len(v_iv)})'
        return out
    c1 = c1[0]
    cut = db.Region(db.Box(c1[0] - 2, yc1 - 1, c1[1] + 2, yc1 + 1)) + db.Region(db.Box(xc - 1, v_iv[0][0] - 2, xc + 1, v_iv[0][1] + 2))
    omega = [p for p in (net - cut).merged().each() if not (db.Region(p) & dpad).is_empty()]
    if len(omega) != 1:
        out['reason'] = f'pad-side region has {len(omega)} components'
        return out
    om = db.Region(omega[0])
    vin, vcut = (v2 & om).count(), (v2 & cut).count()
    single = len(v_iv) == 1 and v_iv[0][0] == G.to_dbu(struct.y_dh)
    out.update(x_c_um=xc * G.DBU, y_c1_um=yc1 * G.DBU, c1_width_um=(c1[1] - c1[0]) * G.DBU, c2_width_um=(v_iv[0][1] - v_iv[0][0]) * G.DBU,
               c2_intervals=len(v_iv), c2_single_header_chord=single, via2_in_omega=vin, via2_on_cuts=vcut,
               omega_area_um2=om.area() * G.DBU ** 2, ok=vin == 0 and vcut == 0 and single)
    if not out['ok']:
        out['reason'] = ('Via2 inside the pad-side region or on a cut' if vin or vcut else 'C2 is not a single header chord')
    return out


def _unsupported(base, reason, **kw):
    base.update(status='UNSUPPORTED', reason=reason, **kw)
    base['explanation'] = f'No capacity proof: {reason}. This says nothing about EM feasibility either way.'
    return base


def drain_capacity_proof(struct, family, current_a, *, stack, drive='fixed_current', setpoint_rel_tol=SETPOINT_REL_TOL,
                         candidate_gds=(), drain_marker=DRAIN_MARKER):
    """Structured proof record for one prescribed drain current (A, either sign)."""
    base = dict(method=METHOD, stage=family.stage, drive=drive, current_a=float(current_a), setpoint_relative_tolerance=setpoint_rel_tol,
                units=dict(current='A', width='um', limit='A'), source_gds=str(struct.gds), source_sha256=struct.gds_sha256,
                scope='Metal3 sections C1, C2 of the drain net; every design of the declared family (stage, H in [H_MIN, H_MAX], '
                      'extensions in [0, e_max], fixed pads/stripes/vias/lower layers); not a reliability statement',
                preconditions={})
    pre = base['preconditions']
    if drive != 'fixed_current':
        return _unsupported(base, 'the drain current is not prescribed (fixed-voltage drive): KCL on Omega needs a prescribed I_D')
    m3c = stack.conductors.get('Metal3')
    via2 = next((c for c in stack.cuts.values() if c.lower == 'Metal2' and c.upper == 'Metal3'), None)
    if m3c is None or via2 is None:
        return _unsupported(base, 'the active technology has no Metal3 / Via2 definition')
    names = list(stack.conductors)
    above = set(names[names.index('Metal3') + 1:])
    below = names[:names.index('Metal3')]
    above_layers = {n: stack.conductors[n].gds for n in above}
    above_layers.update({n: c.gds for n, c in stack.cuts.items() if c.lower in above | {'Metal3'}})
    ly = db.Layout(); ly.read(str(struct.gds)); top = ly.top_cell()
    t1 = {n: _region(ly, top, g).count() for n, g in sorted(above_layers.items())}
    pre['T1_no_upper_metal_path'] = dict(ok=all(v == 0 for v in t1.values()), shapes=t1)
    mark = _region(ly, top, drain_marker)
    dpad = db.Region(G._box(*struct.pads['D']))
    low = {n: (mark & _region(ly, top, stack.conductors[n].gds)).area() * G.DBU ** 2 for n in below}
    pre['T2_drain_injection_metal3_only'] = dict(ok=not mark.is_empty() and (mark - dpad).is_empty() and all(v == 0 for v in low.values()),
                                                 marker=drain_marker, marker_shapes=mark.count(), inside_D_pad=(mark - dpad).is_empty(),
                                                 overlap_lower_conductors_um2=low)
    v2 = _region(ly, top, via2.gds)
    stripes = db.Region(); [stripes.insert(G._box(s.x0, s.y0, s.x1, s.y1)) for s in struct.stripes]
    band = db.Region(G._box(0, struct.y_sh - G.H_MAX_UM, struct.wa, struct.y_sh)) + db.Region(G._box(0, struct.y_dh, struct.wa, struct.y_dh + G.H_MAX_UM))
    pads = db.Region(G._box(*struct.pads['S'])) + dpad
    last = struct.stripes[-1]
    shape_ok = last.net == 'D' and struct.stripes[-2].net == 'S' and abs(last.x1 - struct.wa) < 1e-9 and bool(last.lead)
    top_via = max((b for _, b in last.via_rows), default=None)
    yc1 = (last.lead[0] + last.lead[1]) / 2 if last.lead else None
    pre['T3_via2_and_chord_placement'] = dict(
        ok=shape_ok and (v2 - stripes).is_empty() and (v2 & pads).is_empty() and (v2 & band).is_empty() and top_via is not None
        and top_via < yc1 < struct.y_dh, via2_cuts=v2.count(), outside_stripes=(v2 - stripes).count(), under_pads=(v2 & pads).count(),
        in_header_bands=(v2 & band).count(), pad_adjacent_drain_stripe_ok=shape_ok, last_stripe_top_via_um=top_via, y_c1_um=yc1)
    if not pre['T3_via2_and_chord_placement']['ok'] or not pre['T1_no_upper_metal_path']['ok'] or not pre['T2_drain_injection_metal3_only']['ok']:
        failed = [k for k, v in pre.items() if not v['ok']]
        return _unsupported(base, f'precondition(s) {", ".join(failed)} not met on the source geometry')
    U = maximal_union(struct, family)
    topo = [topology(_region(ly, top, m3c.gds), v2, struct, 'source'), topology(U, v2, struct, f'maximal admissible union (stage {family.stage})')]
    for c in candidate_gds:
        l2 = db.Layout(); l2.read(str(c)); t2 = l2.top_cell()
        topo.append(topology(_region(l2, t2, m3c.gds), _region(l2, t2, via2.gds), struct, Path(c).name))
    w_last = last.x1 - last.x0
    ext = G.e_max(struct) if family.stage == 2 else 0.0
    w1max, w2max = w_last + ext, G.H_MAX_UM
    widths_ok = all(t['ok'] and t['c1_width_um'] <= w1max + 1e-6 and t['c2_width_um'] <= w2max + 1e-6 for t in topo)
    pre['T4_topology'] = dict(ok=all(t['ok'] for t in topo), layouts=topo)
    lims = {k: _lim(m3c, w) for k, w in (('C1_min', w_last), ('C1_max', w1max), ('C2_min', G.H_MIN_UM), ('C2_max', w2max))}
    same_rule = all(l['status'] == 'OK' and l['kind'] == 'A_current_per_width' for l in lims.values()) and \
        len({l['rule_value'] for l in lims.values()}) == 1
    pre['T5_widths_and_rule'] = dict(ok=widths_ok and same_rule, w_C1_max_um=w1max, w_C2_max_um=w2max, w_last_drain_stripe_um=w_last,
                                     e_max_um=ext, rule=lims['C1_max'].get('rule'), rule_value_mA_per_um=lims['C1_max'].get('rule_value'),
                                     applies_when=lims['C1_max'].get('applies_when'), same_rule_at_min_and_max=same_rule)
    failed = [k for k, v in pre.items() if not v['ok']]
    if failed:
        return _unsupported(base, f'precondition(s) {", ".join(failed)} not met')
    cap = (lims['C1_max']['limit_mA'] + lims['C2_max']['limit_mA']) * 1e-3
    need = abs(float(current_a)) * (1.0 - setpoint_rel_tol)
    proven = need > cap
    base.update(status='INFEASIBLE_PROVEN' if proven else 'NOT_DECIDED_BY_BOUND', capacity_a=cap, required_current_lower_bound_a=need,
                ratio=need / cap, chords=dict(C1=f'lead of the pad-adjacent drain stripe (w <= {w1max:.4g} um)',
                                              C2=f'drain header at the first source column centre (h <= {w2max:.4g} um)'))
    if proven:
        base['explanation'] = (f'|I_D| >= {need * 1e3:.4g} mA exceeds the Metal3 capacity {cap * 1e3:.4g} mA of the two drain-side '
                               f'sections ({lims["C1_max"]["rule"]}, {lims["C1_max"]["rule_value"]} mA/um): every Metal3 shape of this '
                               f'family (stage {family.stage}) violates the Metal3 EM limit at this current (ratio {need / cap:.3g}).')
    else:
        base['explanation'] = (f'|I_D| = {need * 1e3:.4g} mA does not exceed the capacity bound {cap * 1e3:.4g} mA: the bound does not '
                               'decide EM feasibility (a non-exceeded bound never proves feasibility).')
    return base


def _lim(conductor, w):
    from ..resistance import em_screening as em
    return em.metal_limit(conductor, w)
