"""SA-013 WP2: exact passive sensitivities vs closed forms and independent central finite differences (directive s.5.2).

Set SA013_EVIDENCE=<dir> to also write the full FD sweep tables (sensitivity_fd.json) for the checkpoint evidence."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from klayout_power_switch_extractor.multilayer import sensitivity as S, synthetic as Y

DELTAS = (1e-1, 1e-2, 1e-3, 1e-4, 1e-5, 1e-6)
REL_TOL = 1e-5            # well-conditioned nonzero derivatives
ABS_FLOOR = 1e-9          # near-zero derivatives: |FD - exact| <= ABS_FLOOR * R
NEAR_ZERO = 1e-6          # |exact| < NEAR_ZERO * R is treated as near-zero
RESULTS = []


def _cases():
    return {
        'series': Y.series(), 'parallel': Y.parallel(), 'bridge_asymmetric': Y.bridge(),
        'bridge_near_balanced': Y.bridge((1.0, 2.0, 5.0, 3.0, 6.0 * (1 + 1e-7))),
        'via_ladder_opposite': Y.via_ladder(feed='opposite'), 'via_ladder_same': Y.via_ladder(feed='same'),
        'multilayer': Y.multilayer(), 'fem_sheet_regions': Y.fem_sheet(), 'fem_sheet_elements': Y.fem_sheet(nx=4, ny=2, per_element=True),
    }


def _sweep(name, net, src, snk, mode):
    sol = S.solve(net, src, snk)
    sens = S.sensitivities(net, sol)
    out = []
    for k, g in enumerate(net.groups):
        if mode == 'resistor_value' and g.kind not in ('resistor', 'via'):
            continue
        exact = sens['groups'][k]['dR_dr'] if mode == 'resistor_value' else sens['groups'][k]['dR_dln_resistivity_ohm']
        errs = []
        for d in DELTAS:
            fd = S.finite_difference(net, src, snk, k, d, mode=mode)
            errs.append(dict(delta=d, fd=fd, abs_err=abs(fd - exact), rel_err=abs(fd - exact) / abs(exact) if exact else None))
        near_zero = abs(exact) < NEAR_ZERO * sol.R
        best = min(errs, key=lambda e: e['abs_err'])
        ok = best['abs_err'] <= ABS_FLOOR * sol.R if near_zero else best['rel_err'] <= REL_TOL
        out.append(dict(case=name, group=g.name, mode=mode, exact=exact, near_zero=near_zero, best=best, sweep=errs, ok=ok))
    return sol, sens, out


@pytest.mark.parametrize('name', list(_cases()))
def test_fd_agreement_ln_resistivity(name):
    net, src, snk, _ = _cases()[name]
    _, _, rows = _sweep(name, net, src, snk, 'ln_resistivity')
    RESULTS.extend(rows)
    bad = [(r['group'], r['best']) for r in rows if not r['ok']]
    assert not bad, bad


@pytest.mark.parametrize('name', ['series', 'parallel', 'bridge_asymmetric', 'bridge_near_balanced', 'via_ladder_opposite', 'multilayer'])
def test_fd_agreement_resistor_value(name):
    net, src, snk, _ = _cases()[name]
    _, _, rows = _sweep(name, net, src, snk, 'resistor_value')
    RESULTS.extend(rows)
    assert all(r['ok'] for r in rows), [(r['group'], r['best']) for r in rows if not r['ok']]


def test_closed_forms():
    net, s, t, info = Y.series(); sol = S.solve(net, s, t); sn = S.sensitivities(net, sol)
    assert sol.R == pytest.approx(info['R_exact'], rel=1e-13)
    assert [g['dR_dr'] for g in sn['groups']] == pytest.approx(info['dR_dr_exact'], rel=1e-12)
    net, s, t, info = Y.parallel(); sol = S.solve(net, s, t); sn = S.sensitivities(net, sol)
    assert sol.R == pytest.approx(info['R_exact'], rel=1e-13)
    assert [g['dR_dr'] for g in sn['groups']] == pytest.approx(info['dR_dr_exact'], rel=1e-12)
    net, s, t, info = Y.fem_sheet(); sol = S.solve(net, s, t); sn = S.sensitivities(net, sol)
    assert sol.R == pytest.approx(info['R_exact'], rel=1e-12)          # uniform field: P1 exact
    for g in sn['groups']:
        assert g['dR_dln_resistivity_ohm'] == pytest.approx(info['R_exact'] / 2, rel=1e-12)


@pytest.mark.parametrize('name', list(_cases()))
def test_energy_homogeneity_sign_conservation(name):
    net, src, snk, _ = _cases()[name]
    sol = S.solve(net, src, snk)
    c = S.sensitivities(net, sol)['checks']
    assert c['energy_relative'] < 1e-12 and c['homogeneity_relative'] < 1e-12
    assert c['min_P_w'] >= -1e-15 * sol.R
    assert c['kcl_max_relative'] < 1e-10


@pytest.mark.parametrize('name', ['bridge_asymmetric', 'multilayer', 'fem_sheet_regions'])
def test_current_scaling_invariance(name):
    net, src, snk, _ = _cases()[name]
    a = S.sensitivities(net, S.solve(net, src, snk, current=1e-3))
    b = S.sensitivities(net, S.solve(net, src, snk, current=30e-3))
    assert a['R'] == pytest.approx(b['R'], rel=1e-14)
    assert [g['dR_dln_resistivity_ohm'] for g in a['groups']] == pytest.approx([g['dR_dln_resistivity_ohm'] for g in b['groups']], rel=1e-12)


def test_unequal_via_currents_and_layer_aggregation():
    net, src, snk, _ = Y.via_ladder(feed='opposite')
    sn = S.sensitivities(net, S.solve(net, src, snk))
    vias = [g for g in sn['groups'] if g['kind'] == 'via']
    i = np.array([v['i_a'] for v in vias])
    assert i.max() / i.min() > 1.5                        # end vias carry more current than the middle ones
    assert sum(i) == pytest.approx(1.0, rel=1e-12)        # all current crosses the via plane
    assert sn['by_layer']['via'] == pytest.approx(sum(v['dR_dln_resistivity_ohm'] for v in vias), rel=1e-14)
    # dR/dr_k = (i_k/I)^2 and r_k dR/dr_k = dR/dln r_k
    for v in vias:
        assert v['dR_dr'] * v['r_ohm'] == pytest.approx(v['dR_dln_resistivity_ohm'], rel=1e-12)


def test_near_balanced_bridge_derivative_is_tiny():
    net, s, t, _ = Y.bridge((1.0, 2.0, 5.0, 3.0, 6.0 * (1 + 1e-7)))
    sn = S.sensitivities(net, S.solve(net, s, t))
    bridge = [g for g in sn['groups'] if g['name'] == 'R12'][0]
    assert abs(bridge['dR_dr']) < 1e-14


def teardown_module(module):
    d = os.environ.get('SA013_EVIDENCE')
    if d:
        p = Path(d); p.mkdir(parents=True, exist_ok=True)
        (p / 'sensitivity_fd.json').write_text(json.dumps(dict(
            settings=dict(deltas=DELTAS, rel_tol=REL_TOL, abs_floor_times_R=ABS_FLOOR, near_zero_times_R=NEAR_ZERO,
                          fd='central, independent re-solve per perturbation (production solve_dirichlet, SuperLU)'),
            linear_solves=S.SOLVE_COUNTER['solves'], rows=RESULTS), indent=1, default=float) + '\n', encoding='utf-8')
