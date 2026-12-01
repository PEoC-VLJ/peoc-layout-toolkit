"""SA-008 Test E attribution: conformity of the terminal/landing patches of drain_bus_probes under the OLD code
(b42bd2e worktree), measured with the NEW gate module loaded from this checkout by file path.

    python tools/sa008/attribute_passive.py        (runs itself in the old worktree)
    -> docs/SA-008/evidence/test_e_attribution_passive.json"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = ROOT / 'validation/sa008/worktree_b42bd2e'


def child():
    sys.path.insert(0, str(WT))
    import klayout.db as db
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec, _pieces
    import klayout_power_switch_extractor.resistance.probe_extraction as pe
    spec = importlib.util.spec_from_file_location('fpc_new', ROOT / 'klayout_power_switch_extractor/resistance/footprint_conformity.py')
    fpc = importlib.util.module_from_spec(spec); spec.loader.exec_module(fpc)
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    captured = {}
    orig = pe._footprint_check

    def spy(system, terminals):
        captured['system'] = system; captured['terminals'] = terminals
        return orig(system, terminals)
    pe._footprint_check = spy
    out = {}
    for h in (0.1,):
        r = extract_probe_resistance(str(src), load_canonical(), ProbeSpec('9000/0', 'Metal2'), ProbeSpec('9001/0', 'Metal1'),
                                     mesh_size_um=h, keep_fields=True)
        net = r['_field'].network
        sysm = captured['system']
        terms = {n: dict(row=idx, layer=p['gds'], layer_name=p['layer'], pieces=_pieces(p['footprint'])) for n, (idx, p) in captured['terminals'].items()}
        conf = fpc.check(sysm, terms, fpc.landing_patches(net, sysm))
        out[f'h{h}'] = dict(R_old_ohm=r['resistance']['R_eff_ohm'], old_footprint_check=r['footprint_check'],
                            new_gate_on_old_mesh={n: {k: t[k] for k in ('status', 'intended_area_um2', 'represented_area_um2',
                                                                         'max_piece_symmetric_difference_relative', 'model_merged_landings')}
                                                  for n, t in conf['terminals'].items()})
    return out


if __name__ == '__main__':
    if '--child' in sys.argv:
        print(json.dumps(child()))
    else:
        if not WT.exists():
            subprocess.run(['git', 'worktree', 'add', '--detach', str(WT), 'b42bd2e'], cwd=ROOT, check=True)
        r = subprocess.run([sys.executable, __file__, '--child'], cwd=str(WT), env=dict(os.environ, PYTHONPATH=str(WT)),
                           capture_output=True, text=True, check=True)
        data = json.loads(r.stdout.strip().splitlines()[-1])
        new = json.loads((ROOT / 'docs/SA-008/evidence/test_e_nonregression_new.json').read_text(encoding='utf8'))
        data['R_new_ohm'] = new['passive']['R_ohm']
        data['relative_change'] = abs(data['R_new_ohm'] / data['h0.1']['R_old_ohm'] - 1)
        (ROOT / 'docs/SA-008/evidence/test_e_attribution_passive.json').write_text(json.dumps(data, indent=1), encoding='utf8')
        print(json.dumps(data, indent=1))
