"""SA-006 Tests D/K (candidate electrical validity, robustness) and the real-layout part of
Test E, with the pinned PSP runtime (PS_NG10 for speed; PS_NG50_TAPER for the coverage fix)."""
import json
import math
from pathlib import Path

import pytest

from klayout_power_switch_extractor.optimisation import geometry as G, evaluate as E, em_scope, workflow
from klayout_power_switch_extractor.optimisation.search import Problem

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / 'Examples/sa005_benchmarks'
FAM1 = G.Family(stations=4)
I10 = 0.6e-3 * 10


@pytest.fixture(scope='module')
def ng10(tmp_path_factory):
    s = G.recognise(BENCH / 'PS_NG10.gds')
    ev = E.Evaluator(s, E.EvalSettings(currents_a=(I10,)), tmp_path_factory.mktemp('ev10'))
    return s, ev


def _why(r):
    """SA-012 s.9: diagnostic text for a failed evaluation (criteria unchanged): status, stage, diagnostics, context, traceback."""
    import json as _json
    keep = {k: r.get(k) for k in ('status', 'prepare_status', 'failure_stage', 'diagnostics', 'point_diagnostics', 'failure_context')}
    keep['points'] = [{k: p.get(k) for k in ('status', 'diagnostics', 'setpoint_relative_error')} for p in r.get('points') or []]
    return _json.dumps(keep, default=str)[:6000] + (chr(10) + r['traceback'][-3000:] if r.get('traceback') else '')


def test_candidate_resolved_with_actual_psp_and_conservation(ng10):
    s, ev = ng10
    c_uni = G.generate(s, FAM1, G.uniform_design(s, FAM1))
    c_tap = G.generate(s, FAM1, G.Design({'S': (8, 6, 4, 2), 'D': (8, 6, 4, 2)}))
    r1 = ev.evaluate(c_uni, family=FAM1); r2 = ev.evaluate(c_tap, family=FAM1)
    for r in (r1, r2):
        assert r['status'] == 'OK' and r['invariants']['ok'], _why(r)
        p = r['points'][0]
        assert p['setpoint_relative_error'] < 1e-3                 # current setpoint below 0.1 %
        assert p['kcl_max_relative'] < 1e-6 and p['power_balance_relative'] < 1e-6
        assert p['on_state_check']['on_state'] is True and not p['on_state_check']['saturated_fingers']   # linear-region on state
        assert p['R_DS_on_ohm'] == pytest.approx(p['V_DS_v'] / I10, rel=1e-6)
        parts = p['R_equivalent_ohm']
        assert parts['devices'] + parts['metals'] + parts['vias'] == pytest.approx(p['P_all_terminals_w'] / p['I_D_a'] ** 2, rel=1e-5)
        assert p['R_excess_ohm'] == pytest.approx(p['R_DS_on_ohm'] - p['R_ideal_ohm'], rel=1e-12)
        assert p['em']['flux_max_relative'] < 1e-6
    # distinct geometry -> distinct, re-solved operating point (no reuse of the uniform field)
    assert r1['geometry_hash'] != r2['geometry_hash'] and r1['cache'] == r2['cache'] == 'MISS'
    assert r1['points'][0]['V_DS_v'] != r2['points'][0]['V_DS_v']


def test_cache_hit_and_invalidation(ng10, tmp_path):
    s, ev = ng10
    c = G.generate(s, FAM1, G.uniform_design(s, FAM1))
    a = ev.evaluate(c, family=FAM1)
    b = ev.evaluate(c, family=FAM1)
    assert b['cache'] == 'HIT'
    k_cur, _ = ev.key(c.geometry_hash, E.EvalSettings(currents_a=(I10 * 0.5,)))
    k_mesh, _ = ev.key(c.geometry_hash, E.EvalSettings(currents_a=(I10,), h_um=0.1))
    k_geo, _ = ev.key(G.generate(s, FAM1, G.Design({'S': (5.5, 4.5, 5, 5), 'D': (5.5, 4.5, 5, 5)})).geometry_hash)
    k0, f0 = ev.key(c.geometry_hash)
    assert len({k0, k_cur, k_mesh, k_geo}) == 4
    # tampered / stale entry: stored fields do not match -> refused, never reused
    p = ev.cache.root / f'{k0}.json'
    rec = json.loads(p.read_text())
    rec['cache_fields']['settings']['currents_a'] = [123.0]
    p.write_text(json.dumps(rec))
    before = ev.cache.refused
    assert ev.cache.get(k0, f0) is None and ev.cache.refused == before + 1


def test_unreachable_current_and_resource_limit_and_cancellation(ng10, tmp_path):
    s, ev = ng10
    c = G.generate(s, FAM1, G.uniform_design(s, FAM1))
    r = ev.evaluate(c, settings=E.EvalSettings(currents_a=(5.0,)), family=FAM1)               # 5 A from 10 fingers
    assert r['status'] == 'TARGET_UNREACHABLE' and r['points'][0]['status'] == 'TARGET_UNREACHABLE'
    assert Problem('R').score(r).valid is False
    r = ev.evaluate(c, settings=E.EvalSettings(currents_a=(I10,), local_points=1000), family=FAM1)
    assert r['status'] == 'RESOURCE_LIMIT' and 'MESH_RESOURCE_LIMIT' in r['prepare_status']
    r = ev.evaluate(c, settings=E.EvalSettings(currents_a=(I10 * 0.9,)), family=FAM1, cancel=lambda: True)
    assert r['status'] == 'CANCELLED'
    bad = G.generate(s, FAM1, G.Design({'S': (9.5, 9.5, 0.5, 0.5), 'D': (9.5, 9.5, 0.5, 0.5)}))
    r = ev.evaluate(bad, family=FAM1)
    assert r['status'] == 'REJECTED_GEOMETRY' and r['electrical'] is False


def test_cutset_bound_classification():
    s = G.recognise(BENCH / 'PS_NG50.gds')
    fam2 = G.Family(stations=4, groups=('near', 'mid', 'far'))
    hi = em_scope.cutset_bound(s, fam2, 0.6e-3 * 50)
    lo = em_scope.cutset_bound(s, fam2, 0.075e-3 * 50)
    assert hi['status'] == 'INFEASIBLE_PROVEN' and hi['capacity_upper_bound_a'] == pytest.approx(2e-3 * (2.74 + G.e_max(s) + 9.0))
    assert lo['status'] == 'NOT_DECIDED_BY_BOUND'               # no proof: a failed search would be NO_FEASIBLE_CANDIDATE_FOUND


def test_sa005_taper_metal3_coverage_restored(tmp_path):
    """SA-005 reported Metal3 utilisation 8e-12 on PS_NG50_TAPER (coverage lost on the stepped
    header). The topology-aware scope evaluates every required Metal3 section of the same file."""
    s = G.recognise(BENCH / 'PS_NG50_TAPER.gds')
    ev = E.Evaluator(s, E.EvalSettings(currents_a=(0.03,)), tmp_path)
    r = ev.evaluate_source(BENCH / 'PS_NG50_TAPER.gds')
    assert r['status'] == 'OK', _why(r)
    emr = r['points'][0]['em']
    assert emr['coverage']['unknown_required'] == 0 and emr['coverage']['metal3_evaluable'] == emr['coverage']['metal3_required']
    hdr = [x for x in emr['metal3_sections'] if x['part'] == 'header']
    assert len(hdr) > 20 and max(x['utilisation'] for x in hdr) > 0.5        # loaded header pieces near the pad are now checked
    assert emr['max_utilisation_by_layer']['Metal3'] > 1.0                  # the pad-adjacent stripe still fails (as uniform)
    assert emr['flux_max_relative'] < 1e-6
    assert G.sha256(BENCH / 'PS_NG50_TAPER.gds') == s.gds_sha256
