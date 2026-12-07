"""SA-012 WP5: Device + Metal3 co-design backend (family legality, budgets, resources, deterministic designs, verification
registry, rankings, paired rule, export safety, accepted payloads, freshness, worker lifecycle). No electrical solve:
the worker tests exercise prepare, cancellation and stale refusal, which all stop before any FEM-PSP solve."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from klayout_power_switch_extractor.codesign import (contract, designs, export, family, payloads, presentation as P,  # noqa: E402
                                                     ranking, verification)

pytestmark = pytest.mark.skipif(not (ROOT / family.FAMILY['anchor']).is_file(), reason='SA-012 example layouts not present')


def test_family_legality_table():
    rows = {o['n_f']: o for o in family.enumerate_organisations(250.0, 0.13)}
    assert rows[25]['status'] == 'VERIFIED' and rows[50]['status'] == 'VERIFIED'
    assert rows[40]['status'] == 'LEGAL_NOT_VERIFIED'                     # legal, never generated or evaluated
    assert rows[5]['status'] == 'EXCLUDED' and any('maximum' in r for r in rows[5]['reasons'])
    assert rows[15]['status'] == 'EXCLUDED' and any('grid' in r for r in rows[15]['reasons'])
    assert all(o['status'] in ('VERIFIED', 'LEGAL_NOT_VERIFIED', 'EXCLUDED') for o in rows.values())
    assert all(v['ok'] for v in family.verify_sources().values())


def test_budgets_exact_and_resources_disclosed():
    b = contract.budgets()
    assert b['per_net_dbu2'] == dict(S=328295000, D=328295000)
    r = contract.organisation_resources()['rows']
    assert r['O50']['delta_vs_O50']['counts'] == dict(Cont=0, Via1=0, Via2=0)
    assert r['O25']['counts']['Via2'] == 600 and r['O25V2CAP']['counts']['Via2'] == 300
    assert abs(r['O25']['delta_vs_O50']['area_um2']['Metal2'] - 156.322) < 1e-6
    rows = P.resource_rows(contract.organisation_resources())
    assert [x[0] for x in rows] == ['O50', 'O25', 'O25V2CAP']


def test_designs_deterministic_exact_and_verified(tmp_path):
    reg = verification.registry()
    a = designs.make('O50', 'uniform', tmp_path / 'a')
    assert a['gds_sha256'].startswith('7fff9097fd00')                      # reproduces finalist A byte for byte
    for org in ('O25', 'O25V2CAP'):
        for kind in designs.KINDS:
            d1 = designs.make(org, kind, tmp_path / '1'); d2 = designs.make(org, kind, tmp_path / '2')
            assert d1['status'] == 'GENERATED' and d1['invariants_ok']
            assert d1['gds_sha256'] == d2['gds_sha256'] and d1['geometry_hash'] == d2['geometry_hash']
            assert d1['area_error_dbu2'] == dict(S=0, D=0)
            assert verification.status_of(d1['gds_sha256'], reg)['status'] == 'VERIFIED'
    with pytest.raises(ValueError):
        designs.make('O40', 'uniform')                                     # legal but not verified: never regenerable


def test_verification_is_byte_exact():
    st = verification.status_of('0' * 64)
    assert st['status'] == 'NOT_VERIFIED'
    for k in ('A', 'B'):
        p, h, ok = verification.baseline_path(k)
        assert ok, k


def test_rankings_separate_and_fail_closed():
    recs = [dict(name='x', family='per_net_matched', status='OK', R_ohm=3.0, mesh_h_um=0.075, em_status='EM_UNKNOWN'),
            dict(name='y', family='per_net_matched', status='OK', R_ohm=2.9, mesh_h_um=0.15, em_status='EM_PASS_IN_DECLARED_SCOPE',
                 em_max_utilisation=0.4),
            dict(name='z', family='total_area_original', status='OK', R_ohm=1.0, mesh_h_um=0.075, em_status='EM_FAIL')]
    with pytest.raises(ValueError):
        ranking.resistance_ranking(recs, 'per_net_matched')               # mixed meshes refused
    r = ranking.resistance_ranking(recs, 'per_net_matched', 0.075)
    assert [x['name'] for x in r] == ['x']                                 # other family never mixed in
    em = ranking.em_ranking(recs, 'per_net_matched')
    assert {k: em[0][k] for k in ('rank', 'name', 'em_status', 'max_utilisation')} ==         dict(rank=1, name='y', em_status='EM_PASS_IN_DECLARED_SCOPE', max_utilisation=0.4)
    assert em[1]['rank'] is None and em[1]['em_status'] == 'EM_UNKNOWN'    # UNKNOWN listed, never ranked or shown as pass


def test_paired_rule():
    a = dict(R_fine=3.0, R_coarse=2.99)
    assert ranking.paired(dict(R_fine=2.9, R_coarse=2.89), a)['verdict'] == 'IMPROVES'
    assert ranking.paired(dict(R_fine=2.995, R_coarse=2.95), a)['verdict'] == 'NOT_RESOLVED'
    assert ranking.paired(dict(R_fine=None, R_coarse=2.9), a)['verdict'] == 'NOT_AVAILABLE'


def test_export_safety(tmp_path):
    d = designs.public(designs.make('O25', 'taper', tmp_path / 'w'))
    with pytest.raises(export.ExportRefused):                              # never over a source / anchor / baseline
        export.export_candidate(d, ROOT / family.VERIFIED['O25']['gds'])
    with pytest.raises(export.ExportRefused):
        export.export_candidate(d, ROOT / verification.BASELINES['A']['gds'])
    t = tmp_path / 'out' / 'cand.gds'
    man = export.export_candidate(d, t, result=[dict(R_DS_on_ohm=3.0)], profile_digest='p')
    assert man['sha256'] == d['gds_sha256'] and man['verification']['status'] == 'VERIFIED'
    assert json.loads(Path(str(t) + '.manifest.json').read_text(encoding='utf8'))['design']['geometry_hash'] == d['geometry_hash']
    with pytest.raises(export.ExportRefused):                              # never overwrites
        export.export_candidate(d, t)
    Path(d['gds']).write_bytes(Path(d['gds']).read_bytes() + b'\0')        # stale candidate
    with pytest.raises(export.ExportRefused):
        export.export_candidate(d, tmp_path / 'out' / 'cand2.gds')
    assert family.sha256(ROOT / family.VERIFIED['O25']['gds']) == family.VERIFIED['O25']['sha256']


def test_accepted_payload_families_never_mixed():
    p = payloads.accepted()
    fams = {r['family'] for r in p['records']}
    assert fams == {'per_net_matched', 'total_area_original'}
    tot = {r['name'] for r in p['records'] if r['family'] == 'total_area_original'}
    pn = {r['name'] for r in p['records'] if r['family'] == 'per_net_matched'}
    assert 'C_O25_uniform' in tot and 'C_O25_uniform' not in pn and all(not n.startswith('CM_') for n in tot)
    v2 = next(r for r in p['records'] if r['name'] == 'C_O25V2CAP_uniform')
    assert v2['em_status'] == 'EM_UNKNOWN'                                 # preserved, never reported as FAIL or PASS
    a = next(r for r in p['records'] if r['name'] == 'A_O50_uniform' and r['family'] == 'per_net_matched')
    assert a['validation']['status'] == 'VERIFIED' and a['R_fine'] is not None


def test_freshness_detects_changes(tmp_path):
    d = designs.public(designs.make('O25', 'uniform', tmp_path))
    ds = {d['name']: d}
    ref = P.context(ds)
    assert P.stale_reasons(ref, P.context(ds), ds) == []
    Path(d['gds']).write_bytes(b'x')
    why = P.stale_reasons(ref, P.context(ds), ds)
    assert any('candidate file' in w for w in why)
    cur = dict(ref, profile_digest='other')
    assert any('profile' in w for w in P.stale_reasons(ref, cur, {}))
    assert P.result_stale(d, dict(gds_sha256=d['gds_sha256'], geometry_hash=d['geometry_hash'])) == []
    assert P.result_stale(d, dict(gds_sha256='0', geometry_hash=d['geometry_hash']))


# ------------------------------------------------------------------------------------------------ worker lifecycle
def _worker(job, tmp_path):
    from klayout_power_switch_extractor.ui.explorer_job import BackgroundExplorer

    class W(BackgroundExplorer):
        WORKER = 'codesign_worker.py'; PREFIX = 'peoc_codesign_job_'
    script = ROOT / 'klayout_power_switch_extractor/ui/codesign_worker.py'
    return W(dict(job, workdir=str(tmp_path)), limits=dict(run_seconds=900), argv=[sys.executable, str(script)])


def _wait(j, t=600):
    t0 = time.time()
    while time.time() - t0 < t:
        r = j.poll()
        if r is not None:
            return r
        time.sleep(0.5)
    j.stop(grace_s=1.0)
    raise AssertionError('worker did not finish')


def test_worker_prepare_cancel_and_stale(tmp_path):
    pytest.importorskip('klayout')
    j = _worker(dict(kind='prepare', organisations=['O25']), tmp_path / 'p')
    st, pay = _wait(j); j.cleanup()
    assert st == 'done', pay
    ds = pay['designs']
    assert set(ds) == {'CM_O25_uniform', 'CM_O25_taper'}
    assert all(d['verification']['status'] == 'VERIFIED' for d in ds.values())
    assert pay['budgets']['per_net_dbu2']['S'] == 328295000
    # stale refusal: a record whose identity no longer matches the regenerated design is refused before any solve
    bad = {k: dict(v, gds_sha256='0' * 64) for k, v in ds.items()}
    j = _worker(dict(kind='evaluate', designs=bad, names=list(bad), currents_a=[0.03], h_um=0.15, ledger=False), tmp_path / 's')
    st, pay = _wait(j); j.cleanup()
    assert st == 'done' and all(r['status'] == 'STALE_REFUSED' for r in pay['results'].values())
    # cancellation before the first operating point: nothing is solved, every design is reported CANCELLED
    j = _worker(dict(kind='evaluate', designs=ds, names=list(ds), currents_a=[0.03], h_um=0.15, ledger=False), tmp_path / 'c')
    Path(j.job['cancel']).write_text('cancel', encoding='utf8')
    st, pay = _wait(j); j.cleanup()
    assert st == 'done' and pay['cancelled'] and all(r['status'] == 'CANCELLED' for r in pay['results'].values())
