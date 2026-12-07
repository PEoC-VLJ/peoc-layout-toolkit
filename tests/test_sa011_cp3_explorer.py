"""SA-011 Checkpoint 3 (WP4): user-facing Resistance Explorer service, GUI logic and worker lifecycle.

Constructed project fixtures only (Examples/sa011, Examples/sa009/gf180); no ledger charges (routine tests, decision s.7).
The worker tests start real processes (plain CPython with the klayout module) through the same BackgroundExplorer class
the GUI uses."""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from klayout_power_switch_extractor.explorer import engine as en
from klayout_power_switch_extractor.explorer import layout_discovery as ld
from klayout_power_switch_extractor.explorer import service as sv
from klayout_power_switch_extractor.explorer.assembly import LayoutScope, build_model
from klayout_power_switch_extractor.explorer.ledger import BudgetExceeded, cp3_ledger
from klayout_power_switch_extractor.profiles.registry import make_stack
from klayout_power_switch_extractor.profiles.technology import load_profile
from klayout_power_switch_extractor.ui import explorer_logic as XL

ROOT = Path(__file__).resolve().parents[1]
GF = load_profile(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json', 'nominal', builtin=True)
SG = make_stack('sg13g2:target')
SYN = load_profile(json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8')))
BUS = ROOT / 'Examples/sa011/sg13g2/explorer_bus.gds'
BUS_SYN = ROOT / 'Examples/sa011/synthetic/explorer_bus.gds'
NMOS = ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds'
OVERLAP = ROOT / 'Examples/sa009/gf180/overlap_no_via.gds'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def bus_cfg(lo='Metal2', up='Metal3', label='30/25', h=0.25):
    c = sv.default_config()
    c.update(mesh_um=h, layers=[lo, up], roi_um=[-0.5, -0.5, 33.0, 9.5], pitch_um=4.0, min_separation_um=0.5,
             exclusions_um=[[16.0, -1.0, 18.0, 5.0]], access_um=dict(A=[[-0.5, -0.5, 4.0, 4.5]], B=[[22.0, 4.0, 27.0, 9.5]]),
             markers=[['9000/0', lo], ['9001/0', up]], labels=[[label, up, 0.5]])
    c['footprint']['side_um'] = 0.4
    return c


@pytest.fixture(scope='module')
def bus():
    h0 = sha(BUS)
    sc = LayoutScope(BUS, SG, 'TOP')
    cfg = bus_cfg()
    d = sv.discover(sc, cfg)
    yield sc, cfg, d
    assert sha(BUS) == h0                       # the source GDS is never written


# ------------------------------------------------------------------ configuration and parsing
def test_config_validation_refuses_bad_values_and_raised_limits():
    c = sv.default_config()
    assert sv.validate_config(c, SG) == []
    bad = dict(c, mesh_um=-1, pitch_um=float('nan'), layers=['NotALayer'], markers=[['9000', 'Metal3']],
               evaluation=dict(mode='map', reference=7, subset=None), limits=dict(mesh_nodes_max=10 ** 9, bogus=1))
    p = sv.validate_config(bad, SG)
    text = ' | '.join(p)
    for k in ('mesh_um', 'pitch_um', 'NotALayer', 'markers[0]', 'evaluation.reference', 'limits.mesh_nodes_max', 'limits.bogus'):
        assert k in text
    assert sv.validate_config(dict(c, limits=dict(mesh_nodes_max=1000)), SG) == []       # lowering is allowed
    # map mode before discovery: no reference can exist yet (CP3 GUI session: a loaded map-mode settings file must not block
    # Discover); the request itself is refused without a reference of the current candidate set
    assert sv.validate_config(dict(c, evaluation=dict(mode='map', reference=None, subset=None)), SG) == []
    with pytest.raises(ValueError, match='reference'):
        sv.requested_pairs({}, 'map', reference=None)
    assert sv.validate_config({'schema': 'other'}) and sv.validate_config(None)


def test_text_parsers_round_trip_and_refuse():
    names = list(SG.conductors)
    assert XL.parse_rects('3,4, 1,2; 0 0 1 1') == [[1, 2, 3, 4], [0, 0, 1, 1]]
    for bad in ('1,2,3', '1,1,1,5', 'a,b,c,d'):
        with pytest.raises(ValueError):
            XL.parse_rects(bad)
    m = XL.parse_markers('9000/0:Metal3; 9001/0 : Metal1', names)
    assert m == [['9000/0', 'Metal3'], ['9001/0', 'Metal1']] and XL.parse_markers(XL.format_markers(m), names) == m
    with pytest.raises(ValueError):
        XL.parse_markers('9000/0:Metal99', names)
    lb = XL.parse_labels('63/25:Metal3:0.5', names)
    assert XL.parse_labels(XL.format_markers(lb), names) == lb
    mn = XL.parse_manual('Metal3:10,5,0.5; Metal2: 1 2 0.25', names)
    assert XL.parse_manual(XL.format_manual(mn), names) == mn
    with pytest.raises(ValueError):
        XL.parse_manual('Metal3:1,2,-1', names)


def test_operator_digest_tracks_operator_inputs_only():
    c = bus_cfg()
    d0 = sv.operator_digest(c, 'sha', 'dg')
    assert sv.operator_digest(dict(c, evaluation=dict(mode='map', reference='x', subset=None), current_ma=5, tie_rel_tolerance=0.1),
                              'sha', 'dg') == d0
    for change in (dict(mesh_um=0.1), dict(footprint=dict(c['footprint'], side_um=0.8)), dict(layers=['Metal3']),
                   dict(markers=[]), dict(roi_um=None), dict(exclusions_um=[])):
        assert sv.operator_digest(dict(c, **change), 'sha', 'dg') != d0
    assert sv.operator_digest(c, 'sha2', 'dg') != d0 and sv.operator_digest(c, 'sha', 'dg2') != d0


def test_stale_reasons_fail_closed():
    fr = dict(layout_key=(0, 0, 'a.gds', 'TOP'), snapshot='s', file_sha256='f', profile_digest='p', operator_digest='o')
    assert XL.stale_reasons(fr, dict(fr)) == []
    assert XL.stale_reasons(None, fr)
    assert XL.stale_reasons(fr, dict(fr, snapshot=None))          # an unverifiable snapshot is stale
    assert len(XL.stale_reasons(fr, dict(fr, snapshot='t', profile_digest='q', operator_digest=None))) == 3


# ------------------------------------------------------------------ discovery and preflight
def test_discovery_records_identities_validity_and_unsearched(bus):
    sc, cfg, d = bus
    rows = d['candidates']
    assert len(rows) == len(d['_cands']) and len({r['stable_id'] for r in rows}) == len(rows)
    assert [r['short'] for r in rows] == [f'C{k + 1:02d}' for k in range(len(rows))]
    assert {'MANUAL', 'LABEL', 'GRID'} <= {r['origin'] for r in rows}
    assert all(r['contact_interface'] == 'NOT_MODELLED' and r['validity'] in ('VALID', 'INVALID', 'INACCESSIBLE') for r in rows)
    assert {'A', 'B'} <= {r['access_set'] for r in rows}
    assert d['counts']['rejected_by_reason'] and 'not evidence of absence' in d['unsearched']
    d2 = sv.discover(sc, cfg)                                    # stable identities, independent of the run
    assert [r['stable_id'] for r in d2['candidates']] == [r['stable_id'] for r in rows]
    assert json.loads(json.dumps(sv.candidates_table(d)))['schema'] == sv.CANDIDATES_SCHEMA


def test_preflight_shows_workload_and_refuses_beyond_limits(bus):
    sc, cfg, d = bus
    cands = d['_cands']
    by = {c.stable_id: c for c in cands}
    pairs = sv.requested_pairs(by, 'exhaustive')
    pf = sv.preflight(sc, cands, dict(cfg, evaluation=dict(mode='exhaustive', reference=None, subset=None)), pairs)
    assert pf['requested_pairs'] == len(pairs) and pf['estimate']['rows'] > 0 and pf['estimate']['memory_bytes'] > 0
    if len(cands) > 16:
        assert not pf['ok'] and any('select a subset' in r for r in pf['refusals'])
    sub = [c.stable_id for c in cands[:5]]
    pf2 = sv.preflight(sc, cands, dict(cfg, evaluation=dict(mode='exhaustive', reference=None, subset=sub)),
                       sv.requested_pairs(by, 'exhaustive', subset=sub))
    assert pf2['ok'] and pf2['requested_pairs'] == 10 and pf2['candidates_in_request'] == 5
    tiny = dict(cfg, limits=dict(mesh_nodes_max=10), evaluation=dict(mode='exhaustive', reference=None, subset=sub))
    pf3 = sv.preflight(sc, cands, tiny, sv.requested_pairs(by, 'exhaustive', subset=sub))
    assert not pf3['ok'] and any('mesh rows' in r for r in pf3['refusals'])
    with pytest.raises(ValueError):
        sv.requested_pairs(by, 'map', reference='nope')
    role = sv.requested_pairs(by, 'role')
    assert role and all(by[a].access_set == 'A' and by[b].access_set == 'B' for a, b in role)


# ------------------------------------------------------------------ evaluation semantics
def _sub_cfg(cfg, ids, mode='exhaustive', ref=None):
    return dict(cfg, evaluation=dict(mode=mode, reference=ref, subset=ids))


def test_evaluate_matches_direct_pair_and_never_ranks_refused(bus, tmp_path):
    sc, cfg, d = bus
    cands = d['_cands']
    ids = [c.stable_id for c in cands[:6]]
    res = sv.evaluate(sc, _sub_cfg(cfg, ids), cands, cache_dir=tmp_path / 'cache', records_path=tmp_path / 'r.jsonl')
    assert res['completion'] == 'COMPLETE' and res['labels'] == ['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL']
    assert res['coverage']['requested_pairs'] == 15 == len(res['records']) == len(sv.read_records(tmp_path / 'r.jsonl'))
    m = build_model(sc, cands, cfg['mesh_um'], budget=None)
    for r in res['records']:
        if r['status'] == 'OK':
            ref = en.direct_pair(m, m.candidate(r['a']), m.candidate(r['b']))
            assert abs(r['R'] - ref['R']) <= 1e-9 * ref['R']      # same candidates, same mesh (budget only bounds it)
            assert r['residual'] < 1e-8 and r['terminal_balance'] < 1e-8
    ranked = {(x['a'], x['b']) for g in res['rankings'] for x in g['ranked']}
    assert ranked == {(r['a'], r['b']) for r in res['records'] if r['status'] == 'OK'}
    assert res['coverage']['electrical_solves'] == sum(1 for r in res['records'] if r.get('method') == 'M')
    for g in res['rankings']:                                     # one comparability (layers, areas, access) per ranking
        assert all(json.loads(next(r['comparability'] for r in res['records'] if (r['a'], r['b']) == (x['a'], x['b']))) == g['comparability']
                   for x in g['ranked'])
    # cache reuse: second run, verified identity, no assembly
    res2 = sv.evaluate(sc, _sub_cfg(cfg, ids[:3]), cands, cache_dir=tmp_path / 'cache')
    assert res2['model']['cache_hit'] and res2['operator_identity'] == res['operator_identity']


def test_cancel_marks_cancelled_never_open_and_resume_does_not_resolve(bus, tmp_path):
    sc, cfg, d = bus
    cands = d['_cands']
    ids = [c.stable_id for c in cands[:6]]
    cancel = tmp_path / 'cancel'
    n = [0]

    def status(text):
        if text.startswith('pair '):
            n[0] += 1
            if n[0] == 4:                                   # requested while pair 4 runs: pair 4 completes
                cancel.write_text('x')
    part = sv.evaluate(sc, _sub_cfg(cfg, ids), cands, cache_dir=tmp_path / 'cache', cancel_path=cancel, status=status)
    assert part['completion'] == 'CANCELLED' and part['coverage']['cancelled'] == 15 - 4
    assert all(r['status'] == 'CANCELLED' and r['R'] is None for r in part['records'][4:])
    assert not any(r['status'].startswith('OPEN') for r in part['records'] if r['pair_class'] is None)
    assert part['coverage']['complete'] is False
    cancel.unlink()
    prev = {(r['a'], r['b']): r for r in part['records'] if r['status'] != 'CANCELLED'}
    full = sv.evaluate(sc, _sub_cfg(cfg, ids), cands, cache_dir=tmp_path / 'cache', previous=prev)
    assert full['completion'] == 'COMPLETE' and full['coverage']['reused_from_earlier_run'] == 4
    assert full['coverage']['electrical_solves'] == sum(1 for r in full['records'] if r.get('method') == 'M' and not r.get('reused'))
    fresh = sv.evaluate(sc, _sub_cfg(cfg, ids), cands, cache_dir=tmp_path / 'cache')
    assert [(r['status'], r.get('R')) for r in full['records']] == [(r['status'], r.get('R')) for r in fresh['records']]


def test_open_states_are_distinguished():
    sc = LayoutScope(NMOS, SG, None)
    cs, _ = ld.marker_candidates(sc, [('9000/0', 'Metal2'), ('9001/0', 'Metal2')])
    cfg = sv.default_config(); cfg.update(mesh_um=0.3, evaluation=dict(mode='exhaustive', reference=None, subset=None))
    res = sv.evaluate(sc, cfg, cs)
    r = res['records'][0]                                        # drain - source: joined only through diffusion / channel
    assert r['status'] == 'OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH' and 'semiconductor' in r['reason'] and r['R'] is None
    assert res['coverage']['ranked'] == 0 and res['rankings'] == []
    sc2 = LayoutScope(OVERLAP, GF, 'TOP')
    c2, _ = ld.marker_candidates(sc2, [('9000/0', 'Metal1'), ('9001/0', 'Metal2')])
    assert len(c2) == 2
    r2 = sv.evaluate(sc2, dict(cfg, mesh_um=0.2), c2)['records'][0]
    assert r2['status'] == 'OPEN' and 'semiconductor conduction is not modelled' in r2['reason'] and r2['R'] is None


# ------------------------------------------------------------------ selected pair, unknown thickness, capability gates
def test_selected_pair_production_separate_and_unknown_thickness(tmp_path):
    h0 = sha(BUS_SYN)
    sc = LayoutScope(BUS_SYN, SYN, 'TOP')
    cfg = bus_cfg('LowerMetal', 'UpperMetal', '250/0')
    cfg['current_ma'] = 2.0
    d = sv.discover(sc, cfg)
    cands = d['_cands']
    mk = [c for c in cands if c.origin == 'MANUAL']
    rec, fs, pfs = sv.selected_pair(sc, cfg, cands, mk[0].stable_id, mk[1].stable_id, cache_dir=tmp_path / 'c', workdir=tmp_path)
    assert rec['status'] == 'OK' and rec['labels'] == ['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL']
    p = rec['production']
    assert p['status'] == 'OK' and 'measured_relative_difference' in p and 'not by itself a proven' in p['difference_note']
    assert p['derived_copy']['sha256'] != h0 and sha(BUS_SYN) == h0
    assert abs(sum(rec['loss_contributions']['per_layer'].values()) + rec['loss_contributions']['vias'] - 1) < 1e-9
    assert rec['common_mesh']['kcl_free_rows_normalised'] < 1e-8 and rec['common_mesh']['energy_residual_relative'] < 1e-8
    assert fs.physical and pfs is not None
    up = SYN.conductors['UpperMetal'].gds
    assert 'NOT_AVAILABLE' in rec['fields']['volume_current']
    mx = fs.raw_maxima()
    assert up in mx and mx[up]['J_a_per_um2'] is None and mx[up]['K_a_per_um'] > 0     # K available, J not (no thickness)
    lo = SYN.conductors['LowerMetal'].gds
    if lo in mx:
        assert mx[lo]['J_a_per_um2'] is not None


def test_fail_closed_technology_selection(bus):
    sc, cfg, d = bus
    assert any('not a conductor' in p for p in sv.validate_config(dict(cfg, layers=['Metal2', 'LowerMetal']), SG))
    assert any('markers[0]' in p for p in sv.validate_config(dict(cfg, markers=[['9000/0', 'MetalTop']]), SG))
    sc_gf = LayoutScope(BUS, GF, 'TOP')                          # SG13G2 geometry with the GF180 profile
    g = sv.discover(sc_gf, dict(cfg, layers=['Metal2', 'Metal3'], markers=[], labels=[]))
    sg_ids = {gds for gds in (SG.conductors['Metal2'].gds, SG.conductors['Metal3'].gds)}
    gf_ids = {GF.conductors['Metal2'].gds, GF.conductors['Metal3'].gds}
    if not (sg_ids & gf_ids):                                     # different layer numbers: nothing is found on them
        assert g['counts']['accepted'] == 0 and 'NOT_INSIDE_CONDUCTOR' in g['counts']['rejected_by_reason']


def test_cp3_ledger_refuses_f_and_counts(tmp_path):
    L = cp3_ledger(tmp_path / 'l.json')
    assert L.data['schema'] == 'peoc.sa011.cp3_ledger/1' and L.caps['direct_pair_factorisations'] == 300
    with pytest.raises(BudgetExceeded):
        L.charge('contact_response_rhs', 1)
    L.charge('direct_pair_factorisations', 300)
    with pytest.raises(BudgetExceeded):
        L.charge('direct_pair_factorisations', 1)
    assert json.loads((tmp_path / 'l.json').read_text())['totals']['direct_pair_factorisations'] == 300


# ------------------------------------------------------------------ exports and map
def test_export_bundle_and_map_scale(bus, tmp_path):
    sc, cfg, d = bus
    cands = d['_cands']
    ref = next(c.stable_id for c in cands if c.origin == 'MANUAL')
    ids = [c.stable_id for c in cands[:7]]
    res = sv.evaluate(sc, _sub_cfg(cfg, ids, 'map', ref), cands)
    assert res['mode'] == 'map' and res['coverage']['requested_pairs'] == 6
    files = XL.write_bundle(tmp_path / 'out', config=_sub_cfg(cfg, ids, 'map', ref), discovery=d, result=res, provenance=dict(x=1))
    assert {'candidates.json', 'result.json', 'pairs.csv', 'resistance_map.json', 'explorer_settings.json'} <= set(files)
    man = json.loads((tmp_path / 'out' / 'MANIFEST.json').read_text())
    assert man['labels'] == ['PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL'] and man['limitations']
    for name, h in files.items():
        assert hashlib.sha256((tmp_path / 'out' / name).read_bytes()).hexdigest() == h
    assert not list((tmp_path / 'out').glob('*.gds'))
    mp = json.loads((tmp_path / 'out' / 'resistance_map.json').read_text())
    assert mp['interpolation'].startswith('none') and all(e['R_ohm'] is None or e['status'] == 'OK' for e in mp['entries'])
    sc_ = XL.map_scale([1.0, 2.0, 4.0, None], nbins=4)
    assert sc_['n'] == 3 and XL.colour_of(sc_, 1.0) != XL.colour_of(sc_, 4.0) and XL.colour_of(sc_, None) is None
    assert XL.map_scale([], 4)['edges'] == [] and XL.map_scale([2.0, 2.0], 4)['edges']
    lg = XL.map_scale([1.0, 10.0, 100.0], 3, log=True)
    assert lg['log'] and abs(lg['edges'][1] - 100 ** (1 / 3)) < 1e-9
    txt = XL.result_text(res, XL.short_of(d))
    assert 'PASSIVE_LINEAR' in txt and 'Not ranked' in txt or res['coverage']['by_status'] == {'OK': 6}


# ------------------------------------------------------------------ worker process lifecycle (real processes)
def _job(sc, cfg, cands, kind, tmp_path, **kw):
    from klayout_power_switch_extractor.profiles.registry import SG13G2_PROFILE
    spec = dict(key='sg13g2:target', kind='v1', path=str(SG13G2_PROFILE), value_set='target', digest=None, builtin=True)
    return dict(kind=kind, gds=str(BUS), cell='TOP', profile=spec, config=cfg, cache_dir=str(tmp_path / 'cache'),
                candidates=[sv.cand_to_dict(c) for c in cands], **kw)


def _argv():
    return [sys.executable, str(ROOT / 'klayout_power_switch_extractor/ui/explorer_worker.py')]


def _wait(j, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        r = j.poll()
        if r is not None:
            return r
        time.sleep(0.1)
    raise AssertionError('worker did not finish')


def test_worker_streams_records_and_cancels_cooperatively(bus, tmp_path):
    from klayout_power_switch_extractor.ui.explorer_job import BackgroundExplorer
    sc, cfg, d = bus
    cands = d['_cands']
    ids = [c.stable_id for c in cands[:6]]
    j = BackgroundExplorer(_job(sc, _sub_cfg(cfg, ids), cands, 'evaluate', tmp_path), limits=sv.limits_of(cfg), argv=_argv())
    end = time.time() + 300
    while not j.records() and time.time() < end and j.proc.poll() is None:
        time.sleep(0.05)
    j.request_cancel()
    status, payload = _wait(j)
    recs = j.records()
    j.cleanup()
    assert status == 'done', payload
    res = payload['result']
    assert res['completion'] in ('CANCELLED', 'COMPLETE')         # COMPLETE only if every pair finished before the request
    assert len(res['records']) == 15 and len(recs) == 15
    if res['completion'] == 'CANCELLED':
        assert any(r['status'] == 'CANCELLED' for r in res['records'])


def test_worker_discover_and_bounded_stop(bus, tmp_path):
    from klayout_power_switch_extractor.ui.explorer_job import BackgroundExplorer
    sc, cfg, d = bus
    jd = _job(sc, cfg, [], 'discover', tmp_path)
    jd.pop('candidates')
    j = BackgroundExplorer(jd, argv=_argv())
    status, payload = _wait(j)
    j.cleanup()
    assert status == 'done', payload
    got = [sv.cand_from_dict(x).stable_id for x in payload['discovery']['candidate_transport']]
    assert got == [c.stable_id for c in d['_cands']]
    # a worker that ignores the cancel request is ended after the grace period (its own process only)
    j2 = BackgroundExplorer(dict(jd), argv=[sys.executable, '-c', 'import time; time.sleep(120)'])
    time.sleep(0.5)
    rep = j2.stop(grace_s=0.5)
    j2.cleanup()
    assert rep['state'] == 'terminated_after_grace' and j2.proc.poll() is not None
    # a hard memory limit stops the worker from the GUI side
    j3 = BackgroundExplorer(dict(jd), argv=[sys.executable, '-c', 'import time; x = bytearray(300 * 2**20); time.sleep(120)'],
                            limits=dict(worker_rss_bytes=50 * 2 ** 20, run_seconds=600))
    j3.GRACE_S = 0.5
    end = time.time() + 60
    r = None
    while r is None and time.time() < end:
        r = j3.poll(); time.sleep(0.2)
    j3.cleanup()
    assert r is not None and r[0] == 'failed' and 'LIMIT' in r[1] and j3.proc.poll() is not None
