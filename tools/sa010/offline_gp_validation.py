"""SA-010 offline surrogate validation on the historical SA-006 archive (declared validation problem; no electrical solve).

Phase 1 (--freeze-split): canonical physical geometry = Metal3 geometry hash of the archived record (every operating point
of a geometry stays with it). Stratified by case, the geometries are permuted with numpy default_rng(20261203) and cut
60 / 20 / 20 (train / validation / test, floor for train and validation, rest test). The uniform design is the physics
anchor of the residual model (its solve is the common initialisation, as in the online method C) and is excluded from
the split. The manifest is written once (refuses to overwrite) and committed before any fit.
Phase 2 (--fit): per case, on the TRAIN set only:
  direct    GP on R_ON(I_ref)
  residual  GP on R_ON - R_phys, R_phys = R_uniform + R_s / I^2 sum_k q_k (1/h_k - 1/h_uniform,k), q_k from the uniform
            solve (station_weights, both nets), R_s Metal3 sheet resistance of the canonical profile
  physics   R_phys alone (no fit), and the train mean (constant)
Inputs: the 23 common-family variables (4-station archive heights repeated 5x = the exact 20-station representation),
normalised by the declared bounds. GP: gp_service.py in the isolated environment, seed 20261203.
Selection rule (preregistered): on VALIDATION, the lower RMSE between direct and residual; within 5 % of each other, the
lower mean negative log predictive density. TEST metrics are computed once, after selection, for both GP variants.
Labels are the archived values (h 0.15, SA-006 code); they test the surrogate, not the current solver.
Output: docs/SA-010/pilot/offline_split_manifest.json, docs/SA-010/pilot/offline_gp_validation.json"""
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402
from klayout_power_switch_extractor.optimisation import sa010_methods as M  # noqa: E402

OUT = ROOT / 'docs/SA-010/pilot'; OUT.mkdir(parents=True, exist_ok=True)
MANIFEST = OUT / 'offline_split_manifest.json'
SEED = 20261203
CASES = ('PS_NG50', 'PS_NG200')
RS_M3 = 0.088                         # Metal3 RSMET3 target (canonical profile), checked against the stack below


def records(case):
    out = []
    for f in sorted((ROOT / f'validation/sa006/{case}/cache').glob('*.json')):
        r = json.loads(f.read_text(encoding='utf8'))
        if r.get('status') != 'OK' or not r.get('points') or r['points'][0].get('R_DS_on_ohm') is None:
            continue
        out.append(r)
    return out


def vec20(design):
    k = 20 // len(design['h']['S'])
    return [float(v) for v in design['h']['S'] for _ in range(k)] + [float((design.get('e', {}).get('S') or {}).get(g, 0.0))
                                                                         for g in ('near', 'mid', 'far')]


def uniform_hash(case):
    su = G.recognise(ROOT / f'Examples/sa005_benchmarks/{case}.gds')
    return su, G.generate(su, M.FAMILY20, G.uniform_design(su, M.FAMILY20)).geometry_hash


def freeze():
    if MANIFEST.exists():
        raise SystemExit(f'{MANIFEST} exists: the split is frozen')
    man = dict(schema='peoc.sa010.offline_split/1', seed=SEED, fractions=[0.6, 0.2, 0.2], grouping='Metal3 geometry hash (canonical physical '
               'geometry); all operating points of a geometry in one partition', stratified_by='case', anchor_excluded='uniform', cases={})
    for case in CASES:
        _, uh = uniform_hash(case)
        recs = records(case)
        hashes = sorted({r['geometry_hash'] for r in recs} - {uh})
        perm = np.random.default_rng(SEED).permutation(len(hashes))
        n = len(hashes); ntr = int(math.floor(0.6 * n)); nva = int(math.floor(0.2 * n))
        order = [hashes[i] for i in perm]
        man['cases'][case] = dict(anchor_uniform=uh, anchor_in_archive=any(r['geometry_hash'] == uh for r in recs), n=n,
                                  train=sorted(order[:ntr]), validation=sorted(order[ntr:ntr + nva]), test=sorted(order[ntr + nva:]))
    data = json.dumps(man, indent=1).encode('utf8')
    MANIFEST.write_bytes(data)
    print('frozen', hashlib.sha256(data).hexdigest(), {c: (len(v['train']), len(v['validation']), len(v['test'])) for c, v in man['cases'].items()})


def metrics(y, m, s):
    y, m = np.asarray(y, float), np.asarray(m, float)
    e = m - y
    if s is None:                                   # deterministic predictor: no predictive distribution
        return dict(n=int(len(y)), rmse=float(np.sqrt(np.mean(e ** 2))), mae=float(np.mean(np.abs(e))), max_abs=float(np.max(np.abs(e))),
                    bias=float(np.mean(e)))
    s = np.asarray(s, float)
    s = np.maximum(s, 1e-300)
    z = e / s
    nlpd = float(np.mean(0.5 * np.log(2 * np.pi * s ** 2) + 0.5 * z ** 2))
    return dict(n=int(len(y)), rmse=float(np.sqrt(np.mean(e ** 2))), mae=float(np.mean(np.abs(e))), max_abs=float(np.max(np.abs(e))),
                nlpd=nlpd, coverage_68=float(np.mean(np.abs(z) <= 1.0)), coverage_95=float(np.mean(np.abs(z) <= 1.96)),
                z_std=float(np.std(z)), mean_sd=float(np.mean(s)))


def fit():
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    assert abs(load_canonical().conductor_by_gds(M.METAL3).sheet_resistance_ohm_sq - RS_M3) < 1e-12
    man_bytes = MANIFEST.read_bytes(); man = json.loads(man_bytes)
    res = dict(schema='peoc.sa010.offline_gp_validation/1', manifest_sha256=hashlib.sha256(man_bytes).hexdigest(), seed=SEED,
               definition=__doc__.split('Output:')[0], cases={})
    for case in CASES:
        su, uh = uniform_hash(case)
        sp = M.CommonSpace(su)
        recs = {r['geometry_hash']: r for r in records(case)}
        ur = recs[uh]
        I = float(ur['points'][0]['I_target_a']) if ur['points'][0].get('I_target_a') else float(ur['settings']['currents_a'][0])
        q = M.station_weights(ur, su, M.FAMILY20)
        h_u = vec20(ur['candidate']['design'])[:20]
        R_u = float(ur['points'][0]['R_DS_on_ohm'])
        phys = lambda v: R_u + M.separable_delta_r(q, h_u, v[:20], RS_M3 / I ** 2)
        part = {k: [(vec20(recs[h]['candidate']['design']), float(recs[h]['points'][0]['R_DS_on_ohm'])) for h in man['cases'][case][k]]
                for k in ('train', 'validation', 'test')}
        Xtr = M.normalise(sp, [v for v, _ in part['train']]); ytr = [r for _, r in part['train']]
        out = dict(I_ref_a=I, R_uniform_ohm=R_u, q_uniform=q.tolist(), sizes={k: len(v) for k, v in part.items()}, models={})
        preds = {}
        for mode in ('direct', 'residual'):
            base = (lambda v: 0.0) if mode == 'direct' else phys
            yt = [r - base(v) for v, r in part['train']]
            Xall = M.normalise(sp, [v for v, _ in part['validation'] + part['test']])
            g = M.gp_subprocess(Xtr, yt, Xall, SEED)
            if g.get('status') != 'OK':
                out['models'][mode] = dict(status=g.get('status'), error=g.get('error')); continue
            nv = len(part['validation'])
            mv = [base(v) + m for (v, _), m in zip(part['validation'] + part['test'], g['mean'])]
            preds[mode] = (mv[:nv], g['std'][:nv], mv[nv:], g['std'][nv:])
            out['models'][mode] = dict(status='OK', kernel=g['kernel'], log_marginal_likelihood=g['log_marginal_likelihood'], fit_s=g['fit_s'],
                                       warnings=g['warnings'], versions=g['versions'],
                                       train=metrics(ytr, [base(v) + m for (v, _), m in zip(part['train'], g['train_mean'])], g['train_std']),
                                       validation=metrics([r for _, r in part['validation']], preds[mode][0], preds[mode][1]))
        yv = [r for _, r in part['validation']]
        out['models']['physics_only'] = dict(validation=metrics(yv, [phys(v) for v, _ in part['validation']], None),
                                             note='deterministic, uncalibrated separable header model; no predictive distribution')
        out['models']['train_mean'] = dict(validation=metrics(yv, [float(np.mean(ytr))] * len(yv), [float(np.std(ytr))] * len(yv)))
        ok = [m for m in ('direct', 'residual') if out['models'].get(m, {}).get('status') == 'OK']
        if len(ok) == 2:
            a, b = (out['models'][m]['validation'] for m in ('direct', 'residual'))
            if abs(a['rmse'] - b['rmse']) <= 0.05 * min(a['rmse'], b['rmse']):
                sel = 'direct' if a['nlpd'] < b['nlpd'] else 'residual'; rule = 'RMSE within 5 %: lower NLPD'
            else:
                sel = 'direct' if a['rmse'] < b['rmse'] else 'residual'; rule = 'lower validation RMSE'
        else:
            sel, rule = (ok[0] if ok else None), 'only one model fitted'
        out['selected'] = dict(model=sel, rule=rule)
        yte = [r for _, r in part['test']]
        for m in ok:                                  # computed once, after selection
            out['models'][m]['test'] = metrics(yte, preds[m][2], preds[m][3])
        out['models']['physics_only']['test'] = metrics(yte, [phys(v) for v, _ in part['test']], None)
        out['models']['train_mean']['test'] = metrics(yte, [float(np.mean(ytr))] * len(yte), [float(np.std(ytr))] * len(yte))
        res['cases'][case] = out
        print(case, 'selected', sel, {m: (round(out['models'][m]['validation']['rmse'] * 1e3, 4), round(out['models'][m].get('test', {}).get('rmse', float('nan')) * 1e3, 4))
                                      for m in out['models'] if 'validation' in out['models'][m]}, '(RMSE mOhm val, test)')
    (OUT / 'offline_gp_validation.json').write_bytes(json.dumps(res, indent=1, default=str).encode('utf8'))


if __name__ == '__main__':
    freeze() if '--freeze-split' in sys.argv else fit()
