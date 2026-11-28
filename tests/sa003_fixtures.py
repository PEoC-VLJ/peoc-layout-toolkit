"""SA-003 test helpers: pinned backend, an INDEPENDENT hand-netlist ngspice runner,
cached official LVS recognition, and analytic ladder geometry."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
EX = ROOT / 'Examples/sa003_nmos'
NG10 = EX / 'NMOS_NG10_W5_L013.gds'
NG1 = EX / 'NMOS_NG1_W5_L013.gds'
KLAYOUT = Path.home() / 'AppData/Roaming/KLayout/klayout_app.exe'
BACKEND = ROOT / 'validation/dev4/backend.json'


def runtime_or_skip():
    from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime, BackendUnavailable
    try:
        rt = PspRuntime(BACKEND); rt.verify(); return rt
    except (BackendUnavailable, FileNotFoundError) as exc:
        if os.environ.get('PEOC_REQUIRE_PSP'):   # dedicated acceptance run (SA-004 s.12): never a silent skip
            pytest.fail(f'RUNTIME_UNAVAILABLE: pinned ngspice/PSP backend required for scientific verification: {exc}')
        pytest.skip(f'pinned ngspice/PSP backend unavailable: {exc}')


def klayout_or_skip():
    if not KLAYOUT.is_file():
        if os.environ.get('PEOC_REQUIRE_PSP'):
            pytest.fail('KLAYOUT_UNAVAILABLE: official LVS requires the KLayout executable in the acceptance run')
        pytest.skip('KLayout executable unavailable for official LVS')


def hand_ngspice(netlist_text, prints, workdir):
    """Independent reference runner: literal netlist text, own driver, own parsing.
    Uses only the pinned executable/OSDI/model-card files named in backend.json."""
    cfg = json.loads(BACKEND.read_text()); base = BACKEND.parent
    exe = (base / cfg['ngspice']['path']).resolve(); osdi = (base / cfg['osdi']['path']).resolve()
    models = (base / cfg['pdk_root']).resolve() / 'ngspice/models'
    out = Path(workdir); out.mkdir(parents=True, exist_ok=True)
    for p in models.glob('*.lib'):
        shutil.copyfile(p, out / p.name)
    shutil.copyfile(osdi, out / 'psp103.osdi')
    (out / 'ref.cir').write_text(netlist_text.strip() + '\n.end\n', encoding='ascii')
    drv = ['* ref driver', '.control', 'pre_osdi psp103.osdi', 'source ref.cir', 'op', 'set numdgt=15'] + [f'print {p}' for p in prints] + ['quit', '.endc', '.end']
    (out / 'drv.cir').write_text('\n'.join(drv) + '\n', encoding='ascii'); (out / 'spinit').write_text('')
    env = dict(os.environ, SPICE_USERINIT_DIR=str(out), SPICE_SCRIPTS=str(out))
    run = subprocess.run([str(exe), '-n', '-b', 'drv.cir'], cwd=out, env=env, capture_output=True, text=True, timeout=120)
    vals = {}
    for m in re.finditer(r'^\s*(\S+)\s*=\s*([-+0-9.eE]+)\s*$', run.stdout, re.M):
        vals[m.group(1).lower()] = float(m.group(2))
    missing = [p for p in prints if p.lower() not in vals]
    assert not missing, f'reference run missing {missing}: {run.stdout[-1500:]}'
    return vals


HEADER = """* hand reference
.lib "cornerMOSlv.lib" mos_tt
.temp 27
.options reltol=1e-9 abstol=1e-15 vntol=1e-12
"""

_LVS_CACHE = {}


def lvs_records(gds, tmp_root):
    """Official LVS recognition + terminal geometry, cached per GDS for the session."""
    from klayout_power_switch_extractor.geometry.ihp_lvs import IhpLvsRunner
    from klayout_power_switch_extractor.geometry.multifinger_ports import terminal_geometry
    key = str(gds)
    if key not in _LVS_CACHE:
        klayout_or_skip()
        out = Path(tmp_root) / f'lvs_{Path(gds).stem}'
        rec = IhpLvsRunner(ROOT / 'third_party/ihp_sg13g2', KLAYOUT).recognize(gds, out, top_cell=Path(gds).stem)
        recs = terminal_geometry(out / 'recognition.json', out / 'layout.lvsdb', ROOT / 'third_party/ihp_sg13g2')
        _LVS_CACHE[key] = (out, rec, recs)
    return _LVS_CACHE[key]
