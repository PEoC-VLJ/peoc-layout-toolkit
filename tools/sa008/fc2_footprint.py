"""SA-008 WP2 / Test C: terminal-footprint conformity (F-C2), before and after the fix.

    python tools/sa008/fc2_footprint.py --label before|after -> docs/SA-008/evidence/test_c_footprint_<label>.json

Fixtures in validation/sa008/fc2 (regenerable). Gate and metric: docs/SA-008/evidence/experimental_declaration.md (WP2)."""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
import klayout.db as db  # noqa: E402
from sa002_fixtures import write_gds, sg13g2, M1, M2, PA, PB  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402

WORK = ROOT / 'validation/sa008/fc2'
EV = ROOT / 'docs/SA-008/evidence'
STACK = sg13g2()


def ngon(r, n, c=(0.0, 0.0), phase=0.0):
    return [db.DPoint(c[0] + r * math.cos(2 * math.pi * k / n + phase), c[1] + r * math.sin(2 * math.pi * k / n + phase)) for k in range(n)]


def run(name, path, h, a=PA, b=PB, **kw):
    sha0 = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    t = time.perf_counter()
    r = extract_probe_resistance(str(path), STACK, ProbeSpec(a, **kw.get('a_kw', {})), ProbeSpec(b, **kw.get('b_kw', {})), mesh_size_um=h)
    out = dict(case=name, h_um=h, status=r['status'], R_ohm=(r.get('resistance') or {}).get('R_eff_ohm'),
               diagnostic_only_R_ohm=((r.get('diagnostic_only') or {}).get('resistance') or {}).get('R_eff_ohm'),
               footprint_check=r.get('footprint_check'), footprint_conformity=r.get('footprint_conformity'),
               diagnostics=r.get('diagnostics'), source_unchanged=hashlib.sha256(Path(path).read_bytes()).hexdigest() == sha0,
               wall_s=time.perf_counter() - t)
    return out


def fixtures():
    WORK.mkdir(parents=True, exist_ok=True)
    cases = []
    # P2 annulus (SA-007 executed geometry), three levels
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DPolygon(ngon(5.0, 256)))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(ngon(1.0, 256)))
    ring = db.DPolygon(ngon(5.5, 256)); ring.insert_hole(ngon(4.0, 256)); top.shapes(ly.layer(9001, 0)).insert(ring)
    p = WORK / 'p2_annulus.gds'; ly.write(str(p))
    cases += [(f'P2_annulus_h{h}', p, h, '9000/0', '9001/0') for h in (0.4, 0.2, 0.1)]
    # 45-degree octagon probe on a rectangle
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DBox(0, 0, 10, 4))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(ngon(1.0, 8, (2, 2), math.pi / 8)))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    p = WORK / 'octagon.gds'; ly.write(str(p))
    cases += [(f'octagon_h{h}', p, h, '9000/0', '9001/0') for h in (0.2, 0.1)]
    # P1 rectangle, clipped marker (marker larger than metal), tiny square near DBU scale
    p = write_gds(WORK / 'p1.gds', {M1: [(0, 0, 10, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    cases.append(('P1_rectangle_clipped_markers', p, 0.25, PA, PB))
    p = write_gds(WORK / 'tiny.gds', {M1: [(0, 0, 10, 2)], PA: [(1.0, 1.0, 1.01, 1.01)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    cases.append(('tiny_0p01um_square', p, 0.25, PA, PB))
    # rotated (non-Manhattan) small square: 0.5 um, 30 degrees
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(8, 0)).insert(db.DBox(0, 0, 10, 4))
    top.shapes(ly.layer(9000, 0)).insert(db.DPolygon(ngon(0.5, 4, (2, 2), math.radians(30))))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(9.5, -0.5, 10.5, 4.5))
    p = WORK / 'rotated_square.gds'; ly.write(str(p))
    cases.append(('rotated_square_h0.1', p, 0.1, '9000/0', '9001/0'))
    # two marker pieces on one island (intended multi-piece terminal)
    p = write_gds(WORK / 'two_pieces.gds', {M1: [(0, 0, 10, 4)], PA: [(-0.5, -0.5, 0.5, 1.5), (-0.5, 2.5, 0.5, 4.5)], PB: [(9.5, -0.5, 10.5, 4.5)]})
    cases.append(('two_piece_terminal', p, 0.25, PA, PB))
    return cases


def invalid():
    """Existing fail-safe statuses (no new behaviour expected): empty, ambiguous layer, disconnected islands."""
    out = {}
    p = write_gds(WORK / 'empty.gds', {M1: [(0, 0, 10, 2)], PA: [(20, 20, 21, 21)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    out['empty_footprint'] = run('empty_footprint', p, 0.25)
    p = write_gds(WORK / 'ambiguous.gds', {M1: [(0, 0, 10, 2)], M2: [(0, 0, 2, 2)], PA: [(-0.5, -0.5, 0.5, 2.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    out['ambiguous_layer'] = run('ambiguous_layer', p, 0.25)
    p = write_gds(WORK / 'islands.gds', {M1: [(0, 0, 10, 2), (0, 3, 10, 5)], PA: [(-0.5, -0.5, 0.5, 5.5)], PB: [(9.5, -0.5, 10.5, 2.5)]})
    out['disconnected_islands'] = run('disconnected_islands', p, 0.25)
    return {k: {x: v[x] for x in ('status', 'diagnostics', 'source_unchanged')} for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--label', required=True); a = ap.parse_args()
    t0 = time.perf_counter()
    rows = [run(n, p, h, ca, cb) for n, p, h, ca, cb in fixtures()]
    out = dict(schema='peoc.sa008.test_c/1', label=a.label, cases=rows, invalid=invalid(), wall_s=time.perf_counter() - t0)
    EV.mkdir(parents=True, exist_ok=True)
    (EV / f'test_c_footprint_{a.label}.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    for r in rows:
        fc = r['footprint_check'] or {}
        conf = r['footprint_conformity'] or {}
        print(f"{r['case']:30s} {r['status']:20s} R {r['R_ohm']} diag {r['diagnostic_only_R_ohm']} area_rel "
              f"{ {k: round(v['relative_difference'], 6) for k, v in fc.items()} } xor "
              f"{ {k: v.get('max_piece_symmetric_difference_relative') for k, v in (conf.get('terminals') or {}).items()} }")
    print({k: v['status'] for k, v in out['invalid'].items()}, 'wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
