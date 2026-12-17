"""SA-010 checkpoint 1 (WP1): is the exact SA-005 manual taper representable in a common admissible family?

Proof by geometry, not by file name: generate the candidate from the UNIFORM source structure with the shared extended
family (N = 10 equal stations, header only, symmetric) and the manual taper's recognised heights; then compare with the
manual GDS on EVERY layer (XOR of flattened regions, empty = identical), compare per-net Metal3 area, and run the SA-006
invariant checks against the uniform source. Also shows that the SA-006 4-station family cannot express it.
Output: docs/SA-010/checkpoint1/manual_representability.json"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402

OUT = ROOT / 'docs/SA-010/checkpoint1'; OUT.mkdir(parents=True, exist_ok=True)


def layers(path):
    ly = db.Layout(); ly.read(str(path)); top = ly.top_cell()
    out = {}
    for li in ly.layer_indexes():
        info = ly.get_info(li)
        out[(info.layer, info.datatype)] = db.Region(top.begin_shapes_rec(li)).merged()
    return ly, out


def main():
    res = dict(schema='peoc.sa010.manual_representability/1', cases={})
    for case in ('PS_NG50', 'PS_NG200'):
        src = ROOT / f'Examples/sa005_benchmarks/{case}.gds'; man = ROOT / f'Examples/sa005_benchmarks/{case}_TAPER.gds'
        su = G.recognise(src); sm = G.recognise(man)
        r = dict(source=str(src.relative_to(ROOT)).replace('\\', '/'), manual=str(man.relative_to(ROOT)).replace('\\', '/'),
                 source_sha256=G.sha256(src), manual_sha256=G.sha256(man))
        steps = {net: [(round(a, 6), round(b, 6), round(h, 6)) for a, b, h in sm.headers[net]] for net in ('S', 'D')}
        r['manual_header_steps_um'] = steps
        n = len(steps['S'])
        fam = G.Family(stations=n, groups=())
        edges = G.station_edges(su, fam)
        # pad-relative heights: S pad at x = 0, D pad at x = WA
        hS = [h for _, _, h in steps['S']]; hD = [h for _, _, h in reversed(steps['D'])]
        r['equal_stations'] = all(abs(a - edges[i]) < 1e-9 and abs(b - edges[i + 1]) < 1e-9 for i, (a, b, _) in enumerate(steps['S']))
        r['symmetric'] = hS == hD
        design = G.Design({'S': tuple(hS), 'D': tuple(hD)}, {}, 'manual_SA005_exact')
        cand = G.generate(su, fam, design)
        r['candidate_status'] = cand.status; r['candidate_reasons'] = list(cand.reasons)
        r['area_by_net_um2'] = cand.area_by_net; r["area_error_by_net_um2"] = cand.area_error_by_net
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'gen.gds'
            G.write_gds(su, cand, p)
            inv = G.check_invariants(su, p, family=fam)
            r['invariants_vs_uniform_source'] = dict(ok=inv.get('ok'), failed=inv.get('failed'))
            _, A = layers(p); _, B = layers(man)
            diffs = {}
            for key in sorted(set(A) | set(B)):
                a = A.get(key, db.Region()); b = B.get(key, db.Region())
                x = a ^ b
                diffs[f'{key[0]}/{key[1]}'] = dict(xor_area_um2=x.area() * 1e-6, shapes_generated=a.count(), shapes_manual=b.count())
            r['xor_by_layer'] = diffs
            r['identical_all_layers'] = all(v['xor_area_um2'] == 0 for v in diffs.values())
        r['geometry_hash_generated'] = cand.geometry_hash
        # the SA-006 4-station family cannot express a 10-step staircase on 3.1 um stations
        e4 = G.station_edges(su, G.Family(stations=4))
        r['sa006_4station_edges_um'] = e4
        r['representable_in_4_station_family'] = all(any(abs(b - e) < 1e-9 for e in e4) for _, b, _ in steps['S'][:-1])
        res['cases'][case] = r
        print(case, 'N', n, 'equal stations', r['equal_stations'], 'symmetric', r['symmetric'], 'status', cand.status,
              'invariants', r['invariants_vs_uniform_source']['ok'], 'identical all layers', r['identical_all_layers'],
              "area err", cand.area_error_by_net, 'in 4-station family', r['representable_in_4_station_family'])
    # ---- common family proposal: N = 20 equal stations (edges every 1.55 um = common refinement of the manual 3.1 um and
    # the SA-006 7.75 um stations) + stage-2 groups near/mid/far, symmetric. Every seed must be reproduced EXACTLY.
    fam20 = G.Family(stations=20, groups=('near', 'mid', 'far'))
    res['common_family'] = dict(stations=20, groups=list(fam20.groups), symmetric=True, seeds={})
    for case in ('PS_NG50', 'PS_NG200'):
        src = ROOT / f'Examples/sa005_benchmarks/{case}.gds'; su = G.recognise(src)
        seeds = {'uniform': (src, {'S': [5.0] * 4, 'D': [5.0] * 4}, {}),
                 'manual_SA005': (ROOT / f'Examples/sa005_benchmarks/{case}_TAPER.gds',
                                  {'S': [8.6, 7.8, 7.0, 6.2, 5.4, 4.6, 3.8, 3.0, 2.2, 1.4], 'D': [8.6, 7.8, 7.0, 6.2, 5.4, 4.6, 3.8, 3.0, 2.2, 1.4]}, {})}
        for fin in ('R1', 'R2', 'Eref2', 'Elow2'):
            side = json.loads((ROOT / f'Examples/sa006_results/{case}_{fin}.json').read_text(encoding='utf8'))
            d = side['candidate']['design']
            seeds[f'SA006_{fin}'] = (ROOT / f'Examples/sa006_results/{case}_{fin}.gds', d['h'], d['e'])
        out = {}
        for name, (gds, h, e) in seeds.items():
            k = 20 // len(h['S'])
            h20 = {net: tuple(v for v in h[net] for _ in range(k)) for net in ('S', 'D')}
            e20 = {net: {g: float((e.get(net) or {}).get(g, 0.0)) for g in fam20.groups} for net in ('S', 'D')}
            cand = G.generate(su, fam20, G.Design(h20, e20, name))
            with tempfile.TemporaryDirectory() as td:
                pth = Path(td) / 'gen.gds'; G.write_gds(su, cand, pth)
                inv = G.check_invariants(su, pth, family=fam20)
                _, A = layers(pth); _, B = layers(gds)
                xor = {f'{a}/{b}': ((A.get((a, b), db.Region()) ^ B.get((a, b), db.Region())).area() * 1e-6) for (a, b) in sorted(set(A) | set(B))}
            out[name] = dict(gds=gds.relative_to(ROOT).as_posix(), status=cand.status, area_error_by_net_um2=cand.area_error_by_net,
                             invariants_ok=inv.get('ok'), identical_all_layers=all(v == 0 for v in xor.values()),
                             nonzero_xor_layers={k2: v for k2, v in xor.items() if v}, vector_dim=20 + 3)
            print(case, name, cand.status, 'identical', out[name]['identical_all_layers'], 'inv', inv.get('ok'), 'area err', cand.area_error_by_net)
        res['common_family']['seeds'][case] = out
    (OUT / 'manual_representability.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf8')


if __name__ == '__main__':
    main()
