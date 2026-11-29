"""SA-006 Test J: sensitivity scenarios of the NG200 baselines and finalists (R at I_ref, relative to the nominal of the
same layout; improvement vs the manual taper per scenario; EM at I_low).   python tools/sa006/sens_summary.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load, save
d = load('verify_sensitivity_PS_NG200.json')['results']
tags = ['uniform', 'taper_SA005', 'R2', 'Elow2']
scen = sorted({k.split(':', 1)[1] for k in d}, key=lambda s: (s != 'nominal', s))
R = lambda t, s, k=0: (d.get(f'{t}:{s}') or {}).get('points', [{}, {}])[k].get('R_DS_on_ohm')
E = lambda t, s: (d.get(f'{t}:{s}') or {}).get('points', [{}, {}])[1]
out = dict(rows=[])
print('| scenario | ' + ' | '.join(f'{t} R [ohm]' for t in tags) + ' | R2 vs taper | Elow2 vs taper | Elow2 EM @I_low (max) | taper EM @I_low (max) |')
print('|' + '---|' * (len(tags) + 5))
for s in scen:
    r = {t: R(t, s) for t in tags}
    row = dict(scenario=s, R=r, rel_to_nominal={t: (r[t] / R(t, 'nominal') - 1) if r[t] and R(t, 'nominal') else None for t in tags},
               R2_vs_taper=1 - r['R2'] / r['taper_SA005'] if r['R2'] and r['taper_SA005'] else None,
               Elow2_vs_taper=1 - r['Elow2'] / r['taper_SA005'] if r['Elow2'] and r['taper_SA005'] else None,
               em_low={t: (E(t, s).get('em_status'), E(t, s).get('em_max')) for t in tags})
    out['rows'].append(row)
    f = lambda x: '-' if x is None else f'{x:.6f}'
    p = lambda x: '-' if x is None else f'{100 * x:+.3f} %'
    print(f"| {s} | " + ' | '.join(f(r[t]) + (f" ({p(row['rel_to_nominal'][t])})" if s != 'nominal' else '') for t in tags)
          + f" | {p(row['R2_vs_taper'])} | {p(row['Elow2_vs_taper'])} | {row['em_low']['Elow2'][0]} {row['em_low']['Elow2'][1] or 0:.3f} | "
            f"{row['em_low']['taper_SA005'][0]} {row['em_low']['taper_SA005'][1] or 0:.3f} |")
save('test_j_sensitivity_summary_PS_NG200.json', out)
