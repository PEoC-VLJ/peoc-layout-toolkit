"""1-D sheet-conductor (bus) loss optimisation under an area budget (SA-006 s.4).

Model: longitudinal current I(x) on [0, L] prescribed, sheet resistance Rs, width w(x) > 0,
    P[w] = Rs * int I(x)^2 / w(x) dx,     int w(x) dx = A.

Unconstrained optimum (Cauchy-Schwarz):
    (int |I| dx)^2 = (int (|I| / sqrt(w)) sqrt(w) dx)^2 <= int I^2/w dx * int w dx = (P/Rs) * A
so P >= Rs (int |I| dx)^2 / A, with equality iff |I|/sqrt(w) is proportional to sqrt(w), i.e.
    w*(x) = A |I(x)| / int |I(s)| ds.
Equivalently the Lagrange condition d/dw [I^2/w + mu w] = 0 gives w = |I| / sqrt(mu).

Bounds wlo(x) <= w(x) <= whi(x) (minimum width, landing, EM floor |I|/Jmax): the problem is
convex in w; the KKT conditions give the clipped proportional solution
    w(x) = clip(c |I(x)|, wlo(x), whi(x)),
with c > 0 chosen so that int w = A (monotone in c; bisection). Feasible iff
int wlo <= A <= int whi.

Uniform injection I(x) = I_t x / L: uniform width R_eq = Rs L^2 / (3A); ideal taper
R_eq = Rs L^2 / (4A) (a 25 % reduction of the BUS loss only, zero width at x = 0, not
manufacturable). None of this is a bound on the coupled transistor, where I(x) depends on the
geometry; it is used only for verification and as an optional initial guess.
"""
from __future__ import annotations
import itertools
import math

import numpy as np


def uniform_injection_closed_form(rs, L, A, i_total=1.0):
    """Equivalent bus resistances R_eq = P / I_t^2 for I(x) = I_t x/L."""
    r_uni = rs * L ** 2 / (3.0 * A)
    r_opt = rs * L ** 2 / (4.0 * A)
    return dict(R_uniform_ohm=r_uni, R_ideal_taper_ohm=r_opt, reduction=1.0 - r_opt / r_uni,
                P_uniform_w=r_uni * i_total ** 2, P_ideal_w=r_opt * i_total ** 2,
                ideal_width='w(x) = 2 A x / L^2 (zero at x = 0: not manufacturable)')


def loss(rs, x, current, width):
    """P = Rs int I^2/w dx on a dense grid (composite Simpson when the point count is odd)."""
    x = np.asarray(x, float); f = rs * np.asarray(current, float) ** 2 / np.asarray(width, float)
    return float(_integrate(f, x))


def _integrate(f, x):
    n = len(x)
    if n >= 3 and n % 2 == 1 and np.allclose(np.diff(x), x[1] - x[0], rtol=1e-12, atol=0):
        h = x[1] - x[0]
        return h / 3.0 * (f[0] + f[-1] + 4.0 * f[1:-1:2].sum() + 2.0 * f[2:-1:2].sum())
    return np.trapezoid(f, x) if hasattr(np, 'trapezoid') else np.trapz(f, x)


def unconstrained_optimum(x, current, A):
    x = np.asarray(x, float); a = np.abs(np.asarray(current, float))
    s = _integrate(a, x)
    return A * a / s, dict(P_min_over_rs=s ** 2 / A)


def clipped_proportional(x, current, A, wlo, whi, *, tol=1e-13, max_iter=400):
    """KKT optimum w = clip(c|I|, wlo, whi) with int w = A. wlo/whi scalars or arrays on x.
    -> (w, info); info['status'] in OK | INFEASIBLE_AREA_BELOW_MINIMUM | INFEASIBLE_AREA_ABOVE_MAXIMUM."""
    x = np.asarray(x, float); a = np.abs(np.asarray(current, float))
    lo = np.broadcast_to(np.asarray(wlo, float), x.shape).astype(float)
    hi = np.broadcast_to(np.asarray(whi, float), x.shape).astype(float)
    if np.any(lo > hi):
        return None, dict(status='INFEASIBLE_BOUNDS', reason='wlo > whi somewhere')
    a_lo, a_hi = _integrate(lo, x), _integrate(hi, x)
    if A < a_lo - 1e-12 * max(1.0, A):
        return None, dict(status='INFEASIBLE_AREA_BELOW_MINIMUM', area_min=a_lo, area_max=a_hi)
    if A > a_hi + 1e-12 * max(1.0, A):
        return None, dict(status='INFEASIBLE_AREA_ABOVE_MAXIMUM', area_min=a_lo, area_max=a_hi)
    area = lambda c: _integrate(np.clip(c * a, lo, hi), x)
    c_lo, c_hi = 0.0, 1.0
    while area(c_hi) < A and c_hi < 1e300:
        c_hi *= 2.0
    for _ in range(max_iter):
        c = 0.5 * (c_lo + c_hi)
        if area(c) < A:
            c_lo = c
        else:
            c_hi = c
        if c_hi - c_lo <= tol * c_hi:
            break
    c = 0.5 * (c_lo + c_hi)
    w = np.clip(c * a, lo, hi)
    return w, dict(status='OK', multiplier_c=c, area=area(c), active_lower=float(np.mean(w <= lo + 1e-12)),
                   active_upper=float(np.mean(w >= hi - 1e-12)))


def station_optimum(edges, q, A, wlo, whi):
    """Piecewise-constant widths w_i on stations [e_i, e_{i+1}] (lengths L_i), loss
    P = Rs sum Q_i / w_i with Q_i = int_station I^2 dx. KKT: w_i = clip(c sqrt(Q_i/L_i), lo_i, hi_i),
    sum w_i L_i = A. Exact (no grid)."""
    L = np.diff(np.asarray(edges, float)); q = np.asarray(q, float)
    lo = np.broadcast_to(np.asarray(wlo, float), L.shape).astype(float)
    hi = np.broadcast_to(np.asarray(whi, float), L.shape).astype(float)
    if A < (lo * L).sum() - 1e-12 or A > (hi * L).sum() + 1e-12:
        return None, dict(status='INFEASIBLE_AREA')
    s = np.sqrt(q / L)
    area = lambda c: float((np.clip(c * s, lo, hi) * L).sum())
    c_lo, c_hi = 0.0, 1.0
    while area(c_hi) < A:
        c_hi *= 2.0
    for _ in range(300):
        c = 0.5 * (c_lo + c_hi)
        c_lo, c_hi = (c, c_hi) if area(c) < A else (c_lo, c)
    w = np.clip(0.5 * (c_lo + c_hi) * s, lo, hi)
    return w, dict(status='OK', loss_over_rs=float((q / w).sum()))


def station_q(edges, current_fn, n_sub=2001):
    """Q_i = int_station I(x)^2 dx by composite Simpson (n_sub odd points per station)."""
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        xs = np.linspace(a, b, n_sub)
        out.append(_integrate(np.asarray(current_fn(xs), float) ** 2, xs))
    return np.array(out)


def enumerate_stations(edges, q, A, *, grid, wlo, whi, area_tol):
    """Exhaustive search over station widths on a grid (multiples of `grid`) within
    [wlo, whi], subject to |sum w_i L_i - A| <= area_tol. Independent of station_optimum.
    -> (best widths, best loss/Rs, number of feasible combinations)."""
    L = np.diff(np.asarray(edges, float)); q = np.asarray(q, float)
    levels = np.arange(math.ceil(wlo / grid - 1e-9), math.floor(whi / grid + 1e-9) + 1) * grid
    best, best_p, n_feas = None, math.inf, 0
    for combo in itertools.product(levels, repeat=len(L) - 1):
        rest = A - float(np.dot(combo, L[:-1]))
        w_last = round(rest / L[-1] / grid) * grid
        if w_last < wlo - 1e-12 or w_last > whi + 1e-12:
            continue
        w = np.array(list(combo) + [w_last])
        if abs(float(np.dot(w, L)) - A) > area_tol:
            continue
        n_feas += 1
        p = float((q / w).sum())
        if p < best_p - 1e-15:
            best, best_p = w, p
    return best, best_p, n_feas
