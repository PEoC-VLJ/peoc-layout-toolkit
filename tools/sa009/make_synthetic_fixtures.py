"""SA-009 test D fixtures (original, project licence): an unrecognised two-metal layout drawn on the synthetic profile's
layers (211/0 lower metal, 212/0 cut, 213/0 upper metal) and the identical topology on GF180MCU layer numbers
(34/0 Metal1, 35/0 Via1, 36/0 Metal2) for the remapping test. Asymmetric 2-D: L-shaped lower metal, two cuts, a wider
upper strap. Output: Examples/sa009/synthetic/*.gds"""
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'Examples/sa009/synthetic'; OUT.mkdir(parents=True, exist_ok=True)
LOWER = [(0, 0, 6.5, 0.78), (5.72, 0, 6.5, 3.9)]          # L-shaped lower metal
UPPER = [(5.2, 3.12, 11.7, 4.42)]                         # upper strap, 1.3 um wide
CUTS = [(5.85, 3.25, 6.11, 3.51), (5.85, 3.77, 6.11, 4.03)]
A = (0, 0, 0.52, 0.78)                                     # over the lower metal only
B = (11.18, 3.12, 11.7, 4.42)                              # over the upper metal only


def write(name, lower, cut, upper):
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('UNRECOGNISED_TWO_METAL')
    for r in LOWER:
        top.shapes(ly.layer(*lower)).insert(db.DBox(*r))
    for r in UPPER:
        top.shapes(ly.layer(*upper)).insert(db.DBox(*r))
    for r in CUTS:
        top.shapes(ly.layer(*cut)).insert(db.DBox(*r))
    top.shapes(ly.layer(9000, 0)).insert(db.DBox(*A)); top.shapes(ly.layer(9001, 0)).insert(db.DBox(*B))
    p = OUT / name
    if not p.is_file():                  # SA-009-C1: never rewrite an existing original fixture
        ly.write(str(p))
    return p


if __name__ == '__main__':
    print(write('two_metal_synthetic_layers.gds', (211, 0), (212, 0), (213, 0)))
    print(write('two_metal_gf180_layers.gds', (34, 0), (35, 0), (36, 0)))
