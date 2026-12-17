"""SA-010 checkpoint 1: evidence for the analytical/discrete reference problems -> docs/SA-010/checkpoint1/analytical_reference.json"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import analytic as A, physics_reference as P  # noqa: E402

out = dict(schema='peoc.sa010.analytical_reference/1')
out['continuous_bus'] = A.uniform_injection_closed_form(0.088, 31.0, 155.0, 0.03)
rows = []
for n in (4, 10, 20):
    q = P.uniform_injection_q(n); hmin, hmax, g, mean = 1.0, 9.0, 0.25, 5.0
    ho = P.greedy_optimum(q, mean, hmin, hmax, g); h, st = P.pairwise_transfer(q, [mean] * n, hmin, hmax, g, steps=[8, 4, 2, 1])
    rows.append(dict(stations=n, grid=g, bounds=[hmin, hmax], mean_height=mean, optimum=ho, loss_uniform=P.loss(q, [mean] * n),
                     loss_optimum=P.loss(q, ho), reduction=1 - P.loss(q, ho) / P.loss(q, [mean] * n), transfer_search_loss=P.loss(q, h),
                     transfer_reaches_optimum=abs(P.loss(q, h) - P.loss(q, ho)) <= 1e-12 * P.loss(q, ho), transfer_stats=st))
out['discrete_stations'] = rows
sens = []
for seed in (0, 1, 2):
    edges, r = P.random_network(seed); R0, rs = P.network_sensitivities(12, edges, r, 0, 11)
    sens.append(dict(seed=seed, R_eff=R0, edges=len(edges),
                     max_rel_err_dR_dr=max(abs(x['analytic_dR_dr'] - x['fd_dR_dr']) / max(abs(x['fd_dR_dr']), 1e-30) for x in rs),
                     max_abs_err_dR_dg=max(abs(x['analytic_dR_dg'] - x['fd_dR_dg']) for x in rs),
                     euler_check=sum(x['analytic_dR_dr'] * ri for x, ri in zip(rs, r)) / R0 - 1))
out['passive_sensitivity_identities'] = sens
dst = ROOT / 'docs/SA-010/checkpoint1/analytical_reference.json'; dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(json.dumps(out, indent=1, default=float), encoding='utf8')
for r in rows:
    print(r['stations'], 'reduction %.4f' % r['reduction'], 'transfer reaches optimum', r['transfer_reaches_optimum'], r['transfer_stats'])
for s in sens:
    print('seed', s['seed'], 'R %.4f' % s['R_eff'], 'max rel err dR/dr %.1e' % s['max_rel_err_dR_dr'], 'euler %.1e' % s['euler_check'])
