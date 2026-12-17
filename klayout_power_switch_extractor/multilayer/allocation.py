"""SA-013 WP3: analytical resource allocation (directive s.6.1, s.6.2). Frozen-current models: the currents are inputs.

Metal strip (segments i of length L_i carrying |I_i|, sheet resistance R_s):
    P(w) = R_s sum_i L_i I_i^2 / w_i,   A = sum_i L_i w_i  (fixed)
    KKT: R_s I_i^2 / w_i^2 = lambda  ->  w_i = c |I_i|, clipped to [w_min_i, w_max_i]; c from the area constraint (bisection).
    Unconstrained optimum P* = R_s (sum_i L_i |I_i|)^2 / A.
Two nets sharing a corridor of height H per segment (S/D Metal2 buses, h_S + h_D = H - gap):
    P = R_s sum_i L_i (I_S,i^2 / h_S,i + I_D,i^2 / h_D,i),  sum_i L_i h_S,i = A_S (then A_D follows)
    KKT per segment: I_S^2 / h_S^2 - I_D^2 / h_D^2 = mu, solved by bisection in h_S per segment, outer bisection on mu.
Vias (group j with prescribed current I_j, N_j identical cuts of resistance R_j):
    P = sum_j R_j I_j^2 / N_j, sum_j c_j N_j = B  ->  N_j proportional to |I_j| sqrt(R_j / c_j)   (c_j = 1: total cut count)
    Integer version: separable convex in N_j -> greedy marginal allocation from the minimum counts is exactly optimal
    (discrete resource allocation with convex separable cost); ties broken by the lowest group index (deterministic).
These are design heuristics: real via currents do not share equally and every geometry change alters the network, so each
proposal is re-verified electrically later.
"""
from __future__ import annotations

import math

import numpy as np


def strip_power(I, L, w, rs):
    I, L, w = map(lambda a: np.asarray(a, float), (I, L, w))
    return float(rs * np.sum(L * I * I / w))


def strip_allocation(I, L, area, rs, w_min, w_max, tol=1e-14):
    """Continuous optimum widths at fixed area with per-segment bounds. Returns dict(w, P, P_unconstrained_opt, c, status)."""
    I = np.abs(np.asarray(I, float)); L = np.asarray(L, float)
    wmin = np.broadcast_to(np.asarray(w_min, float), I.shape).copy(); wmax = np.broadcast_to(np.asarray(w_max, float), I.shape).copy()
    lo_a, hi_a = float(np.sum(L * wmin)), float(np.sum(L * wmax))
    if area < lo_a - 1e-12 or area > hi_a + 1e-12:
        return dict(status='INFEASIBLE', reason=f'area {area} outside [{lo_a}, {hi_a}] allowed by the width bounds')
    f = lambda c: float(np.sum(L * np.clip(c * I, wmin, wmax))) - area
    c_lo, c_hi = 0.0, 1.0
    while f(c_hi) < 0:
        c_hi *= 2
        if c_hi > 1e300:
            break
    for _ in range(300):
        c = 0.5 * (c_lo + c_hi)
        (c_lo, c_hi) = (c, c_hi) if f(c) < 0 else (c_lo, c)
        if c_hi - c_lo <= tol * max(c_hi, 1e-300):
            break
    c = 0.5 * (c_lo + c_hi)
    w = np.clip(c * I, wmin, wmax)
    w *= area / float(np.sum(L * w)) if np.all((w > wmin) & (w < wmax)) else 1.0
    P_star = rs * float(np.sum(L * I)) ** 2 / area
    return dict(status='OK', w=w, P=strip_power(I, L, w, rs), P_unconstrained_opt=P_star, c=c,
                active_lower=int(np.sum(np.isclose(w, wmin))), active_upper=int(np.sum(np.isclose(w, wmax))))


def snap_widths_exact_area(w, L, area_dbu2, grid_dbu, I=None, rs=1.0, L_dbu=None):
    """Round widths to the grid so that sum L_i w_i equals the target exactly (integer DBU^2) where representable.
    Start from floor; add grid steps where the marginal power reduction per added area is largest (greedy, deterministic).
    Returns dict(w_dbu, residual_dbu2, status)."""
    Ld = np.asarray(L_dbu if L_dbu is not None else L, dtype=np.int64)
    wd = (np.floor(np.asarray(w, float) / grid_dbu) * grid_dbu).astype(np.int64)
    res = int(area_dbu2 - int(np.sum(Ld * wd)))
    Ia = np.abs(np.asarray(I if I is not None else np.ones(len(wd)), float))
    while res > 0:
        gain = np.array([(Ia[i] ** 2 * Ld[i] * (1 / wd[i] - 1 / (wd[i] + grid_dbu))) / (Ld[i] * grid_dbu) if Ld[i] * grid_dbu <= res else -1
                         for i in range(len(wd))])
        k = int(np.argmax(gain))
        if gain[k] < 0:
            break
        wd[k] += grid_dbu; res -= int(Ld[k] * grid_dbu)
    return dict(w_dbu=wd, residual_dbu2=res, status='EXACT' if res == 0 else 'RESIDUAL')


def split_allocation(I_S, I_D, L, H, area_S, rs, h_min_S, h_min_D, tol=1e-13):
    """Optimal S/D split h_S,i (h_D,i = H_i - h_S,i) at fixed S area. I_S, I_D: lateral bus currents per segment."""
    IS = np.abs(np.asarray(I_S, float)); ID = np.abs(np.asarray(I_D, float)); L = np.asarray(L, float)
    H = np.broadcast_to(np.asarray(H, float), IS.shape)
    lo = np.broadcast_to(np.asarray(h_min_S, float), IS.shape); hi = H - np.broadcast_to(np.asarray(h_min_D, float), IS.shape)
    if np.any(hi < lo):
        return dict(status='INFEASIBLE', reason='corridor smaller than the two minimum heights')
    if not (np.sum(L * lo) - 1e-12 <= area_S <= np.sum(L * hi) + 1e-12):
        return dict(status='INFEASIBLE', reason='S area outside the representable range')

    def h_of(mu):
        h = np.empty_like(IS)
        for i in range(len(IS)):
            g = lambda x: IS[i] ** 2 / x ** 2 - ID[i] ** 2 / (H[i] - x) ** 2 - mu     # decreasing in x
            a, b = lo[i], hi[i]
            if g(a) <= 0:
                h[i] = a; continue
            if b >= H[i] or g(b) >= 0:
                h[i] = b; continue
            for _ in range(200):
                m = 0.5 * (a + b)
                (a, b) = (m, b) if g(m) > 0 else (a, m)
                if b - a <= 1e-15 * H[i]:
                    break
            h[i] = 0.5 * (a + b)
        return h

    f = lambda mu: float(np.sum(L * h_of(mu))) - area_S            # decreasing in mu
    m_lo, m_hi = -1.0, 1.0
    while f(m_lo) < 0:
        m_lo *= 2
    while f(m_hi) > 0:
        m_hi *= 2
    for _ in range(300):
        m = 0.5 * (m_lo + m_hi)
        (m_lo, m_hi) = (m, m_hi) if f(m) > 0 else (m_lo, m)
        if abs(m_hi - m_lo) <= tol * max(1.0, abs(m)):
            break
    h = h_of(0.5 * (m_lo + m_hi))
    P = rs * float(np.sum(L * (IS ** 2 / h + ID ** 2 / (H - h))))
    return dict(status='OK', h_S=h, h_D=H - h, P=P, mu=0.5 * (m_lo + m_hi))


def via_power(I, N, R):
    I, N, R = (np.asarray(a, float) for a in (I, N, R))
    return float(np.sum(R * I * I / N))


def via_allocation_continuous(I, R, budget, cost=1.0):
    """N_j = budget * w_j / sum(c_j w_j), w_j = |I_j| sqrt(R_j / c_j). Returns dict(N, P)."""
    I = np.abs(np.asarray(I, float)); R = np.broadcast_to(np.asarray(R, float), I.shape)
    c = np.broadcast_to(np.asarray(cost, float), I.shape)
    w = I * np.sqrt(R / c)
    N = budget * w / float(np.sum(c * w))
    return dict(N=N, P=via_power(I, N, R), P_min_formula=float(np.sum(np.sqrt(c * R) * I)) ** 2 / budget)


def via_allocation_integer(I, R, budget, n_min=1, n_max=None):
    """Exactly optimal integer counts for sum_j R_j I_j^2 / N_j with sum N_j = budget and n_min <= N_j <= n_max (legal sites).
    Returns dict(N, P, status, trace) or status INFEASIBLE with the reason."""
    I = np.abs(np.asarray(I, float)); R = np.broadcast_to(np.asarray(R, float), I.shape)
    lo = np.broadcast_to(np.asarray(n_min, dtype=np.int64), I.shape).copy()
    hi = np.broadcast_to(np.asarray(n_max if n_max is not None else budget, dtype=np.int64), I.shape).copy()
    if np.any(lo < 1):
        return dict(status='INFEASIBLE', reason='every connected group needs at least one cut (connectivity)')
    if np.any(hi < lo):
        return dict(status='INFEASIBLE', reason='legal sites fewer than the required minimum in some group')
    if lo.sum() > budget:
        return dict(status='INFEASIBLE', reason=f'minimum counts {int(lo.sum())} exceed the budget {budget}')
    if hi.sum() < budget:
        return dict(status='INFEASIBLE', reason=f'legal sites {int(hi.sum())} fewer than the budget {budget}')
    N = lo.copy()
    for _ in range(int(budget - lo.sum())):
        gain = np.where(N < hi, R * I * I * (1.0 / N - 1.0 / (N + 1)), -np.inf)
        k = int(np.argmax(gain))                   # argmax returns the lowest index on ties: deterministic
        N[k] += 1
    return dict(status='OK', N=N, P=via_power(I, N, R))


def bus_currents(strap_x, strap_i, sink_x, sink_share, x_edges):
    """Lateral current of a bus on segments [x_edges[k], x_edges[k+1]]: injections (straps) and extractions (via columns).
    Positive = flowing towards +x. The total injection must equal the total extraction."""
    strap_x = np.asarray(strap_x, float); strap_i = np.asarray(strap_i, float)
    sink_x = np.asarray(sink_x, float); sink = np.asarray(sink_share, float) * strap_i.sum()
    mids = 0.5 * (np.asarray(x_edges[:-1]) + np.asarray(x_edges[1:]))
    return np.array([strap_i[strap_x < m].sum() - sink[sink_x < m].sum() for m in mids])
