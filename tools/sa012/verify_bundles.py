"""SA-012 scoped DRC/LVS verification bundles (pinned IHP decks through tools/sa003/drc_lvs.py, unchanged).

    python tools/sa012/verify_bundles.py NAME[,NAME...] [--gds path --cdl path]

One bundle = main DRC + density + antenna + LVS on the actual GDS. Device/routing DRC is reported separately from the
chip-level density/fill rules (isolated test cell). The LVS extracted netlist is parsed for every device's w, l, ng, m
(PCell width convention and multiplicity audit). Bundles are counted in docs/SA-012/ledger.json (decision s.5: up to
10 initial + 8 finalist bundles). Output: docs/SA-012/checkpoint2/drc_lvs_<NAME>.json."""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/sa003'))
sys.path.append(str(ROOT / "tools/sa012"))
from drc_lvs import run_drc, run_lvs  # noqa: E402
from ledger import Ledger  # noqa: E402

EVID = ROOT / 'docs/SA-012/checkpoint2'
WORK = ROOT / 'validation/sa012/drc_lvs'


def devices(netlist_text):
    out = []
    for line in netlist_text.splitlines():
        m = re.match(r'^\s*[MX]\S*\s+(.*)$', line, re.I)
        if not m or 'nmos' not in line.lower():
            continue
        pars = dict((k.lower(), v) for k, v in re.findall(r'(\w+)=([^\s]+)', line))
        out.append(pars)
    return out


def bundle(name, gds, cdl, kind='initial', cell=None, charge=True):
    cell = cell or name                                   # top cell of the GDS (= CDL subckt); name labels the bundle
    evid = dict(initial=EVID, finalist=ROOT / 'docs/SA-012/checkpoint3', corrective=ROOT / 'docs/SA-012/corrective')[kind]
    if charge:                                            # the corrective campaign charges its own ledger (caller)
        led = Ledger.open()
        led.charge('drc_lvs_bundles_' + kind, 1, f'{name}')
    t0 = time.time(); d = run_drc(gds, cell, WORK / name / 'drc', timeout=3600); t_drc = time.time() - t0
    t0 = time.time(); l = run_lvs(gds, cdl, cell, WORK / name / 'lvs', timeout=3600); t_lvs = time.time() - t0
    ext = l.get('extracted_netlist')
    txt = ext if ext and '\n' in ext else (Path(ext).read_text(errors='replace') if ext and Path(ext).is_file() else '')
    devs = devices(txt)
    rec = dict(bundle=name, cell=cell, gds_sha256=__import__('hashlib').sha256(Path(gds).read_bytes()).hexdigest(), kind=kind, gds=str(Path(gds).relative_to(ROOT)).replace('\\', '/'),
               drc={k: v for k, v in d.items() if k not in ('main', 'density', 'antenna')},
               drc_decks={k: {kk: vv for kk, vv in d[k].items() if kk != 'report'} for k in ('main', 'density', 'antenna')},
               lvs={k: v for k, v in l.items() if k != 'report'}, wall_s=dict(drc=t_drc, lvs=t_lvs),
               extracted_devices=dict(count=len(devs), parameter_sets=sorted({json.dumps({k: v for k, v in p.items() if k in ('w', 'l', 'ng', 'm', 'nf', 'as', 'ad', 'ps', 'pd')}, sort_keys=True) for p in devs})),
               classification=('isolated device test cell: device/routing DRC clean' if d['clean_device_and_routing'] else
                               'device/routing DRC violations present') + '; chip-level density/fill excluded (not a fabrication-ready chip)')
    evid.mkdir(parents=True, exist_ok=True)
    (evid / f'drc_lvs_{name}.json').write_text(json.dumps(rec, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    print(name, 'DRC clean' if d['clean_device_and_routing'] else d['device_and_routing_violations'], 'LVS', l['match'],
          rec['extracted_devices'], round(t_drc), round(t_lvs), flush=True)
    return rec


if __name__ == '__main__':
    names = sys.argv[1].split(',')
    kind = 'finalist' if '--finalist' in sys.argv else 'initial'
    for n in names:
        if '--gds' in sys.argv:
            g = Path(sys.argv[sys.argv.index('--gds') + 1]).resolve(); c = Path(sys.argv[sys.argv.index('--cdl') + 1]).resolve()
        else:
            g = (ROOT / f'Examples/sa012/{n}.gds').resolve(); c = g.with_suffix('.cdl')
        bundle(n, g, c, kind)
