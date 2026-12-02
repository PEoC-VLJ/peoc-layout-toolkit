"""Registry of verified analysis configurations for the delivered example layouts (recognised by SHA-256).

    python tools/sa008/make_example_registry.py -> Examples/library/configs/example_registry.json

The dialog recognises an example (or an unmodified copy of it) by the file hash and OFFERS these settings; it never
applies them silently and verifies them against the actual markers before use. Expected values are the verified results."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'Examples/library/configs/example_registry.json'
PASSIVE = dict(mode='passive', marker_a='9000/0', layer_a='Metal2', marker_b='9001/0', layer_b='Metal1', mesh_um=0.1, current_ma=1.0)
MOS = dict(mode='mosfet', marker_a='9000/0', layer_a=None, marker_b='9001/0', layer_b=None, gate='9002/0', body='9003/0',
           vds=0.1, vgs=1.2, vbs=0.0, temperature=27.0, corner='mos_tt', segments='contacts', mesh_um=0.15)
ENTRIES = [
    ('Examples/sa002_demo/drain_bus_probes.gds', 'Passive drain-bus example (probe A on the Metal2 bus, probe B on one Metal1 finger)',
     PASSIVE, 'R = 8.171 Ohm'),
    ('Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds', 'Passive drain-bus example, Metal2 widened by 0.1 um per side',
     PASSIVE, 'R = 8.116 Ohm'),
    ('Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', 'NMOS, 1 finger, W 5 um, L 0.13 um', MOS, 'R_DS(on) = 141.5 Ohm, I_D = 706.5 uA'),
    ('Examples/sa003_nmos/NMOS_NG10_W5_L013.gds', 'NMOS, 10 fingers, W 5 um, L 0.13 um', MOS, None),
    ('Examples/sa005_benchmarks/PS_NG10.gds', 'Power switch PS_NG10 (Metal3 optimisation supported)', MOS, None),
    ('Examples/sa005_benchmarks/PS_NG50.gds', 'Power switch PS_NG50 (Metal3 optimisation supported)', MOS, None),
    ('Examples/sa005_benchmarks/PS_NG200.gds', 'Power switch PS_NG200 (Metal3 optimisation supported; large: minutes)', MOS, None),
]


def main():
    rows = []
    for rel, title, settings, expected in ENTRIES:
        p = ROOT / rel
        rows.append(dict(file=rel, sha256=hashlib.sha256(p.read_bytes()).hexdigest(), title=title, settings=settings, expected=expected))
    for p in sorted((ROOT / 'Examples/sa006_results').glob('*.gds')):
        rows.append(dict(file=str(p.relative_to(ROOT)).replace('\\', '/'), sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                         title=f'Optimised Metal3 design {p.stem} (SA-006 result; provenance .json beside it)', settings=MOS, expected=None))
    OUT.write_text(json.dumps(dict(schema='peoc.example_registry/1', note=__doc__.split('\n\n')[1], examples=rows), indent=1), encoding='utf8')
    print(len(rows), 'entries ->', OUT)


if __name__ == '__main__':
    main()
