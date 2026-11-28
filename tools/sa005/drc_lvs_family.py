"""Pinned IHP DRC (main, density, antenna) + LVS for the SA-005 benchmark family.

    python tools/sa005/drc_lvs_family.py [NAME,...] [workdir]

Uses tools/sa003/drc_lvs.py unchanged (flat mode, disable_tap_extraction=true). Writes
docs/SA-005/evidence/drc_lvs_<NAME>.json. Device/routing DRC is reported separately from the
chip-level density/fill rules, which cannot apply to an isolated test cell."""
import json, sys, time, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sa003'))
from drc_lvs import run_drc, run_lvs, ROOT  # noqa: E402

BENCH = ROOT / 'Examples/sa005_benchmarks'
EVID = ROOT / 'docs/SA-005/evidence'

if __name__ == '__main__':
    names = sys.argv[1].split(',') if len(sys.argv) > 1 else ['PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG200_TAPER', 'PS_NG50_TAPER', 'PS_NG1000']
    wd = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix='peoc_drc5_'))
    EVID.mkdir(parents=True, exist_ok=True)
    for name in names:
        gds = BENCH / f'{name}.gds'
        t0 = time.time(); d = run_drc(gds, name, wd / name / 'drc', timeout=7200); t_drc = time.time() - t0
        t0 = time.time(); l = run_lvs(gds, gds.with_suffix('.cdl'), name, wd / name / 'lvs', timeout=7200); t_lvs = time.time() - t0
        rec = dict(cell=name, gds=str(gds.relative_to(ROOT)), drc={k: v for k, v in d.items() if k not in ('main', 'density', 'antenna')},
                   drc_decks={k: {kk: vv for kk, vv in d[k].items() if kk != 'report'} for k in ('main', 'density', 'antenna')},
                   lvs={k: v for k, v in l.items() if k != 'report'}, wall_s=dict(drc=t_drc, lvs=t_lvs),
                   classification=('isolated device test cell: device/routing DRC clean' if d['clean_device_and_routing'] else
                                   'device/routing DRC violations present') + '; chip-level density/fill excluded (not a fabrication-ready chip)')
        (EVID / f'drc_lvs_{name}.json').write_text(json.dumps(rec, indent=1, default=str))
        print(name, 'DRC clean' if d['clean_device_and_routing'] else d['device_and_routing_violations'], 'LVS', l['match'],
              round(t_drc), round(t_lvs), flush=True)
