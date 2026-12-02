"""Electromigration SCREENING against the published SG13G2 limits (SA-004 s.5).

Source: SG13G2 Process Specification Rev. 1.2, s.2.15 (canonical profile). Published
applicability: DC, < 0.01 % failures after 11 years at 105 C. The simulation temperature
is a separate input; no derating, acceleration law or lifetime is applied or inferred.
This is screening against reference limits, not sign-off reliability prediction.

Rule kinds (never mixed):
  A  current_per_width  [mA/um]  wide conductors:   I_cross <= JMAX * W_drawn
  B  current_per_line   [mA]     narrow conductors: I_cross <= IMAX (absolute)
  C  current_per_cut    [mA/cut] vias:              |I_via| <= JMAXVIA
Width ranges are taken literally from the profile ('drawn width a-b um' inclusive,
'drawn width > a um'). Widths below the smallest published range, missing limits or
missing excitation give UNKNOWN / NOT_APPLICABLE, never PASS. Contact (Cont) cuts are
NOT_MODELLED: the contact/diffusion connection is an ideal boundary in this model.
"""
from __future__ import annotations
import math
import re

import numpy as np

PASS, FAIL, UNKNOWN, NOT_APPLICABLE, NOT_MODELLED, UNRESOLVED = ('PASS', 'FAIL', 'UNKNOWN', 'NOT_APPLICABLE', 'NOT_MODELLED',
                                                                 'UNRESOLVED')
EQUAL_TOL = 1e-12          # utilisation <= 1 + EQUAL_TOL counts as "at the limit" (PASS)
CLASSIFICATION = ('EM screening against the published SG13G2 Rev. 1.2 s.2.15 reference limits (DC, 11 years, 105 C, '
                  '< 0.01 % failures). Not a sign-off reliability prediction; no lifetime or temperature acceleration inferred.')


def parse_width_condition(text):
    """-> (lo, hi, lo_inclusive, hi_inclusive) in um, or None for 'no width condition'."""
    t = (text or '').strip()
    m = re.match(r'drawn width\s+([0-9.]+)\s*-\s*([0-9.]+)\s*um', t)
    if m:
        return float(m.group(1)), float(m.group(2)), True, True
    m = re.match(r'drawn width\s*>\s*([0-9.]+)\s*um', t)
    if m:
        return float(m.group(1)), math.inf, False, False
    if 'no width condition' in t:
        return None
    raise ValueError(f'Unparsed EM applicability condition {text!r}')


def _in(w, cond, tol=1e-9):
    lo, hi, li, hi_i = cond
    ok_lo = w >= lo - tol if li else w > lo + tol
    ok_hi = w <= hi + tol if hi_i else w < hi - tol
    return ok_lo and ok_hi


def metal_limit(conductor, width_um):
    """Applicable published limit for a straight conductor of drawn width width_um."""
    base = dict(layer=getattr(conductor, 'name', None), width_um=width_um)
    if conductor is None:
        return dict(base, status=UNKNOWN, reason='conductor not in the technology stack')
    limits = list(getattr(conductor, 'em_limits', ()) or ())
    if not limits:
        return dict(base, status=UNKNOWN, reason='no published EM limit for this layer in the profile')
    if width_um is None or not math.isfinite(width_um) or width_um <= 0:
        return dict(base, status=UNKNOWN, reason='conductor width not established')
    for lim in limits:
        cond = parse_width_condition(lim['applies_when'])
        if cond is None:
            if lim['kind'] == 'current_per_width':
                return dict(base, status='OK', kind='A_current_per_width', rule=lim['spec_name'], limit_mA=lim['max'] * width_um,
                            rule_value=lim['max'], rule_unit=lim['unit'], applies_when=lim['applies_when'],
                            note='published without a width condition; applied as JMAX x drawn width', conditions=lim.get('conditions'),
                            source=f"s.{lim.get('section')} p.{lim.get('page')}")
            continue
        if _in(width_um, cond):
            if lim['kind'] == 'current_per_line':
                return dict(base, status='OK', kind='B_current_per_line', rule=lim['spec_name'], limit_mA=float(lim['max']),
                            rule_value=lim['max'], rule_unit=lim['unit'], applies_when=lim['applies_when'], conditions=lim.get('conditions'),
                            source=f"s.{lim.get('section')} p.{lim.get('page')}")
            if lim['kind'] == 'current_per_width':
                return dict(base, status='OK', kind='A_current_per_width', rule=lim['spec_name'], limit_mA=lim['max'] * width_um,
                            rule_value=lim['max'], rule_unit=lim['unit'], applies_when=lim['applies_when'], conditions=lim.get('conditions'),
                            source=f"s.{lim.get('section')} p.{lim.get('page')}")
    return dict(base, status=UNKNOWN, reason=f'drawn width {width_um:.6g} um outside every published range: '
                + '; '.join(f"{l['spec_name']}: {l['applies_when']}" for l in limits))


def via_limit(cut):
    if cut is None:
        return dict(status=UNKNOWN, reason='cut layer not in the technology stack')
    for lim in getattr(cut, 'em_limits', ()) or ():
        if lim['kind'] == 'current_per_cut':
            return dict(status='OK', kind='C_current_per_cut', rule=lim['spec_name'], limit_mA=float(lim['max']), conditions=lim.get('conditions'),
                        source=f"s.{lim.get('section')} p.{lim.get('page')}",
                        note='per standard cut; non-standard or merged cut shapes are not covered by the specification')
    return dict(status=UNKNOWN, reason=f'no published per-cut EM limit for {cut.name}')


def classify(current_a, limit):
    if limit.get('status') != 'OK':
        return dict(status=UNKNOWN, utilisation=None, reason=limit.get('reason'))
    if current_a is None or not math.isfinite(current_a):
        return dict(status=UNKNOWN, utilisation=None, reason='current not available')
    u = abs(current_a) * 1e3 / limit['limit_mA']
    return dict(status=PASS if u <= 1.0 + EQUAL_TOL else FAIL, utilisation=u)


def classify_cut(cs, limit):
    """EM classification of one cross-section record (SA-008 F-C1): only a COMPLETE cut of the
    conductor is a physical cross-section; any other cut (partial, not separating, coverage mismatch)
    is UNKNOWN (never PASS). A complete cut through an ideal patch is UNRESOLVED as before."""
    if not cs.get('complete_cut'):
        return dict(status=UNKNOWN, utilisation=None,
                    reason=f"COVERAGE: {cs.get('cut_status')} cut is not a complete cross-section ({cs.get('reason')})")
    if len(cs.get('intervals') or []) != 1:
        return dict(status=UNKNOWN, utilisation=None,
                    reason=f"COVERAGE: the cut crosses {len(cs.get('intervals') or [])} separate metal intervals; width rules apply per line")
    cl = classify(cs['I_consistent_a'], limit)
    st = cl['status']
    if cs['unresolved'] and st in (PASS, FAIL):
        st = UNRESOLVED
    return dict(cl, status=st)


def _cut_by_gds(stack, gds):
    for c in stack.cuts.values():
        if c.gds == gds:
            return c
    return None


def via_arrays(vias, fs, *, gap_um=0.5):
    """Arrays = cuts of one cut layer joining the same lower and upper conductor polygons,
    single-linkage within gap_um (edge-to-edge, physical)."""
    dom = fs.node_domain()
    groups = {}
    for k, v in enumerate(vias):
        i, j = v['rows']
        groups.setdefault((v['cut_layer'], dom.get(i), dom.get(j)), []).append(k)
    arrays = []
    for key, members in groups.items():
        boxes = []
        for k in members:
            o = vias[k]['outer_um'] or [vias[k]['center_um']]
            xs = [p[0] for p in o]; ys = [p[1] for p in o]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        parent = list(range(len(members)))
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                A, B = boxes[a], boxes[b]
                gx = max(0.0, max(A[0], B[0]) - min(A[2], B[2])); gy = max(0.0, max(A[1], B[1]) - min(A[3], B[3]))
                if max(gx, gy) <= gap_um + 1e-9:
                    parent[find(a)] = find(b)
        clusters = {}
        for a in range(len(members)):
            clusters.setdefault(find(a), []).append(members[a])
        for c in clusters.values():
            arrays.append(dict(cut_layer=key[0], lower_pid=key[1], upper_pid=key[2], members=sorted(c)))
    return arrays


NOT_AVAILABLE_PROFILE = 'NOT_AVAILABLE'


def screen(fs, *, sections=None, pitch_um=0.1, gap_um=0.5, contact_groups=None):
    """Full EM screening report of one FieldSolution."""
    from .field_analysis import identify_sections
    st = fs.stack
    report = dict(schema='peoc.em_screening/1', classification=CLASSIFICATION, field_id=fs.field_id,
                  excitation=fs.excitation, simulation_temperature_c=fs.meta.get('temperature_c'),
                  em_reference=dict(temperature_c=105.0, lifetime_years=11, failure_fraction='< 0.01 %', current='DC',
                                    source='SG13G2 Process Specification Rev. 1.2 s.2.15, A.v'),
                  temperature_note=('The simulation temperature (electrical solution) and the EM reference temperature (105 C) '
                                    'are distinct. Limits are applied unchanged; no derating is published or applied.'))
    if (st.provenance or {}).get('schema') == 'peoc.technology/2' and not any(getattr(c, 'em_limits', ()) for c in st.conductors.values()) and not any(getattr(k, 'em_limits', ()) for k in st.cuts.values()):
        # SA-009: a profile without EM rules is not screened at all (never PASS, never the SG13G2 reference conditions)
        report.update(status=NOT_AVAILABLE_PROFILE, classification=f'No EM rules in technology profile {st.profile_id}: EM screening NOT_AVAILABLE.',
                      em_reference=None, temperature_note=None, sections=[], vias=[], arrays=[],
                      diagnostics=[f'Technology profile {st.profile_id} defines no EM rules: EM screening is NOT_AVAILABLE (never PASS). '
                                   'Contact EM: NOT_MODELLED.'])
        return report
    if fs.zero_excitation:
        report.update(status='ZERO_EXCITATION', sections=[], vias=[], arrays=[],
                      diagnostics=['All potentials are zero: no current, EM screening not applicable (never PASS).'])
        return report
    if not fs.physical:
        report.update(status=NOT_APPLICABLE, sections=[], vias=[], arrays=[],
                      diagnostics=['No physical excitation: the 1 V normalised passive solution is not a current. '
                                   'Give a physical voltage or current for absolute current densities and EM screening.'])
        return report
    if sections is None:
        sections, pieces = identify_sections(fs, pitch_um=pitch_um)
    else:
        pieces = []
    rows = []
    for s in sections:
        cs = fs.cross_section(s['layer'], s['p0'], s['p1'], pid=s.get('pid'), name=s.get('name'))
        cond = st.conductor_by_gds(s['layer'])
        lim = metal_limit(cond, cs['conductor_width_um'])
        cl = classify_cut(cs, lim)
        rows.append(dict(cs, axis=s.get('axis'), position_um=s.get('position_um'), piece=s.get('piece'), limit=lim, status=cl['status'],
                         utilisation=cl['utilisation'], em_reason=cl.get('reason'),
                         current_used='I_consistent_a (algebraically conservative flux) of a complete cut only'))
    vias = fs.vias()
    vrows = []
    for v in vias:
        cut = _cut_by_gds(st, v['cut_layer'])
        lim = via_limit(cut)
        cl = classify(v['current_a'], lim)
        vrows.append(dict({k: x for k, x in v.items() if k != 'rows'}, cut_name=cut.name if cut else None, limit=lim, status=cl['status'],
                          utilisation=cl['utilisation']))
    arrays = []
    for a in via_arrays(vias, fs, gap_um=gap_um):
        cur = np.array([vias[k]['current_a'] for k in a['members']]); mag = np.abs(cur)
        util = [vrows[k]['utilisation'] for k in a['members']]
        known = [u for u in util if u is not None]
        lim = vrows[a['members'][0]]['limit']
        arrays.append(dict(a, cut_name=vrows[a['members'][0]]['cut_name'], n_cuts=len(a['members']), net=vias[a['members'][0]]['net'],
                           total_current_a=float(cur.sum()), total_abs_current_a=float(mag.sum()),
                           mean_abs_current_a=float(mag.mean()), max_abs_current_a=float(mag.max()), min_abs_current_a=float(mag.min()),
                           max_utilisation=max(known) if known else None,
                           mean_utilisation=float(np.mean(known)) if known else None,
                           n_exceeding=sum(1 for u in known if u > 1.0 + EQUAL_TOL),
                           average_based_utilisation=(float(mag.mean()) * 1e3 / lim['limit_mA']) if lim.get('status') == 'OK' else None,
                           nonuniformity=dict(max_over_mean=float(mag.max() / mag.mean()) if mag.mean() else None,
                                              spread_over_mean=float((mag.max() - mag.min()) / mag.mean()) if mag.mean() else None,
                                              cv=float(mag.std() / mag.mean()) if mag.mean() else None),
                           bbox_um=_bbox([vias[k]['outer_um'] for k in a['members']]),
                           status=(UNKNOWN if not known else (FAIL if any(u > 1.0 + EQUAL_TOL for u in known) else PASS)),
                           note='status from the individual cuts (an acceptable average does not hide an overloaded cut)'))
    contact = dict(status=NOT_MODELLED, limit=st.provenance.get('contact_em'),
                   reason=('Contact (Cont) cuts are not explicit elements: the Metal1-to-diffusion connection is an ideal '
                           'equipotential boundary at each finger terminal (or width segment). Individual contact-cut '
                           'currents are not model outputs.'))
    if contact_groups:
        contact['separate_approximation'] = dict(
            label='APPROXIMATION (uniform sharing inside each ideal contact group); NOT an EM verdict',
            groups=[dict(g, uniform_share_per_cut_a=g['current_a'] / g['n_cuts'] if g.get('n_cuts') else None,
                         indicative_utilisation=(abs(g['current_a']) / g['n_cuts'] * 1e3 / st.provenance['contact_em']['max'])
                         if g.get('n_cuts') and st.provenance.get('contact_em') else None, status=NOT_MODELLED)
                    for g in contact_groups])
    counts = {}
    for r in rows + vrows:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    overall = FAIL if counts.get(FAIL) else (PASS if rows + vrows and set(counts) == {PASS} else
                                             ('INCOMPLETE_NO_FAILURE_FOUND' if counts.get(PASS) else UNKNOWN))
    report.update(status=overall, counts=counts, sections=rows, vias=vrows, arrays=arrays, contacts=contact, pieces=pieces,
                  coverage=dict(identified_sections=len(rows), note='Conductor regions outside identified straight pieces '
                                '(bends, junctions, pads) have no applicable width rule here: UNKNOWN, not PASS.'),
                  overall_definition=('FAIL if any evaluated item exceeds its limit; PASS only if every evaluated item passes and '
                                      'none is UNKNOWN/UNRESOLVED; INCOMPLETE_NO_FAILURE_FOUND otherwise (not a PASS). Contact level is always NOT_MODELLED.'))
    return report


def _bbox(polys):
    xs = [p[0] for o in polys for p in o]; ys = [p[1] for o in polys for p in o]
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None
