"""SA-013 WP2: the sensitivity module on a network assembled by the production FEM pipeline (geometry extraction,
meshing, via bridges), checked against the production solve and against independent finite differences obtained by
re-extracting the whole network with a perturbed profile value (Metal1 sheet resistance, Via1 resistance per cut)."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip('klayout.db')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sa004_fixtures import M1, M2, V1, write_polys, canonical  # noqa: E402

from klayout_power_switch_extractor.multilayer import sensitivity as S  # noqa: E402


def patch(x0, y0, x1, y1):
    return ((((x0, y0), (x1, y0), (x1, y1), (x0, y1)), ()),)


def _build(gds, el, h=0.2):
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import build_network, ElectrodeGroup
    from klayout_power_switch_extractor.resistance.sparse_fem import assemble_network
    snap = extract_geometry(str(gds), el['layers'], [b['cut'] for b in el['bridges']])
    net = build_network(snap, el, ElectrodeGroup(M1, patch(0, 0, 0.3, 4), 'S'), ElectrodeGroup(M2, patch(7.7, 0.5, 8.0, 3.5), 'D'), h)
    sysm = assemble_network(net)
    return net, sysm


def _R(net, sysm):
    from klayout_power_switch_extractor.resistance.sparse_fem import solve_dirichlet
    s, d = sysm.index[net.external_ports['S']], sysm.index[net.external_ports['D']]
    sol = solve_dirichlet(sysm.matrix, {'S': ([s], 1.0), 'D': ([d], 0.0)})
    return 1.0 / sol.terminal_currents['S'], s, d


@pytest.fixture(scope='module')
def layout(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('sa013prod')
    gds = write_polys(tmp / 'p.gds', {M1: [(0, 0, 6, 4)], M2: [(4.5, 0.5, 8.0, 3.5)],
                                      V1: [(4.8, 0.8, 4.99, 0.99), (4.8, 2.8, 4.99, 2.99), (5.6, 1.8, 5.79, 1.99)]})
    el = canonical().electrical()
    el['bridges'] = [b for b in el['bridges'] if b['cut'] == V1]
    return gds, el


def test_adapter_reproduces_production_operator_and_resistance(layout):
    gds, el = layout
    net, sysm = _build(gds, el)
    R0, s, d = _R(net, sysm)
    nw = S.from_sparse_system(sysm)
    assert abs(nw.matrix() - sysm.matrix).max() <= 1e-12 * abs(sysm.matrix).max()
    sol = S.solve(nw, [s], [d], current=30e-3)
    assert sol.R == pytest.approx(R0, rel=1e-12)
    sn = S.sensitivities(nw, sol)
    assert sn['checks']['energy_relative'] < 1e-10 and sn['checks']['homogeneity_relative'] < 1e-10
    assert {g['kind'] for g in sn['groups']} == {'sheet', 'via'}


def _with(el, layer=None, cut=None, factor=1.0):
    e = copy.deepcopy(el)
    if layer:
        e['layers'][layer] = e['layers'][layer] * factor
    if cut:
        for b in e['bridges']:
            if b['cut'] == cut:
                b['resistance_ohm_per_cut'] *= factor
    return e


@pytest.mark.parametrize('what', ['Metal1_sheet', 'Via1_per_cut'])
def test_against_independent_reextraction_fd(layout, what):
    gds, el = layout
    net, sysm = _build(gds, el)
    R0, s, d = _R(net, sysm)
    nw = S.from_sparse_system(sysm)
    sn = S.sensitivities(nw, S.solve(nw, [s], [d]))
    if what == 'Metal1_sheet':
        exact = sum(g['dR_dln_resistivity_ohm'] for g in sn['groups'] if g['kind'] == 'sheet' and str(g['layer']) in ('8/0', 'Metal1'))
        kw = dict(layer=M1)
    else:
        exact = sum(g['dR_dln_resistivity_ohm'] for g in sn['groups'] if g['kind'] == 'via')
        kw = dict(cut=V1)
    assert exact > 0
    errs = []
    for delta in (1e-3, 1e-4, 1e-5):
        Rp = _R(*_build(gds, _with(el, factor=np.exp(delta), **kw)))[0]
        Rm = _R(*_build(gds, _with(el, factor=np.exp(-delta), **kw)))[0]
        errs.append(abs((Rp - Rm) / (2 * delta) - exact) / exact)
    assert min(errs) < 1e-5, errs
