"""SA-012 restricted finger-count reference model and an independent resistor-network check (directive s.3).

Reduced model (illustrative design heuristic, NOT a calibrated SG13G2 prediction): N equal fingers at fixed total width
W_tot, one-ended uniformly loaded finger straps of constant width a and sheet resistance Rs_f; identical pitch p; one
collector of fixed metal area A_b and span b = p N, sheet resistance Rs_b; equal injection per finger; no via, device or
gate/body terms. Energy-equivalent resistance R = P / I^2:

    strap     alpha / N^2,  alpha = Rs_f W_tot / (3 a)          (N straps of length W_tot/N in parallel)
    collector beta  * N^2,  beta  = Rs_b p^2 / (k A_b),  k = 3 uniform, 4 ideal triangular width
    R(N) = alpha/N^2 + beta N^2,  continuous optimum N* = (alpha/beta)^(1/4),  R(N*) = 2 sqrt(alpha beta)

Discrete optimum: the best feasible N (neighbours of N* inside the feasible set, or the boundary when N* lies outside).
The network check builds an explicit nodal resistor network (finger straps discretised into m segments with uniform
injection; collector segments between the finger taps) and solves it, so it does not use the closed forms above. The
two agree to O(1/m^2) + O(1/N^2) (discrete injections on the collector)."""
from __future__ import annotations

import math

import numpy as np


def alpha_strap(rs_f, w_tot, a):
    return rs_f * w_tot / (3.0 * a)


def beta_collector(rs_b, p, area_b, profile='uniform'):
    k = dict(uniform=3.0, triangular=4.0)[profile]
    return rs_b * p ** 2 / (k * area_b)


def r_parasitic(n, alpha, beta):
    return alpha / n ** 2 + beta * n ** 2


def continuous_optimum(alpha, beta):
    if alpha <= 0 or beta <= 0:
        raise ValueError('continuous optimum needs alpha > 0 and beta > 0 (otherwise R is monotone in N)')
    n = (alpha / beta) ** 0.25
    return dict(n_star=n, r_star=2.0 * math.sqrt(alpha * beta))


def discrete_optimum(alpha, beta, feasible):
    """Best N of a finite feasible set (ties -> smaller N). Reports whether the optimum is on the boundary of the set
    and where N* lies relative to it."""
    fs = sorted(set(int(n) for n in feasible))
    if not fs:
        return dict(status='NO_FEASIBLE_N')
    vals = {n: r_parasitic(n, alpha, beta) for n in fs}
    best = min(fs, key=lambda n: (vals[n], n))
    out = dict(status='OK', n_best=best, r_best=vals[best], values=vals, boundary=best in (fs[0], fs[-1]))
    if alpha > 0 and beta > 0:
        ns = (alpha / beta) ** 0.25
        out.update(n_star=ns, n_star_position='below' if ns < fs[0] else ('above' if ns > fs[-1] else 'inside'))
    else:
        out.update(n_star=None, n_star_position='monotone')
    return out


# ----------------------------------------------------------------------------- independent nodal network
def _solve(n_nodes, edges, injections, ground):
    """Nodal solve: edges [(i, j, R)], injections {node: current into node}; ground node at 0 V. Returns (v, P)."""
    G = np.zeros((n_nodes, n_nodes))
    for i, j, r in edges:
        g = 1.0 / r
        G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
    b = np.zeros(n_nodes)
    for k, c in injections.items():
        b[k] += c
    keep = [k for k in range(n_nodes) if k != ground]
    v = np.zeros(n_nodes)
    v[keep] = np.linalg.solve(G[np.ix_(keep, keep)], b[keep])
    p = sum((v[i] - v[j]) ** 2 / r for i, j, r in edges)
    return v, p


def ladder_resistance(length, width, rs, n_seg=400, profile='uniform', i_total=1.0):
    """One-ended bus [0, length] with uniform injection i_total/length (lumped at segment midpoints) collected at
    x = length. Width uniform, or 'triangular' w(x) proportional to the current x/length (same area length*width).
    Returns R = P / i_total^2."""
    dx = length / n_seg
    edges = []
    for k in range(n_seg):                  # node k at x_k = (k + 0.5) dx (far end x = 0); node n_seg = collection at x = length
        x0 = (k + 0.5) * dx
        x1 = x0 + dx if k < n_seg - 1 else length
        x_c = 0.5 * (x0 + x1)
        w = width if profile == 'uniform' else 2.0 * width * x_c / length
        edges.append((k, k + 1, rs * (x1 - x0) / w))
    inj = {k: i_total / n_seg for k in range(n_seg)}
    _, p = _solve(n_seg + 1, edges, inj, ground=n_seg)
    return p / i_total ** 2


def finger_array_network(n, w_tot, a, rs_f, p, area_b, rs_b, m=100, i_total=1.0):
    """N straps (length W_tot/N, width a, m segments each, uniform injection, collected at the strap's collector end)
    feeding a uniform collector of span b = p N (width area_b / b) with taps at x_k = (k + 1/2) p, collected at x = b.
    Returns dict(R, R_strap, R_collector) with the energy split P_part / I^2."""
    lf = w_tot / n
    b = p * n
    wb = area_b / b
    edges, inj = [], {}
    col = [k for k in range(n)]                       # collector tap nodes 0..n-1, node n = collection point
    nid = n + 1
    strap_edges = []
    for f in range(n):
        dx = lf / m
        nodes = [nid + k for k in range(m)]           # strap node k at distance (k + 0.5) dx from the far end
        nid += m
        for k in range(m):
            inj[nodes[k]] = i_total / (n * m)
            nxt = nodes[k + 1] if k < m - 1 else col[f]
            seg = dx if k < m - 1 else dx / 2
            strap_edges.append((nodes[k], nxt, rs_f * seg / a))
    coll_edges = []
    for k in range(n):
        x0 = (k + 0.5) * p
        x1 = (k + 1.5) * p if k < n - 1 else b
        coll_edges.append((col[k], col[k + 1] if k < n - 1 else n, rs_b * (x1 - x0) / wb))
    edges = strap_edges + coll_edges
    v, ptot = _solve(nid, edges, inj, ground=n)
    ps = sum((v[i] - v[j]) ** 2 / r for i, j, r in strap_edges)
    pc = sum((v[i] - v[j]) ** 2 / r for i, j, r in coll_edges)
    return dict(R=ptot / i_total ** 2, R_strap=ps / i_total ** 2, R_collector=pc / i_total ** 2)
