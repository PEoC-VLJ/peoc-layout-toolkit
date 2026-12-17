"""SA-010 pilot, inexpensive analytical replay of methods A, B, C (multi-seed, no electrical solve).

Problem (declared, deterministic, 20 stations, exact area in 5 nm quanta, H in [1, 9] um, mean 5 um):
    R(h) = R0 + sum_k q_k(h) / h_k + kappa * sum_k (h_{k+1} - h_k)^2,   q_k(h) = q0_k * (h_k / 5)^gamma
with q0 from a linearly decaying header current (uniform injection, pad at k = 0). gamma > 0 makes the station weights
geometry-dependent (as in the coupled problem) and kappa adds a non-separable term the physics model does not contain.
The "measured" station weight returned to B and C is q_k(h) (= station loss x height), as in an electrical record.
Same start, same budget (20 new evaluations, the start is pre-solved = initialisation), same ledger for all methods.
Seeds: 0 = uniform start; 1..9 = admissible random perturbations of the uniform start (identical for every method).
Reference: continuous constrained optimum (SLSQP, a lower bound for the grid problem).
Output: docs/SA-010/pilot/analytic_replay.json"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import sa010_methods as M  # noqa: E402
from klayout_power_switch_extractor.optimisation.search import PatternSearch, Problem  # noqa: E402

OUT = ROOT / 'docs/SA-010/pilot'; OUT.mkdir(parents=True, exist_ok=True)
N, MEAN, GAMMA, KAPPA, R0 = 20, 5.0, 0.3, 0.004, 1.0
BUDGET, SEEDS = 20, list(range(10))


def q0():
    e = np.linspace(0, 1, N + 1)
    return np.array([((1 - a) ** 3 - (1 - b) ** 3) / 3 for a, b in zip(e, e[1:])]) * 40.0     # int (1-s)^2 ds, scaled


Q0 = q0()


def true_R(h):
    h = np.asarray(h, float)
    q = Q0 * (h / MEAN) ** GAMMA
    return R0 + float(np.sum(q / h)) + KAPPA * float(np.sum(np.diff(h) ** 2)), q


def make_eval(pre):
    calls = dict(n=0)

    def ev(cand, origin):
        h = cand['vec']
        if cand['geometry_hash'] in pre:
            return dict(pre[cand['geometry_hash']], cache='HIT')
        calls['n'] += 1
        R, q = true_R(h)
        return dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=R)], q=q.tolist(), cache='MISS')
    return ev, calls


def start_for(seed, sp):
    v = [MEAN] * N
    if seed:
        rng = np.random.default_rng(1000 + seed)
        for _ in range(12):
            i, j = rng.choice(N, 2, replace=False); d = float(rng.choice([0.25, 0.5, 1.0]))
            if v[i] + d <= 9 and v[j] - d >= 1:
                v[i] += d; v[j] -= d
    return list(sp.materialise(v)['vec'])


def continuous_optimum():
    cons = dict(type='eq', fun=lambda h: np.sum(h) - N * MEAN)
    best = None
    for x0 in (np.full(N, MEAN), np.linspace(8, 2, N)):
        r = minimize(lambda h: true_R(h)[0], x0, bounds=[(1, 9)] * N, constraints=[cons], method='SLSQP', options=dict(maxiter=500, ftol=1e-14))
        if best is None or r.fun < best.fun:
            best = r
    return float(best.fun), best.x.tolist()


def main():
    sp = M.SyntheticSpace(N, MEAN)
    weights = lambda rec: np.asarray(rec['q'])
    scale = lambda rec: 1.0
    r_opt, h_opt = continuous_optimum()
    out = dict(schema='peoc.sa010.analytic_replay/1', problem=dict(N=N, mean=MEAN, gamma=GAMMA, kappa=KAPPA, R0=R0, budget=BUDGET,
                                                                     definition=__doc__.split('Output:')[0]),
               continuous_optimum=dict(R=r_opt, h=h_opt), runs=[])
    for seed in SEEDS:
        v0 = start_for(seed, sp)
        c0 = sp.materialise(v0); R0s, q = true_R(c0['vec'])
        pre = {c0['geometry_hash']: dict(status='OK', points=[dict(status='OK', R_DS_on_ohm=R0s)], q=q.tolist())}
        row = dict(seed=seed, start=v0, R_start=R0s, methods={})
        for name in ('A', 'B', 'C'):
            ev, calls = make_eval(pre)
            led = PatternSearch(sp, ev, Problem('R'), budget=BUDGET, name=name, max_proposals=2000)
            t = time.time()
            if name == 'A':
                res = led.run([('common', v0)])
                diag = None
            elif name == 'B':
                res, run = M.run_b(led, sp, v0, weights, scale)
                diag = run.diag
            else:
                res, run = M.run_c(led, sp, v0, weights, scale, M.gp_subprocess, seed=20261203 + seed)
                diag = dict(proposals=run.diag, gp=run.gp_log)
            hist = []
            best = R0s
            for e in led.archive:
                if e.get('electrical') and e.get('cache') != 'HIT':
                    r = (e.get('summary') or {}).get('points', [{}])[0].get('R_DS_on_ohm')
                    if r is not None:
                        best = min(best, r)
                    hist.append(best)
            row['methods'][name] = dict(termination=res.get('termination'), solver_calls=calls['n'], distinct=led.distinct,
                                        proposals=len(led.archive), rejected=sum(1 for e in led.archive if e['status'] == 'REJECTED_GEOMETRY'),
                                        duplicates=sum(1 for e in led.archive if e['status'] == 'DUPLICATE_GEOMETRY'),
                                        best_R=best, gap_to_continuous_optimum=best - r_opt,
                                        improvement_vs_start=R0s - best, best_vs_eval=hist, wall_s=time.time() - t, diagnostics=diag)
            print(f'seed {seed} {name}: best {best:.6f} (start {R0s:.6f}, opt {r_opt:.6f}) calls {calls["n"]} term {res.get("termination")}', flush=True)
        out['runs'].append(row)
    agg = {}
    for name in ('A', 'B', 'C'):
        g = np.array([r['methods'][name]['gap_to_continuous_optimum'] for r in out['runs']])
        imp = np.array([r['methods'][name]['improvement_vs_start'] for r in out['runs']])
        agg[name] = dict(gap_median=float(np.median(g)), gap_max=float(g.max()), gap_min=float(g.min()),
                         improvement_median=float(np.median(imp)), calls_max=max(r['methods'][name]['solver_calls'] for r in out['runs']))
    wins = dict(C_better_than_B=sum(r['methods']['C']['best_R'] < r['methods']['B']['best_R'] - 1e-12 for r in out['runs']),
                B_better_than_C=sum(r['methods']['B']['best_R'] < r['methods']['C']['best_R'] - 1e-12 for r in out['runs']),
                B_better_than_A=sum(r['methods']['B']['best_R'] < r['methods']['A']['best_R'] - 1e-12 for r in out['runs']))
    out.update(aggregate=agg, pairwise=wins)
    (OUT / 'analytic_replay.json').write_bytes(json.dumps(out, indent=1, default=str).encode('utf8'))
    print(json.dumps(dict(aggregate=agg, pairwise=wins), indent=1))


if __name__ == '__main__':
    main()
