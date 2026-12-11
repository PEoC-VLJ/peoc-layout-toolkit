"""SA-013 WP6: Multilayer & Via co-design workflow (backend boundary, references, deterministic generation, statuses,
verification inheritance, rankings, sensitivity labels, export, worker lifecycle with the stub evaluator). No FEM-PSP solve."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from klayout_power_switch_extractor.mlcodesign import (export as EX, payloads as PL, presentation as PR, ranking as RK,  # noqa: E402
                                                       references as REF, scope as SC, sensitivity as SE)
from klayout_power_switch_extractor.mlcodesign.job import accounting_refusal, compute  # noqa: E402

PILOT_SHA = dict(O50_B=dict(A0='07c53333', A6='8278cbbe', A2='0ca45f1e', B_M1='c071f7e2', B_M2V2='93a4dcc0', B_COMB='516b9c36'),
                 O25_taper=dict(A0='59bed332', A6='20820945', B_M1='5daaa81b', B_M2V2='e93d97fc', B_COMB='badb9cd3'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _prep(tmp, org, contract, recipes, budgets=None):
    b = budgets if budgets is not None else (REF.zero_budget() if contract == 'A' else REF.contract_b_limit(org))
    return compute(dict(kind='prepare', organisation=org, contract=contract, recipes=recipes, budgets=b, workdir=str(tmp),
                        profile=SC.canonical_profile()))


# ------------------------------------------------------------------------------------------------ boundary
def test_scope_refusals():
    lim = REF.contract_b_limit('O50_B')
    ok = dict(kind='prepare', organisation='O50_B', contract='B', recipes=['B_M1'], budgets=lim)
    assert SC.check(ok) == []
    assert any('not supported' in w for w in SC.check(dict(ok, organisation='PS_NG10')))
    assert any('belongs to Contract B' in w for w in SC.check(dict(ok, contract='A')))
    assert any('not an audited recipe' in w for w in SC.check(dict(ok, recipes=['B_M3'])))
    over = {n: dict(v, Metal2=v['Metal2'] + 1) for n, v in lim.items()}
    assert any('exceeds the frozen Contract B limit' in w for w in SC.check(dict(ok, budgets=over)))
    neg = {n: dict(v, Via2=-1) for n, v in lim.items()}
    assert any('negative' in w for w in SC.check(dict(ok, budgets=neg)))
    assert any('not a number' in w for w in SC.check(dict(ok, budgets={'S': dict(lim['S'], Metal1='x'), 'D': lim['D']})))
    assert any('must be 0' in w for w in SC.check(dict(ok, contract='A', recipes=['A6'])))
    assert any('profile' in w for w in SC.check(dict(ok, profile=dict(profile_id='other'))))
    ev = dict(kind='evaluate', config=dict(organisation='O50_B'), candidates={'x': dict(evaluable=True)}, names=['x'],
              currents_a=[0.03], h_um=0.075, timeout_s=600)
    assert SC.check(ev) == []
    assert any('drain current' in w for w in SC.check(dict(ev, currents_a=[0.01])))
    assert any('mesh h' in w for w in SC.check(dict(ev, h_um=0.1)))
    assert any('time limit' in w for w in SC.check(dict(ev, timeout_s=5)))
    assert any('stub evaluator' in w for w in SC.check(dict(ev, evaluator='stub'), allow_stub=False))
    assert SC.check(dict(ev, evaluator='stub'), allow_stub=True) == []
    assert any('not evaluable' in w for w in SC.check(dict(ev, candidates={'x': dict(evaluable=False, status='NOT_REPRESENTABLE')})))
    r = compute(dict(ok, organisation='bogus'))
    assert r['refused'] and r['candidates'] == {}


def test_accounting_never_uses_historical_allocations():
    led = ROOT / 'docs/SA-013/pilot/ledger.json'
    h = sha(led)
    assert accounting_refusal('operational', 10) is None
    g = accounting_refusal('scientific_verification', 1)
    assert g and 'closed' in g and '39/41' in g
    assert sha(led) == h


# ------------------------------------------------------------------------------------------------ references
def test_references_pinned_and_reproduced(tmp_path):
    pytest.importorskip('klayout')
    for org in SC.REFERENCE_ORGS:
        ident = REF.identity(org)
        assert ident['gds_sha256'] == REF.REFERENCES[org]['sha256'] == sha(ROOT / ident['gds'])
        _, _, chk = REF.evaluation_objects(org, tmp_path)
        assert chk['equal'], chk
    lim = REF.contract_b_limit('O50_B')
    assert lim['S'] == dict(Metal1=7.5, Metal2=30.95, Metal3=0.0, Via1=0, Via2=60)
    assert lim['D']['Metal1'] == 6.25


# ------------------------------------------------------------------------------------------------ generation
def test_generation_deterministic_statuses_and_inheritance(tmp_path):
    pytest.importorskip('klayout')
    seen = {}
    for org in SC.REFERENCE_ORGS:
        for c, rs in (('A', ['A0', 'A6', 'A2']), ('B', ['B_M1', 'B_M2V2', 'B_COMB'])):
            p = _prep(tmp_path / f'{org}{c}', org, c, rs)
            assert not p.get('refused')
            cs = p['candidates']
            assert cs[f'{org}:REF']['verification']['status'] == 'VERIFIED' and cs[f'{org}:REF']['evaluable']
            for r in rs:
                seen[(org, r)] = cs[f'{org}:{r}']
                assert cs[f'{org}:{r}']['resource_class'] == ('fixed' if c == 'A' else 'expanded')
    for org, d in PILOT_SHA.items():                     # byte-identical to the audited pilot candidates
        for r, h in d.items():
            assert seen[(org, r)]['gds_sha256'].startswith(h), (org, r)
    # four statuses kept apart
    a6 = seen[('O25_taper', 'A6')]
    assert a6['status'] == 'NOT_REPRESENTABLE' and a6['construction']['status'] == 'LEGAL' and not a6['evaluable']
    assert a6['representability']['landing_bridges'] == 7 and a6['budget']['status'] == 'WITHIN_BUDGET'
    assert seen[('O25_taper', 'A2')]['status'] == 'REJECTED' and not seen[('O25_taper', 'A2')]['evaluable']
    assert all(seen[(o, r)]['status'] == 'LEGAL' for o, r in seen if (o, r) not in (('O25_taper', 'A6'), ('O25_taper', 'A2')))
    # DRC/LVS evidence inherited only by exact bytes; new candidates keep NOT_VERIFIED
    assert seen[('O50_B', 'A6')]['verification']['status'] == 'VERIFIED'
    assert seen[('O50_B', 'B_M1')]['verification']['status'] == 'NOT_VERIFIED'
    assert seen[('O50_B', 'A0')]['verification']['status'] == 'NOT_VERIFIED'
    # resource increments equal the corrected reporting (corrections.json)
    t = seen[('O50_B', 'B_COMB')]['budget']['increments']['total']
    assert abs(t['metal_um2'] - 75.65) < 1e-6 and t['cuts'] == 120
    t = seen[('O25_taper', 'B_M2V2')]['budget']['increments']['total']
    assert abs(t['metal_um2'] - 61.9) < 1e-6 and t['cuts'] == 108
    assert all(v == 0 for v in seen[('O50_B', 'A6')]['budget']['increments']['total'].values())
    assert seen[('O50_B', 'A6')]['prediction']['label'].startswith('FROZEN_CURRENT_1D_MODEL')
    json.dumps(list(seen.values()))                      # plain data (the evaluate job is JSON)


def test_over_budget_is_fail_closed(tmp_path):
    pytest.importorskip('klayout')
    lim = REF.contract_b_limit('O50_B')
    p = _prep(tmp_path, 'O50_B', 'B', ['B_COMB', 'B_M1'], {n: dict(v, Via2=10) for n, v in lim.items()})
    c = p['candidates']
    assert c['O50_B:B_COMB']['status'] == 'OVER_BUDGET' and not c['O50_B:B_COMB']['evaluable']
    assert any('Via2 increment 60 cuts exceeds the budget 10' in r for r in c['O50_B:B_COMB']['reasons'])
    assert c['O50_B:B_M1']['status'] == 'LEGAL'


# ------------------------------------------------------------------------------------------------ rankings / sensitivity
def test_archived_rankings_separate_and_em_never_ranked_when_fail():
    a = PL.archived()
    assert {x['name'] for x in a['attempts'] if x['status'] != 'OK'} == {'O25_taper:A6', 'O25_taper:CTRL'}
    fx = RK.resistance_ranking(a['records'], 'O50_B', 'fixed', 0.03, 0.075)
    ex = RK.resistance_ranking(a['records'], 'O50_B', 'expanded', 0.03, 0.075)
    assert [d['row']['name'] for d in fx] == ['O50_B:A6']
    assert [d['row']['name'] for d in ex] == ['O50_B:B_COMB', 'O50_B:B_M2V2']
    assert abs(ex[0]['dR_measured_ohm'] - (3.21138 - 3.272754)) < 1e-5
    assert all(d['row']['h_um'] == 0.075 and d['row']['I_a'] == 0.03 for d in fx + ex)
    ranked, unranked = RK.em_ranking(a['records'], 'O50_B', 0.00375, 0.075)
    assert {d['row']['name'] for d in ranked} == {'O50_B:REF', 'O50_B:A6'}
    assert {r['name'] for r in unranked} == {'O50_B:B_COMB', 'O50_B:B_M2V2'}
    f, u, layers = RK.em_violations(unranked[0]['em'])
    assert u == 1 and layers == ['10/0']                 # the unresolved check is Metal2 (errata: not Metal3)
    r30, u30 = RK.em_ranking(a['records'], 'O50_B', 0.03, 0.075)
    assert r30 == [] and RK.em_violations(next(r for r in u30 if r['name'] == 'O50_B:REF')['em'])[0] == 637
    # a reference with a different code fingerprint is not comparable
    rows = [dict(r, code_fingerprint='other') if r['recipe'] == 'REF' else r for r in a['records']]
    assert RK.resistance_ranking(rows, 'O50_B', 'expanded', 0.03, 0.075)[0]['dR_measured_ohm'] is None
    assert RK.per_resource(-0.06, dict(total=dict(metal_um2=60.0, cuts=0)))['ohm_per_cut'] is None
    pvm = RK.predicted_vs_measured(ex, None)              # frozen-manifest prediction for the same bytes, labelled
    assert all(x['dR_predicted_ohm'] is not None and x['prediction_label'].startswith('FROZEN_CURRENT_1D_MODEL') for x in pvm)


def test_sensitivity_categories_are_labelled_and_scoped():
    a = PL.archived()
    ref = next(r for r in a['records'] if r['name'] == 'O25_taper:REF' and r['h_um'] == 0.075 and r['I_a'] == 0.03)
    rows = SE.rows_for(ref)
    cats = {}
    for x in rows:
        cats.setdefault(x['category'], []).append(x)
    assert cats['EXACT_PASSIVE'][0]['value_ohm'] is None and 'NOT APPLICABLE' in cats['EXACT_PASSIVE'][0]['note']
    ver = cats['NONLINEAR_VERIFIED']
    assert len(ver) == 1 and ver[0]['quantity'] == 'dR/dln(rho Metal1)' and 'not a geometric shape derivative' in ver[0]['note']
    assert abs(ver[0]['value_ohm'] - 0.02512576169273679) < 1e-12
    assert {x['quantity'] for x in cats['NONLINEAR_PROVISIONAL']} >= {'dR/dln(rho Metal2)', 'dR/dln(rho Metal3)'}
    assert all('frozen' in x['quantity'] for x in cats['FROZEN_CURRENT_SCREENING'])
    # other bytes, current or mesh: no adjoint value at all
    for other in (dict(ref, gds_sha256='0' * 64), dict(ref, I_a=0.00375), dict(ref, h_um=0.15)):
        assert not [x for x in SE.rows_for(other) if x['category'].startswith('NONLINEAR')]
    o50 = next(r for r in a['records'] if r['name'] == 'O50_B:REF' and r['h_um'] == 0.075 and r['I_a'] == 0.03)
    assert not [x for x in SE.rows_for(o50) if x['category'].startswith('NONLINEAR')]
    assert 'NOT' in SE.LOSS_MAP_NOTE


# ------------------------------------------------------------------------------------------------ freshness / export
def test_freshness_and_export(tmp_path):
    pytest.importorskip('klayout')
    p = _prep(tmp_path / 'g', 'O50_B', 'B', ['B_M1', 'B_M2V2'])
    cfg, cs = p['config'], p['candidates']
    ctx = PR.context(cfg, cs)
    assert PR.stale_reasons(ctx, PR.context(cfg, cs), cs) == []
    assert any('configuration' in w for w in PR.stale_reasons(ctx, PR.context(dict(cfg, digest='x'), cs), cs))
    new = cs['O50_B:B_M1']
    man = EX.export_candidate(new, tmp_path / 'out' / 'b_m1.gds', config=cfg)
    assert man['verification']['status'] == 'NOT_VERIFIED' and 'NOT VERIFIED' in man['verification_note']
    assert sha(tmp_path / 'out' / 'b_m1.gds') == new['gds_sha256']
    man = EX.export_candidate(cs['O50_B:B_M2V2'], tmp_path / 'out' / 'b_m2v2.gds', config=cfg)
    assert man['verification']['status'] == 'VERIFIED'
    with pytest.raises(EX.ExportRefused, match='already exists'):
        EX.export_candidate(new, tmp_path / 'out' / 'b_m1.gds')
    with pytest.raises(EX.ExportRefused, match='reference'):
        EX.export_candidate(new, ROOT / REF.REFERENCES['O50_B']['gds'])
    Path(new['gds']).write_bytes(Path(new['gds']).read_bytes() + b'\0')       # stale bytes
    assert any('B_M1' in w for w in PR.stale_reasons(ctx, PR.context(cfg, cs), cs))
    with pytest.raises(EX.ExportRefused, match='stale'):
        EX.export_candidate(new, tmp_path / 'out' / 'b_m1_again.gds')
    with pytest.raises(EX.ExportRefused, match='not exportable'):
        EX.export_candidate(dict(new, status='REJECTED'), tmp_path / 'out' / 'rej.gds')
    for r in REF.REFERENCES.values():                    # references untouched
        assert sha(ROOT / r['gds']) == r['sha256']


# ------------------------------------------------------------------------------------------------ worker lifecycle
def _worker(job, tmp_path):
    from klayout_power_switch_extractor.ui.explorer_job import BackgroundExplorer

    class W(BackgroundExplorer):
        WORKER = 'mlcodesign_worker.py'; PREFIX = 'peoc_mlcodesign_job_'
    script = ROOT / 'klayout_power_switch_extractor/ui/mlcodesign_worker.py'
    return W(dict(job, workdir=str(tmp_path), profile=SC.canonical_profile()), limits=dict(run_seconds=900),
             argv=[sys.executable, str(script)])


def _wait(j, t=600):
    t0 = time.time()
    while time.time() - t0 < t:
        r = j.poll()
        if r is not None:
            return r
        time.sleep(0.3)
    j.stop(grace_s=1.0)
    raise AssertionError('worker did not finish')


def test_worker_prepare_stub_evaluate_cancel_stale(tmp_path, monkeypatch):
    pytest.importorskip('klayout')
    led = ROOT / 'docs/SA-013/pilot/ledger.json'
    h_led = sha(led)
    monkeypatch.setenv('PEOC_CODESIGN_ALLOW_STUB', '1')
    wd = tmp_path / 'w'
    j = _worker(dict(kind='prepare', organisation='O25_taper', contract='A', recipes=['A0', 'A6'], budgets=REF.zero_budget()), wd)
    st, pay = _wait(j); j.cleanup()
    assert st == 'done' and not pay.get('refused'), pay
    cs = pay['candidates']
    assert cs['O25_taper:A6']['status'] == 'NOT_REPRESENTABLE'
    base = dict(kind='evaluate', config=pay['config'], candidates=cs, currents_a=[0.03, 0.00375], h_um=0.15, evaluator='stub')
    # a not-evaluable candidate is refused at the boundary (nothing runs)
    j = _worker(dict(base, names=['O25_taper:A6']), wd)
    st, p = _wait(j); j.cleanup()
    assert st == 'done' and p['refused'] and any('not evaluable' in w for w in p['reasons'])
    # stub lifecycle: no resistance, every point STUB_OK
    j = _worker(dict(base, names=['O25_taper:REF', 'O25_taper:A0']), wd)
    st, p = _wait(j); j.cleanup()
    assert st == 'done' and all(r['status'] == 'STUB_OK' for r in p['results'].values()), p
    assert all(q['R_DS_on_ohm'] is None for r in p['results'].values() for q in r['points'])
    assert PL.session_rows(p['results'], cs) and not RK.resistance_ranking(PL.session_rows(p['results'], cs), 'O25_taper', 'fixed', 0.03, 0.15)
    # scientific accounting refused inside the worker too
    j = _worker(dict(base, names=['O25_taper:REF'], accounting='scientific_verification'), wd)
    st, p = _wait(j); j.cleanup()
    assert st == 'done' and p['refused'] and 'closed' in p['reasons'][0]
    # stale bytes are refused before any evaluation
    g = Path(cs['O25_taper:A0']['gds']); g.write_bytes(g.read_bytes() + b'\0')
    j = _worker(dict(base, names=['O25_taper:A0']), wd)
    st, p = _wait(j); j.cleanup()
    assert p['results']['O25_taper:A0']['status'] == 'STALE_REFUSED'
    # cancellation before the first point
    j = _worker(dict(base, names=['O25_taper:REF'], stub_seconds=5.0), wd)
    Path(j.job['cancel']).write_text('cancel', encoding='utf8')
    st, p = _wait(j); j.cleanup()
    assert st == 'done' and p['cancelled'] and p['results']['O25_taper:REF']['status'] == 'CANCELLED'
    assert sha(led) == h_led                             # the closed pilot ledger is never written


# ------------------------------------------------------------------------------------------------ delivery closure
def test_distribution_contains_every_file_the_workflow_reads():
    sys.path.insert(0, str(ROOT / 'tools')); sys.path.insert(0, str(ROOT / 'tools/packaging'))
    import build_dist
    from klayout_power_switch_extractor.multilayer import proposals
    from klayout_power_switch_extractor.mlcodesign import sensitivity, verification
    names = {n for _, n in build_dist.collect_distribution_files(ROOT)}
    need = [r['gds'] for r in REF.REFERENCES.values()] + [r['recorded'][0] for r in REF.REFERENCES.values()]
    need += [REF.FROZEN_MANIFEST[0], REF.SA010_PILOT[0], REF.NG50_SOURCE, sensitivity.VERIFICATION, sensitivity.ADJOINT,
             Path(proposals.TECH).relative_to(ROOT).as_posix()]
    need += [p.relative_to(ROOT).as_posix() for p in (ROOT / verification.SA013_DIR).glob('*.json')]
    need += [p.relative_to(ROOT).as_posix() for ph in PL.PHASES for p in (ROOT / PL.PILOT / 'records' / ph).glob('*.json')]
    missing = [n for n in need if n not in names]
    assert not missing, missing
