"""SA-011 Checkpoint 2: compact summary of the campaign evidence (docs/SA-011/checkpoint2/s*.json, ledger.json).

Writes docs/SA-011/checkpoint2/summary.json (accuracy and cost tables used by CHECKPOINT2.md). Reads only.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / 'docs/SA-011/checkpoint2'


def load(n):
    return json.loads((D / f'{n}.json').read_text(encoding='utf8'))


def blocks():
    out = {}
    s1 = load('s1'); out['gf180_asymmetric_three_cuts'] = dict(stage='s1', b=s1['levels']['0.104'], top=s1)
    s2 = load('s2')
    for k in ('gf180_parallel_cuts_four', 'gf180_l_path_metaltop'):
        out[k] = dict(stage='s2', b=dict(s2[k]['levels']['0.104'], **{x: s2[k].get(x) for x in ('equivalence_BA_only',)}), top=s2[k])
    s3 = load('s3')
    for k in ('explorer_bus_sg13g2', 'explorer_bus_gf180', 'explorer_bus_synthetic'):
        out[k] = dict(stage='s3', b=s3[k], top=s3[k])
    for st, k in (('s4', 'drain_bus_probes'), ('s5', 'nmos_ng1_passive'), ('s6', 'ps_ng10_passive'), ('s7', 'ps_ng50_map')):
        x = load(st); out[k] = dict(stage=st, b=x, top=x)
    return out


def row(name, e):
    b = e['b']; m = b['methods']; c = m.get('costs', {})
    mo = b['model']
    r = dict(fixture=name, stage=e['stage'], rows=mo['nodes'], mesh_nodes=mo['mesh_nodes'], triangles=mo['triangles'], vias=mo['vias'],
             candidates=mo['candidates'], valid=mo['valid'], unique_contact_rows=mo['unique_contact_rows'], pairs=m['pairs'],
             classes=m['classes'], build_s=mo['timings_s'].get('total_s'))
    if 'M' in c:
        r.update(M_pairs=c['M']['pairs_solved'], M_total_s=c['M']['total_s'], M_per_pair_s=c['M']['per_pair_s'],
                 M_factor_nnz_mean=c['M']['factor_nnz_mean'])
    if 'F' in c:
        f = c['F']
        r.update(F_rows=f['stats']['unique_contact_rows'], F_factorisations=f['stats']['factorisations'], F_rhs=f['stats']['rhs_solves'],
                 F_factorise_s=f['timings_s']['factorise'], F_rhs_s=f['timings_s']['rhs'], F_setup_s=f['setup_s'],
                 F_per_query_s=f['per_query_s'], F_queries_s=f['queries_s'], F_Z_bytes=f['z_block_bytes'], F_fill=f['fill_in_factor_nnz_over_matrix_nnz'],
                 F_symmetry=f['symmetry'], F_max_bordered_residual=f['max_bordered_residual'], F_max_bordered_cond=f['max_bordered_cond'],
                 F_fallbacks=f['fallbacks'], F_ones_probe_max=max(g['ones_probe_relative_residual'] for g in f['stats']['grounded_factorisations']),
                 F_backward_probe_max=max(g['backward_probe_relative_residual'] for g in f['stats']['grounded_factorisations']),
                 F_set=dict((k, v) for k, v in m['F_contact_set'].items() if k in ('cap', 'F_rows', 'F_candidates', 'all_valid_unique_rows')),
                 F_excluded=len(m['F_contact_set'].get('excluded_from_F', [])))
    if m.get('F_vs_M'):
        r['F_vs_M_max_rel'] = m['F_vs_M']['max_rel_diff']; r['F_vs_M_pairs'] = m['F_vs_M']['pairs_compared']
        r['F_vs_M_classes_identical'] = m['F_vs_M']['classes_and_statuses_identical']
    S = m.get('methods', {}).get('S') or b.get('S_subset') or {}
    r['S'] = {k: dict(max_rel=(v.get('vs_ref') or v.get('vs_M') or {}).get('max_rel_diff'), pairs=(v.get('vs_ref') or v.get('vs_M') or {}).get('pairs_compared'),
                      setup_s=v.get('setup_s'), per_query_s=v.get('per_query_s'), retained=v['ownership']['retained_nodes'],
                      reduced_nnz=v['ownership']['reduced_nnz'], interface=v['ownership']['interface_nodes'],
                      local_factorisations=v['ownership']['local_factorisations'], dense_schur_bytes=v['ownership']['dense_schur_bytes'],
                      vias_owned=f"{v['ownership']['vias_owned']}/{v['ownership']['vias']}",
                      triangles_owned=f"{v['ownership']['triangles_owned']}/{v['ownership']['triangles']}",
                      landing_rows_on_interface=v['landing_rows_on_interfaces'])
              for k, v in S.items() if 'ownership' in v}
    p5 = b.get('P5') or {}
    r['P5'] = {k: p5.get(k) for k in ('reciprocity_max_rel', 'nonnegative', 'pairs_total', 'pairs_classified', 'statuses',
                                      'exhaustive_truth_rank_order_identical', 'smallest_adjacent_rel_gap_M')}
    r['peak_working_set_bytes'] = e['top'].get('process_peak_working_set_bytes')
    return r


def main():
    led = json.loads((D / 'ledger.json').read_text(encoding='utf8'))
    rows = [row(k, e) for k, e in blocks().items()]
    out = dict(schema='peoc.sa011.cp2_summary/1', ledger_totals=led['totals'], caps=led['caps'],
               refused=[e for e in led['events'] if e['kind'] in ('REFUSED', 'ABORT_RSS')],
               runs={k: v.get('runs') for k, v in led['per_fixture'].items() if v.get('runs')},
               mesh_levels={k: v.get('mesh_levels') for k, v in led['per_fixture'].items() if v.get('mesh_levels')},
               production_per_fixture={k: v.get('production_manual') for k, v in led['per_fixture'].items() if v.get('production_manual')},
               fixtures=rows)
    (D / 'summary.json').write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    for r in rows:
        print(r['fixture'], r['rows'], r.get('F_vs_M_max_rel'), {k: v['max_rel'] for k, v in r['S'].items()}, r.get('M_per_pair_s'),
              r.get('F_setup_s'), r.get('F_per_query_s'))
    print(out['ledger_totals']); print(out['refused']); print(out['runs'])


if __name__ == '__main__':
    main()
