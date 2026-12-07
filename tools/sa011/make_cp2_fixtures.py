"""SA-011 Checkpoint 2: original project-generated fixture for discovery, hierarchy and via validation.

One geometry, written with the layer numbers of three profiles (identical coordinates):
    sg13g2     lower Metal2 10/0, cut Via2 29/0, upper Metal3 30/0
    gf180      lower Metal2 36/0, cut Via2 38/0, upper Metal3 42/0       (verified GF180MCU 1P6M profile)
    synthetic  lower 211/0, cut 212/0, upper 213/0                        (imported SYNTHETIC passive profile, SA-009)
Contents (um): lower bus (0,0)-(20,4) with a 45-degree chamfer at (20,3)-(19,4) and a hole (8,1.5)-(10,2.5); upper strap
(6,0)-(26,4) plus extension (23,4)-(26,6.5); three via columns of 0.2 um cuts (x = 7.0, 13.0 straddling the x = 13 slice
edge used in tests, 17.0; y = 0.5 ... 3.5 pitch 0.5); hierarchical cell PAD (upper 3 x 3 um square, label 'P' at (0.5, 0))
instanced with rotation 90 and mirror at (24.5, 7.5); a floating upper island (30,0)-(32,2); a rectangle on the
unsupported layer 999/0; markers 9000/0 (lower, (0,0.5)-(1,3.5)) and 9001/0 (upper, (24,7)-(25,8)). Label layer: 30/25
for SG13G2 (Metal3 text), 250/0 for the other two (declared, not a process layer). Unlabelled for discovery purposes:
the grid mode uses no label. Never overwrites an existing file. Output: Examples/sa011/<profile>/explorer_bus.gds and
Examples/sa011/generation.json (SHA-256 of every file).
"""
import hashlib
import json
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'Examples' / 'sa011'
MAPS = dict(sg13g2=dict(lower=(10, 0), cut=(29, 0), upper=(30, 0), label=(30, 25)),
            gf180=dict(lower=(36, 0), cut=(38, 0), upper=(42, 0), label=(250, 0)),
            synthetic=dict(lower=(211, 0), cut=(212, 0), upper=(213, 0), label=(250, 0)))
VIA_X = (7.0, 13.0, 17.0)
VIA_Y = tuple(0.5 + 0.5 * k for k in range(7))


def build(m):
    ly = db.Layout(); ly.dbu = 0.001
    top = ly.create_cell('TOP'); pad = ly.create_cell('PAD')
    L = {k: ly.layer(*v) for k, v in m.items()}
    lower = db.DPolygon([db.DPoint(*p) for p in ((0, 0), (20, 0), (20, 3), (19, 4), (0, 4))])
    lower.insert_hole([db.DPoint(*p) for p in ((8, 1.5), (10, 1.5), (10, 2.5), (8, 2.5))])
    top.shapes(L['lower']).insert(lower)
    top.shapes(L['upper']).insert(db.DBox(6, 0, 26, 4))
    top.shapes(L['upper']).insert(db.DBox(23, 4, 26, 6.5))
    for x in VIA_X:
        for y in VIA_Y:
            top.shapes(L['cut']).insert(db.DBox(x - 0.1, y - 0.1, x + 0.1, y + 0.1))
    pad.shapes(L['upper']).insert(db.DBox(-1.5, -1.5, 1.5, 1.5))
    pad.shapes(L['label']).insert(db.DText('P', db.DTrans(db.DVector(0.5, 0.0))))
    top.insert(db.DCellInstArray(pad.cell_index(), db.DCplxTrans(1.0, 90.0, True, db.DVector(24.5, 7.5))))
    top.shapes(L['upper']).insert(db.DBox(30, 0, 32, 2))
    top.shapes(ly.layer(999, 0)).insert(db.DBox(0, 5, 2, 7))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(0, 0.5, 1, 3.5))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(24, 7, 25, 8))
    return ly


def main():
    rec = dict(generator='tools/sa011/make_cp2_fixtures.py', note='original project fixtures; constructed, not fabrication-ready',
               files={})
    for name, m in MAPS.items():
        p = OUT / name / 'explorer_bus.gds'
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.is_file():
            opt = db.SaveLayoutOptions(); opt.write_context_info = False
            ly = build(m)
            ly.write(str(p), opt)
        rec['files'][f'{name}/explorer_bus.gds'] = dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                                                       layers={k: f'{v[0]}/{v[1]}' for k, v in m.items()})
    (OUT / 'generation.json').write_text(json.dumps(rec, indent=1, sort_keys=True) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(rec, indent=1))


if __name__ == '__main__':
    sys.exit(main())
