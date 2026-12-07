"""SA-012 final software closeout (docs/directives/SA-012_final_scientific_acceptance.md s.3 F1-F4). No electrical solve:
the worker runs use the guarded STUB evaluator (PEOC_CODESIGN_ALLOW_STUB=1) or stop at the backend boundary."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from klayout_power_switch_extractor.codesign import (designs, export, family, job as J, operations as O, payloads,  # noqa: E402
                                                     presentation as P, ranking, scope)

pytestmark = pytest.mark.skipif(not (ROOT / family.FAMILY['anchor']).is_file(), reason='SA-012 example layouts not present')
LEDGER = ROOT / 'docs/SA-012/corrective/ledger.json'


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def prepared(tmp_path_factory):
    wd = tmp_path_factory.mktemp('prep')
    pay = J.prepare(dict(kind='prepare', organisations=['O25'], workdir=str(wd)), lambda t: None)
    return wd, pay


# ------------------------------------------------------------------------------------------------ F2 backend boundary
def _ev(ds, **k):
    return dict(dict(kind='evaluate', designs=ds, names=list(ds), currents_a=[0.03], h_um=0.15, timeout_s=1800.0), **k)


def test_scope_accepts_the_verified_family(prepared):
    _, pay = prepared
    ds = pay['designs']
    assert scope.check(dict(kind='prepare', organisations=['O25', 'O25V2CAP'], w_tot_um=250.0, l_um=0.13,
                            profile=scope.canonical_profile())) == []
    assert scope.check(_ev(ds, currents_a=[0.03, 0.00375], h_um=0.075, profile=scope.canonical_profile())) == []


@pytest.mark.parametrize('bad, key', [
    (dict(w_tot_um=200.0), 'W_tot'), (dict(l_um=0.5), 'L '), (dict(organisations=['O40']), 'organisation'),
    (dict(organisations=['O50']), 'organisation'), (dict(organisations=[]), 'no organisation'),
    (dict(profile=dict(profile_id='gf180mcu_user')), 'profile'), (dict(profile=dict(value_set='max')), 'value set'),
    (dict(profile=dict(digest='0' * 64)), 'digest'), (dict(kind='sweep'), 'unknown job kind')])
def test_scope_refuses_unsupported_prepare(bad, key, tmp_path):
    jb = dict(dict(kind='prepare', organisations=['O25'], workdir=str(tmp_path)), **bad)
    why = scope.check(jb)
    assert why and any(key in w for w in why), why
    out = J.compute(jb)                                    # refused before generation: nothing written
    assert out['refused'] and not list(tmp_path.iterdir())


@pytest.mark.parametrize('bad, key', [
    (dict(currents_a=[0.01]), 'drain current'), (dict(currents_a=[]), 'no drain current'), (dict(h_um=0.1), 'mesh'),
    (dict(timeout_s=5000), 'time limit'), (dict(names=['CM_O40_uniform']), 'not among'), (dict(evaluator='stub'), 'stub'),
    (dict(accounting='campaign'), 'accounting'), (dict(w_tot_um=300.0), 'W_tot')])
def test_scope_refuses_unsupported_evaluate(prepared, bad, key, monkeypatch):
    monkeypatch.delenv('PEOC_CODESIGN_ALLOW_STUB', raising=False)
    _, pay = prepared
    jb = _ev(pay['designs'], **bad)
    out = J.compute(jb)
    assert out['refused'] and any(key in w for w in out['reasons']), out['reasons']
    ds = {k: dict(v, organisation='O50') for k, v in pay['designs'].items()}   # a record outside the family
    assert any('outside the verified family' in w for w in scope.check(_ev(ds)))


def test_legality_table_does_not_enable_other_widths():
    # the legality table may list other organisations, but only O25 / O25V2CAP are generated and nothing substitutes them
    rows = family.enumerate_organisations()
    assert {r['status'] for r in rows} <= {'VERIFIED', 'LEGAL_NOT_VERIFIED', 'EXCLUDED'}
    assert scope.ORGANISATIONS == ('O25', 'O25V2CAP')
    txt = P.scope_text(scope.canonical_profile(), 'gf180mcu_user')
    assert 'W_tot = 250 um' in txt and 'L = 0.13 um' in txt and 'NOT used' in txt and scope.PROFILE_ID in txt


# ------------------------------------------------------------------------------------------------ F1 accounting
def test_historical_ledger_is_closed_and_read_only():
    h0 = _sha(LEDGER)
    st = O.ledger_state()
    assert st['closed'] and st['remaining'] == 0 and st['total_used'] == 16 and st['used'] == 2
    assert 'closed' in O.accounting_refusal('scientific_verification', 1)
    assert O.accounting_refusal('operational', 4) is None
    assert _sha(LEDGER) == h0


def test_operational_evaluation_not_refused_by_exhausted_campaign(prepared, monkeypatch, tmp_path):
    monkeypatch.setenv('PEOC_CODESIGN_ALLOW_STUB', '1')
    monkeypatch.setenv('PEOC_CODESIGN_RECORDS', str(tmp_path / 'records.jsonl'))
    wd, pay = prepared
    h0 = _sha(LEDGER)
    out = J.compute(_ev(pay['designs'], evaluator='stub', currents_a=[0.03, 0.00375], workdir=str(wd)))
    assert not out.get('refused') and out['accounting'] == 'operational' and out['evaluator'] == 'stub'
    for r in out['results'].values():
        assert r['status'] == 'STUB_OK' and [p['eval_status'] for p in r['points']] == ['STUB_OK', 'STUB_OK']
        assert all(p['R_DS_on_ohm'] is None and p['resources_before']['available_memory_bytes'] for p in r['points'])
    # scientific verification obeys the closed ledger: refused, nothing run, ledger untouched
    sci = J.compute(_ev(pay['designs'], evaluator='stub', accounting='scientific_verification', workdir=str(wd)))
    assert all(p['eval_status'] == 'LEDGER_REFUSED' for r in sci['results'].values() for p in r['points'])
    assert _sha(LEDGER) == h0
    rec = O.record('start', kind='evaluate', accounting='operational')
    assert rec['_written'] == str(tmp_path / 'records.jsonl')
    assert json.loads((tmp_path / 'records.jsonl').read_text(encoding='utf8').splitlines()[-1])['event'] == 'start'


def test_resource_safeguard_refuses_points(prepared, monkeypatch):
    wd, pay = prepared
    monkeypatch.setitem(O.RESERVES, 'min_free_disk_bytes', 1e18)
    why, meas = O.preflight(wd)
    assert why and 'free disk' in why[0] and meas['free_disk_bytes']
    out = J.evaluate(_ev(pay['designs'], evaluator='stub', workdir=str(wd)), lambda t: None)
    assert all(p['eval_status'] == 'REFUSED_RESOURCES' for r in out['results'].values() for p in r['points'])


def test_tree_memory_is_measured():
    import subprocess
    pr = subprocess.Popen([sys.executable, '-c', 'import time; x = bytearray(80 * 2 ** 20); time.sleep(3)'])
    try:
        time.sleep(1.0)
        assert O.tree_rss_bytes(pr.pid) > 50 * 2 ** 20
        assert O.tree_rss_bytes(os.getpid()) > 0
    finally:
        pr.kill(); pr.wait()


# ------------------------------------------------------------------------------------------------ F3 in-memory freshness
def test_in_memory_candidate_geometry(prepared):
    import klayout.db as db
    _, pay = prepared
    d = pay['designs']['CM_O25_taper']
    assert d['snapshot']['snapshot'] and d['verification']['status'] == 'VERIFIED'
    ly = db.Layout(); ly.read(d['gds']); top = ly.top_cell()
    assert P.view_stale(d, ly, top) == []                                # fresh copy of the verified GDS is usable
    li = ly.layer(30, 0)
    sh = top.shapes(li).insert(db.Box(0, 0, 100, 100))                   # unsaved in-memory edit
    assert any('differs' in w for w in P.view_stale(d, ly, top))
    top.shapes(li).erase(sh)                                             # edit + undo: identical geometry is valid again
    assert P.view_stale(d, ly, top) == []
    other = ly.create_cell('OTHER')
    assert any('cell' in w for w in P.view_stale(d, ly, other))
    assert P.view_stale(dict(d, snapshot=None), ly, top)                # no snapshot recorded: fail closed


def test_export_matches_evaluated_geometry(prepared, tmp_path):
    wd, pay = prepared
    d = pay['designs']['CM_O25_uniform']
    man = export.export_candidate(d, tmp_path / 'x.gds', provenance=dict(profile=pay['profile']))
    assert man['sha256'] == d['gds_sha256'] and man['geometry_snapshot'] == d['snapshot'] and man['provenance']['profile']['digest']
    with pytest.raises(export.ExportRefused):
        export.export_candidate(dict(d, verification=dict(status='NOT_VERIFIED')), tmp_path / 'y.gds')
    with pytest.raises(export.ExportRefused):                            # snapshot of the bytes no longer the evaluated one
        export.export_candidate(dict(d, snapshot=dict(d['snapshot'], snapshot='0' * 64)), tmp_path / 'z.gds')


# ------------------------------------------------------------------------------------------------ F4 presentation, provenance
def test_em_per_mesh_and_known_violations():
    recs = payloads.accepted()['records']
    by = {(r['family'], r['name']): r for r in recs}
    v2 = by[('per_net_matched', 'CM_O25V2CAP_taper')]
    for h in (0.15, 0.075):
        e = ranking.em_point(v2, 0.03, h)
        assert e['status'] == 'EM_UNKNOWN'
        assert (e['violations']['metal3_fail'], e['violations']['metal3_unknown'], e['violations']['other_fail']) == (28, 5, 720)
        assert 'known violations: 28 required Metal3 FAIL, 720 other-layer FAIL' in payloads.em_text(e)
    assert all(r['source'].startswith('ARCHIVED') and r['provenance']['code_fingerprint_prefix'] == '73756e23' for r in recs)
    # the original family has EM at 3.75 mA on different meshes: never combined
    with pytest.raises(ValueError):
        ranking.em_ranking(recs, 'total_area_original')
    em = {r['name']: r for r in ranking.em_ranking(recs, 'total_area_original', h_um=0.075)}
    assert em['D_O25_analytic_taper']['em_status'] == 'NOT_AVAILABLE_AT_THIS_MESH' and em['D_O25_analytic_taper']['rank'] is None
    pn = ranking.em_ranking(recs, 'per_net_matched', h_um=0.075)
    assert [r['name'] for r in pn if r['rank']][:2] and all(r['h_um'] == 0.075 and r['I_a'] == 0.00375 for r in pn)
    rows = P.em_rows(pn)
    assert all(r[2] == 'ARCHIVED' for r in rows)
    rr = P.ranking_rows(ranking.resistance_ranking([dict(r, R_ohm=r['R_fine'], mesh_h_um=0.075) for r in recs
                                                    if r['family'] == 'per_net_matched' and r['R_fine']], 'per_net_matched', 0.075))
    assert rr[0][1] == 'CM_O25_taper' and rr[0][2] == 'ARCHIVED' and rr[0][4] == '30'


def test_design_rows_full_hashes_and_verified_only_when_generated(prepared, monkeypatch, tmp_path):
    _, pay = prepared
    rows = P.design_rows(pay['designs'])
    assert all(len(r[3]) > 12 and len(r[4]) == 64 for r in rows)
    real = designs.make

    def rejected(org, kind, wd=None):                     # same bytes as a VERIFIED design, but invariants failed
        d = real(org, kind, wd)
        d.update(status='REJECTED', invariants_ok=False, reasons=['invariant x failed'])
        return d
    monkeypatch.setattr(designs, 'make', rejected)
    out = J.prepare(dict(kind='prepare', organisations=['O25'], workdir=str(tmp_path)), lambda t: None)
    assert all(d['verification']['status'] == 'NOT_VERIFIED' and 'snapshot' not in d for d in out['designs'].values())
