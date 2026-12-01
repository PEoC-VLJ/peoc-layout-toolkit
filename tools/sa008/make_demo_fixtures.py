"""Final delivery: demonstration copy with changed conductor geometry (new file; the original is never modified).

    python tools/sa008/make_demo_fixtures.py
    -> Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds   (Metal2 sized +0.1 um per side)

Expected passive R (A 9000/0 Metal2, B 9001/0 Metal1, h 0.1 um): 8.116 Ohm vs 8.171 Ohm for the original."""
import hashlib
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
OUT = ROOT / 'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds'


def main():
    h0 = hashlib.sha256(SRC.read_bytes()).hexdigest()
    ly = db.Layout(); ly.read(str(SRC)); top = ly.top_cell(); li = ly.layer(10, 0)
    m2 = db.Region(top.begin_shapes_rec(li)).sized(int(round(0.1 / ly.dbu)))
    for c in ly.each_cell():
        c.shapes(li).clear()
    top.shapes(li).insert(m2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    opt = db.SaveLayoutOptions(); opt.write_timestamp = False
    ly.write(str(OUT), opt)
    assert hashlib.sha256(SRC.read_bytes()).hexdigest() == h0
    if '--check' in sys.argv:
        sys.path.insert(0, str(ROOT))
        from klayout_power_switch_extractor.profiles.canonical import load_canonical
        from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
        for p in (SRC, OUT):
            r = extract_probe_resistance(str(p), load_canonical(), ProbeSpec('9000/0', 'Metal2'), ProbeSpec('9001/0', 'Metal1'), mesh_size_um=0.1)
            print(p.name, r['status'], r['resistance']['R_eff_ohm'])
    print(OUT, hashlib.sha256(OUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
