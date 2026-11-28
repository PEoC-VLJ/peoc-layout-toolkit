"""SA-006 Test B evidence: analytical bus optimisation vs independent integration / enumeration.

    python tools/sa006/analytic_evidence.py  -> docs/SA-006/evidence/test_b_analytic.json"""
import sys
from pathlib import Path

import numpy as np
from scipy import integrate, optimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import save  # noqa: E402
from klayout_power_switch_extractor.optimisation import analytic as an  # noqa: E402

RS, L, A, IT = 0.088, 31.0, 155.0, 0.03       # Metal3 nominal sheet resistance class, PS_NG50 header (L, A), I_ref
lin = lambda x: IT * np.asarray(x, float) / L
out = dict(case='Test B', inputs=dict(Rs_ohm_sq=RS, L_um=L, A_um2=A, I_total_a=IT,
                                      note='Rs is an illustrative value for the closed forms; the reductions are independent of Rs'))
cf = an.uniform_injection_closed_form(RS, L, A, IT)
p_uni = integrate.quad(lambda x: RS * (IT * x / L) ** 2 / (A / L), 0, L, epsrel=1e-13)[0]
p_opt = integrate.quad(lambda s: RS * (IT * s / L) ** 2 / (2 * A * s / L ** 2) if s > 0 else 0.0, 0, L, epsrel=1e-13)[0]
out['unconstrained'] = dict(closed_form=cf, quad_uniform_w=p_uni, quad_ideal_w=p_opt, reduction_quad=1 - p_opt / p_uni,
                            rel_err_uniform=abs(p_uni / cf['P_uniform_w'] - 1), rel_err_ideal=abs(p_opt / cf['P_ideal_w'] - 1),
                            derivation=('Cauchy-Schwarz: (int|I|)^2 <= int I^2/w * int w = (P/Rs) A, equality iff w ~ |I|; '
                                        'Lagrange: d/dw (I^2/w + mu w) = 0 -> w = |I|/sqrt(mu)'))
x = np.linspace(0, L, 40001)
rows = []
for wmin, wmax in ((1.0, 9.0), (2.0, 9.0), (1.0, 7.0), (0.5, 20.0)):
    w, info = an.clipped_proportional(x, lin(x), A, wmin, wmax)
    p = an.loss(RS, x, lin(x), w)
    n = 200; e = np.linspace(0, L, n + 1); q = an.station_q(e, lin, n_sub=21); lc = np.diff(e); qs = q / q.sum()
    res = optimize.minimize(lambda v: float((qs / v).sum()), np.full(n, A / L), method='SLSQP', bounds=[(wmin, wmax)] * n,
                            jac=lambda v: -qs / v ** 2, constraints=[dict(type='eq', fun=lambda v: float(v @ lc) / A - 1.0, jac=lambda v: lc / A)],
                            options=dict(ftol=1e-14, maxiter=2000))
    p_slsqp = RS * res.fun * q.sum()
    rows.append(dict(wmin_um=wmin, wmax_um=wmax, P_clipped_w=p, reduction_vs_uniform=1 - p / cf['P_uniform_w'],
                     active_lower=info['active_lower'], active_upper=info['active_upper'], P_slsqp_200cells_w=p_slsqp,
                     rel_diff_slsqp=abs(p_slsqp / p - 1), slsqp_success=bool(res.success)))
out['constrained_min_max_width'] = rows
# station problem (4 stations = the SA-006 header family) vs exhaustive grid enumeration
edges = np.linspace(0, L, 5); q = an.station_q(edges, lin)
w_c, info = an.station_optimum(edges, q, A, 1.0, 9.0)
enum = []
for grid in (0.5, 0.25):
    w_e, p_e, nf = an.enumerate_stations(edges, q, A, grid=grid, wlo=1.0, whi=9.0, area_tol=0.5 * grid * L / 4)
    enum.append(dict(grid_um=grid, widths_um=w_e.tolist(), loss_over_rs=p_e, feasible_combinations=nf,
                     gap_vs_continuous=p_e / info['loss_over_rs'] - 1, max_width_diff_um=float(np.max(np.abs(w_e - w_c)))))
p_uni4 = float((q / (A / L)).sum())
out['stations_4'] = dict(continuous_widths_um=w_c.tolist(), loss_over_rs=info['loss_over_rs'], reduction_vs_uniform=1 - info['loss_over_rs'] / p_uni4,
                         enumeration=enum, taper4_widths_um=[8, 6, 4, 2],
                         taper4_reduction=1 - float((q / np.array([8, 6, 4, 2])[::-1]).sum()) / p_uni4,
                         note='x = 0 is the far (zero-current) end here; taper4 is tall where the current is large')
# EM floor (prescribed current): w >= |I|/Jmax
cur = 0.5 * lin(x); floor = np.maximum(0.3, np.abs(cur) / 2e-3)
w, info = an.clipped_proportional(x, cur, A, floor, 9.0)
out['em_floor'] = dict(I_total_a=0.5 * IT, J_max_a_per_um=2e-3, status=info['status'], min_margin_um=float(np.min(w - floor)),
                       infeasible_if_area_below_um2=float(an._integrate(floor, x)))
print(save('test_b_analytic.json', out))
print(round(out['unconstrained']['reduction_quad'], 15), [round(r['reduction_vs_uniform'], 4) for r in rows],
      [round(r['rel_diff_slsqp'], 6) for r in rows], round(out['stations_4']['reduction_vs_uniform'], 4), [e['gap_vs_continuous'] for e in enum])
