"""SA-006 search campaign for one benchmark (declared problems, budgets and starts).

    python tools/sa006/campaign.py PS_NG50 [R1,R2,Eref2,Elow2]

Every candidate is evaluated at (I_ref, I_low) with the partitioned backend at h = 0.15 um;
searches of one benchmark share one strict cache (a later search re-uses earlier evaluations
at no budget cost). Output: docs/SA-006/evidence/search_<bench>_<problem>.json (result, full
archive, CPU/wall) and validation/sa006/<bench>/<problem>/ (candidate GDS, cache, progress)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, BENCH, EVID, RAW, BUDGET, currents, save, load, CpuSampler  # noqa: E402
from klayout_power_switch_extractor.optimisation import workflow  # noqa: E402

PROBLEMS = dict(R1=dict(stage=1, problem='R', point=0), R2=dict(stage=2, problem='R', point=0),
                Eref2=dict(stage=2, problem='E', point=0), Elow2=dict(stage=2, problem='E', point=1))
NG = 3                                    # stage-2 groups


def best_vec(bench, prob, stage):
    r = load(f'search_{bench}_{prob}.json')
    if not r:
        return None
    res = r['result']
    pick = res.get('best_feasible') if PROBLEMS[prob]['problem'] == 'E' and res.get('best_feasible') else res.get('incumbent')
    if not pick:
        return None
    v = list(pick['vec'])
    if PROBLEMS[prob]['stage'] == 1 and stage == 2:
        v += [0.0] * NG
    if PROBLEMS[prob]['stage'] == 2 and stage == 1:
        return None
    return v


def starts_for(bench, prob):
    st = PROBLEMS[prob]['stage']
    out = []
    order = dict(R1=[], R2=['R1'], Eref2=['R2', 'R1'], Elow2=['R2', 'Eref2', 'R1'])[prob]
    for p in order:
        v = best_vec(bench, p, st)
        if v:
            out.append((f'best_{p}', v))
    if bench == 'PS_NG200':                       # same WA and header area as PS_NG50: vectors transfer directly
        for p in [prob] + order:
            v = best_vec('PS_NG50', p, st)
            if v:
                out.append((f'PS_NG50_best_{p}', v))
    seen, uniq = set(), []
    for lab, v in out:
        k = tuple(round(x, 6) for x in v)
        if k not in seen:
            seen.add(k); uniq.append((lab, v))
    return uniq


def main(bench, probs):
    for prob in probs:
        cfgp = PROBLEMS[prob]
        wd = RAW / bench / prob
        cfg = dict(gds=str(BENCH / f'{bench}.gds'), workdir=str(wd), stage=cfgp['stage'], problem=cfgp['problem'], point=cfgp['point'],
                   currents_a=list(currents(bench)), budget=BUDGET[bench], cache_dir=str(RAW / bench / 'cache'),
                   label=f'{bench}_{prob}', extra_starts=starts_for(bench, prob), progress=str(wd / 'progress.json'))
        cpu = CpuSampler()
        res = workflow.run(cfg)
        cost = cpu.stop()
        archive = json.loads((wd / 'archive.json').read_text(encoding='utf8')) if (wd / 'archive.json').is_file() else []
        save(f'search_{bench}_{prob}.json', dict(config=cfg, result=res, archive=archive, cost=cost))
        print(bench, prob, res.get('termination'), res.get('classification'), res.get('distinct_evaluations'),
              (res.get('incumbent') or {}).get('score'), round(cost['wall_s']), flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2].split(',') if len(sys.argv) > 2 else list(PROBLEMS))
