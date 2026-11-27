"""Test J: coupled 10-finger PSP/PEX regression with SG13G2 spec values (sensitivity study).

Same fixture, bias, LVS, PSP card and coupling as SA-001 (multifinger, bottom Source
pad). Only the passive layer values change: archived illustrative profile vs the
canonical SG13G2 Rev. 1.2 target values. The complete coupled problem is re-solved.

    python tools/sa002/run_test_j.py   -> docs/SA-002/evidence/test_j.json
Raw run folders: validation/sa002/test_j/ (untracked).
"""
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.geometry.connectivity import get_starter_rules  # noqa: E402

LEGACY = ROOT / 'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json'


def spec_profile(dest):
    """Legacy profile document with an explicit electrical_network from the canonical stack.
    Same conductor/cut set as the archived run (IHP starter rules), only values differ."""
    profile = json.loads(LEGACY.read_text(encoding='utf8'))
    stack = load_canonical()
    el = stack.electrical()
    rules = get_starter_rules('IHP SG13G2')
    el['layers'] = {g: el['layers'][g] for g in rules['conductors']}
    el['bridges'] = [b for b in el['bridges'] if b['cut'] in {r['via'] for r in rules['bridges']}]
    profile['electrical_network'] = el
    profile['profile_id'] = 'sa002_test_j_spec_rev1p2_target'
    dest.write_text(json.dumps(profile, indent=1), encoding='utf8')
    return dest, el


def run(label, profile_path, mesh_um, out):
    from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
    from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
    from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
    b = load_backend_config(ROOT / 'validation/dev4/backend.json')
    backend = MultifingerPspBackend(b.pdk_root, executable=b.executable, osdi=b.osdi, expected_version=b.expected_version,
                                    osdi_build_manifest=b.osdi_build_manifest, runtime_artifacts=b.runtime_artifacts)
    config = json.loads((ROOT / 'Examples/constructed_dev5/constructed_connected.json').read_text())
    config['gds'] = str(ROOT / 'Examples/constructed_dev5' / config['gds'])
    config['technology_profile'] = str(profile_path)
    config['mesh_target_um'] = mesh_um
    y = -0.8
    config['external_contacts']['S']['polygon_um'] = [[-1.5, y], [-1.25, y], [-1.25, y + .2], [-1.5, y + .2]]
    out.mkdir(parents=True, exist_ok=True)
    (out / 'config.json').write_text(json.dumps(config))
    klayout = str(Path.home() / 'AppData/Roaming/KLayout/klayout_app.exe')
    t0 = time.perf_counter()
    request, ports, _ = build_multifinger_pilot(out / 'config.json', backend.pdk_root, klayout, out / 'prep', backend)
    result = backend.solve_dc(request, out / 'dc', external_ports=ports)
    bus = result.get('physical_bus_summary', {})
    fingers = [dict(device_id=f['device_id'], id_a=f['currents_a']['D'], vgs_v=f['vgs_v'], vds_v=f['vds_v'])
               for f in result['fingers']]
    ids = [f['id_a'] for f in fingers]
    return dict(label=label, mesh_um=mesh_um, status=result['status'], I_D_a=result['terminal_current_a'],
                R_on_secant_ohm=result['terminal_secant_resistance_ohm'],
                metal_loss_w=sum(bus.get('layer_power_w', {}).values()), metal_loss_by_layer_w=bus.get('layer_power_w'),
                via_loss_w=bus.get('via_power_w'), via_count=bus.get('via_count'),
                passive_power_w=result.get('passive_power_w'), device_power_w=result.get('device_power_w'),
                kcl=result.get('kcl_relative_error'), power_error=result.get('power_relative_error'),
                fingers=fingers, finger_current_spread=(max(ids) - min(ids)) / (sum(ids) / len(ids)),
                vgs_range_v=[min(f['vgs_v'] for f in fingers), max(f['vgs_v'] for f in fingers)],
                vds_range_v=[min(f['vds_v'] for f in fingers), max(f['vds_v'] for f in fingers)],
                network_sha256=result.get('network_sha256'), profile_sha256=result.get('profile_sha256'),
                wall_s=time.perf_counter() - t0)


def main():
    base = ROOT / 'validation/sa002/test_j'
    base.mkdir(parents=True, exist_ok=True)
    spec_path, el = spec_profile(base / 'spec_profile.json')
    rows = []
    for mesh in (0.2, 0.1):
        for label, prof in (('archived_illustrative', LEGACY), ('sg13g2_spec_target', spec_path)):
            out = base / f'{label}_h{mesh}_{int(time.time())}'
            row = run(label, prof, mesh, out)
            rows.append(row)
            print(label, mesh, row['I_D_a'], row['R_on_secant_ohm'], row['metal_loss_w'], row['via_loss_w'], flush=True)
    dest = ROOT / 'docs/SA-002/evidence'; dest.mkdir(parents=True, exist_ok=True)
    (dest / 'test_j.json').write_text(json.dumps(dict(
        classification='Sensitivity study on a constructed, non-fabrication-ready fixture. Not silicon validation.',
        fixture='Examples/constructed_dev5/constructed_five_source_vias.gds, bottom Source pad, mos_tt, 27 C, VG=1 V, VD=50 mV',
        spec_electrical_network=el, rows=rows), indent=2))


if __name__ == '__main__':
    main()
