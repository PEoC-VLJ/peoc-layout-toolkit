"""SA-010 closeout: derive the corrected reporting quantities from the COMMITTED pilot records (read only, no solve).

    python docs/SA-010/closeout/closeout_extract.py > docs/SA-010/closeout/closeout_data.json

Inputs (byte-identical, not modified): docs/SA-010/pilot/PS_NG50|PS_NG200/pilot_<case>.json, loss_decomposition.json,
gp_and_direction_diagnostics.json, analytic_replay.json, and raw_record_inventory.json (from inventory_raw_records.py).
Sections p1..p5 follow the assessment's closeout points 1-5 (docs/directives/SA-010_pilot_assessment.md)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
P = ROOT / 'docs/SA-010/pilot'
CASES = ('PS_NG50', 'PS_NG200')
pil = {c: json.loads((P / c / f'pilot_{c}.json').read_text(encoding='utf8')) for c in CASES}
loss = json.loads((P / 'loss_decomposition.json').read_text(encoding='utf8'))
gpd = json.loads((P / 'gp_and_direction_diagnostics.json').read_text(encoding='utf8'))
ana = json.loads((P / 'analytic_replay.json').read_text(encoding='utf8'))
inv = json.loads((ROOT / 'docs/SA-010/closeout/raw_record_inventory.json').read_text(encoding='utf8'))


def em_row(em):
    bl = em.get('by_layer') or {}
    top = max(bl, key=bl.get) if bl else None
    cov = em.get('coverage') or {}
    return dict(raw_status=em.get('status'), max_utilisation_all_layers=em.get('max_utilisation'), max_layer=top,
                metal3_utilisation=bl.get('Metal3'), by_layer=bl, metal3_required=cov.get('metal3_required'),
                metal3_evaluable=cov.get('metal3_evaluable'), unknown_required=cov.get('unknown_required'),
                other_layer_unresolved_excluded=cov.get('other_layer_unresolved_excluded'))


def coarse_record(d, name):
    """Coarse (h 0.15) record of a fine-row design: init seed or a method's best new candidate."""
    key = name.split(':', 1)[-1]
    if key in d['init']:
        return d['init'][key]['record']
    if key.startswith('best_new_'):
        return d['search'][key[-1]]['best_new']['record']
    return None


out = dict(schema='peoc.sa010.closeout/1', inputs={str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in
           [P / c / f'pilot_{c}.json' for c in CASES] + [P / 'loss_decomposition.json', P / 'gp_and_direction_diagnostics.json', P / 'analytic_replay.json']})

# ---- point 1: EM, raw aggregate status vs demonstrated violations vs family proof; I_low coarse scope only
p1 = {}
for c, d in pil.items():
    rows = []
    for r in d['fine']['rows']:
        name = r['names'][0]
        fine = em_row(r['record']['em'][0])
        cr = coarse_record(d, name)
        cl = em_row(cr['em'][1]) if cr and len(cr.get('em') or []) > 1 else None
        rows.append(dict(design=name, fine_h_um=r['record']['mesh']['h_um'], fine_I_ref=fine,
                         demonstrated_metal3_violation=bool(fine['metal3_utilisation'] and fine['metal3_utilisation'] > 1),
                         coarse_I_low=cl, coarse_h_um=cr['mesh']['h_um'] if cr else None))
    proof = d['capacity_proof_revalidation']['sa010_common20']['proofs']
    p1[c] = dict(fine_I_a=d['fine']['I_a'], rows=rows,
                 family_proof={k: {kk: v.get(kk) for kk in ('status', 'bound', 'required', 'note') if kk in v} for k, v in proof.items()},
                 same_maximal_union_as_sa006=d['capacity_proof_revalidation']['same_maximal_union'])
out['p1_em'] = p1

# ---- point 2: historical best vs Eref2; A's incumbent
p2 = {}
for c, d in pil.items():
    hist = {k: dict(geometry_hash=v['record']['geometry_hash'], R_coarse_ohm=v['record']['R_ohm'][0])
            for k, v in d['init'].items() if k.startswith('SA006_') or k == 'Eref2_external'}
    p2[c] = dict(start=d['start']['name'], start_R_coarse_ohm=d['start']['R_ohm'], init_aliases=d['init_aliases'], historical=hist,
                 A=dict(best_new_R_coarse_ohm=d['search']['A']['best_new']['R_ohm'], best_new_improves_start=d['search']['A']['best_new'].get('improves_start'),
                        best_verified=d['search']['A']['best_verified']))
out['p2_reference_designs'] = p2

# ---- point 3: signed gate/body term of the energy bookkeeping
p3 = {}
for c, rows in loss['cases'].items():
    p3[c] = [dict(design=r['name'], mesh=r['mesh'], R_DS_on_ohm=r['R_DS_on_ohm'], R_energy_total_ohm=r['R_energy_total_ohm'],
                  gate_body_term_ohm=r['R_energy_total_ohm'] - r['R_DS_on_ohm'],
                  gate_body_term_relative=(r['R_energy_total_ohm'] - r['R_DS_on_ohm']) / r['R_DS_on_ohm'],
                  metal3_share=r['share']['metal3'], share_denominator='R_energy_total_ohm') for r in rows]
import tarfile                                        # noqa: E402  (raw records packed by pack_raw_records.py)


def raw_points(case):
    """geometry_hash -> {h_um: record} from the packed raw records (fine and coarse)."""
    res = {}
    with tarfile.open(ROOT / f'docs/SA-010/closeout/raw_records_{case}.tar.gz') as t:
        for m in t.getmembers():
            if m.name.endswith('archive.json'):
                continue
            r = json.load(t.extractfile(m))
            res.setdefault(r['geometry_hash'], {})[r['mesh']['h_um']] = r
    return res


def gate_body(p):
    """Signed (P_G + P_B) / I_D^2 from raw terminal data, inward currents, V_S = 0."""
    b = p.get('bias') or {}
    vg, vb = b.get('VGS_v', b.get('V_GS_v')), b.get('VBS_v', b.get('V_BS_v'))
    if vg is None or vb is None or not p.get('I_D_a'):
        return None
    return (vg * p['I_G_a'] + vb * p['I_B_a']) / p['I_D_a'] ** 2


matched = {}
for c, d in pil.items():
    raw = raw_points(c)
    designs = {'uniform': d['init']['uniform']['record']['geometry_hash'], 'start': d['init'][d['start']['name']]['record']['geometry_hash']}
    designs.update({f'best_new_{m}': d['search'][m]['best_new']['geometry_hash'] for m in 'ABC'})
    rows = []
    for name, h in designs.items():
        for hu, r in sorted((raw.get(h) or {}).items()):
            p = r['points'][0]; eq = p['R_equivalent_ohm']
            rows.append(dict(design=name, h_um=hu, I_D_a=p['I_D_a'], R_DS_on_ohm=p['R_DS_on_ohm'], metal3_ohm=eq['by_layer'].get('30/0'),
                             devices_ohm=eq['devices'], vias_ohm=eq['vias'], gate_body_term_ohm_raw=gate_body(p), bias=p.get('bias'),
                             I_G_a=p.get('I_G_a'), I_B_a=p.get('I_B_a')))
    matched[c] = rows
out['p3_matched_mesh_raw'] = matched

out['p3_energy'] = dict(identity='R_energy_total = R_DS_on + (P_G + P_B) / I_D^2, inward (into the network) sign convention; '
                                 'gate_body_term_ohm = R_energy_total_ohm - R_DS_on_ohm as recorded in loss_decomposition.json',
                        rows=p3)

# ---- point 4: GP / direction diagnostics, as counts
p4 = {}
for c in CASES:
    g = gpd[c]['C']; pr = g['predictions']
    p4[c] = dict(gp_mode=g['mode'], gp_fits=g['gp_fits'], fit_status=g['fit_status'], gp_chosen_solves=g['solves_from_gp'],
                 b_fallback_solves=g['solves_from_b_fallback'], within_1sd=f"{round(pr['within_1sd'] * pr['n'])}/{pr['n']}",
                 within_2sd=f"{round(pr['within_2sd'] * pr['n'])}/{pr['n']}", z_mean=pr['z_mean'], rmse_mohm=pr['rmse_mohm'],
                 direction_B=gpd[c]['direction_checks']['B'], direction_C=gpd[c]['direction_checks']['C'])
out['p4_gp'] = dict(cases=p4, analytic_replay_summary=ana.get('summary') or {k: v for k, v in ana.items() if k != 'runs' and not isinstance(v, list)})

# ---- point 5: budget units and record counts
p5 = {}
for c, d in pil.items():
    acc = {m: d['search'][m]['accounting'] for m in 'ABC'}
    iv = inv[c]
    # accounting: solver_calls (= budget 20) are new solves; the one cache hit per method is the start evaluation (outside the
    # 20; equivalent_uncached_wall_s = wall_s + cache_hit_saved_wall_s), checked below against the raw method folders
    p5[c] = dict(search_candidate_evaluations=sum(a['solver_calls'] for a in acc.values()),
                 operating_points_per_search_evaluation=2,
                 search_operating_point_solves=2 * sum(a['solver_calls'] for a in acc.values()),
                 start_cache_hits_outside_budget=sum(a['cache_hits'] for a in acc.values()),
                 init_distinct_solves=d['init_cost']['solver_calls'], init_wall_s_of_solves=d['init_cost']['wall_s_of_solves'],
                 init_wall_s_this_run=d['init_cost']['wall_s_this_run'],
                 fine_solves=d['fine']['solver_calls'], fine_wall_s=d['fine']['wall_s'], phase_wall_s=d['phase_wall_s'],
                 search_wall_s={m: d['search'][m]['wall_s'] for m in 'ABC'},
                 raw_records=dict(root=iv.get('root'), files=iv.get('solver_record_files'), unique_geometries=iv.get('unique_geometries'),
                                  invariant_failures=iv.get('invariant_failures'), by_folder=iv.get('by_folder')))
    # unique geometries split: init seeds, new search geometries, fine (same geometry hashes as their coarse records)
    recs = iv.get('records') or []
    init_h = {r['geometry_hash'] for r in recs if r['folder'] == 'cache_init'}
    meth_h = {r['geometry_hash'] for r in recs if r['folder'].startswith('method_')}
    fine_h = {r['geometry_hash'] for r in recs if r['folder'] == 'cache_fine'}
    p5[c]['raw_records'].update(init_geometries=len(init_h), method_folder_geometries=len(meth_h),
                                method_geometries_not_in_init=len(meth_h - init_h), fine_geometries=len(fine_h),
                                fine_geometries_without_coarse_record=len(fine_h - meth_h - init_h),
                                method_files_that_are_init_copies=sum(1 for r in recs if r['folder'].startswith('method_') and r['geometry_hash'] in init_h),
                                new_records_per_method={m: sum(1 for r in recs if r['folder'] == 'method_' + m and r['geometry_hash'] not in init_h) for m in 'ABC'},
                                geometries_solved_by_two_methods=sum(1 for h in meth_h - init_h if sum(1 for r in recs if r['folder'].startswith('method_') and r['geometry_hash'] == h) > 1),
                                identity=f"{len(init_h)} init + 3 x ({len(init_h)} seed copies + 20 new) + {len(fine_h)} fine = "
                                         f"{len(init_h) + 3 * (len(init_h) + 20) + len(fine_h)} files")
out['p5_budget'] = p5
out['p5_total_raw_records'] = inv['_total_solver_record_files']
print(json.dumps(out, indent=1, default=str))
