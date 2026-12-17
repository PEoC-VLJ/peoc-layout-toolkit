"""SA-013 WP6 software-equivalence check (operational accounting; not a scientific operating point, not charged to any
ledger): the Multilayer & Via co-design worker path (mlcodesign.job.compute, fem_psp) re-evaluates the O50_B reference at
the pilot baseline point (30 mA, h 0.15 um) and must reproduce the archived pilot record on the same code fingerprint.
Writes docs/SA-013/wp6/equivalence.json.  Usage: python tools/sa013/wp6_equivalence.py"""
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.mlcodesign import references as REF  # noqa: E402
from klayout_power_switch_extractor.mlcodesign.job import compute  # noqa: E402
from klayout_power_switch_extractor.mlcodesign.scope import canonical_profile  # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    led = ROOT / 'docs/SA-013/pilot/ledger.json'
    h_led = sha(led)
    wd = Path(tempfile.mkdtemp(prefix='peoc_wp6_eq_'))
    prof = canonical_profile()
    p = compute(dict(kind='prepare', organisation='O50_B', contract='A', recipes=['A6'], budgets=REF.zero_budget(), workdir=str(wd), profile=prof))
    t = time.time()
    e = compute(dict(kind='evaluate', config=p['config'], candidates=p['candidates'], names=['O50_B:REF'], currents_a=[0.03], h_um=0.15,
                     timeout_s=1800, workdir=str(wd), profile=prof))
    wall = time.time() - t
    r = e['results']['O50_B:REF']
    pt = {k: v for k, v in r['points'][0].items() if not k.startswith('_')} if r.get('points') else {}
    arch = json.loads((ROOT / 'docs/SA-013/pilot/records/baseline/O50_B_REF.json').read_text())
    ap = arch['points'][0]
    out = dict(schema='peoc.sa013.wp6_equivalence/1', purpose=__doc__.split('\n')[0], accounting=e['accounting'],
               candidate='O50_B:REF', gds_sha256=r.get('gds_sha256'), I_a=0.03, h_um=0.15, status=r.get('status'),
               R_ohm=pt.get('R_DS_on_ohm'), archived_R_ohm=ap['R_DS_on_ohm'], archived_record='docs/SA-013/pilot/records/baseline/O50_B_REF.json',
               abs_difference_ohm=(pt.get('R_DS_on_ohm') - ap['R_DS_on_ohm']) if pt.get('R_DS_on_ohm') is not None else None,
               code_fingerprint=(e.get('fingerprints') or {}).get('code'), archived_code_fingerprint=(arch.get('fingerprints') or {}).get('code'),
               triangles=(r.get('mesh') or {}).get('triangles'), archived_triangles=(arch.get('mesh') or {}).get('triangles'),
               em_status=(pt.get('em') or {}).get('status'), archived_em_status=(ap.get('em') or {}).get('status'),
               kcl=pt.get('kcl_max_relative'), power_balance=pt.get('power_balance_relative'), wall_s=wall,
               reference_check=r.get('reference_check'), pilot_ledger_unchanged=sha(led) == h_led)
    out['verdict'] = 'EQUIVALENT' if (out['status'] == 'OK' and out['abs_difference_ohm'] is not None and abs(out['abs_difference_ohm']) < 1e-9
                                      and out['code_fingerprint'] == out['archived_code_fingerprint']
                                      and out['triangles'] == out['archived_triangles'] and out['pilot_ledger_unchanged']) else 'NOT_EQUIVALENT'
    d = ROOT / 'docs/SA-013/wp6'; d.mkdir(parents=True, exist_ok=True)
    (d / 'equivalence.json').write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main()
