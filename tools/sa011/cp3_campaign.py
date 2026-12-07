"""SA-011 Checkpoint 3 targeted scientific closeout (decision s.6), method M only, under the CP3 ledger (s.7).

Usage: python tools/sa011/cp3_campaign.py
Writes docs/SA-011/checkpoint3/closeout.json and charges docs/SA-011/checkpoint3/ledger.json BEFORE every expensive
action (failed and aborted attempts stay charged). Original GDS files are only read; SHA-256 checked before and after.

  C1  Fixed-footprint common-mesh refinement, at most 3 levels (h = 0.104 / 0.052 / 0.026 um), on the GF180 asymmetric
      three-cut fixture (the 9 CP2 candidates) and the re-entrant GF180 L-path (the 4 CP2 candidates). The h = 0.104
      results are REUSED from the CP2 records (not re-solved). Richardson extrapolation where the sequence is monotone.
  C2  Comparison with the independent FVM references (CP2 / SA-009, cited); target |rel| <= 0.5 %.
  C3  Footprint sensitivity: three terminal sizes x two mesh levels, two-candidate models, separating the contact-size
      effect (same h, different size) from the mesh effect (same size, different h).
  C4  Unknown thickness / unsupported capability on the imported synthetic profile: passive R and K reported, J
      NOT_AVAILABLE where the thickness is missing; capability report.
  C5  Fail-closed technology selection; a wrong profile with compatible layer IDs is NOT always detectable (demonstration).
"""
import hashlib
import json
import math
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402

from klayout_power_switch_extractor.explorer import engine as en  # noqa: E402
from klayout_power_switch_extractor.explorer import layout_discovery as ld  # noqa: E402
from klayout_power_switch_extractor.explorer import service as sv  # noqa: E402
from klayout_power_switch_extractor.explorer.assembly import LayoutScope, OperatorCache, build_model  # noqa: E402
from klayout_power_switch_extractor.explorer.contract import Candidate  # noqa: E402
from klayout_power_switch_extractor.explorer.ledger import BudgetExceeded, cp3_ledger  # noqa: E402
from klayout_power_switch_extractor.profiles.registry import make_stack  # noqa: E402
from klayout_power_switch_extractor.profiles.technology import capability_report, load_profile  # noqa: E402

OUT = ROOT / 'docs/SA-011/checkpoint3'; OUT.mkdir(parents=True, exist_ok=True)
CP2 = ROOT / 'docs/SA-011/checkpoint2'
DER = ROOT / 'validation/sa011'
LEDGER = cp3_ledger(OUT / 'ledger.json')
CACHE = OperatorCache(DER / 'cache')
GF = load_profile(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json', 'nominal', builtin=True)
SG = make_stack('sg13g2:target')
SYN_JSON = ROOT / 'Examples/sa009/synthetic_two_metal_profile.json'
SYN = load_profile(json.loads(SYN_JSON.read_text(encoding='utf8')))
FIX = dict(three=ROOT / 'Examples/sa009/gf180/asymmetric_three_cuts.gds',
           lpath=ROOT / 'Examples/sa009/gf180/l_path_metaltop.gds',
           bus_sg13g2=ROOT / 'Examples/sa011/sg13g2/explorer_bus.gds',
           bus_synthetic=ROOT / 'Examples/sa011/synthetic/explorer_bus.gds')
LEVELS = (0.104, 0.052, 0.026)
TARGET = 5e-3


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


HASH0 = {k: sha(p) for k, p in FIX.items()}


def rel(p):
    return str(Path(p).relative_to(ROOT)).replace('\\', '/')


def lay_of(stack, cname):
    return tuple(int(x) for x in stack.conductors[cname].gds.split('/'))


def sq(stack, cname, cx, cy, s, origin='USER'):
    h = s / 2
    fp = tuple((round(x, 9), round(y, 9)) for x, y in ((cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)))
    return Candidate(layer=lay_of(stack, cname), footprint=fp, origin=origin)


def jdefault(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    return str(o)


def get_model(scope, cands, h, fixture):
    m, ident = CACHE.get(scope, cands, h)
    if m is not None:
        LEDGER.event('CACHE_HIT', fixture=fixture, identity=ident[:16], note=f'h={h}; verified identity; no assembly charged')
        return m, True
    est = sv.preflight(scope, cands, dict(sv.default_config(), mesh_um=h, evaluation=dict(mode='exhaustive', reference=None,
                                                                                            subset=None)), [])
    LEDGER.preflight(est['estimate']['memory_bytes'], f'{fixture} h={h}')
    m = build_model(scope, cands, h, ledger=LEDGER, fixture=fixture)
    CACHE.put(m)
    return m, False


def richardson(levels):
    """levels: [(h, R)] with h halving. Observed order from three levels; UNRESOLVED if not monotone/convergent."""
    if len(levels) < 3:
        return dict(status='UNRESOLVED', reason='fewer than three levels')
    (h1, r1), (h2, r2), (h3, r3) = levels[-3:]
    d1, d2 = r1 - r2, r2 - r3
    if d1 == 0 or d2 == 0 or d1 * d2 <= 0 or abs(d2) >= abs(d1):
        return dict(status='UNRESOLVED', reason='non-monotone or non-contracting sequence', differences=[d1, d2])
    p = math.log(abs(d1 / d2)) / math.log(h1 / h2)
    rinf = r3 + d2 / ((h2 / h3) ** p - 1)
    return dict(status='EXTRAPOLATED', observed_order=p, R_extrapolated=rinf, differences=[d1, d2],
                note='empirical Richardson estimate from three fixed-footprint levels; not a proven error bound')


def cp2_records(stage_json, fixture_key):
    d = json.loads((CP2 / stage_json).read_text(encoding='utf8'))
    rec = d if fixture_key is None else d[fixture_key]
    return rec, {(r['a'], r['b']): r for r in rec['levels']['0.104']['methods']['methods']['M']}


# ================================================================================================ C1 + C2
def refinement(fx, path, cands, names, pairs, cp2_m, fvm_ref):
    sc = LayoutScope(path, GF, 'TOP')
    ids = {c.stable_id: n for c, n in zip(cands, names)}
    sid = {n: c.stable_id for c, n in zip(cands, names)}
    out = dict(fixture=rel(path), candidates={n: dict(layer=c.layer, footprint=c.footprint, origin=c.origin) for c, n in zip(cands, names)},
               pairs=[list(p) for p in pairs], levels={}, fvm=fvm_ref)
    run = LEDGER.start(f'{fx}_refinement')
    status = 'OK'
    try:
        for h in LEVELS:
            run.check_time()
            lv = dict(h_um=h, results={})
            if h == 0.104:
                lv['source'] = 'REUSED from CP2 method-M records (h = 0.104 um, same candidate set); not re-solved'
                for a, b in pairs:
                    r = cp2_m.get((sid[a], sid[b])) or cp2_m.get((sid[b], sid[a]))
                    lv['results'][f'{a}-{b}'] = dict(status=r['status'], R=r['R'], residual=r.get('residual'), reused=True)
            else:
                t0 = time.perf_counter()
                m, hit = get_model(sc, cands, h, fx)
                lv['model'] = dict(m.summary(), cache_hit=hit, wall_s=time.perf_counter() - t0)
                labels_ = en.components(m.system.matrix)
                for a, b in pairs:
                    A, B = m.candidate(sid[a]), m.candidate(sid[b])
                    cls, _st, why = en.classify(m, A, B, labels_)
                    if cls != 'VALID_DISTINCT':
                        lv['results'][f'{a}-{b}'] = dict(status=cls, reason=why, R=None)
                        continue
                    try:
                        r = en.direct_pair(m, A, B, LEDGER, fx)
                    except ArithmeticError as e:        # solver acceptance check failed: FAILED, tolerance NOT relaxed
                        lv['results'][f'{a}-{b}'] = dict(status='FAILED', R=None, reason=f'{type(e).__name__}: {e}',
                                                         note='charged to the ledger; the factorisation residual '
                                                              'tolerance (1e-10) was not relaxed')
                        continue
                    lv['results'][f'{a}-{b}'] = dict(status=r['status'], R=r['R'], residual=r.get('residual'),
                                                     n_free=r.get('n_free'), time_s=r['time_s'])
                    run.check_time()
            out['levels'][str(h)] = lv
    except BudgetExceeded as e:
        status = f'ABORTED: {e}'
        out['aborted'] = str(e)
    finally:
        LEDGER.finish(run, status=status if not any(v.get('status') == 'FAILED' for lv in out['levels'].values()
                                                    for v in lv['results'].values()) else 'OK_WITH_FAILED_PAIRS')
    seqs = {}
    for a, b in pairs:
        k = f'{a}-{b}'
        lv = [(float(h), out['levels'][h]['results'][k]['R']) for h in out['levels']
              if out['levels'][h]['results'].get(k, {}).get('R') is not None]
        rr = richardson(lv)
        seqs[k] = dict(levels=lv, richardson=rr)
        if k == 'A-B' and fvm_ref:
            ref = fvm_ref['richardson_R']
            seqs[k]['vs_fvm'] = dict(
                fvm_richardson_R=ref,
                per_level_rel={str(h): (r - ref) / ref for h, r in lv},
                finest_rel=(lv[-1][1] - ref) / ref,
                extrapolated_rel=(rr['R_extrapolated'] - ref) / ref if rr['status'] == 'EXTRAPOLATED' else None,
                target_abs_rel=TARGET,
                finest_within_target=abs(lv[-1][1] - ref) / ref <= TARGET,
                extrapolated_within_target=(abs(rr['R_extrapolated'] - ref) / ref <= TARGET) if rr['status'] == 'EXTRAPOLATED' else None,
                note='FVM is an independent finite-volume discretisation of the same idealised terminals (cited reference); '
                     'agreement is a numerical consistency check, not silicon validation')
    out['sequences'] = seqs
    return out


# ================================================================================================ C3
def footprint_sensitivity():
    fx = 'gf180_three_cut_footprint'
    sc = LayoutScope(FIX['three'], GF, 'TOP')
    sizes = (0.26, 0.39, 0.52)
    levels = (0.052, 0.026)
    out = dict(fixture=rel(FIX['three']), terminals='squares centred on the CP2 marker centres: Metal5 (0.26, 0.26), '
               'MetalTop (12.22, 0.26); side 0.52 = the CP2 marker footprint', sizes_um=sizes, levels_um=levels, R={})
    run = LEDGER.start(fx)
    status = 'OK'
    try:
        for s in sizes:
            a = sq(GF, 'Metal5', 0.26, 0.26, s)
            b = sq(GF, 'MetalTop', 12.22, 0.26, s)
            for h in levels:
                run.check_time()
                m, hit = get_model(sc, [a, b], h, f'{fx}_s{s}')
                r = en.direct_pair(m, m.candidate(a.stable_id), m.candidate(b.stable_id), LEDGER, fx)
                out['R'][f'{s}|{h}'] = dict(size_um=s, h_um=h, status=r['status'], R=r['R'], residual=r.get('residual'),
                                           nodes=m.summary()['nodes'], cache_hit=hit)
    except BudgetExceeded as e:
        status = f'ABORTED: {e}'
        out['aborted'] = str(e)
    LEDGER.finish(run, status=status)
    R = {k: v['R'] for k, v in out['R'].items() if v.get('R') is not None}
    ana = dict(contact_size_effect={}, mesh_effect={})
    for h in levels:
        vals = [R.get(f'{s}|{h}') for s in sizes]
        if None not in vals:
            ana['contact_size_effect'][str(h)] = dict(R=vals, rel_change_0p26_to_0p52=(vals[2] - vals[0]) / vals[2],
                                                      rel_change_0p39_to_0p52=(vals[2] - vals[1]) / vals[2])
    for s in sizes:
        a_, b_ = R.get(f'{s}|{levels[0]}'), R.get(f'{s}|{levels[1]}')
        if a_ is not None and b_ is not None:
            ana['mesh_effect'][str(s)] = dict(R=[a_, b_], rel_change_h0052_to_h0026=(a_ - b_) / b_)
    ce = [abs(v['rel_change_0p26_to_0p52']) for v in ana['contact_size_effect'].values()]
    me = [abs(v['rel_change_h0052_to_h0026']) for v in ana['mesh_effect'].values()]
    ana['separation'] = dict(max_contact_size_effect=max(ce) if ce else None, max_mesh_effect=max(me) if me else None,
                             note='contact-size effect = same h, different footprint (a property of the idealised '
                                  'equipotential terminal definition, NOT a discretisation error); mesh effect = same '
                                  'footprint, h halved (an empirical discretisation indicator, not a proven bound)')
    out['analysis'] = ana
    return out


# ================================================================================================ C4
def unknown_thickness(workdir):
    fx = 'synthetic_unknown_thickness'
    sc = LayoutScope(FIX['bus_synthetic'], SYN, 'TOP')
    cfg = sv.default_config()
    cfg.update(mesh_um=0.25, layers=['LowerMetal', 'UpperMetal'], roi_um=[-0.5, -0.5, 33.0, 9.5], pitch_um=4.0,
               min_separation_um=0.5, markers=[['9000/0', 'LowerMetal'], ['9001/0', 'UpperMetal']], labels=[])
    cfg['footprint']['side_um'] = 0.4
    cfg['current_ma'] = 1.0
    cap = capability_report(SYN)
    d = sv.discover(sc, cfg)
    cands = [c for c in d['_cands'] if c.origin == 'MANUAL']
    run = LEDGER.start(fx)
    out = dict(profile=rel(SYN_JSON), profile_id=SYN.profile_id, capability_report=cap,
               thickness_um={k: c.thickness_um for k, c in SYN.conductors.items()})
    try:
        rec, fs, pfs = sv.selected_pair(sc, cfg, cands, cands[0].stable_id, cands[1].stable_id, cache_dir=DER / 'cache',
                                        workdir=workdir, production=True, ledger=LEDGER, fixture=fx)
        mx = fs.raw_maxima()
        out.update(status=rec['status'], labels=rec['labels'], R_common_mesh=rec['common_mesh'].get('R_ohm'),
                   production=dict((k, v) for k, v in rec['production'].items() if k != 'derived_copy'),
                   fields=rec['fields'],
                   raw_maxima={g: dict(K_a_per_um=v.get('K_a_per_um'), J_a_per_um2=v.get('J_a_per_um2'))
                               for g, v in mx.items()},
                   conclusion='Passive R and sheet current density K are reported; volume current density J is '
                              'NOT_AVAILABLE on conductors without a thickness in the imported profile (never estimated)')
        LEDGER.finish(run)
    except BudgetExceeded as e:
        out['aborted'] = str(e)
        LEDGER.finish(run, status=f'ABORTED: {e}')
    return out


# ================================================================================================ C5
def fail_closed():
    sc = LayoutScope(FIX['bus_sg13g2'], SG, 'TOP')
    cfg = sv.default_config()
    cfg.update(mesh_um=0.25, layers=['Metal2', 'Metal3'], pitch_um=4.0, markers=[['9000/0', 'Metal2'], ['9001/0', 'Metal3']])
    cases = []

    def case(name, fn):
        try:
            res = fn()
            cases.append(dict(case=name, outcome='REFUSED' if res else 'ACCEPTED', problems=res if isinstance(res, list) else None))
        except Exception as e:      # noqa: BLE001 (any refusal is recorded verbatim)
            cases.append(dict(case=name, outcome='REFUSED', exception=f'{type(e).__name__}: {str(e)[:200]}'))

    case('layer not a conductor of the selected profile', lambda: sv.validate_config(dict(cfg, layers=['Metal2', 'LowerMetal']), SG))
    case('marker conductor not in the profile', lambda: sv.validate_config(dict(cfg, markers=[['9000/0', 'MetalTop']]), SG))
    case('unknown profile selection', lambda: make_stack('sg13g2:does_not_exist'))
    case('unknown technology', lambda: make_stack('no_such_pdk:target'))
    case('raised resource limit', lambda: sv.validate_config(dict(cfg, limits=dict(mesh_nodes_max=3_000_000)), SG))
    case('settings file of another schema', lambda: sv.validate_config(dict(cfg, schema='peoc.other/1'), SG))
    bad = json.loads(SYN_JSON.read_text(encoding='utf8'))
    bad.pop('conductors', None)
    case('imported profile without conductors', lambda: load_profile(bad))
    case('valid configuration (control)', lambda: sv.validate_config(cfg, SG))
    # wrong profile with compatible layer IDs: geometry of the SG13G2 bus read with the GF180 profile
    demo = {}
    for pname, st, layers in (('SG13G2 target (correct)', SG, ['Metal2', 'Metal3']), ('GF180 (wrong, other layer IDs)', GF, ['Metal2', 'Metal3']),
                              ('SG13G2 max (wrong value set, same layer IDs)', make_stack('sg13g2:max'), ['Metal2', 'Metal3'])):
        s = LayoutScope(FIX['bus_sg13g2'], st, 'TOP')
        dd = sv.discover(s, dict(cfg, layers=layers, markers=[]))
        demo[pname] = dict(layer_ids={n: st.conductors[n].gds for n in layers},
                           sheet_resistance_ohm_sq={n: st.conductors[n].sheet_resistance_ohm_sq for n in layers},
                           accepted=dd['counts']['accepted'], rejected=dd['counts'].get('rejected_by_reason'),
                           candidate_ids=sorted(c['stable_id'] for c in dd['candidates']),
                           profile_digest=st.provenance.get('profile_digest'))
    ids_sg = set(demo['SG13G2 target (correct)']['layer_ids'].values())
    ids_gf = set(demo['GF180 (wrong, other layer IDs)']['layer_ids'].values())
    same = demo['SG13G2 target (correct)']['candidate_ids'] == demo['SG13G2 max (wrong value set, same layer IDs)']['candidate_ids']
    compat_note = ('SG13G2 "max" value set vs "target": identical layer IDs, identical discovered candidates '
                   f'({"same" if same else "DIFFERENT"} stable IDs), different sheet resistances. Nothing in the layout reveals '
                   'the wrong selection: a wrong profile or value set with compatible layer IDs is NOT detectable; the profile '
                   'id, value set and digest are recorded in every result and export for review.')
    note = ('The GF180 profile maps Metal2/Metal3 to the SAME GDS layer IDs as SG13G2: discovery accepts candidates and '
            'the solve would silently use the wrong sheet resistances and via resistances. Such a wrong profile is NOT '
            'detectable from the layout alone; the user must select the profile, and the profile id and digest are '
            'recorded in every result for review.') if ids_sg & ids_gf else (
            'The GF180 layer IDs differ from SG13G2 for these conductors, so no candidates are found (fail-closed by '
            'accident of numbering). With compatible layer IDs a wrong profile is NOT detectable from the layout alone.')
    return dict(cases=cases, wrong_profile_demo=dict(profiles=demo, shared_layer_ids_sg13g2_gf180=sorted(ids_sg & ids_gf),
                                                     note_gf180=note, compatible_ids_undetectable=same, note_compatible=compat_note),
                all_invalid_refused=all(c['outcome'] == 'REFUSED' for c in cases if 'control' not in c['case']),
                control_accepted=[c for c in cases if 'control' in c['case']][0]['outcome'] == 'ACCEPTED')


# ================================================================================================ main
def main():
    res = dict(schema='peoc.sa011.cp3_closeout/1', directive='docs/directives/SA-011_checkpoint2_acceptance_and_checkpoint3.md',
               method='M (direct pair solve on the common mesh) only', labels=['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL'],
               contact_interface='NOT_MODELLED', gds_sha256_before=HASH0)
    t0 = time.perf_counter()
    # three-cut: CP2 s1 candidates
    s1, m1 = cp2_records('s1.json', None)
    sc = LayoutScope(FIX['three'], GF, 'TOP')
    (a, b), _ = ld.marker_candidates(sc, [('9000/0', 'Metal5'), ('9001/0', 'MetalTop')])
    cands = [a, b] + [sq(GF, 'Metal5', x, 0.26, 0.26) for x in (2.6, 3.9, 6.5, 7.8)] + [sq(GF, 'MetalTop', x, 0.26, 0.26) for x in (3.9, 6.5, 9.1)]
    names = ['A', 'B', 'm5_2.6', 'm5_3.9', 'm5_6.5', 'm5_7.8', 'top_3.9', 'top_6.5', 'top_9.1']
    assert {c.stable_id for c in cands} == set(s1['candidates_short']), 'three-cut candidate identities differ from CP2'
    jobs = []
    jobs.append(('C1_three_cut', lambda: refinement(
        'gf180_asymmetric_three_cuts', FIX['three'], cands, names,
        [('A', 'B'), ('A', 'top_9.1'), ('m5_2.6', 'B'), ('m5_3.9', 'top_6.5'), ('m5_6.5', 'top_3.9')], m1, s1['fvm'])))
    s2, m2 = cp2_records('s2.json', 'gf180_l_path_metaltop')
    scl = LayoutScope(FIX['lpath'], GF, 'TOP')
    (la, lb), _ = ld.marker_candidates(scl, [('9000/0', 'MetalTop'), ('9001/0', 'MetalTop')])
    lc = [la, lb, sq(GF, 'MetalTop', 2.6, 0.39, 0.26), sq(GF, 'MetalTop', 4.68, 2.6, 0.26)]
    assert {c.stable_id for c in lc} == set(s2['candidates_short']), 'L-path candidate identities differ from CP2'
    jobs.append(('C1_l_path', lambda: refinement(
        'gf180_l_path_metaltop', FIX['lpath'], lc, ['A', 'B', 'x1', 'x2'],
        [('A', 'B'), ('A', 'x1'), ('A', 'x2'), ('B', 'x1'), ('B', 'x2'), ('x1', 'x2')], m2, s2['fvm'])))
    jobs.append(('C3_footprint_sensitivity', footprint_sensitivity))
    jobs.append(('C4_unknown_thickness', lambda: unknown_thickness(DER / 'cp3_closeout')))
    jobs.append(('C5_fail_closed', fail_closed))
    only = sys.argv[1:]
    prev = OUT / 'closeout.json'
    if only and prev.is_file():                     # re-run selected stages; keep the other stage records
        old = json.loads(prev.read_text(encoding='utf8'))
        for k, v in old.items():
            if k.startswith('C') and k not in only:
                res[k] = v
        res['history'] = old.get('history', []) + [dict(rerun=only, previous={k: (old.get(k) or {}).get('status') or 'recorded'
                                                                              for k in only})]
    for name, fn in jobs:
        if only and name not in only:
            continue
        print('==', name, flush=True)
        try:
            res[name] = fn()
        except Exception as e:      # noqa: BLE001 (recorded, not hidden)
            res[name] = dict(status='FAILED', error=f'{type(e).__name__}: {e}', traceback=traceback.format_exc()[-2000:])
            print(res[name]['error'], flush=True)
        (OUT / 'closeout.json').write_text(json.dumps(res, indent=1, default=jdefault) + '\n', encoding='utf8', newline='\n')
    now = {k: sha(p) for k, p in FIX.items()}
    res['gds_sha256_after'] = now
    res['gds_unchanged'] = now == HASH0
    res['wall_s'] = time.perf_counter() - t0
    res['ledger_totals'] = LEDGER.data['totals']
    (OUT / 'closeout.json').write_text(json.dumps(res, indent=1, default=jdefault) + '\n', encoding='utf8', newline='\n')
    print('gds unchanged', res['gds_unchanged'], 'ledger', LEDGER.data['totals'])


if __name__ == '__main__':
    main()
