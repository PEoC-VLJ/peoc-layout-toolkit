"""SA-006 s.5: topology-aware Metal3 cross-sections and scoped EM evaluation.

The required Metal3 sections are derived from the generated geometry description (header
staircase, stripe spans, via bands) and fixed physical landmarks, independently of the mesh and
of any straight-piece detector, so a candidate cannot look safer by losing a check:

Header (per net). The header is divided into FREE SEGMENTS between consecutive own-net stripe
junctions (stripe + extension x-span). The longitudinal current is constant inside a free
segment, so its utilisation is maximal on its narrowest piece. Every free segment is cut
(i) at the centre of the opposite-net column it contains (fixed landmark, never covered by an
extension because generated metal keeps SPACE_GEN_UM there) and (ii) on both sides of every
station step inside it. This covers every piece of every free segment.

Stripes (per stripe). FREE PIECES are the parts of a stripe outside its Via2 bands (lead piece
between the header and the first band, pieces between bands). Each is cut at its midpoint
(fixed landmark) and on both sides of every width change (end of an extension) inside it.
Stripe ends beyond the last band carry no transport current and are not required.

Junctions (stripe/header T, header/pad, stripe/pad corner) and the Via2 bands have no
applicable straight-conductor rule: reported as JUNCTION indicators (mean |K|, flagged area),
never as PASS. Every via cut (Via1, Via2) is checked individually. Metal1/Metal2 are unchanged
between candidates; their straight sections come from identify_sections (identical cut set
for every candidate). Contact level: NOT_MODELLED.

A section is applicable only when the measured chord of the actual conductor along the cut
equals the width predicted by the description (else UNKNOWN: coverage failure, blocks a
feasibility certification)."""
from __future__ import annotations
import math

import numpy as np

from ..resistance import em_screening as em
from ..resistance.field_analysis import identify_sections
from .geometry import SPACE_GEN_UM, H_MAX_UM, e_max

M3_GDS = '30/0'
EPS = 1e-3                    # cut overhang beyond the conductor edge (um)
STEP_OFFSET = 0.1             # cuts on both sides of a width change (um)
MIN_MARGIN = 0.05             # a step cut must stay this far inside its free piece
SCOPE_LABEL = ('all required resolved BEOL cross-section checks (topology-aware Metal3 sections; Metal1/Metal2 identified '
               'straight sections) and every Via1/Via2 cut within the published SG13G2 Rev. 1.2 s.2.15 reference limits; '
               'junction/bend regions, ideal terminal/landing patches and contact level (NOT_MODELLED) remain limitations')


def _header_height(steps, x):
    for a, b, h in steps:
        if a - 1e-9 <= x <= b + 1e-9:
            return h
    return None


def describe(struct, cand=None):
    """Geometry description used by the section generator: header steps and stripe spans."""
    steps = cand.header_steps if cand is not None else struct.headers
    ext = {}
    for idx, side, bx in (cand.ext_boxes if cand is not None else []):
        ext.setdefault(idx, []).append(bx)
    stripes = []
    for s in struct.stripes:
        bxs = ext.get(s.index, [])
        x0 = min([s.x0] + [b[0] for b in bxs]); x1 = max([s.x1] + [b[2] for b in bxs])
        ylo = min([b[1] for b in bxs], default=None); yhi = max([b[3] for b in bxs], default=None)
        stripes.append(dict(index=s.index, net=s.net, group=s.group, pad_rank=s.pad_rank, base=(s.x0, s.x1), y=(s.y0, s.y1),
                            wide=(x0, x1), ext_y=(ylo, yhi) if bxs else None, bands=list(s.via_rows)))
    return dict(header_steps={k: list(v) for k, v in steps.items()}, stripes=stripes, wa=struct.wa, y_sh=struct.y_sh, y_dh=struct.y_dh,
                pads=struct.pads)


def _width_at(st, y):
    if st['ext_y'] and st['ext_y'][0] - 1e-9 <= y <= st['ext_y'][1] + 1e-9:
        return st['wide']
    return st['base']


def required_metal3_sections(desc):
    out = []
    wa = desc['wa']
    for net in ('S', 'D'):
        own = sorted([s for s in desc['stripes'] if s['net'] == net], key=lambda s: s['wide'][0])
        opp = sorted([s for s in desc['stripes'] if s['net'] != net], key=lambda s: s['base'][0])
        steps = desc['header_steps'][net]
        y_in = desc['y_sh'] if net == 'S' else desc['y_dh']
        sign = -1 if net == 'S' else 1
        # free header segments between consecutive own-net junction spans (and the array ends)
        bounds = [(-math.inf, 0.0)] + [s['wide'] for s in own] + [(wa, math.inf)]
        for (a0, a1), (b0, b1) in zip(bounds, bounds[1:]):
            lo, hi = a1, b0
            if hi - lo <= 1e-9:
                continue
            cols = [o for o in opp if lo - 1e-9 <= 0.5 * (o['base'][0] + o['base'][1]) <= hi + 1e-9]
            xs = [('column_centre', 0.5 * (c['base'][0] + c['base'][1]), f"col{c['index']}") for c in cols]
            for xa, xb, h in steps:
                for xe in (xa, xb):
                    if lo + MIN_MARGIN < xe < hi - MIN_MARGIN:
                        for side, x in (('step_left', xe - STEP_OFFSET), ('step_right', xe + STEP_OFFSET)):
                            if lo + MIN_MARGIN <= x <= hi - MIN_MARGIN:
                                xs.append((side, x, f'x{xe:.3f}'))
            seen = set()
            for kind, x, tag in xs:
                key = round(x, 6)
                if key in seen:
                    continue
                seen.add(key)
                h = _header_height(steps, x)
                if h is None:
                    continue
                p0 = (x, y_in + sign * (h + EPS)); p1 = (x, y_in - sign * EPS)
                if net == 'D':
                    p0, p1 = p1, p0                       # p0 below p1 for both nets: positive = +x
                out.append(dict(id=f'M3_{net}_header_{kind}_{tag}', net=net, part='header', kind=kind, layer=M3_GDS, p0=p0, p1=p1,
                                expected_width_um=h, position_um=x, segment=(lo, hi),
                                downstream=[s['index'] for s in own if (s['wide'][0] >= hi - 1e-9 if net == 'S' else s['wide'][1] <= lo + 1e-9)]))
        # stripe free pieces
        for s in own:
            bands = sorted(s['bands'])
            if not bands:
                continue
            pieces = []
            if net == 'S':
                pieces.append(('lead', s['y'][0], bands[0][0]))
            else:
                pieces.append(('lead', bands[-1][1], s['y'][1]))
            for (b0, b1), (c0, c1) in zip(bands, bands[1:]):
                pieces.append((f'between_bands_{len(pieces)}', b1, c0))
            for kind, ya, yb in pieces:
                ys = [(kind + '_mid', 0.5 * (ya + yb))]
                if s['ext_y']:
                    for ye in s['ext_y']:
                        if ya + MIN_MARGIN < ye < yb - MIN_MARGIN:
                            for side, y in (('below', ye - STEP_OFFSET), ('above', ye + STEP_OFFSET)):
                                if ya + MIN_MARGIN <= y <= yb - MIN_MARGIN:
                                    ys.append((f'{kind}_ext_end_{side}', y))
                for k2, y in ys:
                    x0, x1 = _width_at(s, y)
                    out.append(dict(id=f"M3_{net}_stripe{s['index']}_{k2}", net=net, part='stripe', kind=k2, stripe=s['index'],
                                    group=s['group'], pad_rank=s['pad_rank'], layer=M3_GDS, p0=(x1 + EPS, y), p1=(x0 - EPS, y),
                                    expected_width_um=x1 - x0, position_um=y, lead=kind == 'lead'))
    return out


def junctions(desc):
    """Regions with no applicable straight-section rule (indicators only)."""
    out = []
    for s in desc['stripes']:
        y = desc['y_sh'] if s['net'] == 'S' else desc['y_dh']
        x0, x1 = s['wide']
        out.append(dict(id=f"J_{s['net']}_stripe{s['index']}_header", net=s['net'], box=(x0, y - 0.5, x1, y + 0.5)))
    sp, dp = desc['pads']['S'], desc['pads']['D']
    out.append(dict(id='J_S_pad_entry', net='S', box=(sp[2] - 0.5, desc['y_sh'] - H_MAX_UM, sp[2] + 0.5, desc['y_sh'])))
    out.append(dict(id='J_D_pad_entry', net='D', box=(dp[0] - 0.5, desc['y_dh'], dp[0] + 0.5, desc['y_dh'] + H_MAX_UM)))
    return out


def _classify_section(fs, spec, stack):
    row = dict(spec)
    try:
        cs = fs.cross_section(spec['layer'], spec['p0'], spec['p1'])
    except ValueError as exc:
        row.update(status=em.UNKNOWN, reason=f'COVERAGE: {exc}', utilisation=None, I_a=None, width_um=None)
        return row
    w = cs['conductor_width_um']
    row.update(I_a=cs['I_consistent_a'], I_line_a=cs['I_line_a'], width_um=w, flags=cs['flags'], unresolved=cs['unresolved'],
               triangles_crossed=cs['triangles_crossed'])
    if abs(w - spec['expected_width_um']) > 1e-6:
        row.update(status=em.UNKNOWN, utilisation=None,
                   reason=f"COVERAGE: chord {w:.6f} um != described width {spec['expected_width_um']:.6f} um (not a clean cross-section)")
        return row
    lim = em.metal_limit(stack.conductor_by_gds(spec['layer']), w)
    cl = em.classify_cut(cs, lim)
    row.update(status=cl['status'], utilisation=cl['utilisation'], limit_mA=lim.get('limit_mA'), rule=lim.get('rule'), rule_kind=lim.get('kind'),
               cut_status=cs['cut_status'])
    if cl.get('reason') and cl['status'] == em.UNKNOWN:
        row['reason'] = cl['reason']
    return row


def via_rows(fs, stack):
    """Every modelled via cut, individually (rule C, current per cut)."""
    out = []
    for v in fs.vias():
        cut = em._cut_by_gds(stack, v['cut_layer'])
        lim = em.via_limit(cut)
        cl = em.classify(v['current_a'], lim)
        out.append(dict(cut_layer=v['cut_layer'], cut_name=cut.name if cut else None, center_um=v['center_um'], net=v['net'],
                        I_a=v['current_a'], status=cl['status'], utilisation=cl['utilisation']))
    return out


def classify_section(fs, spec, stack):
    """Public form of the section check: spec = dict(id, layer, p0, p1, expected_width_um)."""
    return _classify_section(fs, spec, stack)


def flux_checks(rows, vias_by_stripe, net_current):
    """KCL cross-checks of the section currents: stripe lead = own Via2 transfer (sign by net),
    header cut = sum of the downstream stripe leads; pad-side total = net current."""
    lead = {r['stripe']: r for r in rows if r['part'] == 'stripe' and r.get('lead') and r['kind'] == 'lead_mid' and r.get('I_a') is not None}
    out = []
    for k, r in lead.items():
        v = vias_by_stripe.get(k)
        if v is None:
            continue
        expect = -v if r['net'] == 'S' else v
        out.append(dict(check=f'stripe{k}_lead_vs_via2', I_section_a=r['I_a'], I_expected_a=expect,
                        relative=abs(r['I_a'] - expect) / max(abs(expect), 1e-15)))
    for r in rows:
        if r['part'] == 'header' and r['kind'] == 'column_centre' and r.get('I_a') is not None:
            ds = [lead[k]['I_a'] for k in r['downstream'] if k in lead]
            if len(ds) != len(r['downstream']):
                continue
            expect = sum(ds)
            out.append(dict(check=f"{r['id']}_vs_downstream_leads", I_section_a=r['I_a'], I_expected_a=expect,
                            relative=abs(r['I_a'] - expect) / max(abs(net_current), 1e-15)))
    return out


def evaluate(fs, struct, desc, stack, *, net_current_a, other_layers=('8/0', '10/0'), pitch_um=0.1, uncertainty=0.0):
    """Scoped EM evaluation of one physical FieldSolution (fixed-current point)."""
    if fs.zero_excitation or not fs.physical:
        return dict(status='EM_NOT_APPLICABLE', reason='no physical excitation')
    m3 = [_classify_section(fs, s, stack) for s in required_metal3_sections(desc)]
    # other layers (unchanged geometry): identified straight sections
    secs, _ = identify_sections(fs, pitch_um=pitch_um, layers=set(other_layers))
    other = []
    for s in secs:
        cs = fs.cross_section(s['layer'], s['p0'], s['p1'], pid=s.get('pid'))
        lim = em.metal_limit(stack.conductor_by_gds(s['layer']), cs['conductor_width_um'])
        cl = em.classify_cut(cs, lim)
        other.append(dict(layer=s['layer'], layer_name=cs['layer_name'], p0=s['p0'], p1=s['p1'], width_um=cs['conductor_width_um'],
                          I_a=cs['I_consistent_a'], status=cl['status'], utilisation=cl['utilisation'], cut_status=cs['cut_status'],
                          reason=cl.get('reason')))
    vrows = via_rows(fs, stack)
    by_stripe = {}
    for v in vrows:
        if v['cut_layer'] == '29/0':
            cx, cy = v['center_um']
            for s in desc['stripes']:
                if s['base'][0] <= cx <= s['base'][1] and s['y'][0] <= cy <= s['y'][1]:
                    by_stripe[s['index']] = by_stripe.get(s['index'], 0.0) + v['I_a']
    jn = []
    for j in junctions(desc):
        x0, y0, x1, y1 = j['box']
        try:
            ra = fs.region_average(M3_GDS, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
            jn.append(dict(j, status='JUNCTION_NO_APPLICABLE_RULE', mean_K_a_per_um=ra.get('mean_of_magnitude_K_a_per_um'),
                           metal_area_um2=ra.get('metal_area_um2'), flagged_area_um2=ra.get('flagged_area_um2')))
        except Exception as exc:                      # indicator only
            jn.append(dict(j, status='JUNCTION_NO_APPLICABLE_RULE', error=str(exc)))
    flux = flux_checks(m3, by_stripe, net_current_a)
    return summarise(m3, other, vrows, jn, flux, uncertainty=uncertainty)


def summarise(m3, other, vias, jn, flux, *, uncertainty=0.0):
    req = m3 + [r for r in other if r['status'] in (em.PASS, em.FAIL, em.UNKNOWN)] + vias
    unknown = [r for r in req if r['status'] in (em.UNKNOWN, em.UNRESOLVED)]
    fails = [r for r in req if r['status'] == em.FAIL]
    utils = [r['utilisation'] for r in req if r.get('utilisation') is not None]
    by_layer = {}
    for r in m3:
        if r.get('utilisation') is not None:
            by_layer['Metal3'] = max(by_layer.get('Metal3', 0.0), r['utilisation'])
    for r in other:
        if r.get('utilisation') is not None and r['status'] in (em.PASS, em.FAIL):
            by_layer[r['layer_name']] = max(by_layer.get(r['layer_name'], 0.0), r['utilisation'])
    for r in vias:
        if r.get('utilisation') is not None:
            by_layer[r['cut_name']] = max(by_layer.get(r['cut_name'], 0.0), r['utilisation'])
    umax = max(utils) if utils else None
    if unknown:
        status = 'EM_UNKNOWN'
    elif fails:
        status = 'EM_FAIL'
    else:
        status = 'EM_PASS_IN_DECLARED_SCOPE'
    borderline = bool(umax is not None and status == 'EM_PASS_IN_DECLARED_SCOPE' and umax > 1.0 - uncertainty)
    m3_fail = sorted([r for r in m3 if r['status'] == em.FAIL], key=lambda r: -r['utilisation'])
    count = lambda rows: {s: sum(1 for r in rows if r['status'] == s) for s in sorted({r['status'] for r in rows})}
    return dict(status=status, scope=SCOPE_LABEL, max_utilisation=umax, max_violation=max(0.0, umax - 1.0) if umax is not None else None,
                max_utilisation_by_layer=by_layer, borderline=borderline, uncertainty_used=uncertainty,
                counts=dict(metal3_required=count(m3), other_layers=count(other), vias=count(vias)),
                coverage=dict(metal3_required=len(m3), metal3_evaluable=sum(1 for r in m3 if r['status'] in (em.PASS, em.FAIL)),
                              unknown_required=len(unknown), other_layer_unresolved_excluded=sum(1 for r in other if r['status'] == em.UNRESOLVED),
                              junction_regions=len(jn)),
                metal3_sections=m3, metal3_failures=[{k: r.get(k) for k in ('id', 'width_um', 'I_a', 'utilisation')} for r in m3_fail],
                worst_other=sorted([r for r in other if r.get('utilisation') is not None and r['status'] in (em.PASS, em.FAIL)],
                                   key=lambda r: -r['utilisation'])[:5],
                worst_vias=sorted([r for r in vias if r.get('utilisation') is not None], key=lambda r: -r['utilisation'])[:5],
                max_via_utilisation=max((r['utilisation'] for r in vias if r.get('utilisation') is not None), default=None),
                unknown=[{k: r.get(k) for k in ('id', 'layer', 'status', 'reason')} for r in unknown][:50],
                junctions=jn, flux_checks=flux, flux_max_relative=max((f['relative'] for f in flux), default=None),
                contacts='NOT_MODELLED',
                definitions=('utilisation = |I_section| / limit (rule A: 2 mA/um x drawn width for Metal3 width > 0.30 um; B: absolute '
                             'for narrow lines; C: per via cut); I_section = algebraically consistent flux through the cut; a required '
                             'check that cannot be evaluated gives EM_UNKNOWN (never PASS); borderline = pass within the numerical '
                             'uncertainty of 1'))


def cutset_bound(struct, family, current_a, *, j_max_ma_per_um=2.0, h_max_um=H_MAX_UM, other_terminal_current_a=0.0):
    """DEPRECATED (SA-008): historical SA-006 source-side bound, kept only to reproduce SA-006 records
    (tools/sa006). It needs a gate/body leakage bound that was only sampled (SA-007 erratum E1). Production
    code uses optimisation.capacity_proof.drain_capacity_proof.

    Necessary condition from a mandatory cut set of each net (s.5 infeasibility semantics).

    Cut set C(net) = {lead section of the pad-adjacent stripe, header section at the centre of the
    first opposite-net column}. Every current path between the net's pad and its Via2 cuts on
    other stripes crosses the header section, and every path into the pad-adjacent stripe's vias
    crosses its lead section (Metal3 is the only layer of the pad; stripes connect only through
    the header and their own vias). Both are straight sections with width > 0.30 um for every
    design of the family (rule A), so sum_C I <= J_max * (w_lead_max + h_max). If the net current
    exceeds this, at least one required section fails for EVERY design in the declared domain:
    INFEASIBLE_PROVEN (Metal3 scope, parameter domain stated). Otherwise: not decided."""
    ext = e_max(struct) if family.groups else 0.0
    w_lead = struct.stripe_w + ext                     # near stripe: one side only (routing envelope)
    cap = j_max_ma_per_um * 1e-3 * (w_lead + h_max_um)
    need = current_a - abs(other_terminal_current_a)
    proven = need > cap
    return dict(status='INFEASIBLE_PROVEN' if proven else 'NOT_DECIDED_BY_BOUND', net_current_lower_bound_a=need, capacity_upper_bound_a=cap,
                ratio=need / cap, cut_set='lead of the pad-adjacent stripe + header at the first opposite-net column centre (each net)',
                domain=dict(h_max_um=h_max_um, lead_width_max_um=w_lead, stage=family.stage),
                assumption=f'|I_G| + |I_B| <= {abs(other_terminal_current_a):.3g} A (measured on the evaluated points)')
