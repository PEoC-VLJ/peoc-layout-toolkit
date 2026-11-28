"""Print the SA-005 report tables from docs/SA-005/evidence (markdown).

    python tools/sa005/summarise.py [section]"""
import json
import sys
from pathlib import Path

EVID = Path(__file__).resolve().parents[2] / 'docs/SA-005/evidence'


def J(name):
    p = EVID / name
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def f(x, nd=3):
    if x is None:
        return '-'
    if isinstance(x, (int,)) and not isinstance(x, bool):
        return f'{x:,}'
    if isinstance(x, float):
        if x == 0:
            return '0'
        if abs(x) >= 1e4 or abs(x) < 1e-3:
            return f'{x:.{nd}g}'
        return f'{x:.{nd}f}'.rstrip('0').rstrip('.') if '.' in f'{x:.{nd}f}' else f'{x:.{nd}f}'
    return str(x)


def profile():
    print('| benchmark | backend | status | stage | wall [s] | peak RSS [GB] | triangles | mesh nodes | DOFs | ports | nnz K | reduced operator | SPICE passive elements | mesh [s] | reduction [s] | solve [s] | ngspice [s] | field+EM [s] | export [s] | R_DS(on) [ohm] |')
    print('|' + '---|' * 21)
    for name in ('PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG1000'):
        for be in ('dense', 'dense_forced', 'sparse', 'partitioned'):
            tag = f'profile_{name}_h0.15_{be}' if be != 'dense_forced' else f'profile_{name}_h0.15_dense_forced'
            d = J(f'{tag}.json')
            if not d:
                continue
            run, r = d['run'], d['result'] or {}
            c = r.get('counts', {}); t = r.get('timings_s', {}); pr = t.get('prepare', {}) or {}
            pt = r.get('point', {}) or {}
            red = c.get('reduced_operator', {})
            redtxt = (f"{red.get('dimension')}^2 dense, {red.get('nonzero_off_diagonal_pairs')} nz pairs" if 'dense' in str(red.get('kind')) else
                      (f"{red.get('dimension')} nodes, nnz {red.get('nnz')}" if red.get('kind') == 'sparse_static_condensation' else
                       ('none' if red else '-')))
            sim = pt.get('simulator', {}) or {}
            st = r.get('prepare_status') if r.get('prepare_status') != 'PREPARED' else pt.get('status')
            print(f"| {name} | {be} | {run['status']} / {st} | {run['last_stage']} | {f(run['wall_s'], 0)} | {f(run['peak_tree_rss_bytes'] / 2 ** 30, 2)} | "
                  f"{f(c.get('fem_triangles'))} | {f(c.get('original_mesh_nodes'))} | {f(c.get('independent_dofs_after_contraction'))} | "
                  f"{f(c.get('retained_ports'))} | {f(c.get('sparse_matrix_nnz'))} | {redtxt} | {f((pt.get('circuit_size') or {}).get('passive_elements'))} | "
                  f"{f(pr.get('mesh_s'), 1)} | {f(pr.get('reduction_s'), 1)} | {f(t.get('solve_total'), 1)} | {f(sim.get('wall_s') or (pt.get('timings_s') or {}).get('ngspice_wall'), 1)} | "
                  f"{f((t.get('field_elements_and_summary') or 0) + (t.get('em_screening') or 0), 1)} | {f((t.get('raw_export') or 0) + (t.get('analysis_layout_export') or 0), 1)} | "
                  f"{f(pt.get('R_DS_on_ohm'), 6)} |")


if __name__ == '__main__':
    {'profile': profile}[sys.argv[1] if len(sys.argv) > 1 else 'profile']()
