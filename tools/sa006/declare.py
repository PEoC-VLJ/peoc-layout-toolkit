"""SA-006 pre-search declaration (written BEFORE any search; never edited afterwards).

    python tools/sa006/declare.py

Fixes the operating points, the lower-load rule with its justification from the SA-005 baseline
evidence, parameter families and bounds, grid / area tolerance, search method, budgets,
ranking, cut-set capacity bounds and the acceptance thresholds of s.7."""
import json
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, BENCH, EVID, SA5, FINGERS, I_PER_FINGER_REF, LOW_DIVISOR, BUDGET, currents, save, load, sha256, git_head)  # noqa
from klayout_power_switch_extractor.optimisation import geometry as G, em_scope  # noqa: E402

if (EVID / 'declaration.json').exists():
    raise SystemExit('declaration.json exists: the declaration is frozen (s.2: established before the search)')

base = {}
for pair in ('PS_NG50_TAPER', 'PS_NG200_TAPER'):
    d = load(f'wp7_baselines_{pair}.json', SA5)['result']['variants']
    uni = pair.replace('_TAPER', '')
    base[uni] = d[uni]['em_fixed_current']['max_resolved_utilisation_by_layer']
non_m3 = {k: max(v for l, v in u.items() if l != 'Metal3') for k, u in base.items()}
justification = dict(
    rule=f'I_low = I_ref / {LOW_DIVISOR} (0.075 mA per physical finger)',
    criterion=('largest power-of-two divisor for which the SA-005 uniform baseline utilisation of every UNCHANGED layer '
               '(Metal1, Metal2, Via1, Via2) at I_ref, scaled linearly, is <= 0.5 on NG50 and NG200 (margin 2 for current '
               'redistribution by the Metal3 shape); the linear scaling is used only to choose the load, every candidate is '
               'solved with the nonlinear fixed-current PSP model at I_low'),
    sa005_uniform_max_utilisation_by_layer_at_I_ref=base, max_unchanged_layer_utilisation_at_I_ref=non_m3,
    scaled_to_I_low={k: v / LOW_DIVISOR for k, v in non_m3.items()},
    divisor_4_would_give={k: v / 4 for k, v in non_m3.items()},
    sa005_uniform_metal3_at_I_low_linear_estimate={k: u['Metal3'] / LOW_DIVISOR for k, u in base.items()},
    sources=[str((SA5 / f'wp7_baselines_{p}.json').relative_to(ROOT)) for p in ('PS_NG50_TAPER', 'PS_NG200_TAPER')])
assert all(v / LOW_DIVISOR <= 0.5 for v in non_m3.values()) and not all(v / (LOW_DIVISOR / 2) <= 0.5 for v in non_m3.values())

fam1 = G.Family(stations=4); fam2 = G.Family(stations=4, groups=('near', 'mid', 'far'))
bounds = {}
for n in ('PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG1000'):
    s = G.recognise(BENCH / f'{n}.gds')
    i_ref, i_low = currents(n)
    edges = G.station_edges(s, fam1)
    bounds[n] = dict(I_ref_a=i_ref, I_low_a=i_low, wa_um=s.wa, header_area_um2=s.header_area_by_net, metal3_area_by_net_um2=s.metal3_area_by_net,
                     station_edges_um=edges, e_max_um=G.e_max(s), groups={g: [t.index for t in s.stripes if t.group == g] for g in fam2.groups},
                     area_tol_um2=0.5 * G.GRID_UM * (edges[-1] - edges[-2]),
                     cutset={f'stage{f.stage}_{lab}': em_scope.cutset_bound(s, f, i) for f in (fam1, fam2) for lab, i in (('I_ref', i_ref), ('I_low', i_low))})

decl = dict(
    schema='peoc.sa006.declaration/1', written_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), git_head=git_head(),
    operating_points=dict(VGS_v=1.2, VBS_v=0.0, VS_v=0.0, temperature_c=27.0, corner='mos_tt', beol_temperature_model='reference',
                          I_ref=f'{I_PER_FINGER_REF * 1e3} mA per physical finger (SA-005 matched-current baseline)',
                          I_low=justification['rule'], per_benchmark={n: dict(I_ref_a=b['I_ref_a'], I_low_a=b['I_low_a']) for n, b in bounds.items()},
                          control='fixed external drain current (ideal source), VDS solved; reachability checked at VDS = 1.2 V (domain edge)',
                          independent_check_point='VGS = 1.0 V at I_ref (not used in any search); fixed-voltage VDS = 0.1 V as secondary protocol'),
    lower_load_justification=justification,
    numerics=dict(h_um=0.15, segmentation='contacts (SA-004/SA-005 default)', search_backend='partitioned',
                  verification_backend='sparse (coupled ngspice reference) at the same mesh and point',
                  refinement_levels_um=[0.15, 0.1, 0.075], em_pitch_um=0.1),
    parameterisation=dict(
        stage1='header heights on 4 equal pad-relative stations, symmetric (same profile for S and D, 180-degree symmetric layout)',
        stage2='stage 1 + per-side extension of the comb stripes of groups near/mid/far into the vacant half of the neighbouring '
               'opposite-net column over the stripe lead zone; extension area taken from the header (per-net budget frozen)',
        bounds=dict(h_um=[G.H_MIN_UM, G.H_MAX_UM], e_um='[0, e_max] (spacing 0.24 um kept to the symmetric neighbour)'),
        grid_um=G.GRID_UM, rounding='half away from zero to the 5 nm grid; area repair on station 4 (farthest from the pad)',
        area=('per-net Metal3 union area frozen to the source value; |error| <= 0.5 * grid * L_station and never above the cap '
              'beyond that tolerance'),
        envelope='generated metal only in x = [0, WA], y within H_MAX of the header inner edges; pads, stripes, vias untouched',
        representable_baselines='uniform (exact, XOR = 0); SA-005 manual taper (10 steps) NOT representable on 4 stations: '
                                'independent baseline; 4-station sampling of the same linear law used as a start'),
    search=dict(method='opportunistic compass search, area-preserving moves (all station pairs; stage 2 + group extension vs uniform '
                       'header change), last successful direction first, step halving',
                h_steps_um=[1.0, 0.5, 0.25, 0.125], e_steps_um=[0.4, 0.2, 0.1, 0.05], starts=['uniform', 'taper4', 'current_weighted',
                'best stage-1 vector (stage-2 searches)', 'NG50 best vectors (NG200, same WA and header area)'],
                improvement_tolerance=dict(f_relative=1e-6, violation_absolute=1e-6),
                ranking='invalid < infeasible (max violation, EM_UNKNOWN = +inf) < feasible (objective)', budgets_distinct_evaluations=BUDGET,
                problems=dict(R1='Problem R, stage 1, I_ref', R2='Problem R, stage 2, I_ref', Eref2='Problem E, stage 2, I_ref '
                              '(cut-set bound proves infeasibility -> minimise the maximum violation)', Elow2='Problem E, stage 2, I_low'),
                objective='f = V_DS,ext / I_target at fixed current (= P_DS / I_target^2)'),
    em_scope=dict(label=em_scope.SCOPE_LABEL, required='topology-aware Metal3 sections; identified Metal1/Metal2 straight sections '
                  '(resolved); every Via1/Via2 cut', excluded='junction/bend regions (indicators), ideal patches (UNRESOLVED, fixed between '
                  'candidates), contact level NOT_MODELLED'),
    acceptance_thresholds=dict(R_variation=0.005, layer_power=0.02, sections_and_regions=0.05, current_setpoint=1e-3, imbalance=1e-6,
                               improvement_vs_uncertainty='claimed improvement must exceed the empirical uncertainty budget (target 3x), '
                                                          'else NUMERICALLY_INCONCLUSIVE'),
    benchmarks=bounds,
    source_hashes={n: sha256(BENCH / f'{n}.gds') for n in FINGERS},
    sa005_test_c_region_archive={p: sha256(SA5 / p) for p in ('test_c_g_backends_PS_NG10.json', 'test_c_g_backends_PS_NG50.json',
                                                             'test_c_g_backends_PS_NG200.json')})
print(save('declaration.json', decl))
print(json.dumps(justification['scaled_to_I_low'], indent=1), json.dumps({n: {k: v['status'] for k, v in b['cutset'].items()} for n, b in bounds.items()}, indent=1))
