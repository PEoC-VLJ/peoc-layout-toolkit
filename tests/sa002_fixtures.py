"""GDS fixture builders for the SA-002 acceptance tests (geometry in um)."""
from pathlib import Path
import klayout.db as db

from klayout_power_switch_extractor.profiles.canonical import illustrative_stack, load_canonical

M1, M2, V1 = '8/0', '10/0', '19/0'
ACTIV, CONT = '1/0', '6/0'
PA, PB = '9000/0', '9001/0'


def unit_stack(rs1=1.0, rs2=1.0, rvia=10.0):
    """Round-number stack for exact network checks (SG13G2 layer numbers)."""
    return illustrative_stack('unit_test', {'Metal1': (M1, rs1), 'Metal2': (M2, rs2)},
                              {'Via1': (V1, 'Metal1', 'Metal2', rvia)},
                              semiconductor={'Activ': ACTIV}, semiconductor_cuts={'Cont': CONT},
                              note='round numbers for analytical tests')


def sg13g2():
    return load_canonical()


def box(x0, y0, x1, y1):
    return (x0, y0, x1, y1)


def write_gds(path, shapes, *, dbu=0.001, child=None, instances=()):
    """shapes: {'l/d': [box,...]} in the top cell. child: {'l/d': [box,...]} placed
    by instances [(DCplxTrans, nx, ny, dx_um, dy_um)]."""
    ly = db.Layout(); ly.dbu = dbu
    top = ly.create_cell('TOP')

    def put(cell, spec):
        for ld, boxes in spec.items():
            li = ly.layer(*map(int, ld.split('/')))
            for b in boxes:
                cell.shapes(li).insert(db.DBox(*b))
    put(top, shapes)
    if child:
        c = ly.create_cell('CHILD'); put(c, child)
        for trans, nx, ny, dx, dy in instances:
            if nx == 1 and ny == 1:
                top.insert(db.DCellInstArray(c.cell_index(), trans))
            else:
                top.insert(db.DCellInstArray(c.cell_index(), trans, db.DVector(dx, 0), db.DVector(0, dy), nx, ny))
    ly.write(str(path))
    return Path(path)
