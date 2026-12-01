"""SA-008 WP1 / Test B: cross-section estimator selection (F-C1), before and after the fix.

    python tools/sa008/fc1_cross_section.py --label before|after [--skip-p2]
        -> docs/SA-008/evidence/test_b_cross_section_<label>.json

Fixtures (validation/sa008/fc1, regenerable): R1 rectangle (exact uniform K), H1 rectangle with a hole, T2 two Metal1
polygons joined through Metal2, P2 annulus (analytic radial field), P3 constriction (SA-007 independent FV value, frozen).
Tolerances are those of docs/SA-008/evidence/experimental_declaration.md."""
import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
import klayout.db as db  # noqa: E402
from sa002_fixtures import write_gds, sg13g2, M1, M2, V1, PA, PB  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402

WORK = ROOT / 'validation/sa008/fc1'
EV = ROOT / 'docs/SA-008/evidence'
I0 = 1e-3
STACK = sg13g2()
L1 = '8/0'
SA007 = json.loads((ROOT / 'docs/SA-007/evidence/test_c_passive_reference.json').read_text(encoding='utf8'))


def solve(path, a=PA, b=PB, h=0.25):
    kw = dict(mesh_size_um=h, keep_fields=True, excitation={'current_a': I0})
    try:
        r = extract_probe_resistance(str(path), STACK, ProbeSpec(a), ProbeSpec(b), diagnostic_on_mismatch=True, **kw)
    except TypeError:                                     # code before SA-008 has no diagnostic mode
        r = extract_probe_resistance(str(path), STACK, ProbeSpec(a), ProbeSpec(b), **kw)
    fs = r.get('_field') or (r.get('diagnostic_only') or {}).get('_field')
    return r, fs


def cut(fs, p0, p1, **kw):
    """Cross-section record; refusals are recorded, never raised."""
    try:
        cs = fs.cross_section(L1, p0, p1, **kw)
    except ValueError as exc:
        return dict(refused=True, reason=str(exc))
    keys = ('I_line_a', 'I_consistent_a', 'I_selected_a', 'estimator', 'cut_status', 'I_consistent_applicable', 'reason', 'flags',
            'unresolved', 'conductor_width_um', 'covered_length_um', 'intervals', 'separating')
    return dict(refused=False, **{k: cs.get(k) for k in keys})


def primary(c):
    """Current the code presents as THE cut current: SA-008 I_selected; before SA-008 the GUI/EM used I_consistent."""
    if c.get('refused'):
        return None
    return c['I_selected_a'] if c.get('cut_status') is not None else c['I_consistent_a']


def rel(a, b):
    return abs(a - b) / max(abs(b), 1e-12) if a is not None else None


def case_r1():
    p = write_gds(WORK / 'r1.gds', {M1: [(0, 0, 10, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    r, fs = solve(p)
    K = I0 / 2.0
    spec = [('full', (5, -0.5), (5, 2.5), I0, 'COMPLETE'), ('full_reversed', (5, 2.5), (5, -0.5), -I0, 'COMPLETE'),
            ('full_oblique', (4, -0.5), (6, 2.5), I0, 'COMPLETE'), ('full_on_mesh_line', (5.0, 0.0 - 1e-3), (5.0, 2.0 + 1e-3), I0, 'COMPLETE'),
            ('partial_straight', (5, 0.5), (5, 1.5), K * 1.0, 'PARTIAL'), ('partial_oblique', (4.5, 0.5), (5.5, 1.5), K * 1.0, 'PARTIAL'),
            ('partial_one_end_outside', (5, -0.5), (5, 1.0), K * 1.0, 'PARTIAL'),
            ('through_terminal_patch', (0.2, -0.5), (0.2, 2.5), None, 'UNRESOLVED')]
    rows = []
    for name, p0, p1, exact, expect in spec:
        c = cut(fs, p0, p1)
        val = primary(c)
        rows.append(dict(name=name, p0=p0, p1=p1, exact_a=exact, expected_status=expect, primary_a=val,
                         primary_rel_error=rel(val, exact) if exact is not None else None, **c))
    inv = dict(zero_length=cut(fs, (5, 1), (5, 1)), no_metal=cut(fs, (5, 5), (5, 6)))
    return dict(status=r['status'], R_ohm=(r.get('resistance') or {}).get('R_eff_ohm'), K_exact_a_per_um=K, cuts=rows, invalid=inv,
                conservation={k: r['conservation'][k] for k in ('kcl_free_node_normalised', 'power_balance_relative')})


def case_h1():
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    poly = db.DPolygon(db.DBox(0, 0, 10, 4)); poly.insert_hole([db.DPoint(4, 1.5), db.DPoint(6, 1.5), db.DPoint(6, 2.5), db.DPoint(4, 2.5)])
    top.shapes(ly.layer(8, 0)).insert(poly)
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(-0.5, -0.5, 0.5, 4.5)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    p = WORK / 'h1_hole.gds'; WORK.mkdir(parents=True, exist_ok=True); ly.write(str(p))
    r, fs = solve(p, h=0.1)
    rows = []
    for name, p0, p1, exact, expect in [('full_two_intervals', (5, -0.5), (5, 4.5), I0, 'COMPLETE'),
                                        ('outer_to_hole', (5, -0.5), (5, 2.0), I0 / 2, 'COMPLETE (not separating)'),
                                        ('partial_in_lower_arm', (5, 0.3), (5, 1.2), None, 'PARTIAL')]:
        c = cut(fs, p0, p1); val = primary(c)
        rows.append(dict(name=name, exact_a=exact, expected_status=expect, primary_a=val,
                         primary_rel_error=rel(val, exact) if exact is not None else None, **c))
    return dict(status=r['status'], cuts=rows, note='outer_to_hole reference I/2 by the mirror symmetry about y = 2')


def case_t2():
    p = write_gds(WORK / 't2.gds', {M1: [(0, 0, 10, 2), (15, 0, 25, 2)], M2: [(9, 0, 16, 2)], V1: [(9, 0, 10, 2), (15, 0, 16, 2)],
                                     PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(24.5, -0.5, 25.5, 2.5)]})
    r, fs = solve(p)
    return dict(status=r['status'], two_polygons=cut(fs, (5, 1), (20, 1.2)),
                through_via_landing=cut(fs, (9.5, -0.5), (9.5, 2.5)), clean_full=cut(fs, (5, -0.5), (5, 2.5)))


def ngon(r, n=256):
    return [db.DPoint(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def case_p2():
    N, Rout, r1, r2 = 256, 5.0, 1.0, 4.0               # SA-007 executed geometry (scaled annulus)
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DPolygon(ngon(Rout, N)))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(ngon(r1, N)))
    ring = db.DPolygon(ngon(Rout + 0.5, N)); ring.insert_hole(ngon(r2, N)); top.shapes(ly.layer(9001, 0)).insert(ring)
    p = WORK / 'p2_annulus.gds'; ly.write(str(p))
    xc, yc = 1.5, 3.0
    frac = 2 * math.atan(yc / xc) / (2 * math.pi)
    rows = []
    for h in (0.4, 0.2, 0.1):
        t = time.perf_counter()
        r, fs = solve(p, '9000/0', '9001/0', h)
        c = cut(fs, (xc, -yc), (xc, yc)) if fs else dict(refused=True, reason='no field')
        val = primary(c)
        rows.append(dict(h_um=h, extraction_status=r['status'], primary_fraction=val / I0 if val is not None else None,
                         primary_rel_error=rel(val / I0, frac) if val is not None else None,
                         line_rel_error=rel(c['I_line_a'] / I0, frac) if not c.get('refused') else None,
                         consistent_rel_error=rel(c['I_consistent_a'] / I0, frac) if not c.get('refused') else None,
                         wall_s=time.perf_counter() - t, **c))
    return dict(reference_fraction=frac, chord=dict(x_um=xc, y_um=[-yc, yc]), levels=rows,
                note='SA-008 (after addendum A2): the annulus terminals conform after the F-C2 root-cause fix; the field is a release-valid solution')


def case_p3():
    A, B = (0, 0.5, 0.5, 1.5), (9.5, 2.5, 10, 3.5)
    p = write_gds(WORK / 'p3.gds', {M1: [(0, 0, 10, 4)], PA: [A], PB: [B]})
    ref = SA007['P3']['fv_extrapolated']['flux_fraction']
    rows = []
    for h in (0.2, 0.1, 0.05):
        r, fs = solve(p, h=h)
        c = cut(fs, (3.0, 0.0), (3.0, 2.0)); val = primary(c)
        rows.append(dict(h_um=h, extraction_status=r['status'], primary_rel_error=rel(val / I0, ref) if val is not None else None,
                         line_rel_error=rel(c['I_line_a'] / I0, ref), consistent_rel_error=rel(c['I_consistent_a'] / I0, ref), **c))
    return dict(reference='SA-007 independent FV, Richardson (frozen record)', reference_fraction=ref, levels=rows)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--label', required=True); ap.add_argument('--skip-p2', action='store_true')
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    out = dict(schema='peoc.sa008.test_b/1', label=a.label, units=dict(current='A', length='um'),
               sign='positive from the left to the right of p0 -> p1', R1=case_r1(), H1=case_h1(), T2=case_t2(), P3=case_p3())
    if not a.skip_p2:
        out['P2'] = case_p2()
    out['wall_s'] = time.perf_counter() - t0
    EV.mkdir(parents=True, exist_ok=True)
    (EV / f'test_b_cross_section_{a.label}.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    for c in out['R1']['cuts'] + out['H1']['cuts']:
        print(f"{c['name']:26s} primary {c['primary_a']} err {c['primary_rel_error']} status {c.get('cut_status')} est {c.get('estimator')}")
    for k in ('P2', 'P3'):
        for lv in out.get(k, {}).get('levels', []):
            print(k, lv['h_um'], lv.get('extraction_status'), 'primary', lv['primary_rel_error'], 'line', lv['line_rel_error'],
                  'cons', lv['consistent_rel_error'], lv.get('cut_status'))
    print('T2', {k: (v.get('refused'), v.get('cut_status'), v.get('reason')) for k, v in out['T2'].items() if isinstance(v, dict)})
    print('wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
