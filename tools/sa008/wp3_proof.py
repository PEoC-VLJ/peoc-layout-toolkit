"""SA-008 WP3 / Test D: production drain-side capacity proof vs the accepted SA-007 record; adversarial cases.

    python tools/sa008/wp3_proof.py -> docs/SA-008/evidence/test_d_capacity_proof.json

Geometry only (no electrical solve). Adversarial fixtures are edited COPIES in validation/sa008/wp3."""
import copy
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.optimisation import geometry as G, capacity_proof as CP  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402

WORK = ROOT / 'validation/sa008/wp3'
SA007 = json.loads((ROOT / 'docs/SA-007/evidence/drain_cutset_proof.json').read_text(encoding='utf8'))
FINGERS = dict(PS_NG50=50, PS_NG200=200, PS_NG1000=1000)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
STACK = load_canonical()
FAM = {1: G.Family(stations=4), 2: G.Family(stations=4, groups=('near', 'mid', 'far'))}


def brief(p):
    return dict(status=p['status'], capacity_a=p.get('capacity_a'), ratio=p.get('ratio'), reason=p.get('reason'))


def benchmark(name):
    gds = ROOT / f'Examples/sa005_benchmarks/{name}.gds'; h0 = sha(gds)
    st = G.recognise(gds)
    cands = [f for f in sorted((ROOT / 'Examples/sa006_results').glob('*.gds'))
             if Path(json.loads(f.with_suffix('.json').read_text(encoding='utf8'))['source_gds']).name == gds.name]
    n = FINGERS[name]; i_ref, i_low = 0.6e-3 * n, 0.6e-3 * n / 8
    out = dict(gds=str(gds.relative_to(ROOT)), candidates=[c.name for c in cands])
    full = CP.drain_capacity_proof(st, FAM[2], i_ref, stack=STACK, candidate_gds=cands)
    out['stage2_I_ref_full'] = full
    ref = SA007['benchmarks'][name]
    cap007 = ref['T5_capacity']['stage2']['capacity_a']
    out['capacity_vs_sa007'] = dict(production_a=full.get('capacity_a'), sa007_a=cap007,
                                    relative=abs(full['capacity_a'] - cap007) / cap007 if full.get('capacity_a') else None)
    ops = {}
    for stage in (1, 2):
        for lab, i in (('I_ref', i_ref), ('I_low', i_low)):
            for sign in (1, -1):
                p = CP.drain_capacity_proof(st, FAM[stage], sign * i, stack=STACK)
                ops[f'stage{stage}_{lab}_{"pos" if sign > 0 else "neg"}'] = brief(p)
    cap2 = full['capacity_a']
    for lab, i in (('exactly_at_capacity', cap2), ('just_above_with_tolerance', cap2 / (1 - CP.SETPOINT_REL_TOL) * (1 + 1e-9)),
                   ('below', 0.99 * cap2)):
        ops[f'stage2_{lab}'] = brief(CP.drain_capacity_proof(st, FAM[2], i, stack=STACK))
    out['operating_points'] = ops
    out['sa007_classifications'] = {k: v['classification'] for k, v in ref['operating_points'].items()}
    out['source_unchanged'] = sha(gds) == h0
    return out


def edited(name, fn):
    """Edited copy of PS_NG50.gds; returns the proof (or the recognise() refusal)."""
    src = ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds'
    ly = db.Layout(); ly.read(str(src)); top = ly.top_cell()
    st0 = G.recognise(src)
    fn(ly, top, st0)
    WORK.mkdir(parents=True, exist_ok=True)
    p = WORK / f'{name}.gds'; ly.write(str(p))
    try:
        st = G.recognise(p)
    except G.UnsupportedLayout as exc:
        return dict(status='REFUSED_BY_RECOGNISE', reason=str(exc))
    return brief(CP.drain_capacity_proof(st, FAM[2], 30e-3, stack=STACK))


def adversarial():
    out = {}
    def via_outside(ly, top, st):
        s = st.stripes[3]; x = s.x1 + st.gap / 2; y = (s.y0 + s.y1) / 2
        top.shapes(ly.layer(29, 0)).insert(G._box(x - 0.095, y - 0.095, x + 0.095, y + 0.095))
    def metal4(ly, top, st):
        top.shapes(ly.layer(50, 0)).insert(G._box(1, st.y_dh + 1, 5, st.y_dh + 3))
    def marker_on_m2(ly, top, st):
        x0, y0, x1, y1 = st.pads['D']
        top.shapes(ly.layer(10, 0)).insert(G._box(x0, y0, x0 + 2, y0 + 2))
    def via_in_header(ly, top, st):
        x = st.wa / 2; y = st.y_dh + 0.5
        top.shapes(ly.layer(29, 0)).insert(G._box(x - 0.095, y - 0.095, x + 0.095, y + 0.095))
        top.shapes(ly.layer(10, 0)).insert(G._box(x - 0.2, y - 0.2, x + 0.2, y + 0.2))
    for n, f in (('via2_outside_stripe', via_outside), ('metal4_present', metal4), ('drain_marker_over_metal2', marker_on_m2),
                 ('via2_in_drain_header', via_in_header)):
        out[n] = edited(n, f)
    st = G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
    out['fixed_voltage_drive'] = brief(CP.drain_capacity_proof(st, FAM[2], 30e-3, stack=STACK, drive='fixed_voltage'))
    import dataclasses
    s2 = copy.deepcopy(STACK); s2.conductors['Metal3'] = dataclasses.replace(s2.conductors['Metal3'], em_limits=())
    out['unknown_metal3_rule'] = brief(CP.drain_capacity_proof(st, FAM[2], 30e-3, stack=s2))
    s3 = copy.deepcopy(STACK); del s3.conductors['Metal3']
    out['no_metal3_in_technology'] = brief(CP.drain_capacity_proof(st, FAM[2], 30e-3, stack=s3))
    return out


def main():
    t0 = time.perf_counter()
    out = dict(schema='peoc.sa008.test_d/1', method=CP.METHOD, setpoint_relative_tolerance=CP.SETPOINT_REL_TOL,
               benchmarks={n: benchmark(n) for n in FINGERS}, adversarial=adversarial())
    out['wall_s'] = time.perf_counter() - t0
    p = ROOT / 'docs/SA-008/evidence/test_d_capacity_proof.json'
    p.write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    for n, b in out['benchmarks'].items():
        print(n, b['stage2_I_ref_full']['status'], 'cap', b['capacity_vs_sa007'], 'cands', len(b['candidates']))
        print('   ', {k: (v['status'], round(v['ratio'], 4) if v['ratio'] else None) for k, v in b['operating_points'].items()})
        print('    sa007', b['sa007_classifications'])
    for k, v in out['adversarial'].items():
        print(k, v['status'], (v.get('reason') or '')[:110])
    print('wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
