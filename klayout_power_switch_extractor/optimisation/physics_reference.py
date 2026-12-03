"""SA-010 analytical and discrete reference problems for physics-guided width allocation (pure numpy, no solver).

1. Continuous bus (SA-006 optimisation/analytic.py, reused): P[w] = Rs * int I(x)^2 / w(x) dx under int w = A; optimum
   w ~ |I|; uniform injection: ideal taper has 25 % less BUS loss than the uniform bus (not a total R_ON prediction).

2. Discrete station problem with a provably known optimum (this module):
       minimise  P(h) = sum_k q_k / h_k      (q_k = Rs * int_station I^2 dx / L_k^2 ... any positive weights)
       subject to sum_k L_k h_k = A,  h_k in {hmin, hmin+g, ..., hmax}  (grid g, bounds, exact area).
   With equal station lengths the area constraint fixes the number of grid quanta; P is separable and convex in each
   h_k, so the exact discrete optimum is obtained by GREEDY MARGINAL ALLOCATION of quanta (classical result for
   separable convex resource allocation with integer variables). `brute_force` verifies it on small instances.

3. Passive sensitivity identities for a linear resistor network at fixed terminal current I:
       dR_eff/dr_e = (i_e / I)^2,      dR_eff/dg_e = -(dV_e / I)^2
   (Tellegen / energy argument; fixed topology, positive conductances). They motivate width transfers; they are NOT
   exact shape derivatives of the nonlinear PSP-coupled problem, where a shape change also changes currents,
   topology and device operating points. `network_sensitivities` returns the analytic values and finite differences.

4. Pairwise-transfer search (prototype of the SA-010 physics-guided method B on problem 2): moves one grid quantum (or
   a step on the declared ladder) of height from station i to station j, ranked by the marginal-loss estimate
   q_i/h_i^2 - q_j/h_j^2; rejects proposals that violate bounds; recognises duplicates; stops when no admissible
   transfer improves P. Reports proposals, rejected, duplicate and accepted counts.
"""
from __future__ import annotations

import itertools
import math

import numpy as np


# ----------------------------------------------------------------------------- 2. discrete station problem
def loss(q, h):
    return float(sum(qi / hi for qi, hi in zip(q, h)))


def _quanta(v, hmin, g):
    return int(round((v - hmin) / g))


def greedy_optimum(q, A_per_len, hmin, hmax, g):
    """Exact optimum of sum q_k/h_k, equal station lengths, mean height A_per_len (exact on the grid), hmin<=h<=hmax."""
    n = len(q)
    total = _quanta(A_per_len * n, hmin * n, g)            # quanta above hmin to distribute
    if abs((A_per_len * n - hmin * n) / g - total) > 1e-9:
        raise ValueError('area is not reachable on the grid')
    kmax = _quanta(hmax, hmin, g)
    if not 0 <= total <= kmax * n:
        raise ValueError('area outside the bounds')
    k = [0] * n
    for _ in range(total):
        best, gain = None, -math.inf
        for i in range(n):
            if k[i] < kmax:
                h0 = hmin + k[i] * g
                d = q[i] / h0 - q[i] / (h0 + g)            # marginal loss reduction of one more quantum
                if d > gain + 1e-15:
                    best, gain = i, d
        k[best] += 1
    return [hmin + ki * g for ki in k]


def brute_force(q, A_per_len, hmin, hmax, g):
    n = len(q); total = _quanta(A_per_len * n, hmin * n, g); kmax = _quanta(hmax, hmin, g)
    best, bh = math.inf, None
    for ks in itertools.product(range(kmax + 1), repeat=n):
        if sum(ks) == total:
            h = [hmin + k * g for k in ks]; v = loss(q, h)
            if v < best - 1e-15:
                best, bh = v, h
    return bh


def uniform_injection_q(n, L=1.0, i_total=1.0, rs=1.0):
    """q_k = Rs * int_station I(x)^2 dx / L_k^2 * L_k ... for I(x) = I_t x / L on n equal stations (width = height here)."""
    edges = np.linspace(0, L, n + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        out.append(rs * (i_total / L) ** 2 * (b ** 3 - a ** 3) / 3.0)   # int I^2 dx over the station; / h gives P
    return out


# ----------------------------------------------------------------------------- 4. pairwise-transfer search (method B prototype)
def pairwise_transfer(q, h0, hmin, hmax, g, *, max_iter=10000, steps=None):
    """Deterministic area-preserving pairwise transfers ranked by marginal loss. steps: declared step ladder in grid
    quanta (default [1]). Returns (h, stats)."""
    h = list(h0); n = len(h)
    steps = steps or [1]
    seen = {tuple(round(x / g) for x in h)}
    stats = dict(proposals=0, rejected_bounds=0, duplicates=0, accepted=0, evaluations=1)
    for _ in range(max_iter):
        improved = False
        for s in steps:
            d = s * g
            marg = [q[i] / (h[i] * h[i]) for i in range(n)]             # -dP/dh_i
            order = sorted(((marg[j] - marg[i], i, j) for i in range(n) for j in range(n) if i != j), reverse=True)
            for est, i, j in order:
                if est <= 0:
                    break                                               # no transfer predicted to help
                stats['proposals'] += 1
                if h[i] - d < hmin - 1e-12 or h[j] + d > hmax + 1e-12:
                    stats['rejected_bounds'] += 1; continue
                trial = list(h); trial[i] -= d; trial[j] += d
                key = tuple(round(x / g) for x in trial)
                if key in seen:
                    stats['duplicates'] += 1; continue
                seen.add(key); stats['evaluations'] += 1
                if loss(q, trial) < loss(q, h) - 1e-15:
                    h = trial; stats['accepted'] += 1; improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return h, stats


# ----------------------------------------------------------------------------- 3. network sensitivities
def network_resistance(n_nodes, edges, r, a, b):
    """Effective resistance between nodes a and b; edges [(u, v)], r [ohm]. Returns (R, node voltages at I = 1 A)."""
    G = np.zeros((n_nodes, n_nodes))
    for (u, v), re in zip(edges, r):
        g = 1.0 / re
        G[u, u] += g; G[v, v] += g; G[u, v] -= g; G[v, u] -= g
    keep = [k for k in range(n_nodes) if k != b]
    rhs = np.zeros(n_nodes); rhs[a] = 1.0                      # 1 A into a, out of b (ground)
    V = np.zeros(n_nodes)
    V[keep] = np.linalg.solve(G[np.ix_(keep, keep)], rhs[keep])
    return float(V[a] - V[b]), V


def network_sensitivities(n_nodes, edges, r, a, b, rel_step=1e-4):
    """Analytic sensitivities and central finite differences (step 1e-4 relative: truncation ~1e-8 relative, round-off ~1e-12)."""
    R0, V = network_resistance(n_nodes, edges, r, a, b)
    I = 1.0
    rows = []
    for e, ((u, v), re) in enumerate(zip(edges, r)):
        dv = V[u] - V[v]; ie = dv / re
        an_r = (ie / I) ** 2; an_g = -(dv / I) ** 2
        h = rel_step * re
        rp = list(r); rp[e] = re + h; rm = list(r); rm[e] = re - h
        fd_r = (network_resistance(n_nodes, edges, rp, a, b)[0] - network_resistance(n_nodes, edges, rm, a, b)[0]) / (2 * h)
        g = 1.0 / re; dg = rel_step * g
        rp = list(r); rp[e] = 1.0 / (g + dg); rm = list(r); rm[e] = 1.0 / (g - dg)
        fd_g = (network_resistance(n_nodes, edges, rp, a, b)[0] - network_resistance(n_nodes, edges, rm, a, b)[0]) / (2 * dg)
        rows.append(dict(edge=e, analytic_dR_dr=an_r, fd_dR_dr=fd_r, analytic_dR_dg=an_g, fd_dR_dg=fd_g))
    return R0, rows


def random_network(seed=0, n_nodes=12, extra_edges=14):
    """Connected random resistor network (spanning chain + random chords), positive resistances 0.5..5 ohm."""
    rng = np.random.default_rng(seed)
    edges = [(k, k + 1) for k in range(n_nodes - 1)]
    while len(edges) < n_nodes - 1 + extra_edges:
        u, v = sorted(rng.choice(n_nodes, 2, replace=False).tolist())
        if (u, v) not in edges:
            edges.append((u, v))
    r = rng.uniform(0.5, 5.0, len(edges)).tolist()
    return edges, r


# ----------------------------------------------------------------------------- 5. one-shot proportional reallocation (method B core)
def proportional_allocation(q, mean, hmin, hmax, g):
    """Separable loss sum q_k/h_k with sum h_k = n*mean: continuous KKT optimum h_k = clip(c*sqrt(q_k), hmin, hmax)
    (bisection on c), then projection to the grid with the exact quanta count: round down, then give the remaining quanta
    to the stations with the largest marginal gain. In the electrical problem q_k is estimated from ONE solve
    (station Metal3 power x height); the coupled q_k changes with h, so the step is iterated and every step is solved."""
    n = len(q); target = mean * n
    lo, hi = 0.0, 1e6
    for _ in range(200):
        c = 0.5 * (lo + hi)
        s = sum(min(max(c * math.sqrt(x), hmin), hmax) for x in q)
        lo, hi = (c, hi) if s < target else (lo, c)
    hc = [min(max(c * math.sqrt(x), hmin), hmax) for x in q]
    k = [int(math.floor((h - hmin) / g + 1e-9)) for h in hc]
    total = int(round((target - hmin * n) / g)); kmax = int(round((hmax - hmin) / g))
    while sum(k) < total:
        best = max((i for i in range(n) if k[i] < kmax), key=lambda i: q[i] / (hmin + k[i] * g) - q[i] / (hmin + (k[i] + 1) * g))
        k[best] += 1
    while sum(k) > total:
        best = min((i for i in range(n) if k[i] > 0), key=lambda i: q[i] / (hmin + (k[i] - 1) * g) - q[i] / (hmin + k[i] * g))
        k[best] -= 1
    return [hmin + ki * g for ki in k], hc
