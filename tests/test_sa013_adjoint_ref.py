"""SA-013 WP4 synthetic reference adjoint: exact discrete adjoint vs central finite differences, linear-limit identity,
frozen-current indicator error, and the effect of a production-like forward-difference device Jacobian."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from klayout_power_switch_extractor.multilayer import adjoint_ref as A

I_OP = 0.03
ROWS = []


def _device_derivatives_match_fd():
    d = A.Device(0, 1, 2e-3)
    for vd, vs in ((0.08, 0.01), (0.2, 0.05)):
        i, a, b = A.device_iv(d, vd, vs, 1.2)
        h = 1e-7
        assert a == pytest.approx((A.device_iv(d, vd + h, vs, 1.2)[0] - A.device_iv(d, vd - h, vs, 1.2)[0]) / (2 * h), rel=1e-7)
        assert b == pytest.approx((A.device_iv(d, vd, vs + h, 1.2)[0] - A.device_iv(d, vd, vs - h, 1.2)[0]) / (2 * h), rel=1e-7)


def test_device_law_derivatives():
    _device_derivatives_match_fd()


def test_root_satisfies_kcl_and_linear_region():
    p = A.power_switch()
    r = A.solve(p, I_OP)
    assert r.residual_relative < 1e-13
    for d in p.devices:
        vds, vov = r.v[d.d] - r.v[d.s], p.vg - r.v[d.s] - d.vt
        assert 0 < vds < vov                                          # model validity (linear region)


def test_linear_limit_adjoint_equals_frozen_current():
    p = A.power_switch(linear=True)
    r = A.solve(p, I_OP)
    a = A.adjoint(p, r)
    assert a['dR_dln_rho'] == pytest.approx(a['frozen_current'], rel=1e-10, abs=1e-14)
    assert a['lam'][r.unk] == pytest.approx(r.v[r.unk] / I_OP, rel=1e-10)


@pytest.mark.parametrize('k', [0, 7, 14, 15, 16, 30, 31])
def test_adjoint_matches_central_fd(k):
    p = A.power_switch()
    r = A.solve(p, I_OP)
    a = A.adjoint(p, r)
    best = min(abs(A.finite_difference(p, I_OP, k, d, root=r) - a['dR_dln_rho'][k]) for d in (1e-3, 1e-4, 1e-5))
    assert best <= 1e-6 * abs(a['dR_dln_rho'][k]) + 1e-12 * r.R
    ROWS.append(dict(group=p.net.groups[k].name, adjoint=a['dR_dln_rho'][k], frozen=a['frozen_current'][k],
                     frozen_rel_error=(a['frozen_current'][k] - a['dR_dln_rho'][k]) / a['dR_dln_rho'][k], fd_abs_error=best))


def test_frozen_current_is_a_biased_indicator_in_the_nonlinear_case():
    """Source-side metal de-biases the channels: the exact derivative exceeds P_k/I^2 there; recorded, not tuned."""
    p = A.power_switch()
    r = A.solve(p, I_OP)
    a = A.adjoint(p, r)
    rel = (a['frozen_current'] - a['dR_dln_rho']) / a['dR_dln_rho']
    src = [k for k, g in enumerate(p.net.groups) if g.name.startswith(('rail_S', 'via_S', 'strap_S'))]
    assert np.all(rel[src] < -1e-3)                               # frozen indicator under-estimates source-side groups
    assert np.max(np.abs(rel)) < 1.0                              # but stays a usable screening indicator here
    # ranking agreement (Spearman) between indicator and exact derivative
    ra, rf = np.argsort(np.argsort(a['dR_dln_rho'])), np.argsort(np.argsort(a['frozen_current']))
    rho = 1 - 6 * np.sum((ra - rf) ** 2) / (len(ra) * (len(ra) ** 2 - 1))
    ROWS.append(dict(summary='frozen_vs_adjoint', max_abs_rel_error=float(np.max(np.abs(rel))), spearman=float(rho),
                     source_side_mean_rel_error=float(np.mean(rel[src]))))
    assert rho > 0.8


@pytest.mark.parametrize('noise', [0.0, 1e-9, 1e-7])
def test_production_like_fd_jacobian_error(noise):
    """Adjoint built on a forward-difference device Jacobian (delta 1e-5 V, as partitioned_newton) with relative
    evaluation noise: gradient error measured against the exact adjoint."""
    p = A.power_switch()
    r = A.solve(p, I_OP)
    exact = A.adjoint(p, r)['dR_dln_rho']
    Jfd = A.solve(p, I_OP, v0=r.v, jac='fd', fd_delta=1e-5, eval_noise=noise, seed=3).J
    approx = A.adjoint(p, r, J=Jfd)['dR_dln_rho']
    err = float(np.max(np.abs(approx - exact) / np.abs(exact)))
    ROWS.append(dict(summary='fd_jacobian', eval_noise_relative=noise, max_rel_gradient_error=err))
    assert err < (1e-3 if noise == 0 else 0.5)


def test_write_evidence():
    out = os.environ.get('SA013_EVIDENCE')
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / 'adjoint_ref.json').write_text(json.dumps(dict(rows=ROWS, nonlinear_solves=A.NONLINEAR_SOLVES[0]), indent=1, default=float) + '\n',
                                                    encoding='utf-8', newline='\n')
