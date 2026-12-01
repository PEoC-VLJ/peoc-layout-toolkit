"""SA-008 demonstration fixture (new file; existing examples are not modified).

    python tools/sa008/make_demo_fixtures.py -> Examples/library/demo/split_marker_terminal.gds

Metal1 strip 10 x 4 um; probe A drawn as TWO marker boxes 1 nm apart (9000/0), probe B a full-width box (9001/0).
The mesh bridges the 1 nm gap, so the represented patch is not one-to-one with the drawn pieces: the extraction is refused
with FOOTPRINT_TOPOLOGY (no number) - the F-C2 safeguard. Merging the two boxes into one gives a normal result."""
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'Examples/library/demo/split_marker_terminal.gds'


def main():
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('SPLIT_MARKER_DEMO')
    top.shapes(ly.layer(8, 0)).insert(db.DBox(0, 0, 10, 4))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(1, 1, 2, 3)); top.shapes(ly.layer(9000, 0)).insert(db.DBox(2.001, 1, 3, 3))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    opt = db.SaveLayoutOptions(); opt.write_timestamp = False          # reproducible bytes
    ly.write(str(OUT), opt)
    print(OUT)


if __name__ == '__main__':
    main()
