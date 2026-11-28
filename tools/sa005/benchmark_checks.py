"""SA-005 Test J: matched-geometry constraints of the optimisation benchmark pairs.

    python tools/sa005/benchmark_checks.py   -> docs/SA-005/evidence/test_j_benchmark_constraints.json

For each (uniform, taper) pair: every layer other than Metal3 must be identical (XOR empty, flat),
the probe footprints and LVS labels identical, the Metal3 area equal within the GDS grid
tolerance, and the via counts equal. Metal areas are reported per physical layer."""
import json
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / 'Examples/sa005_benchmarks'
EVID = ROOT / 'docs/SA-005/evidence'
NAMES = {(1, 0): 'Activ', (5, 0): 'GatPoly', (6, 0): 'Cont', (8, 0): 'Metal1', (19, 0): 'Via1', (10, 0): 'Metal2', (29, 0): 'Via2',
         (30, 0): 'Metal3', (14, 0): 'pSD', (8, 25): 'Metal1 text', (10, 25): 'Metal2 text', (30, 25): 'Metal3 text',
         (9000, 0): 'D marker', (9001, 0): 'S marker', (9002, 0): 'G marker', (9003, 0): 'B marker'}


_KEEP = []


def flat(path):
    ly = db.Layout(); ly.read(str(path)); top = ly.top_cell()
    regs = {}
    for li in ly.layer_indexes():
        info = ly.get_info(li)
        r = db.Region(top.begin_shapes_rec(li)); r.merge()   # materialise before the layout goes out of scope
        regs[(info.layer, info.datatype)] = r.dup()
    texts = {}
    for li in ly.layer_indexes():
        info = ly.get_info(li)
        it = top.begin_shapes_rec(li)
        while not it.at_end():
            if it.shape().is_text():
                t = it.shape().text.transformed(it.trans())
                texts.setdefault((info.layer, info.datatype), []).append((t.string, t.x, t.y))
            it.next()
    _KEEP.append(ly)
    return ly.dbu, regs, texts


def compare(a, b, modified=(30, 0)):
    dbu, ra, ta = flat(BENCH / f'{a}.gds')
    _, rb, tb = flat(BENCH / f'{b}.gds')
    layers = sorted(set(ra) | set(rb))
    rows = {}
    ok = True
    for ld in layers:
        A = ra.get(ld, db.Region()).merged(); B = rb.get(ld, db.Region()).merged()
        x = A ^ B
        same = x.is_empty()
        rows[f'{ld[0]}/{ld[1]} {NAMES.get(ld, "")}'.strip()] = dict(area_um2=[A.area() * dbu ** 2, B.area() * dbu ** 2], polygons=[A.count(), B.count()],
                                                                   xor_area_um2=x.area() * dbu ** 2, identical=same,
                                                                   modified_layer=ld == modified)
        if ld != modified and not same:
            ok = False
    m3a, m3b = (r[modified].merged().area() * dbu ** 2 for r in (ra, rb))
    grid_tol = 2 * 0.005 * 0.005 * 4 * 2 * 10       # documented: <= one 5 nm grid quantum per staircase vertex (generous)
    texts_same = ta == tb
    via = {n: [ra[ld].count(), rb[ld].count()] for ld, n in (((19, 0), 'Via1'), ((29, 0), 'Via2'))}
    return dict(pair=[a, b], modified_layer='30/0 Metal3', layers=rows, all_other_layers_identical=ok, labels_identical=texts_same,
                metal3_area_um2=[m3a, m3b], metal3_area_difference_um2=abs(m3a - m3b), metal3_area_tolerance_um2=grid_tol,
                metal3_area_equal=abs(m3a - m3b) <= grid_tol, via_counts=via, via_arrays_identical=via['Via1'][0] == via['Via1'][1] and
                via['Via2'][0] == via['Via2'][1] and rows['29/0 Via2']['identical'] and rows['19/0 Via1']['identical'],
                verdict='MATCHED' if ok and texts_same and abs(m3a - m3b) <= grid_tol else 'NOT_MATCHED',
                definitions='identical = flat XOR of merged shapes is empty; Metal3 tolerance from the 5 nm drawing grid of the '
                            'staircase vertices')


if __name__ == '__main__':
    out = dict(schema='peoc.sa005_benchmark_constraints/1', pairs=[compare('PS_NG50', 'PS_NG50_TAPER'), compare('PS_NG200', 'PS_NG200_TAPER')])
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / 'test_j_benchmark_constraints.json').write_text(json.dumps(out, indent=1))
    for p in out['pairs']:
        print(p['pair'], p['verdict'], p['metal3_area_um2'], p['metal3_area_difference_um2'], p['via_counts'], p['labels_identical'])
