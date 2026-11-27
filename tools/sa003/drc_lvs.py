"""Run the pinned, unmodified IHP SG13G2 DRC and LVS decks (PDK 5e6d592) in KLayout batch.

    python tools/sa003/drc_lvs.py Examples/sa003_nmos/NMOS_NG10_W5_L013.gds

DRC: third_party/ihp_sg13g2_drc/tech/drc/ihp-sg13g2.drc (tables 'main'), rule values
from the PDK's sg13g2_tech_mod.json (the deck's own default), flat mode.
LVS: third_party/ihp_sg13g2/lvs/sg13g2.lvs with the reference .cdl, flat mode,
disable_tap_extraction=true (the PDK's documented option: ptap1 ties are connected
but not extracted as devices, so the schematic needs no tap instances).
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KLAYOUT = Path.home() / 'AppData/Roaming/KLayout/klayout_app.exe'
DRC_DECK = ROOT / 'third_party/ihp_sg13g2_drc/tech/drc/ihp-sg13g2.drc'
DRC_JSON = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json'
LVS_DECK = ROOT / 'third_party/ihp_sg13g2/lvs/sg13g2.lvs'

# Rule categories that cannot apply to an isolated device test cell (chip-level
# density windows / fill). Reported separately, never hidden.
CHIP_LEVEL = re.compile(r'^(AFil|GFil|M\dFil|MFil|TM\dFil|M\d\.j|M\d\.k|M1\.j|M1\.k|TM\d\.c|TM\d\.d|.*density.*|Pas\.|LBE|Seal|Pad)', re.I)


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _run(cmd, cwd, timeout):
    env = dict(os.environ, KLAYOUT_HOME=str(Path(cwd) / 'klayout_home'))
    (Path(cwd) / 'klayout_home').mkdir(exist_ok=True)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)


def _deck(deck, gds, cell, out, name, timeout):
    report = out / f'{cell}_{name}.lyrdb'
    cmd = [str(KLAYOUT), '-b', '-r', str(deck), '-rd', f'input={gds}', '-rd', f'topcell={cell}', '-rd', f'report={report}',
           '-rd', f'log={out / (name + ".log")}', '-rd', 'run_mode=flat', '-rd', f'drc_json={DRC_JSON}']
    run = _run(cmd, out, timeout)
    (out / f'{name}_stdout.log').write_text(run.stdout + run.stderr, encoding='utf8')
    if run.returncode != 0 or not report.is_file():
        raise RuntimeError(f'DRC {name} run failed ({run.returncode}); see {out}')
    root = ET.parse(report).getroot()
    rules = [c.findtext('name') for c in root.iter('category')]
    counts = {}
    for item in root.iter('item'):
        cat = item.findtext('category').strip("'")
        counts[cat] = counts.get(cat, 0) + 1
    return dict(deck=str(Path(deck).relative_to(ROOT)), deck_sha256=sha256(deck), report=str(report), rules_checked=len(rules), violations=counts)


def run_drc(gds, cell, out_dir, timeout=1200):
    """Main table (device + routing rules), then the density and antenna decks.
    Density windows apply to a full chip, not an isolated test cell: they are reported
    as a separate, explicitly scoped category, never dropped."""
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    before = sha256(gds)
    main = _deck(DRC_DECK, gds, cell, out, 'main', timeout)
    density = _deck(DRC_DECK.parent / 'rule_decks/density.drc', gds, cell, out, 'density', timeout)
    antenna = _deck(DRC_DECK.parent / 'rule_decks/antenna.drc', gds, cell, out, 'antenna', timeout)
    if sha256(gds) != before:
        raise IOError('GDS changed during DRC')
    device = {k: v for k, v in {**main['violations'], **antenna['violations']}.items() if not CHIP_LEVEL.match(k)}
    chip = {k: v for k, v in {**main['violations'], **density['violations'], **antenna['violations']}.items() if CHIP_LEVEL.match(k)}
    return dict(main=main, density=density, antenna=antenna, rule_values=str(DRC_JSON.relative_to(ROOT)),
                rule_values_sha256=sha256(DRC_JSON), gds_sha256=before, cell=cell,
                device_and_routing_violations=device, chip_level_density_fill_violations=chip,
                clean_device_and_routing=not device, klayout_sha256=sha256(KLAYOUT),
                scope=('Density/fill windows (chip-level) cannot apply to an isolated device test cell; their violations are '
                       'listed in chip_level_density_fill_violations and are not part of the device/routing verdict.'))


def run_lvs(gds, cdl, cell, out_dir, timeout=1200):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    before = sha256(gds)
    report = out / f'{cell}.lvsdb'
    cmd = [str(KLAYOUT), '-b', '-r', str(LVS_DECK), '-rd', f'input={gds}', '-rd', f'schematic={cdl}', '-rd', f'topcell={cell}',
           '-rd', f'report={report}', '-rd', f'log={out / "lvs.log"}', '-rd', f'target_netlist={out / (cell + "_extracted.cir")}',
           '-rd', 'run_mode=flat', '-rd', 'disable_tap_extraction=true']
    run = _run(cmd, out, timeout)
    text = run.stdout + run.stderr
    (out / 'lvs_stdout.log').write_text(text, encoding='utf8')
    if sha256(gds) != before:
        raise IOError('GDS changed during LVS')
    match = "Congratulations! Netlists match" in text
    mismatch = "Netlists don't match" in text
    if run.returncode not in (0, 1) or not (match or mismatch):
        raise RuntimeError(f'LVS run failed ({run.returncode}); see {out}')
    ext = out / (cell + '_extracted.cir')
    return dict(deck=str(LVS_DECK.relative_to(ROOT)), deck_sha256=sha256(LVS_DECK), gds_sha256=before, cdl=str(cdl), cdl_sha256=sha256(cdl),
                cell=cell, match=match and not mismatch, report=str(report), extracted_netlist=ext.read_text() if ext.is_file() else None,
                options=dict(run_mode='flat', disable_tap_extraction=True), klayout_sha256=sha256(KLAYOUT))


if __name__ == '__main__':
    gds = Path(sys.argv[1]).resolve(); cell = gds.stem
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix='peoc_drclvs_'))
    d = run_drc(gds, cell, out / 'drc')
    print(json.dumps({k: v for k, v in d.items() if 'violations' in k or k == 'clean_device_and_routing'}, indent=1))
    print({k: d[k]['rules_checked'] for k in ('main', 'density', 'antenna')})
    l = run_lvs(gds, gds.with_suffix('.cdl'), cell, out / 'lvs')
    print('LVS match', l['match']); print(l['extracted_netlist'])
