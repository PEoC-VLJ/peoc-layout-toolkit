"""SA-013 pilot s.11: recovery of the central-FD result from the two charged perturbed solves (no new solve).

Both perturbed production solves converged (Newton 3 iterations, residual 2.5e-11, setpoint error < 3e-11) but were
classified CONSERVATION_FAILED by the post-solve conservation audit, which evaluates passive power and the recovered
interior KCL with the UNPERTURBED element sheet resistances (problem.system) while the operator was scaled by
exp(-/+0.05) on Metal1. The expected audit imbalance is ~ |exp(-/+d)-1| * P_Metal1 / P_ext ~ 4e-4 (> tolerance); it is a
consequence of the experiment design, not a solver failure. R+/- = external V_DS / achieved I_D is recovered from the
retained current-setpoint record (ngspice Newton solution, full double precision). Derivative w.r.t. ln(rho_Metal1):
central difference (R+ - R-) / (2 * 0.05) = (R+ - R-) / 0.1. One perturbation bracket only (truncation not separated).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / 'docs/SA-013/pilot/adjoint.json'
d = json.loads(P.read_text())
fd = d['finite_difference']
DELTA = fd['delta']
runs = fd['runs']
R = {}
for k in ('plus', 'minus'):
    cs = runs[k]['current_setpoint']
    R[k] = cs['external_vds_v'] / cs['achieved_a']
    runs[k]['R_recovered_ohm'] = R[k]
    runs[k]['recovery'] = 'R = external_vds_v / achieved_a from the retained current_setpoint record'
ref = d['primal']['current_setpoint']
R0 = ref['external_vds_v'] / ref['achieved_a']
dfd = (R['plus'] - R['minus']) / (2 * DELTA)
adj = d['sensitivities']['Metal1']['adjoint_dR_dln_rho_ohm']
frz = d['sensitivities']['Metal1']['frozen_current_P_over_I2_ohm']
steps = [runs[k]['newton']['final_step_v'] for k in runs] + [d['primal']['newton']['final_step_v']]
res_R = max(steps) / 0.030
floor_fd = 2 * res_R / (2 * DELTA)
abs_floor = max(10 * floor_fd, 1e-5)
second = (R['plus'] - 2 * R0 + R['minus']) / DELTA ** 2
fd.update(
    conservation_audit_note=__doc__.strip().split('\n\n')[1],
    R_reference_recovered_ohm=R0, R_reference_record_ohm=d['R_reference_ohm'],
    fd_dR_dln_rho_ohm=dfd, fd_formula='(R(+0.05) - R(-0.05)) / 0.1',
    adjoint_dR_dln_rho_ohm=adj, frozen_current_ohm=frz,
    absolute_discrepancy_ohm=abs(adj - dfd), relative_discrepancy_adjoint_vs_fd=abs(adj - dfd) / abs(dfd),
    frozen_vs_fd_relative=(frz - dfd) / dfd,
    signs_agree=bool((adj > 0) == (dfd > 0) == (frz > 0)),
    delta_R_plus_minus_ohm=R['plus'] - R['minus'],
    second_difference_d2R_dln_rho2_ohm=second,
    resistance_resolution_per_solve_ohm=res_R, fd_derivative_resolution_ohm=floor_fd, absolute_floor_ohm=abs_floor,
    perturbation_vs_resolution=dict(delta_R_ohm=R['plus'] - R['minus'], resolution_ohm=2 * res_R,
                                    ratio=(R['plus'] - R['minus']) / (2 * res_R)),
    well_resolved=abs(dfd) > abs_floor,
    target='relative discrepancy <= 1 % with |dR/dln rho| above the absolute floor',
    verdict='PASS' if (abs(adj - dfd) <= 0.01 * abs(dfd) and abs(dfd) > abs_floor) else 'FAIL',
    limitations=['single central-difference bracket (delta 0.05): O(delta^2) truncation not separated by a second bracket',
                 'adjoint uses forward-difference PSP stamps (delta 1e-5 V): numerically approximated nonlinear adjoint',
                 'parameter = uniform Metal1 sheet-resistance scale; not a shape derivative, not generalised to other parameters',
                 'perturbed-solve conservation audit not applicable (unperturbed sheet resistances in the audit)'])
fd['curvature_note'] = ('second difference (R+ - 2 R0 + R-)/delta^2 is reported for information; R0 comes from the same mesh '
                        'and settings (the O25 REF fine reference solve)')
d['finite_difference'] = fd
P.write_text(json.dumps(d, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
print(dict(R0=R0, Rp=R['plus'], Rm=R['minus'], fd=dfd, adj=adj, frozen=frz, rel=abs(adj - dfd) / abs(dfd), floor=abs_floor,
           verdict=fd['verdict'], ratio=fd['perturbation_vs_resolution']['ratio']))
