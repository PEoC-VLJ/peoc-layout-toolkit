"""SA-011 Checkpoint 1 evidence: residuals, conditioning, refinement and a small equal-semantics cost comparison.

Constructed synthetic fixtures only (explorer/fixtures.py); no GDS, no PSP, no campaign.
Usage: python tools/sa011/checkpoint1_evidence.py [out.json]   (default docs/SA-011/checkpoint1/evidence.json)
"""
from __future__ import annotations

import itertools
import json
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np                                                         # noqa: E402
import scipy                                                               # noqa: E402

from klayout_power_switch_extractor.explorer import fixtures as fx        # noqa: E402
from klayout_power_switch_extractor.explorer.nodal import (FootprintSchur, GroundedOperator, connected_components,  # noqa: E402
                                                           contract_footprints, laplacian, pair_equipotential_direct)
from klayout_power_switch_extractor.explorer.partition import (SpatialReduction, assign_slices,  # noqa: E402
                                                               checks_against_monolithic, dense_schur)
from klayout_power_switch_extractor.resistance.sparse_fem import solve_dirichlet  # noqa: E402

EPS = float(np.finfo(float).eps)


def box(d, x0, y0, x1, y1, e=1e-6, layer='8/0'):
    return d.nodes_in(layer, [(x0 - e, y0 - e), (x1 + e, y0 - e), (x1 + e, y1 + e), (x0 - e, y1 + e)])


def grounded_cond(g, node):
    """2-norm condition number of the grounded block of the connected component containing `node` (one reference
    node removed). Floating components are excluded, as in the solver."""
    _, labels = connected_components(g)
    rows = np.flatnonzero(labels == labels[node])
    a = g[rows][:, rows].toarray()[1:, 1:]
    return float(np.linalg.cond(a))


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    return x


def reduction_cases():
    out = []
    cases = [
        ('strip_10x2_h0.5', fx.strip(), lambda d: (box(d, 0, 0, 0, 2), box(d, 10, 0, 10, 2)), 'x', (1, 2, 4, 8), 0.5),
        ('two_layer_strip_vias', fx.two_layer_strip(), lambda d: (box(d, 0, 0, 0, 2), box(d, 10, 0, 10, 2)), 'x',
         (1, 2, 3, 10), None),
        ('L_hole_h0.25_patch_across_slices', fx.l_shape_with_hole(h=0.25),
         lambda d: (box(d, 0, 0, 0, 2), box(d, 4, 5.5, 6, 6)), 'x', (2, 4), None),
        ('L_hole_island_floating', fx.l_shape_with_hole(h=0.25, island=True),
         lambda d: (box(d, 0, 0, 0, 2), box(d, 4, 6, 6, 6)), 'x', (2,), None),
        ('U_current_return', fx.u_shape(), lambda d: (box(d, 0, 0, 0, 1), box(d, 0, 2, 0, 3)), 'x', (4,), None),
    ]
    for name, d, ab, axis, ns, exact in cases:
        a, b = ab(d)
        g = d.operator()
        for n in ns:
            t, v = assign_slices(d, axis, n, (0.0, 10.0) if 'two_layer' in name else None)
            red = SpatialReduction(d, t, v, retained_extra=a + b)
            c = checks_against_monolithic(red, a, b)
            rec = dict(case=name, slices=n, axis=axis, nodes=len(d.xy), ownership=red.ownership,
                       R_reduced_ohm=c['R_reduced'], R_monolithic_ohm=c['R_monolithic'],
                       R_rel_discrepancy=c['R_relative_discrepancy'], potential_max_abs_diff_V=c['potential_max_abs_diff_V'],
                       kcl_free_node_normalised=c['kcl_free_node_normalised'],
                       energy_residual_relative=c['energy_residual_relative'],
                       slice_loss_over_I2_ohm=[p / c['I_A'] ** 2 for p in c['slice_loss_w']],
                       absolute_floor_kcl_A=EPS * float(abs(g).max()) * 1.0,
                       I_A=c['I_A'], reduction_time_s=red.timings_s['reduction'])
            if len(red.retained) <= 400:
                s = dense_schur(red.full, red.retained)
                rec['K_vs_dense_schur_rel_fro'] = float(np.linalg.norm(red.K.toarray() - s) / np.linalg.norm(s))
            if exact is not None:
                rec['R_exact_ohm'] = exact
                rec['R_exact_rel_error'] = abs(c['R_reduced'] - exact) / exact
            if len(d.xy) <= 1500:
                rec['grounded_condition_number_2norm'] = grounded_cond(g, a[0])
            rec['verdict_same_mesh'] = 'PASS' if (c['R_relative_discrepancy'] <= 1e-8 and c['kcl_free_node_normalised'] <= 1e-6
                                                  and c['energy_residual_relative'] <= 1e-6) else 'FAIL'
            out.append(rec)
    return out


def nodal_cases():
    out = {}
    op = GroundedOperator(laplacian(3, [(0, 1, 2.0), (0, 2, 1.0), (2, 1, 3.0)]))
    out['parallel_2_and_4_ohm'] = dict(R=op.effective_resistance(0, 1)[1], exact=4 / 3, route_2ohm_edge=2.0,
                                       slice_contributions=[8 / 9, 4 / 9])
    g = laplacian(4, [(0, 1, 1.0), (0, 2, 2.0), (1, 3, 2.0), (2, 3, 1.0)])
    gc, port = contract_footprints(g, {'A': [0], 'B': [3], 'C': [1, 2]})
    out['unused_electrode_nodal'] = dict(R_pair_equipotential=pair_equipotential_direct(g, [0], [3])['R'], exact=1.5,
                                         R_all_candidates_shorted=GroundedOperator(gc).effective_resistance(port['A'], port['B'])[1],
                                         exact_shorted=4 / 3)
    d = fx.strip()
    g = d.operator()
    a, b, c = box(d, 0, 0, 0, 2), box(d, 10, 0, 10, 2), box(d, 4, 0, 6, 2)
    gc, port = contract_footprints(g, {'A': a, 'B': b, 'C': c})
    out['unused_electrode_fem_strip'] = dict(R_pair_equipotential=pair_equipotential_direct(g, a, b)['R'], exact=0.5,
                                             R_all_candidates_shorted=GroundedOperator(gc).effective_resistance(port['A'], port['B'])[1],
                                             exact_shorted=0.4)
    return out


def refinement():
    seq = []
    for h in (0.25, 0.125, 0.0625, 0.03125):
        d = fx.l_shape_with_hole(h=h)
        t0 = time.perf_counter()
        r = pair_equipotential_direct(d.operator(), box(d, 0, 0, 0, 2), box(d, 4, 6, 6, 6))['R']
        seq.append(dict(h_um=h, nodes=len(d.xy), R_ohm=r, solve_s=time.perf_counter() - t0))
    ref = seq[-1]['R_ohm']
    for s in seq:
        s['rel_diff_to_h0.03125'] = abs(s['R_ohm'] - ref) / ref
        s['verdict_0p5pct'] = 'REFERENCE' if s is seq[-1] else ('PASS' if s['rel_diff_to_h0.03125'] <= 5e-3 else 'FAIL')
    return dict(case='L-bend with hole, edge electrodes; no analytical value; nested refinement; no order claimed',
                sequence=seq, monotone_increasing=all(x['R_ohm'] < y['R_ohm'] for x, y in zip(seq, seq[1:])))


def cost_comparison(n_cand=12, h=0.125, slices=4):
    """Equal semantics (pair-specific equipotential, unused candidates free) on ONE common mesh that contains every
    candidate footprint: repeated manual direct solves vs reusable footprint Schur vs spatial reduction."""
    d = fx.l_shape_with_hole(h=h)
    g = d.operator()
    centres = [(0.5, 0.5), (0.5, 1.5), (3.0, 0.5), (3.0, 1.5), (4.5, 0.5), (5.5, 1.5), (4.5, 3.0), (5.5, 3.0),
               (4.5, 4.5), (5.5, 4.5), (4.5, 5.5), (5.5, 5.5)][:n_cand]
    cands = {f'c{k}': box(d, x - 0.25, y - 0.25, x + 0.25, y + 0.25) for k, (x, y) in enumerate(centres)}
    pairs = list(itertools.combinations(sorted(cands), 2))
    res = {}
    t0 = time.perf_counter(); man = {}
    for p, q in pairs:
        man[(p, q)] = pair_equipotential_direct(g, cands[p], cands[q])['R']
    res['repeated_manual'] = dict(time_s=time.perf_counter() - t0, factorisations=len(pairs), assemblies=1,
                                  rhs_solves=len(pairs))
    t0 = time.perf_counter(); fs = FootprintSchur(g, cands); conds = []; dev = 0.0
    for p, q in pairs:
        r = fs.pair(p, q); conds.append(r['bordered_condition']); dev = max(dev, abs(r['R'] - man[(p, q)]) / man[(p, q)])
    st = fs.stats
    res['reusable_footprint_schur'] = dict(time_s=time.perf_counter() - t0, factorisations=st['factorisations'],
                                           rhs_solves=st['rhs_solves'], cached_columns=st['cached_columns'],
                                           footprint_nodes_total=sum(len(v) for v in cands.values()),
                                           bordered_systems=len(pairs), max_bordered_condition=max(conds),
                                           max_rel_dev_vs_manual=dev)
    t0 = time.perf_counter()
    t, v = assign_slices(d, 'x', slices)
    red = SpatialReduction(d, t, v, retained_extra=[k for n in cands.values() for k in n])
    t_red = time.perf_counter() - t0
    t0 = time.perf_counter(); dev = 0.0
    for p, q in pairs:
        r = red.pair_equipotential(cands[p], cands[q]); dev = max(dev, abs(r['R'] - man[(p, q)]) / man[(p, q)])
    res['spatial_reduction'] = dict(time_s=t_red + time.perf_counter() - t0, reduction_time_s=t_red,
                                    local_factorisations=sum(1 for prt in red.parts if prt.get('lu') is not None),
                                    reduced_factorisations=len(pairs), retained_nodes=len(red.retained),
                                    reduced_nnz=int(red.K.nnz), max_rel_dev_vs_manual=dev)
    return dict(fixture=f'L-bend with hole h={h} um, {len(d.xy)} nodes', candidates=len(cands), pairs=len(pairs),
                semantics='PAIR_EQUIPOTENTIAL on one common mesh containing all footprints', methods=res,
                note='timings are single small runs on a constructed fixture; indicative only, not a benchmark')


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'docs' / 'SA-011' / 'checkpoint1' / 'evidence.json'
    t0 = time.perf_counter()
    ev = dict(schema='sa011-checkpoint1-evidence-1',
              environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                               machine_epsilon=EPS),
              targets=dict(same_mesh_R=1e-8, kcl=1e-6, energy=1e-6, refined_reference=5e-3,
                           well_conditioned_analytical=1e-10),
              nodal=nodal_cases(), reduction=reduction_cases(), refinement=refinement(), cost=cost_comparison())
    ev['wall_time_s'] = time.perf_counter() - t0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(clean(ev), indent=1, sort_keys=True) + '\n', encoding='utf8', newline='\n')
    worst = max(r['R_rel_discrepancy'] for r in ev['reduction'])
    print(f'wrote {out}; worst same-mesh R discrepancy {worst:.2e}; wall {ev["wall_time_s"]:.1f}s')


if __name__ == '__main__':
    main()
