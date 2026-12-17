"""SA-011 CP3 (decision s.2): corrected Checkpoint 2 query and performance accounting from the EXISTING CP2 evidence.

Read only: docs/SA-011/checkpoint2/s*.json and summary.json are not modified, nothing is solved. Writes
docs/SA-011/checkpoint3/cp2_accounting.json with, per fixture:
  * attempted pair queries, connectivity classifications (by class), actual electrical solves by backend, and the backend
    assignment of every query (F contact set vs M outside it);
  * whether the F/M comparison is a SUBSET comparison or a full EQUAL-COVERAGE comparison;
  * which F results have an independently measured M reference (all, subset, or spot checks only);
and for PS_NG50 the full-M runtime as an EXTRAPOLATION from the three measured M checks. The coarse-mesh FVM discrepancies
are listed as measured coarse values (no refined Explorer validation in CP2)."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CP2 = ROOT / 'docs/SA-011/checkpoint2'
OUT = ROOT / 'docs/SA-011/checkpoint3'; OUT.mkdir(parents=True, exist_ok=True)


def main():
    summ = json.loads((CP2 / 'summary.json').read_text(encoding='utf8'))
    fixtures = []
    for f in summ['fixtures']:
        valid = (f.get('classes') or {}).get('VALID_DISTINCT', 0)
        m_pairs = f.get('M_pairs') or 0
        fvm_pairs = f.get('F_vs_M_pairs')
        f_used = f.get('F_set') is not None
        if not f_used:
            cov = 'M only (no F evaluation on this fixture)'
        elif fvm_pairs is None:
            cov = 'F (+M outside the F set); NO full M run; M spot checks only'
        elif fvm_pairs == valid and m_pairs == valid and not f.get('F_excluded'):
            cov = 'EQUAL COVERAGE: every VALID_DISTINCT pair evaluated by F and by M'
        else:
            cov = f'SUBSET: F evaluated {fvm_pairs} of {valid} VALID_DISTINCT pairs (F contact-row budget); M evaluated {m_pairs}'
        fixtures.append(dict(fixture=f['fixture'], stage=f['stage'], attempted_queries=f['pairs'], classifications=f['classes'],
                             valid_distinct=valid, M_solves=m_pairs, F_vs_M_pairs_compared=fvm_pairs, F_vs_M_max_rel=f.get('F_vs_M_max_rel'),
                             F_excluded_candidates=f.get('F_excluded'), F_contact_set=f.get('F_set'), comparison_coverage=cov,
                             S_pairs_compared={k: v['pairs'] for k, v in (f.get('S') or {}).items()}))
    s7 = json.loads((CP2 / 's7.json').read_text(encoding='utf8'))
    mp = s7['map']
    assign = Counter((x['pair_class'], x['status'], 'F' if x['method'] == 'F' else 'M (outside F contact set)') for x in mp)
    checks = s7['M_checks']
    t_mean = sum(c['M_time_s'] for c in checks) / len(checks)
    valid = sum(1 for x in mp if x['pair_class'] == 'VALID_DISTINCT')
    fc = s7['methods']['costs']['F']
    ng50 = dict(
        attempted_pair_queries=len(mp),
        connectivity_classifications=dict(Counter(x['pair_class'] for x in mp)),
        classification_note='DISCONNECTED queries are classified from the operator components; no electrical solve',
        backend_assignment={f'{c} / {s} / {b}': n for (c, s, b), n in sorted(assign.items())},
        electrical_solves=dict(
            F_bordered_pair_solves=sum(1 for x in mp if x['method'] == 'F' and x['pair_class'] == 'VALID_DISTINCT'),
            M_direct_solves_outside_F_set=sum(1 for x in mp if x['method'] != 'F' and x['pair_class'] == 'VALID_DISTINCT'),
            M_spot_checks_of_F_results=len(checks),
            F_setup_rhs_solves=fc['stats']['rhs_solves'], F_grounded_factorisations=fc['stats']['factorisations']),
        F_results_with_independent_M_reference=f'{len(checks)} spot checks (smallest, median, largest F value); the other '
                                               f"{sum(1 for x in mp if x['method'] == 'F' and x['pair_class'] == 'VALID_DISTINCT') - len(checks)} "
                                               'F results have NO independently measured M reference',
        M_spot_checks=checks,
        full_M_runtime=dict(kind='EXTRAPOLATION (not measured)', basis=f'mean of the {len(checks)} measured M check solves '
                            f'({t_mean:.4f} s) x {valid} VALID_DISTINCT queries', estimate_s=t_mean * valid,
                            excludes='assembly (shared with F) and classification'),
        F_measured=dict(setup_s=fc['setup_s'], queries_s=fc['queries_s'], per_query_s=fc['per_query_s']))
    fvm = []
    s1 = json.loads((CP2 / 's1.json').read_text(encoding='utf8')); s2 = json.loads((CP2 / 's2.json').read_text(encoding='utf8'))
    for name, blk in (('gf180_asymmetric_three_cuts', s1['fvm']), ('gf180_parallel_cuts_four', s2['gf180_parallel_cuts_four']['fvm']),
                      ('gf180_l_path_metaltop', s2['gf180_l_path_metaltop']['fvm'])):
        fvm.append(dict(fixture=name, explorer_levels=blk.get('explorer_levels'), fvm_richardson_R=blk.get('richardson_R'),
                        explorer_vs_fvm_richardson_rel=blk.get('explorer_finest_vs_fvm_richardson_rel'),
                        status='MEASURED AT ONE COARSE EXPLORER LEVEL (h = 0.104 um); not a refined Explorer validation'))
    out = dict(schema='peoc.sa011.cp3_cp2_accounting/1', source='docs/SA-011/checkpoint2 (unchanged)', fixtures=fixtures,
               ps_ng50_map=ng50, coarse_fvm=fvm,
               corrections=[
                   'CP2 report rows that said "F vs M" for drain_bus_probes, nmos_ng1, ps_ng10 and explorer_bus_sg13g2 are SUBSET '
                   'comparisons (F contact-row budget), not equal-coverage comparisons.',
                   'PS_NG50: 63 attempted queries = 28 connectivity classifications without a solve + 35 electrical solves '
                   '(33 F bordered + 2 M outside the F set), plus 3 M spot checks; the full-M runtime is an extrapolation.',
                   'Statements that every F result was checked against M apply only to the equal-coverage fixtures (three '
                   'GF180 fixtures); elsewhere only the compared subset or the spot checks have an M reference.',
                   'The FVM discrepancies (-0.17 % to -0.18 %) are coarse-mesh values at h = 0.104 um; the refined Explorer '
                   'validation is the CP3 closeout (docs/SA-011/checkpoint3/closeout.json).'])
    (OUT / 'cp2_accounting.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf8', newline='\n')
    for f in fixtures:
        print(f['fixture'], '|', f['comparison_coverage'])
    print(json.dumps(ng50['electrical_solves']), ng50['full_M_runtime'])


if __name__ == '__main__':
    main()
