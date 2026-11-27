"""SA-002 benchmarks: mesh convergence (Test F) and solver performance (Test H).

    python tools/sa002/bench.py convergence     -> docs/SA-002/evidence/convergence.json
    python tools/sa002/bench.py performance     -> docs/SA-002/evidence/performance.json

Each performance point runs in its own process; peak memory is the process peak
working set (Windows) reported by psutil at the end of the run.
"""
from __future__ import annotations
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
OUT = ROOT / 'docs/SA-002/evidence'

from sa002_fixtures import M1, M2, V1, PA, PB, sg13g2, write_gds  # noqa: E402


def geometries(tmp):
    """Representative geometries (um) with SG13G2 target values."""
    g = {}
    g['rect_local_terminals'] = (write_gds(tmp / 'rect.gds', {M1: [(0, 0, 10, 4)], PA: [(0, 1.5, 0.5, 2.5)], PB: [(9.5, 1.5, 10, 2.5)]}),
                                 None, None, 'Metal1 10 x 4 um, 0.5 x 1 um terminals centred on the short sides')
    # Trapezoidal Metal2 bus: 2 um wide at the tap, 6 um at the far end, 20 um long; probes on the two ends
    import klayout.db as db
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(10, 0)).insert(db.DPolygon([db.DPoint(0, 0), db.DPoint(20, -2), db.DPoint(20, 4), db.DPoint(0, 2)]))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(-1, 0.5, 0.5, 1.5))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(19.5, -2.5, 21, 4.5))
    ly.write(str(tmp / 'trap.gds'))
    g['trapezoid_bus'] = (tmp / 'trap.gds', None, None, 'Metal2 trapezoid 20 um long, 2 -> 6 um wide; local tap A, full-width B')
    # Two-layer: Metal1 strap with a 3 x 2 Via1 array onto a Metal2 bus
    cuts = [(4.2 + 0.6 * i, 0.4 + 0.6 * j, 4.4 + 0.6 * i, 0.6 + 0.6 * j) for i in range(3) for j in range(2)]
    g['two_layer_via_array'] = (write_gds(tmp / 'via.gds', {M1: [(0, 0, 6, 1.6)], M2: [(4, 0, 14, 1.6)], V1: cuts,
                                                            PA: [(0, 0, 0.4, 1.6)], PB: [(13.6, 0, 14, 1.6)]}),
                                'Metal1', 'Metal2', 'Metal1 strap, 6 Via1 (0.2 um cuts), Metal2 bus; end terminals')
    return g


def convergence():
    from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
    tmp = Path(tempfile.mkdtemp())
    stack = sg13g2()
    hs = [0.4, 0.2, 0.1, 0.05]
    out = {}
    for name, (path, la, lb, desc) in geometries(tmp).items():
        rows = []
        for h in hs:
            r = extract_probe_resistance(str(path), stack, ProbeSpec(PA, la), ProbeSpec(PB, lb), mesh_size_um=h)
            assert r['status'] == 'OK', r['diagnostics']
            c = r['conservation']
            rows.append(dict(h_um=h, R_ohm=r['resistance']['R_eff_ohm'], nodes=r['numerics']['matrix_dim'],
                             triangles=r['numerics']['triangles'], kcl=c['kcl_free_node_normalised'],
                             imbalance=c['terminal_imbalance_relative'], power=c['power_balance_relative'],
                             p_vias_fraction=c['p_vias_w'] / c['p_terminal_w'], total_s=r['timings']['total_s']))
        R = [x['R_ohm'] for x in rows]
        last = abs(R[-1] - R[-2]) / R[-1]
        r1, r2, r3 = R[-3:]
        ratio = (r2 - r1) / (r3 - r2) if r3 != r2 else math.inf
        p = math.log(abs(ratio)) / math.log(2) if ratio > 0 and math.isfinite(ratio) else None
        r_inf = r3 + (r3 - r2) / (2 ** p - 1) if p else None
        out[name] = dict(description=desc, rows=rows, final_two_relative_change=last, passes_0p5pct=last < 5e-3,
                         richardson=dict(observed_order=p, R_extrapolated_ohm=r_inf,
                                         note='Extrapolation from the last three meshes (refinement ratio 2); reported separately from solved values.'))
        print(name, R, last, p, r_inf, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'convergence.json').write_text(json.dumps(dict(stack=stack.profile_id, results=out), indent=2))


def perf_case(h, solvers):
    """One size: build the network once, then time each solver on the same matrix."""
    import psutil
    from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
    from klayout_power_switch_extractor.resistance.physical_network import Electrode, build_network, solve_network
    from klayout_power_switch_extractor.resistance.sparse_fem import (assemble_network, matrix_from_edges, solve_dirichlet, environment)
    stack = sg13g2(); el = stack.electrical()
    el['layers'] = {M1: el['layers'][M1]}; el['bridges'] = []
    tmp = Path(tempfile.mkdtemp())
    p = write_gds(tmp / 'perf.gds', {M1: [(0, 0, 40, 10)]})
    snap = extract_geometry(str(p), el['layers'], [])
    t0 = time.perf_counter()
    net = build_network(snap, el, Electrode(M1, ((0, 4), (0.5, 4), (0.5, 6), (0, 6)), 'S'),
                        Electrode(M1, ((39.5, 4), (40, 4), (40, 6), (39.5, 6)), 'D'), h)
    t_mesh = time.perf_counter() - t0
    sysm = assemble_network(net)
    res = dict(h_um=h, nodes=len(net.nodes), edges=len(net.edges), nnz=int(sysm.matrix.nnz), mesh_s=t_mesh,
               assembly_s=sysm.assembly_s, solvers={}, environment=environment())
    m, ids, index = matrix_from_edges(net)
    terms = {'D': ([index[net.drain]], 1.0), 'S': ([index[net.source]], 0.0)}
    for s in solvers:
        t0 = time.perf_counter()
        if s == 'legacy-cg':
            r = solve_network(net, solver='legacy-cg')
            res['solvers'][s] = dict(R_ohm=r.passive_resistance_ohm, iterations=r.provenance.get('iterations'),
                                     total_s=time.perf_counter() - t0)
        else:
            sol = solve_dirichlet(m, terms, method=s, rtol=1e-12)
            res['solvers'][s] = dict(R_ohm=1.0 / sol.terminal_currents['D'], iterations=sol.iterations, converged=sol.converged,
                                     relative_residual=sol.relative_residual, total_s=time.perf_counter() - t0,
                                     **{(k if k == 'factor_nnz' else k + '_s'): v for k, v in sol.timings_s.items()})
    info = psutil.Process().memory_info()
    res['peak_memory_mib'] = getattr(info, 'peak_wset', info.rss) / 2 ** 20
    return res


def performance():
    import platform, psutil
    # Legacy pure-Python CG only where it finishes in minutes (about 40k nodes; SA-001 measured
    # 45 s at 52k nodes and an 8,000-iteration cap). Sparse solvers up to about 0.74 M nodes.
    sizes = [(0.4, ['legacy-cg', 'direct', 'pcg']), (0.2, ['legacy-cg', 'direct', 'pcg']), (0.1, ['legacy-cg', 'direct', 'pcg']),
             (0.05, ['direct', 'pcg']), (0.025, ['direct', 'pcg'])]
    rows = []
    for h, solvers in sizes:
        t0 = time.perf_counter()
        proc = subprocess.run([sys.executable, __file__, 'perf-case', str(h), ','.join(solvers)], capture_output=True, text=True, timeout=7200)
        if proc.returncode != 0:
            rows.append(dict(h_um=h, error=proc.stderr[-2000:]))
            print(h, 'ERROR', proc.stderr[-500:], flush=True)
            continue
        row = json.loads(proc.stdout.strip().splitlines()[-1]); row['wall_s'] = time.perf_counter() - t0
        rows.append(row)
        print(h, row['nodes'], {k: round(v['total_s'], 3) for k, v in row['solvers'].items()}, round(row['mesh_s'], 1), round(row['peak_memory_mib']), flush=True)
    host = dict(platform=platform.platform(), processor=platform.processor(), logical_cpus=psutil.cpu_count(),
                ram_gib=psutil.virtual_memory().total / 2 ** 30, python=sys.version.split()[0])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'performance.json').write_text(json.dumps(dict(host=host, case='Metal1 40 x 10 um, 0.5 x 2 um end terminals, SG13G2 target', rows=rows), indent=2))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'convergence':
        convergence()
    elif cmd == 'performance':
        performance()
    elif cmd == 'perf-case':
        print(json.dumps(perf_case(float(sys.argv[2]), sys.argv[3].split(','))))
