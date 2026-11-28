"""SA-005 sparse static condensation (WP4 option C) and repeated-cell passive checks (Test D, E, K)."""
import numpy as np
import pytest
import scipy.sparse as sp

from klayout_power_switch_extractor.resistance.mos_coupled import reduce_passive, multiport_netlist
from klayout_power_switch_extractor.resistance.sparse_reduction import (reduce_sparse, sparse_multiport_netlist, parse_sparse_multiport,
                                                                        verify_sparse)
from klayout_power_switch_extractor.resistance.sparse_fem import assemble_network, SortedIndex
from sa004_fixtures import via_strip, ladder_reference, solve, canonical, PA, PB
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec


@pytest.fixture(scope='module')
def strip(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('strip')
    gds, gaps, cuts = via_strip(tmp, n=6, gap=4.0)
    r, fs = solve(gds, canonical(), h=0.095, excitation={'voltage_v': 0.01}, a=ProbeSpec(PA, 'Metal2'), b=ProbeSpec(PB, 'Metal1'))
    return dict(r=r, fs=fs, gaps=gaps, cuts=cuts)


def _ports(fs, extra=6):
    """Ports: the two probes + the Metal1 landing rows of the vias (a multi-port problem)."""
    sysm = fs.system
    rows = {'A': fs.terminals['D'] if 'D' in fs.terminals else list(fs.terminals.values())[0]}
    rows = {f'T{k}': int(v) for k, v in enumerate(fs.terminals.values())}
    for k, (i, j, g, rec) in enumerate(sysm.lumped[:extra]):
        rows[f'L{k}'] = int(i)
    return rows


def test_c_sparse_schur_equals_dense(strip):
    fs = strip['fs']
    ports = _ports(fs)
    dense = reduce_passive(fs.system.matrix, ports)
    sparse = reduce_sparse(fs.system.matrix, ports)
    s = sparse.port_schur()
    scale = np.max(np.abs(np.diag(dense.k_red)))
    assert np.max(np.abs(s - dense.k_red)) / scale < 1e-10
    v = sparse.checks['unreduced_verification']
    assert v['max_port_current_relative'] < 1e-9 and v['max_energy_relative'] < 1e-9
    assert v['gauge_mode_max_current_relative'] < 1e-9
    assert sparse.checks['retained_nodes'] < fs.system.matrix.shape[0]          # something was eliminated
    assert sparse.checks['eliminated_nodes'] > 0


def test_e_sparse_recovery_matches_full_solve(strip):
    fs = strip['fs']
    ports = _ports(fs)
    sparse = reduce_sparse(fs.system.matrix, ports)
    rng = np.random.default_rng(1)
    vp = rng.standard_normal(len(ports))
    # solve the reduced system with the true ports fixed, then recover every eliminated node
    k = sparse.k_red.tocsr(); n = k.shape[0]; npr = len(ports)
    v_ret = np.zeros(n); v_ret[:npr] = vp
    if n > npr:
        import scipy.sparse.linalg as spla
        v_ret[npr:] = spla.spsolve(k[npr:, npr:].tocsc(), -(k[npr:, :npr] @ vp))
    v_full = sparse.recover(v_ret)
    m = fs.system.matrix
    res = m @ np.nan_to_num(v_full)
    port_rows = np.array(list(ports.values()))
    interior = np.setdiff1d(np.where(~np.isnan(v_full))[0], port_rows)
    assert np.max(np.abs(res[interior])) / np.max(np.abs(res[port_rows])) < 1e-9     # KCL at every original interior node


def test_e_sparse_netlist_round_trip_and_signed_couplings(strip):
    fs = strip['fs']
    sparse = reduce_sparse(fs.system.matrix, _ports(fs))
    lines, rec = sparse_multiport_netlist(sparse.k_red, sparse.ports)
    back = parse_sparse_multiport(lines, sparse.ports)
    assert abs(back - sparse.k_red).max() / abs(sparse.k_red).max() < 1e-15
    # positive off-diagonals (obtuse triangles, eliminated levels) are kept as signed VCCS, never clipped
    assert rec['signed_vccs'] == sparse.checks['reduced_positive_off_diagonals']
    assert sparse.checks['original_positive_off_diagonals'] >= 0


def test_k_shorted_ports_refused(strip):
    fs = strip['fs']
    ports = _ports(fs)
    first = next(iter(ports.values()))
    with pytest.raises(ValueError, match='short'):
        reduce_sparse(fs.system.matrix, dict(ports, dup=first))


def test_d_repeated_cells_have_independent_currents(strip):
    """Six identical via cells at equal pitch on one strip, fed from one end (asymmetric routing):
    the FEM gives the independently assembled ladder solution, not equal currents per cell."""
    fs = strip['fs']; gaps = strip['gaps']
    st = canonical()
    rs = st.conductors['Metal1'].sheet_resistance_ohm_sq; rv = st.cuts['Via1'].resistance_ohm
    va = 0.01
    v0, i_ref, _ = ladder_reference(gaps, 0.19, rs, rv, va)
    vias = sorted(fs.vias(), key=lambda v: v['center_um'][0])
    i_fem = np.array([abs(v['current_a']) for v in vias])
    assert np.max(np.abs(i_fem - np.abs(i_ref))) / np.max(np.abs(i_ref)) < 1e-9
    assert (i_fem.max() - i_fem.min()) / i_fem.mean() > 0.5          # strongly non-uniform although the cells are identical
    # interface conservation: current in the strip between cells k and k+1 = sum of the via currents beyond it
    x_cut = [(vias[k]['center_um'][0] + vias[k + 1]['center_um'][0]) / 2 for k in range(len(vias) - 1)]
    for k, x in enumerate(x_cut):
        cs = fs.cross_section('8/0', (x, -0.1), (x, 0.29))
        beyond = sum(v['current_a'] for v in vias[k + 1:])
        assert abs(abs(cs['I_consistent_a']) - abs(beyond)) / abs(i_fem.sum()) < 1e-9
    # no duplicated conductances: one lumped resistor per drawn cut
    assert len(fs.system.lumped) == len(strip['cuts'])


def test_sorted_index_matches_dict():
    ids = np.array([3, 7, 8, 20, 21])
    idx = SortedIndex(ids)
    assert [idx[i] for i in ids] == [0, 1, 2, 3, 4]
    assert idx.rows([21, 3]).tolist() == [4, 0]
    with pytest.raises(KeyError):
        idx[5]
    assert 5 not in idx and 7 in idx
