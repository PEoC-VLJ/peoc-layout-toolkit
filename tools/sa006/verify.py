"""SA-006 finalist verification (s.7) and NG1000 transfer (s.8).

    python tools/sa006/verify.py PS_NG200 gds,drc,coupled,mesh,bias,sens
    python tools/sa006/verify.py PS_NG50 gds,drc,mesh,bias
    python tools/sa006/verify.py PS_NG1000 transfer

Finalists (from docs/SA-006/evidence/search_<bench>_<problem>.json): R1 and R2 incumbents,
Elow2 best feasible (else incumbent), Eref2 incumbent (minimum violation). Baselines: uniform
(source; identical to the generated uniform design) and the SA-005 manual taper (source file).
Each layout is solved independently (no field reuse between geometry, mesh or operating point).
"""
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, BENCH, EVID, RAW, FINGERS, currents, save, load, sha256, CpuSampler  # noqa: E402
from klayout_power_switch_extractor.optimisation import geometry as G, em_scope, provenance  # noqa: E402
from klayout_power_switch_extractor.optimisation.evaluate import point_metrics, fixed_regions  # noqa: E402
from klayout_power_switch_extractor.optimisation.search import MetalSpace  # noqa: E402
from klayout_power_switch_extractor.optimisation.workflow import GROUPS  # noqa: E402

RESULTS = ROOT / 'Examples/sa006_results'
ALIASES = {}            # bench -> {finalist: finalist with the identical geometry}
STAGE = dict(R1=1, R2=2, Eref2=2, Elow2=2)
MIN_FREE_BYTES = 10 * 2 ** 30   # stop cleanly below 10 GB free
KEEP_SCRATCH = False
TIMEOUT_S = 3600      # coupled (sparse) NG200 netlists need minutes under load; SA-005 used 3600 s


def finalists(bench):
    out = {}
    for prob in ('R1', 'R2', 'Eref2', 'Elow2'):
        r = load(f'search_{bench}_{prob}.json')
        if not r:
            continue
        res = r['result']
        pick = res.get('best_feasible') if prob == 'Elow2' and res.get('best_feasible') else res.get('incumbent')
        if pick:
            out[prob] = dict(vec=pick['vec'], score=pick['score'], stage=STAGE[prob], classification=res.get('classification'))
    return out


def materialise(bench, tag, vec, stage, struct=None):
    struct = struct or G.recognise(BENCH / f'{bench}.gds')
    fam = G.Family(stations=4, groups=GROUPS if stage == 2 else ())
    cand = MetalSpace(struct, fam).materialise(vec, label=tag)
    assert cand.status == 'GENERATED', cand.reasons
    path = RESULTS / f'{bench}_{tag}.gds'
    rec = G.write_gds(struct, cand, path, provenance=dict(benchmark=bench, finalist=tag, vector=vec, stage=stage,
                                                         note='SA-006 generated candidate; Metal3 only changed; analysis copy'))
    inv = G.check_invariants(struct, path, family=fam)
    return path, cand, inv, rec


def layouts(bench):
    """[(tag, gds, struct-for-EM, candidate or None)] baselines first."""
    s = G.recognise(BENCH / f'{bench}.gds')
    out = [('uniform', BENCH / f'{bench}.gds', provenance.load(BENCH / f'{bench}.gds'), None)]
    tp = BENCH / f'{bench}_TAPER.gds'
    if tp.is_file():
        out.append(('taper_SA005', tp, provenance.load(tp), None))
    seen = {}
    for prob, f in finalists(bench).items():
        key = tuple(round(x, 6) for x in (list(f['vec']) + [0.0] * (7 - len(f['vec']))))
        if key in seen:                                   # identical geometry: evaluated once, alias recorded
            ALIASES.setdefault(bench, {})[prob] = seen[key]
            continue
        seen[key] = prob
        p = RESULTS / f'{bench}_{prob}.gds'
        if not p.is_file():
            materialise(bench, prob, f['vec'], f['stage'], s)
        out.append((prob, p, provenance.load(p), None))
    return out


def run_point(gds, struct, *, backend='partitioned', h=0.15, currents_a=(), vgs=1.2, vbs=0.0, corner='mos_tt', temperature_c=27.0,
              beol='reference', stack=None, fixed_vds=(), tag='', local_points=0):
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding
    from klayout_power_switch_extractor.geometry.conforming import MeshBudget
    import shutil
    free = shutil.disk_usage(RAW).free
    if free < MIN_FREE_BYTES:                       # disk-full protection (a full disk corrupted nothing, but stopped the runs)
        raise SystemExit(f'DISK_SPACE_LOW: {free / 2**30:.1f} GB free < {MIN_FREE_BYTES / 2**30:.0f} GB; stopping before {tag}')
    stack = stack or load_canonical()
    kw = dict(mesh_budget=MeshBudget(max_local_points=local_points)) if local_points else {}
    setup = MosSetup(gate=NetBinding('marker', '9002/0'), body=NetBinding('marker', '9003/0'), mesh_size_um=h, width_segments='contacts',
                     backend=backend, corner=corner, temperature_c=temperature_c, beol_temperature_model=beol, **kw)
    cpu = CpuSampler()
    x = MosOnResistanceExtraction(gds, stack, setup, workdir=RAW / 'verify' / tag)
    t = time.time(); prep = x.prepare(); t_prep = time.time() - t
    out = dict(tag=tag, gds=str(gds), gds_sha256=sha256(gds), backend=backend, h_um=h, corner=corner, temperature_c=temperature_c, beol=beol,
               prepare_status=prep['status'], prepare_s=t_prep, points=[], fixed_voltage=[])
    if prep['status'] != 'PREPARED':
        out.update(diagnostics=prep['diagnostics'], cost=cpu.stop()); return out
    out['mesh'] = dict(triangles=prep['numerics']['triangles'], segments=len(x.problem.fingers))
    struct, _cand, desc = struct                       # (source structure, candidate, EM description)
    for i_t in currents_a:
        t = time.time()
        c = x.solve_fixed_current(i_t, vgs, vbs, keep_fields=True, timeout_s=TIMEOUT_S)
        pm = point_metrics(c, i_t)
        pm['I_target_a'] = i_t; pm['solve_s'] = time.time() - t
        if c.get('status') == 'OK':
            fs = c['_field']
            pm['em'] = em_scope.evaluate(fs, struct, desc, stack, net_current_a=i_t)
            pm['segment_id_a'] = [f['id_a'] for f in c['fingers'] if f.get('kind') == 'psp']
            pm['regions'] = {}
            for n, (lay, b) in fixed_regions(struct).items():
                ra = fs.region_average(lay, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
                pm['regions'][n] = dict(mean_K_a_per_um=ra.get('mean_of_magnitude_K_a_per_um'), metal_area_um2=ra.get('metal_area_um2'))
            pm['raw_max_K_a_per_um'] = {k: dict(value=v['K_a_per_um'], flags=v['flags']) for k, v in fs.raw_maxima().items()}
            del c['_field']
        out['points'].append(pm)
    for v in fixed_vds:
        p = x.solve(v, vgs, vbs, timeout_s=TIMEOUT_S)
        i_d = (p.get('external') or {}).get('currents_into_network_a', {}).get('D')
        pm = point_metrics(p, i_d or 1.0)
        pm['VDS_fixed_v'] = v
        out['fixed_voltage'].append(pm)
    out['cost'] = cpu.stop()
    out['disk_free_gb_before'] = free / 2 ** 30
    ok = out['prepare_status'] == 'PREPARED' and all(p.get('status') == 'OK' for p in out['points'] + out['fixed_voltage'])
    if ok and not KEEP_SCRATCH:                      # regenerable solver scratch (netlists, raw files); results are in `out`
        shutil.rmtree(RAW / 'verify' / tag, ignore_errors=True)
        out['scratch'] = 'deleted after a successful run (regenerable)'
    return out


def rel(a, b):
    return abs(a - b) / abs(b) if b else (0.0 if a == b else None)


def compare_points(a, b, net_current):
    """a vs reference b: R, segment currents, layer power, required Metal3 cuts, regions."""
    out = dict(R=rel(a['R_DS_on_ohm'], b['R_DS_on_ohm']), V_DS=rel(a['V_DS_v'], b['V_DS_v']))
    sa, sb = np.array(a.get('segment_id_a', [])), np.array(b.get('segment_id_a', []))
    if len(sa) == len(sb) and len(sa):
        out['segment_current_max_abs_over_mean'] = float(np.max(np.abs(sa - sb)) / abs(sb.mean()))
    out['layer_power'] = {k: rel(a['P_metal_by_layer_w'][k], v) for k, v in b['P_metal_by_layer_w'].items()}
    out['via_power'] = rel(a['P_vias_w'], b['P_vias_w'])
    ca = {r['id']: r for r in a['em']['metal3_sections']}; cb = {r['id']: r for r in b['em']['metal3_sections']}
    common = [k for k in cb if k in ca and ca[k].get('I_a') is not None and cb[k].get('I_a') is not None]
    out['metal3_cuts_max_abs_over_net_current'] = max((abs(ca[k]['I_a'] - cb[k]['I_a']) / net_current for k in common), default=None)
    out['metal3_cuts_compared'] = len(common)
    out['em_max_utilisation'] = rel(a['em']['max_utilisation'], b['em']['max_utilisation'])
    ra, rb = a.get('regions', {}), b.get('regions', {})
    out['regions'] = {k: rel(ra[k]['mean_K_a_per_um'], rb[k]['mean_K_a_per_um']) for k in rb if k in ra and rb[k]['mean_K_a_per_um']}
    return out


def _active_area(bench):
    g = json.loads((BENCH / 'generation.json').read_text())[bench]['layout']
    return dict(nmos_active_um2=g['nmos_active_area_um2'], tap_active_um2=g['tap_active_area_um2'], bbox=g['bbox'])


def step_gds(bench):
    s = G.recognise(BENCH / f'{bench}.gds')
    rows = {}
    for prob, f in finalists(bench).items():
        path, cand, inv, rec = materialise(bench, prob, f['vec'], f['stage'], s)
        rows[prob] = dict(gds=str(path.relative_to(ROOT)), gds_sha256=rec['gds_sha256'], geometry_hash=cand.geometry_hash,
                          design=cand.design.to_json(), area_by_net_um2=cand.area_by_net, area_error_by_net_um2=cand.area_error_by_net,
                          area_tol_um2=cand.area_tol_um2, invariants=inv, score=f['score'], classification=f['classification'],
                          header_steps=cand.header_steps, extension_boxes=cand.ext_boxes, metal3_area_source_um2=s.metal3_area_by_net,
                          via2_count=s.n_via2, active_area_um2=_active_area(bench),
                          note='active area, footprint, vias and every non-Metal3 layer identical to the source (invariants XOR)')
    layouts(bench)
    return save(f'finalists_{bench}.json', dict(benchmark=bench, source_sha256=s.gds_sha256, finalists=rows, aliases=ALIASES.get(bench, {}),
                                                source_sha256_after=sha256(BENCH / f'{bench}.gds')))


def step_drc(bench):
    sys.path.insert(0, str(ROOT / 'tools/sa003'))
    from drc_lvs import run_drc, run_lvs
    import klayout.db as kdb
    out = (load(f'drc_lvs_{bench}.json') or {}).get('results', {})             # resumable (keyed by tag and file hash)
    for tag, gds, _, _ in layouts(bench):
        if tag in out and out[tag].get('gds_sha256') == sha256(gds):
            continue
        ly = kdb.Layout(); ly.read(str(gds)); cell = ly.top_cell().name
        cdl = BENCH / f'{cell}.cdl'                       # generated files keep the source top cell (and its CDL)
        wd = (RAW / 'drc' / f'{bench}_{tag}').resolve()
        t0 = time.time(); d = run_drc(Path(gds).resolve(), cell, wd / 'drc'); t1 = time.time()
        l = run_lvs(Path(gds).resolve(), cdl.resolve(), cell, wd / 'lvs'); t2 = time.time()
        out[tag] = dict(gds=str(Path(gds).relative_to(ROOT)), gds_sha256=sha256(gds), cell=cell, cdl=cdl.name, device_and_routing_violations=d['device_and_routing_violations'],
                        clean_device_and_routing=d['clean_device_and_routing'], chip_level_density_fill_violations=d['chip_level_density_fill_violations'],
                        rules_checked={k: d[k]['rules_checked'] for k in ('main', 'density', 'antenna')}, lvs_match=l['match'],
                        wall_s=dict(drc=t1 - t0, lvs=t2 - t1))
        print(bench, tag, 'DRC clean' if d['clean_device_and_routing'] else d['device_and_routing_violations'], 'LVS', l['match'], flush=True)
    return save(f'drc_lvs_{bench}.json', dict(benchmark=bench, results=out, decks='pinned IHP decks via tools/sa003/drc_lvs.py (flat)',
                                              scope='device/routing DRC + LVS; chip-level density/fill reported separately (isolated test cell)'))


def step_coupled(bench, tags=('uniform', 'taper_SA005', 'R1', 'R2', 'Elow2')):
    i_ref, i_low = currents(bench)
    out = (load(f'verify_coupled_{bench}.json') or {}).get('results', {})      # resumable: completed layouts are kept
    for tag, gds, st, _ in layouts(bench):
        if tag not in tags or (tag in out and all(out[tag].get('comparison') or [None])):
            continue
        a = run_point(gds, st, backend='partitioned', currents_a=(i_ref, i_low), tag=f'{bench}_{tag}_part')
        b = run_point(gds, st, backend='sparse', currents_a=(i_ref, i_low), tag=f'{bench}_{tag}_sparse')
        cmp_ = [compare_points(pa, pb, pa['I_target_a']) if pa.get('status') == 'OK' and pb.get('status') == 'OK' else None
                for pa, pb in zip(a['points'], b['points'])]
        out[tag] = dict(partitioned=a, sparse=b, comparison=cmp_)
        print(bench, tag, 'coupled', [c and round(c['R'], 12) for c in cmp_], flush=True)
        save(f'verify_coupled_{bench}.json', dict(benchmark=bench, h_um=0.15, results=out))
    return out


def step_mesh(bench, hs=(0.15, 0.1, 0.075), tags=None):
    i_ref, i_low = currents(bench)
    prev = load(f'verify_mesh_{bench}.json') or dict(benchmark=bench, levels_um=list(hs), results={})
    out = prev['results']
    for tag, gds, st, _ in layouts(bench):
        if tags and tag not in tags:
            continue
        for h in hs:
            key = f'{tag}@{h}'
            if key in out and out[key].get('prepare_status') == 'PREPARED':
                continue
            out[key] = run_point(gds, st, h=h, currents_a=(i_ref, i_low), tag=f'{bench}_{tag}_h{h}', local_points=4000000 if h < 0.1 else 0)
            print(bench, key, out[key]['prepare_status'], [p.get('R_DS_on_ohm') for p in out[key]['points']], round(out[key]['cost']['wall_s']),
                  flush=True)
            save(f'verify_mesh_{bench}.json', dict(benchmark=bench, levels_um=list(hs), results=out))
    return out


def step_bias(bench, tags=None):
    i_ref, _ = currents(bench)
    out = (load(f'verify_bias_{bench}.json') or {}).get('results', {})         # resumable
    for tag, gds, st, _ in layouts(bench):
        if (tags and tag not in tags) or tag in out:
            continue
        out[tag] = dict(vgs_1p0_fixed_current=run_point(gds, st, currents_a=(i_ref,), vgs=1.0, tag=f'{bench}_{tag}_vgs1'),
                        fixed_voltage_vds_0p1=run_point(gds, st, currents_a=(), fixed_vds=(0.1,), tag=f'{bench}_{tag}_fv'))
        print(bench, tag, 'bias', out[tag]['vgs_1p0_fixed_current']['points'][0].get('R_DS_on_ohm'),
              (out[tag]['fixed_voltage_vds_0p1']['fixed_voltage'] or [{}])[0].get('R_DS_on_ohm'), flush=True)
        save(f'verify_bias_{bench}.json', dict(benchmark=bench, independent_point='VGS = 1.0 V at I_ref (not used in any search)',
                                               secondary='fixed VDS = 0.1 V, VGS = 1.2 V', results=out))
    return out


def scenarios():
    from klayout_power_switch_extractor.profiles.canonical import load_canonical, SG13G2_PROFILE
    prof = json.loads(open(SG13G2_PROFILE).read())
    base = load_canonical()

    def with_(stack, *, layer=None, rs=None, cut=None, r_cut=None):
        conds = dict(stack.conductors); cuts = dict(stack.cuts)
        if layer:
            conds[layer] = replace(conds[layer], sheet_resistance_ohm_sq=rs)
        if cut:
            cuts[cut] = replace(cuts[cut], resistance_ohm=r_cut)
        return replace(stack, conductors=conds, cuts=cuts, value_set=f'{stack.value_set}+perturbed')
    out = [('nominal', dict())]
    for cut in ('Via1', 'Via2'):
        rc = prof['cuts'][cut]['resistance_per_cut']
        for b_ in ('min', 'max'):
            if rc.get(b_) is not None:
                out.append((f'{cut}_R_{b_}', dict(stack=with_(base, cut=cut, r_cut=float(rc[b_])))))
    sr = prof['conductors']['Metal3']['sheet_resistance']
    for b_ in ('min', 'max'):
        out.append((f'Metal3_Rs_{b_}', dict(stack=with_(base, layer='Metal3', rs=float(sr[b_])))))
    for corner in ('mos_ss', 'mos_ff', 'mos_sf', 'mos_fs'):
        out.append((f'corner_{corner}', dict(corner=corner)))
    out.append(('T125C_BEOL_reference', dict(temperature_c=125.0)))
    out.append(('T125C_BEOL_tc1', dict(temperature_c=125.0, beol='tc1')))
    return out


def step_sens(bench, tags=('uniform', 'taper_SA005', 'R2', 'Elow2')):
    i_ref, i_low = currents(bench)
    prev = load(f'verify_sensitivity_{bench}.json') or dict(benchmark=bench, results={})
    out = prev['results']
    for tag, gds, st, _ in layouts(bench):
        if tag not in tags:
            continue
        for lab, kw in scenarios():
            key = f'{tag}:{lab}'
            if key in out:
                continue
            r = run_point(gds, st, currents_a=(i_ref, i_low), tag=f'{bench}_{tag}_{lab}', **kw)
            out[key] = dict(prepare_status=r['prepare_status'], points=[{k: p.get(k) for k in ('status', 'I_target_a', 'R_DS_on_ohm', 'V_DS_v',
                                                                                              'P_DS_w', 'P_metal_by_layer_w', 'P_vias_w', 'P_devices_w',
                                                                                              'reachability')}
                                                                        | dict(em_status=(p.get('em') or {}).get('status'),
                                                                               em_max=(p.get('em') or {}).get('max_utilisation'),
                                                                               em_by_layer=(p.get('em') or {}).get('max_utilisation_by_layer'))
                                                                        for p in r['points']], cost=r['cost'])
            print(bench, key, [p.get('R_DS_on_ohm') for p in r['points']], flush=True)
            save(f'verify_sensitivity_{bench}.json', dict(benchmark=bench, results=out,
                                                          notes=['one-at-a-time specification bounds and correlated PDK corners: scenarios, '
                                                                 'not statistics or yield', 'no PSP or contact-resistance refit']))
    return out


def step_transfer(bench='PS_NG1000', src='PS_NG200'):
    """Transfer the normalised NG200 shape rule (pad-relative station heights as fractions of
    the mean header height; group extensions as fractions of e_max) to NG1000, recompute the
    actual geometry, area, rules and fields."""
    s = G.recognise(BENCH / f'{bench}.gds'); s0 = G.recognise(BENCH / f'{src}.gds')
    i_ref, i_low = currents(bench)
    fin = finalists(src)
    out = dict(benchmark=bench, rule_source=src, results={}, cutset={})
    rows = [('uniform', BENCH / f'{bench}.gds', s, None)]
    for prob in ('R2', 'Elow2'):
        if prob not in fin:
            continue
        v = fin[prob]['vec']
        m0 = s0.header_area_by_net['S'] / s0.wa; m1 = s.header_area_by_net['S'] / s.wa
        hv = [x * m1 / m0 for x in v[:4]]
        ev = [x * G.e_max(s) / G.e_max(s0) for x in v[4:]]
        vec = hv + ev
        path, cand, inv, rec = materialise(bench, f'transfer_{src}_{prob}', vec, 2, s)
        out['results'][f'transfer_{prob}'] = dict(vec=vec, source_vec=v, invariants_ok=inv['ok'], failed=[k for k, c in inv['checks'].items() if not c['ok']],
                                                  area_error_by_net_um2=cand.area_error_by_net, gds=str(path.relative_to(ROOT)), gds_sha256=rec['gds_sha256'])
        rows.append((f'transfer_{prob}', path, provenance.load(path), None))
    rows[0] = ('uniform', BENCH / f'{bench}.gds', provenance.load(BENCH / f'{bench}.gds'), None)
    done = (load(f'transfer_{bench}.json') or {}).get('results', {})           # resumable: completed runs are kept
    for tag, gds, st, _ in rows:
        prev = (done.get(tag) or {}).get('run')
        if prev and prev.get('prepare_status') == 'PREPARED' and prev.get('gds_sha256') == sha256(gds):
            out['results'].setdefault(tag, {}).update(run=prev); continue
        r = run_point(gds, st, currents_a=(i_ref, i_low), tag=f'{bench}_{tag}')
        out['results'].setdefault(tag, {}).update(run=r)
        print(bench, tag, r['prepare_status'], [p.get('R_DS_on_ohm') for p in r['points']], round(r['cost']['wall_s']), flush=True)
        save(f'transfer_{bench}.json', out)
    fam2 = G.Family(stations=4, groups=GROUPS)
    out['cutset'] = {lab: em_scope.cutset_bound(s, fam2, i) for lab, i in (('I_ref', i_ref), ('I_low', i_low))}
    return save(f'transfer_{bench}.json', out)


if __name__ == '__main__':
    bench = sys.argv[1]
    for st in sys.argv[2].split(','):
        dict(gds=step_gds, drc=step_drc, coupled=step_coupled, mesh=step_mesh, bias=step_bias, sens=step_sens,
             transfer=lambda b: step_transfer(b))[st](bench)
