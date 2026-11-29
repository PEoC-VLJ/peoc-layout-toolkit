"""SA-007 WP1: machine-readable companion of docs/SA-007/SA-006_ERRATA.md, read only from frozen SA-006 records.

    python tools/sa007/errata_data.py  -> docs/SA-007/evidence/sa006_errata_data.json

No solver is run. Every value is copied from the SA-006 evidence at tag sa006-implementation; the SHA-256 of each
frozen file is recorded and compared with the blob at the tag (immutability check)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV6 = ROOT / 'docs/SA-006/evidence'
OUT = ROOT / 'docs/SA-007/evidence/sa006_errata_data.json'
TAG = 'sa006-implementation'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def at_tag(rel):
    r = subprocess.run(['git', 'show', f'{TAG}:{rel}'], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def load(name):
    return json.loads((EV6 / name).read_text(encoding='utf8'))


def main():
    frozen = {}
    for p in sorted(EV6.rglob('*')):
        if p.is_file():
            rel = p.relative_to(ROOT).as_posix()
            b = p.read_bytes(); t = at_tag(rel)
            frozen[rel] = dict(sha256=sha(b), identical_to_tag=t is not None and sha(t) == sha(b))
    for rel in ('docs/SA-006/REPORT.md',):
        b = (ROOT / rel).read_bytes(); t = at_tag(rel)
        frozen[rel] = dict(sha256=sha(b), identical_to_tag=t is not None and sha(t) == sha(b))
    # uncertainty: exact ratios and budget components
    unc = {}
    for bench in ('PS_NG50', 'PS_NG200'):
        d = load(f'test_i_uncertainty_{bench}.json')
        for k, c in d['comparisons'].items():
            b = c['budget']
            unc[f'{bench}:{k}'] = dict(improvement_finest=c['improvement_finest'], budget_total=b['total'],
                                       budget_components={x: b[x] for x in ('mesh', 'reference', 'setpoint', 'geometry_quantisation')},
                                       mesh_share=b['mesh'] / b['total'] if b['total'] else None,
                                       ratio_to_budget=c['ratio_to_budget'], verdict=c['verdict'], sign_stable=c['sign_stable'])
    reported = {'PS_NG200:R1_vs_uniform@I_ref': 2040, 'PS_NG200:R1_vs_taper_SA005@I_ref': 170,
                'PS_NG200:R2_vs_uniform@I_ref': 1200, 'PS_NG200:R2_vs_taper_SA005@I_ref': 510,
                'PS_NG200:Elow2_vs_uniform@I_ref': 1530, 'PS_NG200:Elow2_vs_taper_SA005@I_ref': 420}
    ratio_corr = {k: dict(reported_in_SA006_REPORT=v, exact=unc[k]['ratio_to_budget'], rounded_exact=round(unc[k]['ratio_to_budget']))
                  for k, v in reported.items()}
    # sensitivity: what was sampled
    raw = load('verify_sensitivity_PS_NG200.json')['results']
    layouts = sorted({k.split(':')[0] for k in raw}); scen = sorted({k.split(':')[1] for k in raw})
    currents = sorted({p['I_target_a'] for v in raw.values() for p in v.get('points', []) if 'I_target_a' in p})
    ok = sum(1 for v in raw.values() for p in v.get('points', []) if p.get('status') == 'OK')
    summ = load('test_j_sensitivity_summary_PS_NG200.json')['rows']
    gains = [r[k] for r in summ if r['scenario'] != 'nominal' for k in ('R2_vs_taper', 'Elow2_vs_taper')]
    sens = dict(layouts=layouts, scenarios=scen, n_scenarios_excluding_nominal=len(scen) - 1, layout_scenario_records=len(raw),
                currents_a=currents, ok_points=ok, mesh_um=0.15, sampling='one at a time + 4 correlated PDK MOS corners; no combined '
                'BEOL/MOS corners, no other candidates', gain_vs_taper_range_excl_nominal=[min(gains), max(gains)],
                nominal_scenario_R_at_h0p15={k: v for k, v in summ[0]['R'].items()},
                note_44=('"44 new computations" was a campaign progress figure (entries computed in the resumed session); it is not '
                         'a quantity of the frozen record. The record holds 52 layout x scenario entries (4 x 13).'),
                temperature_note='125 C scenarios evaluate R at 125 C (BEOL reference values or TC1) and screen EM against the '
                                 'published reference limits: not a validated 125 C lifetime rule.')
    # search tables: 'best feasible f' semantics
    srch = {}
    for bench in ('PS_NG50', 'PS_NG200'):
        for s in ('R1', 'R2', 'Eref2', 'Elow2'):
            r = load(f'search_{bench}_{s}.json')['result']
            inc = r.get('incumbent') or {}; bv = r.get('best_valid') or {}; bf = r.get('best_feasible') or {}
            srch[f'{bench}:{s}'] = dict(termination=r['termination'], classification=r['classification'],
                                        distinct=r['distinct_evaluations'], budget=r['budget'],
                                        incumbent_f=(inc.get('score') or {}).get('f'), best_valid_f=(bv.get('score') or {}).get('f'),
                                        best_feasible_f=(bf.get('score') or {}).get('f') if bf else None,
                                        incumbent_feasible_flag=(inc.get('score') or {}).get('feasible'),
                                        problem=(r.get('problem') or {}).get('kind'),
                                        feasible_flag_meaning=('Problem R: feasible = electrically and geometrically valid (no EM '
                                                               'constraint)' if (r.get('problem') or {}).get('kind') == 'R' else
                                                               'Problem E: EM-feasible in the declared Metal3 scope at the search current'))
    # leakage: NG1000 assumption string vs recorded currents
    tr = load('transfer_PS_NG1000.json')
    leak = []
    for k, v in tr['results'].items():
        for p in (v.get('run') or {}).get('points', []):
            leak.append(abs(p.get('I_G_a') or 0) + abs(p.get('I_B_a') or 0))
    leakage = dict(ng1000_assumption_string=tr['cutset']['I_ref']['assumption'], ng1000_recorded_max_IG_plus_IB_a=max(leak),
                   sa006_report_max_over_526_points_a=3.4e-8,
                   correction='The source-side bound needs |I_S| >= I_D - |I_G| - |I_B| for every design; a sample maximum is not '
                              'a bound over the domain. Replaced by the drain-side proof (drain_cutset_proof.json), which needs only '
                              'the prescribed drain current.')
    out = dict(schema='peoc.sa007.sa006_errata/1', tag=TAG, frozen_files=frozen,
               all_frozen_identical_to_tag=all(v['identical_to_tag'] for v in frozen.values()),
               uncertainty=unc, ratio_corrections=ratio_corr, sensitivity=sens, searches=srch, leakage=leakage)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    print('frozen files', len(frozen), 'identical', out['all_frozen_identical_to_tag'])
    for k, v in ratio_corr.items():
        print(k, v['reported_in_SA006_REPORT'], '->', round(v['exact'], 1))
    print(json.dumps({k: v for k, v in sens.items() if k not in ('note_44', 'temperature_note')}, indent=0))
    for k, v in srch.items():
        print(k, v)
    print(leakage)
    for k, v in unc.items():
        if 'taper' in k:
            print(k, f"{v['improvement_finest']:.5%}", f"{v['budget_total']:.2e}", v['budget_components'], round(v['ratio_to_budget'], 1), v['verdict'])


if __name__ == '__main__':
    main()
