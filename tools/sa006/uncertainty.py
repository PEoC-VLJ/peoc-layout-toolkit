"""SA-006 s.7 / Test I: paired mesh refinement, empirical uncertainty budget, improvement verdicts.

    python tools/sa006/uncertainty.py PS_NG200 [PS_NG50]

For each candidate c and baseline b (uniform, SA-005 taper) and each current:
  improvement I_h = 1 - R_c(h) / R_b(h) on every refinement level h (same physical model, same
  section locations / windows; geometry identical between levels).
  Budget U (conservative, linear sum; NOT a statistical confidence interval):
    mesh       |I_finest - I_second|  (paired change between the two finest levels)
    reference  |dR/R partitioned vs coupled| of c plus that of b (h = 0.15; the largest measured
               value over the verified layouts is used for layouts without a coupled run)
    setpoint   achieved-current relative error of c plus b (finest level)
    geometry   per-net Metal3 area quantisation |dA|/A_net (upper bound of its relative effect)
  Verdict: I_finest > 3U -> IMPROVEMENT_ROBUST; U < I <= 3U -> IMPROVEMENT_BELOW_3X_MARGIN;
  |I| <= U -> NUMERICALLY_INCONCLUSIVE; I < -U -> WORSE. Sign stability over all levels reported.
Mesh convergence targets (two finest levels): R < 0.5 %, materially significant layer power
(>= 1 % of P_all) < 2 %, required Metal3 cut currents (relative to the net current) and fixed
regions < 5 %; raw peaks reported, never certified."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import save, load, currents  # noqa: E402

BASE = ('uniform', 'taper_SA005')
CANDS = ('R1', 'R2', 'Eref2', 'Elow2')


def pt(res, tag, h, k):
    r = res.get(f'{tag}@{h}') or {}
    pts = r.get('points') or []
    return pts[k] if len(pts) > k and pts[k].get('R_DS_on_ohm') else None


def convergence(res, tag, hs, k):
    ps = [pt(res, tag, h, k) for h in hs]
    ok = [(h, p) for h, p in zip(hs, ps) if p]
    if len(ok) < 2:
        return None
    (h1, a), (h2, b) = ok[-2], ok[-1]
    p_all = b['P_all_terminals_w']
    layers = {l: abs(b['P_metal_by_layer_w'][l] / a['P_metal_by_layer_w'][l] - 1) for l in b['P_metal_by_layer_w']
              if b['P_metal_by_layer_w'][l] >= 0.01 * p_all}
    small = {l: abs(b['P_metal_by_layer_w'][l] / a['P_metal_by_layer_w'][l] - 1) for l in b['P_metal_by_layer_w']
             if b['P_metal_by_layer_w'][l] < 0.01 * p_all}
    ca = {r['id']: r for r in a['em']['metal3_sections']}; cb = {r['id']: r for r in b['em']['metal3_sections']}
    i_net = b['I_target_a']
    cuts = [abs(cb[i]['I_a'] - ca[i]['I_a']) / i_net for i in cb if i in ca and cb[i].get('I_a') is not None and ca[i].get('I_a') is not None]
    reg = {n: abs(b['regions'][n]['mean_K_a_per_um'] / a['regions'][n]['mean_K_a_per_um'] - 1) for n in b.get('regions', {})
           if n in a.get('regions', {}) and a['regions'][n]['mean_K_a_per_um']}
    u_m3 = [(x.get('em') or {}).get('max_utilisation_by_layer', {}).get('Metal3') for x in (a, b)]
    out = dict(levels=[h1, h2], R_change=abs(b['R_DS_on_ohm'] / a['R_DS_on_ohm'] - 1), layer_power_change_significant=layers,
               layer_power_change_minor=small, via_power_change=abs(b['P_vias_w'] / a['P_vias_w'] - 1),
               metal3_cut_change_max=max(cuts, default=None), metal3_cuts=len(cuts), region_change=reg,
               metal3_max_utilisation=u_m3, metal3_max_utilisation_change=abs(u_m3[1] / u_m3[0] - 1) if all(u_m3) else None,
               raw_max_K=dict(coarse=a.get('raw_max_K_a_per_um'), fine=b.get('raw_max_K_a_per_um'),
                              note='raw peaks at re-entrant corners / ideal-patch edges: reported, not certified'))
    out['targets_met'] = dict(R=out['R_change'] < 0.005, layer_power=all(v < 0.02 for v in layers.values()),
                              metal3_cuts=(out['metal3_cut_change_max'] or 0) < 0.05, regions=all(v < 0.05 for v in reg.values()))
    return out


def main(bench):
    m = load(f'verify_mesh_{bench}.json')
    cp = load(f'verify_coupled_{bench}.json') or {}
    fin = load(f'finalists_{bench}.json') or {}
    if not m:
        raise SystemExit('run verify.py mesh first')
    res, hs = m['results'], m['levels_um']
    ref_err = {}
    for tag, r in (cp.get('results') or {}).items():
        ref_err[tag] = [c['R'] if c else None for c in r['comparison']]
    worst_ref = [max((v[k] for v in ref_err.values() if v[k] is not None), default=3e-7) for k in (0, 1)]
    tol = {t: max(abs(e) for e in d['area_error_by_net_um2'].values()) / min(d['metal3_area_source_um2'].values())
           for t, d in (fin.get('finalists') or {}).items()}
    out = dict(benchmark=bench, levels_um=hs, convergence={}, comparisons={}, definitions=__doc__)
    for k, lab in ((0, 'I_ref'), (1, 'I_low')):
        out['convergence'][lab] = {t: convergence(res, t, hs, k) for t in BASE + CANDS if pt(res, t, hs[0], k)}
        for c in CANDS:
            for b in BASE:
                series = []
                for h in hs:
                    pc, pb = pt(res, c, h, k), pt(res, b, h, k)
                    series.append(None if not (pc and pb) else 1 - pc['R_DS_on_ohm'] / pb['R_DS_on_ohm'])
                ok = [(h, v) for h, v in zip(hs, series) if v is not None]
                if len(ok) < 2:
                    continue
                i_f = ok[-1][1]
                u_mesh = abs(ok[-1][1] - ok[-2][1])
                u_ref = (ref_err.get(c, [None, None])[k] or worst_ref[k]) + (ref_err.get(b, [None, None])[k] or worst_ref[k])
                pc, pb = pt(res, c, hs[-1], k), pt(res, b, hs[-1], k)
                u_set = (pc.get('setpoint_relative_error') or 0) + (pb.get('setpoint_relative_error') or 0)
                u_geo = tol.get(c, 0.0) + (tol.get(b, 0.0) if b in tol else 0.0)
                U = u_mesh + u_ref + u_set + u_geo
                verdict = ('IMPROVEMENT_ROBUST' if i_f > 3 * U else 'IMPROVEMENT_BELOW_3X_MARGIN' if i_f > U else
                           'NUMERICALLY_INCONCLUSIVE' if abs(i_f) <= U else 'WORSE')
                signs = {(v > 0) for _, v in ok}
                # EM margin of the candidate
                emc = (pc.get('em') or {})
                out['comparisons'][f'{c}_vs_{b}@{lab}'] = dict(
                    improvement_by_level=dict(zip(map(str, hs), series)), improvement_finest=i_f,
                    budget=dict(mesh=u_mesh, reference=u_ref, setpoint=u_set, geometry_quantisation=u_geo, total=U),
                    ratio_to_budget=i_f / U if U else None, verdict=verdict, sign_stable=len(signs) == 1,
                    P_DS_improvement_finest=1 - pc['P_DS_w'] / pb['P_DS_w'],
                    P_metal3_change_finest=pc['P_metal_by_layer_w']['30/0'] / pb['P_metal_by_layer_w']['30/0'] - 1,
                    em_candidate=dict(status=emc.get('status'), max_utilisation=emc.get('max_utilisation'),
                                      by_layer=emc.get('max_utilisation_by_layer')))
    p = save(f'test_i_uncertainty_{bench}.json', out)
    print(p)
    for k, v in out['comparisons'].items():
        print(k, f"{100 * v['improvement_finest']:+.3f} %", f"U {100 * v['budget']['total']:.4f} %", v['verdict'], v['sign_stable'])


if __name__ == '__main__':
    for b in sys.argv[1:]:
        main(b)
