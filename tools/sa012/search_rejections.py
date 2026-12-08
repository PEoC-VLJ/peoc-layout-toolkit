import json, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import geometry as G, sa010_methods as M
st = G.recognise(ROOT / 'Examples/sa012/SA12_NG50_O25x10.gds'); sp = M.CommonSpace(st)
a = json.loads((ROOT / 'validation/sa012/pilot/search/O25_methodB/archive.json').read_text())
a = a if isinstance(a, list) else a.get('entries', a)
out = []
for e in a:
    if e['status'] != 'REJECTED_GEOMETRY': continue
    c = sp.materialise(e['requested'], e['origin'])
    g = Path(tempfile.mkdtemp()) / 'c.gds'
    G.write_gds(st, c, g)
    inv = G.check_invariants(st, g, family=M.FAMILY20)
    bad = {k: {kk: vv for kk, vv in v.items() if kk != 'ok'} for k, v in inv['checks'].items() if not v['ok']}
    out.append(dict(origin=e['origin'], geometry_hash=c.geometry_hash, failed=bad))
    print(e['origin'], json.dumps(bad, default=str)[:400])
(ROOT / 'docs/SA-012/pilot/search_rejections.json').write_text(json.dumps(dict(note='geometry-only re-check of the 7 invariant-rejected search proposals (no solve)', rows=out), indent=1, default=str) + '\n', encoding='utf8', newline='\n')
