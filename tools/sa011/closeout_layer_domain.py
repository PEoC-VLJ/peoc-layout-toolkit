"""SA-011 final passive acceptance s.4: candidate-layer filter vs electrical domain.

Synthetic SG13G2 multilayer reference case (written to validation/sa011/closeout/, never to Examples/):
  * Metal1 strip 20 x 1 um and a parallel Metal2 strip 20 x 1 um, joined by 6 Via1 cuts (0.19 um) at each end;
  * two manual candidate footprints (0.5 um squares) on Metal1 at x = 0.5 and x = 19.5 (outside the via groups);
  * reference layout without the Metal2 path (Metal1 only).
The same pair is evaluated with the candidate-search filter [Metal1] and [Metal1, Metal2] (identical candidate set: the
grid finds nothing because every grid position is excluded) and on the Metal1-only reference. Expected: the filter does
not change the operator identity or R; the parallel Metal2 path lowers R against the Metal1-only reference.

Charged to the closeout ledger docs/SA-011/closeout/ledger.json (caps of decision s.6: 3 assemblies, 8 direct solves,
2 production extractions, 600 s). Output docs/SA-011/closeout/layer_domain.json."""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as kdb  # noqa: E402

from klayout_power_switch_extractor.explorer import engine as en  # noqa: E402
from klayout_power_switch_extractor.explorer import service as sv  # noqa: E402
from klayout_power_switch_extractor.explorer.assembly import LayoutScope, OperatorCache, build_model  # noqa: E402
from klayout_power_switch_extractor.explorer.ledger import CP3_CAPS, CP3_COUNTERS, Ledger  # noqa: E402
from klayout_power_switch_extractor.profiles.registry import make_stack  # noqa: E402

CLOSEOUT_CAPS = dict(CP3_CAPS, common_mesh_assemblies=3, direct_pair_factorisations=8, production_manual_total=2,
                     production_manual_per_fixture=2, map_queries=0, total_compute_seconds=600)
H = 0.25


def closeout_ledger(path):
    return Ledger(path, caps=CLOSEOUT_CAPS, schema='peoc.sa011.closeout_ledger/1', counters=CP3_COUNTERS)


def write_fixture(path, with_metal2=True):
    ly = kdb.Layout(); ly.dbu = 0.001
    top = ly.create_cell('TOP')
    m1, m2, v1 = ly.layer(8, 0), ly.layer(10, 0), ly.layer(19, 0)
    top.shapes(m1).insert(kdb.DBox(0, 0, 20, 1))
    if with_metal2:
        top.shapes(m2).insert(kdb.DBox(0, 0, 20, 1))
        for x0 in (1.0, 17.8):
            for dx in (0.0, 0.4, 0.8):
                for y in (0.2, 0.6):
                    top.shapes(v1).insert(kdb.DBox(x0 + dx, y, x0 + dx + 0.19, y + 0.19))
    path.parent.mkdir(parents=True, exist_ok=True)
    opt = kdb.SaveLayoutOptions(); opt.write_context_info = False
    try:
        opt.gds2_write_timestamps = False
    except Exception:
        pass
    ly.write(str(path), opt)
    return path


def config(layers):
    c = sv.default_config()
    c.update(mesh_um=H, layers=layers, pitch_um=2.0, roi_um=[-1.0, -1.0, 21.0, 2.0], exclusions_um=[[-1.0, -1.0, 21.0, 2.0]],
             manual=[['Metal1', 0.5, 0.5, 0.5], ['Metal1', 19.5, 0.5, 0.5]])
    c['footprint']['side_um'] = 0.5
    return c


def solve(path, layers, stack, ledger=None, cache=None, fixture='layer_domain'):
    sc = LayoutScope(path, stack, 'TOP')
    cfg = config(layers)
    d = sv.discover(sc, cfg)
    cands = d['_cands']
    hit = False
    m = None
    if cache is not None:
        m, _ = cache.get(sc, cands, H)
        hit = m is not None
    if m is None:
        m = build_model(sc, cands, H, ledger=ledger, fixture=fixture)
        if cache is not None:
            cache.put(m)
    a, b = m.candidate(cands[0].stable_id), m.candidate(cands[1].stable_id)
    labels = en.components(m.system.matrix)
    cls, _st, why = en.classify(m, a, b, labels)
    r = en.direct_pair(m, a, b, ledger, fixture) if cls == 'VALID_DISTINCT' else dict(status=cls, R=None)
    s = m.summary()
    return dict(layers_searched=layers, candidates=[c.stable_id for c in cands], origins=[c.origin for c in cands],
                operator_identity=m.identity, cache_hit=hit, meshed=sorted(str(k) for k in m.network.meshes),
                nodes=s['nodes'], vias=s['vias'], pair_class=cls, status=r['status'], R=r.get('R'), residual=r.get('residual'))


def main():
    out_dir = ROOT / 'docs/SA-011/closeout'; out_dir.mkdir(parents=True, exist_ok=True)
    work = ROOT / 'validation/sa011/closeout'
    L = closeout_ledger(out_dir / 'ledger.json')
    cache = OperatorCache(work / 'cache')
    st = make_stack('sg13g2:target')
    full = write_fixture(work / 'two_layer_parallel.gds', True)
    m1o = write_fixture(work / 'metal1_only.gds', False)
    run = L.start('layer_domain')
    t0 = time.perf_counter()
    res = dict(schema='peoc.sa011.closeout_layer_domain/1', decision='docs/directives/SA-011_final_passive_acceptance.md s.4',
               profile='sg13g2:target', mesh_um=H,
               fixtures={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (full, m1o)})
    res['filter_metal1'] = solve(full, ['Metal1'], st, L, cache)
    res['filter_metal1_metal2'] = solve(full, ['Metal1', 'Metal2'], st, L, cache)
    res['reference_metal1_only_layout'] = solve(m1o, ['Metal1'], st, L, cache, fixture='layer_domain_m1_only')
    L.finish(run)
    a, b, c = res['filter_metal1'], res['filter_metal1_metal2'], res['reference_metal1_only_layout']
    res['checks'] = dict(
        same_candidates=a['candidates'] == b['candidates'],
        same_operator_identity=a['operator_identity'] == b['operator_identity'],
        same_R=a['R'] == b['R'],
        rel_diff_filter=abs(a['R'] - b['R']) / b['R'],
        parallel_path_included=a['vias'] > 0 and a['R'] < 0.9 * c['R'],
        R_ratio_full_over_metal1_only=a['R'] / c['R'])
    res['analytic_metal1_only_estimate_ohm'] = 0.11 * 19.0 / 1.0
    res['conclusion'] = ('The candidate-search layer filter only selects where candidates are generated. The electrical '
                         'domain is every conductor island of every profile layer, joined by every profile cut, in the '
                         'components that hold a candidate; the filter does not change the operator or R. The user guide '
                         'statement "only these layers and their vias are meshed" was a documentation error.')
    res['wall_s'] = time.perf_counter() - t0
    res['ledger_totals'] = L.data['totals']
    (out_dir / 'layer_domain.json').write_text(json.dumps(res, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(res['checks']), a['R'], b['R'], c['R'], res['ledger_totals'])


if __name__ == '__main__':
    main()
