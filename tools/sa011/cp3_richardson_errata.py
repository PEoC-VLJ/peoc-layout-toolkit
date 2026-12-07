"""SA-011 final passive acceptance s.2: versioned corrected derived record for the CP3 Richardson extrapolations.

Reads docs/SA-011/checkpoint3/closeout.json (UNCHANGED; it keeps the original, wrong-sign extrapolations and every raw
resistance) and writes docs/SA-011/checkpoint3/closeout_corrected_v2.json with, for every refinement sequence, the
original and the corrected Richardson estimate and, for A-B, the corrected relative discrepancy vs the FVM reference.
No electrical solve is run: only the recorded R values are post-processed (klayout_power_switch_extractor.explorer
.convergence.richardson)."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.explorer.convergence import FORMULA, richardson  # noqa: E402

SRC = ROOT / 'docs/SA-011/checkpoint3/closeout.json'
OUT = ROOT / 'docs/SA-011/checkpoint3/closeout_corrected_v2.json'


def main():
    raw = SRC.read_bytes()
    c = json.loads(raw)
    out = dict(schema='peoc.sa011.cp3_closeout_corrected/2', supersedes_derived_fields_of=dict(
        path='docs/SA-011/checkpoint3/closeout.json', sha256=hashlib.sha256(raw).hexdigest(), first_commit='0e21694'),
        decision='docs/directives/SA-011_final_passive_acceptance.md s.2', formula=FORMULA,
        erratum='the original post-processing added (R_medium - R_fine)/(2**p - 1) to R_fine (wrong sign); observed '
                'orders and every raw resistance are unaffected', electrical_rerun=False, cases={})
    for case in ('C1_three_cut', 'C1_l_path'):
        blk = c[case]
        rec = {}
        for pair, seq in blk['sequences'].items():
            lv = [tuple(x) for x in seq['levels']]
            new = richardson(lv)
            old = seq['richardson']
            r = dict(levels=lv, original=dict(status=old.get('status'), observed_order=old.get('observed_order'),
                                              R_extrapolated=old.get('R_extrapolated')),
                     corrected=dict(status=new['status'], observed_order=new.get('observed_order'),
                                    R_extrapolated=new.get('R_extrapolated'), reason=new.get('reason')))
            fv = seq.get('vs_fvm')
            if fv:
                ref = fv['fvm_richardson_R']
                r['vs_fvm'] = dict(fvm_richardson_R=ref, finest_rel=fv['finest_rel'],
                                   extrapolated_rel_original=fv.get('extrapolated_rel'),
                                   extrapolated_rel_corrected=(new['R_extrapolated'] - ref) / ref if new['status'] == 'EXTRAPOLATED' else None,
                                   target_abs_rel=fv['target_abs_rel'],
                                   extrapolated_within_target=(abs(new['R_extrapolated'] - ref) / ref <= fv['target_abs_rel'])
                                   if new['status'] == 'EXTRAPOLATED' else None)
            rec[pair] = r
        out['cases'][case] = dict(fixture=blk['fixture'], sequences=rec)
    OUT.write_text(json.dumps(out, indent=1) + '\n', encoding='utf8', newline='\n')
    for case, blk in out['cases'].items():
        for pair, r in blk['sequences'].items():
            print(case, pair, r['corrected']['status'], r['corrected'].get('observed_order'), r['corrected'].get('R_extrapolated'),
                  (r.get('vs_fvm') or {}).get('extrapolated_rel_corrected'))


if __name__ == '__main__':
    main()
