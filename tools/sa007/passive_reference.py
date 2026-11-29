"""SA-007 Test C: existing FEM vs independent references (analytic / own finite-volume code).

    python tools/sa007/passive_reference.py   -> docs/SA-007/evidence/test_c_passive_reference.json

Cases and targets are those of docs/SA-007/evidence/experimental_declaration.md (P1, P2, P3, P4a, P4b).
FEM fixtures are written to validation/sa007/passive/ (regenerable scratch, git-ignored)."""
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from scipy.integrate import quad

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests')); sys.path.insert(0, str(Path(__file__).parent))
import klayout.db as db  # noqa: E402
from sa002_fixtures import write_gds, sg13g2, M1, M2, V1, PA, PB  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402
from fv_reference import FVProblem, richardson  # noqa: E402

OUT = ROOT / 'docs/SA-007/evidence/test_c_passive_reference.json'
WORK = ROOT / 'validation/sa007/passive'
I0 = 1e-3                                       # physical excitation for field quantities (A)
STACK = sg13g2()
RS1 = STACK.conductors['Metal1'].sheet_resistance_ohm_sq
RS2 = STACK.conductors['Metal2'].sheet_resistance_ohm_sq
RV = STACK.cuts['Via1'].resistance_ohm
L1, L2 = '8/0', '10/0'


def rel(a, b):
    return abs(a - b) / abs(b)


def fem(path, a, b, h):
    t = time.perf_counter()
    r = extract_probe_resistance(str(path), STACK, a, b, mesh_size_um=h, keep_fields=True, excitation={'current_a': I0})
    if r['status'] != 'OK':
        raise RuntimeError(f'{path}: {r["status"]} {r["diagnostics"]}')
    r['_wall_s'] = time.perf_counter() - t
    return r


def cons(r):
    c = r['conservation']
    return dict(kcl_free_node_normalised=c['kcl_free_node_normalised'], power_balance_relative=c['power_balance_relative'],
                footprint_meshed_vs_boolean={k: v['relative_difference'] for k, v in r['footprint_check'].items()})


def ngon(r, n=256, c=(0.0, 0.0)):
    return [db.DPoint(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


# ------------------------------------------------------------------ P1 rectangle (analytic)
def case_p1():
    L, W, e = 10.0, 2.0, 0.5
    p = write_gds(WORK / 'p1.gds', {M1: [(0, 0, L, W)], PA: [(-0.5, -0.5, e, W + 0.5)], PB: [(L - e, -0.5, L + 0.5, W + 0.5)]})
    exact = RS1 * (L - 2 * e) / W
    rows = []
    for h in (0.5, 0.25, 0.1):
        r = fem(p, ProbeSpec(PA), ProbeSpec(PB), h)
        R = r['resistance']['R_eff_ohm']
        rows.append(dict(h_um=h, R_fem_ohm=R, rel_error=rel(R, exact), conservation=cons(r), wall_s=r['_wall_s']))
    worst = max(x['rel_error'] for x in rows)
    return dict(reference='analytic Rs (L - 2e) / W', R_exact_ohm=exact, levels=rows, target=5e-3, max_rel_error=worst,
                verdict='PASS' if worst <= 5e-3 else 'FAIL')


# ------------------------------------------------------------------ P2 annulus (analytic, radial crowding)
def case_p2():
    N, Rout, r1, r2 = 256, 5.0, 1.0, 4.0       # declared R_out 10, r2 8 um: refused by the FEM local mesh budget (see deviation)
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DPolygon(ngon(Rout, N)))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(ngon(r1, N)))
    ring = db.DPolygon(ngon(Rout + 0.5, N)); ring.insert_hole(ngon(r2, N))
    top.shapes(ly.layer(9001, 0)).insert(ring)
    p = WORK / 'p2_annulus.gds'; ly.write(str(p))
    c = math.cos(math.pi / N)
    R_mid = RS1 * math.log(r2 / r1) / (2 * math.pi)
    R_lo, R_hi = RS1 * math.log(r2 * c / r1) / (2 * math.pi), RS1 * math.log(r2 / (r1 * c)) / (2 * math.pi)
    # chord x = 3, |y| <= 6: radial field -> fraction atan(6/3) * 2 / (2 pi) of I
    xc, yc = 1.5, 3.0
    frac = 2 * math.atan(yc / xc) / (2 * math.pi)
    # wedge polygons (straight edges): analytic averages of K = I/(2 pi r) r_hat over the polygon
    wedges = []
    for ra, rb in ((1.5, 2.5), (2.5, 3.5)):
        t0, t1 = math.radians(10), math.radians(40)
        poly = [(ra * math.cos(t0), ra * math.sin(t0)), (rb * math.cos(t0), rb * math.sin(t0)),
                (rb * math.cos(t1), rb * math.sin(t1)), (ra * math.cos(t1), ra * math.sin(t1))]
        dlt, tm = t1 - t0, 0.5 * (t0 + t1)
        rin = lambda t: ra * math.cos(dlt / 2) / math.cos(t - tm)
        rou = lambda t: rb * math.cos(dlt / 2) / math.cos(t - tm)
        area = 0.5 * (rb * rb - ra * ra) * math.sin(dlt)
        mag = I0 / (2 * math.pi) * quad(lambda t: rou(t) - rin(t), t0, t1, epsabs=1e-14, epsrel=1e-12)[0] / area
        kx = I0 / (2 * math.pi) * quad(lambda t: (rou(t) - rin(t)) * math.cos(t), t0, t1, epsabs=1e-14, epsrel=1e-12)[0] / area
        ky = I0 / (2 * math.pi) * quad(lambda t: (rou(t) - rin(t)) * math.sin(t), t0, t1, epsabs=1e-14, epsrel=1e-12)[0] / area
        wedges.append(dict(r_um=[ra, rb], angles_deg=[10, 40], polygon_um=poly, area_um2=area, mean_abs_K_a_per_um=mag, mean_K_a_per_um=[kx, ky]))
    rows = []
    for h in (0.4, 0.2, 0.1):
        r = fem(p, ProbeSpec('9000/0'), ProbeSpec('9001/0'), h)
        R = r['resistance']['R_eff_ohm']; fs = r['_field']
        cs = fs.cross_section(L1, (xc, -yc), (xc, yc))
        wr = []
        for w in wedges:
            ra_ = fs.region_average(L1, w['polygon_um'])
            wr.append(dict(mean_abs_K=ra_['mean_of_magnitude_K_a_per_um'], rel_err_mean_abs_K=rel(ra_['mean_of_magnitude_K_a_per_um'], w['mean_abs_K_a_per_um']),
                           mean_K=ra_['mean_K_vector_a_per_um'],
                           rel_err_mean_K=float(np.hypot(*(np.array(ra_['mean_K_vector_a_per_um']) - w['mean_K_a_per_um'])) / np.hypot(*w['mean_K_a_per_um'])),
                           flagged_area_um2=ra_['flagged_area_um2']))
        rows.append(dict(h_um=h, R_fem_ohm=R, rel_error_vs_mid=rel(R, R_mid), inside_polygon_bounds=R_lo <= R <= R_hi,
                         flux_fraction=cs['I_line_a'] / I0, flux_rel_error=rel(cs['I_line_a'] / I0, frac),
                         flux_consistent_fraction=cs['I_consistent_a'] / I0, flux_consistent_rel_error=rel(cs['I_consistent_a'] / I0, frac),
                         flux_flags=cs['flags'], wedges=wr, raw_max_K_mA_per_um=r['fields']['per_layer']['Metal1']['max_sheet_current_mA_per_um'],
                         conservation=cons(r), wall_s=r['_wall_s']))
    fin = rows[-1]
    worst_f = max([fin['flux_rel_error']] + [w['rel_err_mean_abs_K'] for w in fin['wedges']] + [w['rel_err_mean_K'] for w in fin['wedges']])
    ok = fin['rel_error_vs_mid'] <= 5e-3 and worst_f <= 0.05
    return dict(reference='analytic: R = Rs ln(r2/r1)/(2 pi) for circles; concentric regular 256-gons bounded by inscribed/'
                          'circumscribed circles (monotonicity of R in the electrodes); K = I/(2 pi r) r_hat',
                R_analytic_mid_ohm=R_mid, R_polygon_bounds_ohm=[R_lo, R_hi], flux_fraction_exact=frac, wedges_exact=wedges,
                levels=rows, target=dict(R=5e-3, flux_and_averages=0.05),
                finest=dict(R_rel_error=fin['rel_error_vs_mid'], worst_field_rel_error=worst_f),
                note='raw peak |K| at the inner patch rim is mesh dependent (singular-equipotential boundary); reported, not compared',
                deviation=('declared: R_out 10 um, B ring 8-10 um, chord x = 3 um |y| <= 6, wedges r 3-5 / 5-7 um. The FEM refused '
                           'h = 0.1 um (MeshResourceError: local refinement of the 20 x 20 um ring-terminal bounding box at h/4 needs '
                           '640000 candidate points > budget 200000). Run: geometry scaled to R_out 5, ring 4-5, r1 1 um (256-gon), '
                           'chord x = 1.5 um |y| <= 3, wedges r 1.5-2.5 / 2.5-3.5 um, 10-40 deg. Targets and mesh levels unchanged.'),
                geometry=dict(n_gon=N, R_out_um=Rout, r1_um=r1, r2_um=r2),
                verdict='PASS' if ok else 'FAIL')


# ------------------------------------------------------------------ P3 asymmetric constriction (independent FV)
def case_p3():
    A, B = (0, 0.5, 0.5, 1.5), (9.5, 2.5, 10, 3.5)
    p = write_gds(WORK / 'p3.gds', {M1: [(0, 0, 10, 4)], PA: [A], PB: [B]})
    boxes = [(2, 1, 4, 3), (6, 0.5, 8, 2.5)]
    fv = []
    for h in (0.05, 0.025, 0.0125):
        t = time.perf_counter()
        q = FVProblem({'M1': ([(0, 0, 10, 4)], RS1)}, {'A': ('M1', A), 'B': ('M1', B)}, [], h)
        fl = q.flux_x('M1', 3.0, 0.0, 2.0)[0] / q.I
        av = [q.box_average('M1', b) for b in boxes]
        fv.append(dict(h_um=h, R_ohm=q.R, kcl_rel=q.kcl_rel, flux_fraction=fl, unknowns=q.n_unknowns,
                       mean_abs_K_per_I=[a['mean_abs_K'] / q.I for a in av], mean_Kx_per_I=[a['mean_K'][0] / q.I for a in av],
                       wall_s=time.perf_counter() - t))
    Rx, pR, eR = richardson([x['R_ohm'] for x in fv])
    Fx, pF, eF = richardson([x['flux_fraction'] for x in fv])
    Ax = [richardson([x['mean_abs_K_per_I'][k] for x in fv]) for k in range(2)]
    rows = []
    for h in (0.2, 0.1, 0.05):
        r = fem(p, ProbeSpec(PA), ProbeSpec(PB), h)
        R = r['resistance']['R_eff_ohm']; fs = r['_field']
        cs = fs.cross_section(L1, (3.0, 0.0), (3.0, 2.0))
        avs = [fs.region_average(L1, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]) for b in boxes]
        rows.append(dict(h_um=h, R_fem_ohm=R, R_rel_error=rel(R, Rx), flux_fraction=cs['I_line_a'] / I0,
                         flux_rel_error=rel(cs['I_line_a'] / I0, Fx),
                         flux_consistent_fraction=cs['I_consistent_a'] / I0, flux_consistent_rel_error=rel(cs['I_consistent_a'] / I0, Fx),
                         mean_abs_K_per_I=[a['mean_of_magnitude_K_a_per_um'] / I0 for a in avs],
                         mean_abs_K_rel_error=[rel(a['mean_of_magnitude_K_a_per_um'] / I0, Ax[k][0]) for k, a in enumerate(avs)],
                         raw_max_K_mA_per_um=r['fields']['per_layer']['Metal1']['max_sheet_current_mA_per_um'],
                         conservation=cons(r), wall_s=r['_wall_s']))
    fin = rows[-1]
    worst = max([fin['flux_rel_error']] + fin['mean_abs_K_rel_error'])
    ok = fin['R_rel_error'] <= 5e-3 and worst <= 0.05
    return dict(reference='independent vertex-centred FV (tools/sa007/fv_reference.py), Richardson extrapolation of 3 grids',
                fv_levels=fv, fv_extrapolated=dict(R_ohm=Rx, R_order=pR, R_extrapolation_error=eR, flux_fraction=Fx, flux_order=pF,
                                                    mean_abs_K_per_I=[a[0] for a in Ax], orders=[a[1] for a in Ax]),
                levels=rows, target=dict(R=5e-3, flux_and_averages=0.05), finest=dict(R_rel_error=fin['R_rel_error'], worst_field_rel_error=worst),
                note='patch corners inside the conductor are singular (observed FV order < 2); raw peaks reported only',
                verdict='PASS' if ok else 'FAIL')


# ------------------------------------------------------------------ P4a series (exact network) and P4b distributed vias (FV)
def case_p4():
    W, e = 2.0, 0.5
    p = write_gds(WORK / 'p4a.gds', {M1: [(0, 0, 10, W)], M2: [(9, 0, 25, W)], V1: [(9, 0, 10, W)],
                                     PA: [(-1, -1, e, W + 1)], PB: [(25 - e, -1, 26, W + 1)]})
    exact = RS1 * (9 - e) / W + RV + RS2 * (25 - 10 - e) / W
    r = fem(p, ProbeSpec(PA, 'Metal1'), ProbeSpec(PB, 'Metal2'), 0.5)
    p4a = dict(R_exact_ohm=exact, R_fem_ohm=r['resistance']['R_eff_ohm'], rel_error=rel(r['resistance']['R_eff_ohm'], exact),
               target=1e-6, conservation=cons(r))
    p4a['verdict'] = 'PASS' if p4a['rel_error'] <= 1e-6 else 'FAIL'
    cuts = [(2 + 2.0 * i, 0, 2.5 + 2.0 * i, 0.5) for i in range(5)]
    A, B = (0, 0, 0.5, 0.5), (11.5, 0, 12, 0.5)
    pb = write_gds(WORK / 'p4b.gds', {M1: [(0, 0, 12, 0.5)], M2: [(0, 0, 12, 0.5)], V1: cuts, PA: [(-1, -1, 0.5, 1.5)], PB: [(11.5, -1, 13, 1.5)]})
    fv = []
    for h in (0.05, 0.025, 0.0125):
        q = FVProblem({'M1': ([(0, 0, 12, 0.5)], RS1), 'M2': ([(0, 0, 12, 0.5)], RS2)}, {'A': ('M1', A), 'B': ('M2', B)},
                      [('M1', 'M2', c, RV) for c in cuts], h)
        fv.append(dict(h_um=h, R_ohm=q.R, kcl_rel=q.kcl_rel, via_fraction=[i / q.I for i in q.via_currents()], unknowns=q.n_unknowns))
    Rx, pR, eR = richardson([x['R_ohm'] for x in fv])
    Vx = [richardson([x['via_fraction'][k] for x in fv]) for k in range(5)]
    rows = []
    for h in (0.25, 0.1, 0.05):
        r = fem(pb, ProbeSpec(PA, 'Metal1'), ProbeSpec(PB, 'Metal2'), h)
        R = r['resistance']['R_eff_ohm']
        vias = sorted(r['_field'].vias(), key=lambda v: v['center_um'][0])
        vf = [v['current_a'] / I0 for v in vias]
        rows.append(dict(h_um=h, R_fem_ohm=R, R_rel_error=rel(R, Rx), via_fraction=vf,
                         via_rel_error=[rel(a, Vx[k][0]) for k, a in enumerate(vf)], conservation=cons(r), wall_s=r['_wall_s']))
    fin = rows[-1]
    ok = fin['R_rel_error'] <= 5e-3 and max(fin['via_rel_error']) <= 0.05
    p4b = dict(reference='independent two-layer FV, same via model (ideal landing patches + lumped 9 ohm), Richardson',
               fv_levels=fv, fv_extrapolated=dict(R_ohm=Rx, R_order=pR, R_extrapolation_error=eR, via_fraction=[v[0] for v in Vx],
                                                  via_orders=[v[1] for v in Vx]),
               levels=rows, target=dict(R=5e-3, via_currents=0.05),
               finest=dict(R_rel_error=fin['R_rel_error'], worst_via_rel_error=max(fin['via_rel_error'])), verdict='PASS' if ok else 'FAIL')
    return p4a, p4b


def case_p4c():
    """SUPPLEMENTARY (not in the declaration; added after P4b turned out to be one-dimensional: its 0.5 um strips are
    fully covered by the cuts). 2-D via crowding: strips 12 x 2 um, 5 cuts 0.5 x 0.5 um centred at y = 1."""
    W = 2.0
    cuts = [(2 + 2.0 * i, 0.75, 2.5 + 2.0 * i, 1.25) for i in range(5)]
    A, B = (0, 0, 0.5, W), (11.5, 0, 12, W)
    pc = write_gds(WORK / 'p4c.gds', {M1: [(0, 0, 12, W)], M2: [(0, 0, 12, W)], V1: cuts, PA: [(-1, -1, 0.5, W + 1)], PB: [(11.5, -1, 13, W + 1)]})
    fv = []
    for h in (0.05, 0.025, 0.0125):
        q = FVProblem({'M1': ([(0, 0, 12, W)], RS1), 'M2': ([(0, 0, 12, W)], RS2)}, {'A': ('M1', A), 'B': ('M2', B)},
                      [('M1', 'M2', c, RV) for c in cuts], h)
        fv.append(dict(h_um=h, R_ohm=q.R, kcl_rel=q.kcl_rel, via_fraction=[i / q.I for i in q.via_currents()], unknowns=q.n_unknowns,
                       box_mean_abs_K_per_I=q.box_average('M1', (3, 0, 4, 2))['mean_abs_K'] / q.I))
    Rx, pR, eR = richardson([x['R_ohm'] for x in fv])
    Vx = [richardson([x['via_fraction'][k] for x in fv]) for k in range(5)]
    Bx = richardson([x['box_mean_abs_K_per_I'] for x in fv])
    rows = []
    for h in (0.25, 0.1, 0.05):
        r = fem(pc, ProbeSpec(PA, 'Metal1'), ProbeSpec(PB, 'Metal2'), h)
        R = r['resistance']['R_eff_ohm']
        vias = sorted(r['_field'].vias(), key=lambda v: v['center_um'][0])
        vf = [v['current_a'] / I0 for v in vias]
        ba = r['_field'].region_average(L1, [(3, 0), (4, 0), (4, 2), (3, 2)])['mean_of_magnitude_K_a_per_um'] / I0
        rows.append(dict(h_um=h, R_fem_ohm=R, R_rel_error=rel(R, Rx), via_fraction=vf, via_rel_error=[rel(a, Vx[k][0]) for k, a in enumerate(vf)],
                         box_mean_abs_K_rel_error=rel(ba, Bx[0]), conservation=cons(r), wall_s=r['_wall_s']))
    fin = rows[-1]
    ok = fin['R_rel_error'] <= 5e-3 and max(fin['via_rel_error']) <= 0.05 and fin['box_mean_abs_K_rel_error'] <= 0.05
    return dict(supplementary=True, reason='added after the run: P4b (declared) is one-dimensional; targets as declared for P4b',
                reference='independent two-layer FV, same via model, Richardson', fv_levels=fv,
                fv_extrapolated=dict(R_ohm=Rx, R_order=pR, R_extrapolation_error=eR, via_fraction=[v[0] for v in Vx], via_orders=[v[1] for v in Vx],
                                     box_mean_abs_K_per_I=Bx[0], box_order=Bx[1]),
                levels=rows, finest=dict(R_rel_error=fin['R_rel_error'], worst_via_rel_error=max(fin['via_rel_error']),
                                         box_rel_error=fin['box_mean_abs_K_rel_error']),
                verdict='PASS' if ok else 'FAIL')


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    p4a, p4b = case_p4()
    out = dict(schema='peoc.sa007.test_c/1', git_head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               python=platform.python_version(), numpy=np.__version__,
               stack=dict(profile=STACK.profile_id, Rs_Metal1=RS1, Rs_Metal2=RS2, R_Via1=RV), excitation_a=I0,
               declaration='docs/SA-007/evidence/experimental_declaration.md',
               independence=('FV reference: own rasterisation, assembly, terminal/via treatment and post-processing (numpy/scipy only, '
                             'no project import); analytic references derived in this script. Shared: the model definition '
                             '(sheet conductors, ideal terminal and landing patches, lumped via).'),
               flux_estimator=('partial chords (an end inside the conductor): primary = I_line (raw element K along the segment); '
                               'I_consistent (element nodal currents) is reported too: it equals the cut current only for a complete '
                               'cut (boundary to boundary) and does not converge on partial chords (finding F-C1)'),
               P1=case_p1(), P2=case_p2(), P3=case_p3(), P4a=p4a, P4b=p4b, P4c_supplementary=case_p4c())
    out['wall_s'] = time.perf_counter() - t0
    out['verdicts'] = {k: out[k]['verdict'] for k in ('P1', 'P2', 'P3', 'P4a', 'P4b', 'P4c_supplementary')}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=float), encoding='utf8')
    print(json.dumps(out['verdicts']))
    for k in ('P1', 'P2', 'P3', 'P4b', 'P4c_supplementary'):
        print(k, json.dumps(out[k].get('finest') or out[k].get('max_rel_error')))
    print('P4a', p4a['rel_error'], 'wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
