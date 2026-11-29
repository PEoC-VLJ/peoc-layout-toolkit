"""SA-006 Tests D/E aggregates over every distinct electrically evaluated candidate (cache records)
and the count of genuinely comb-modified geometries (interim observation 2).

    python tools/sa006/archive_summary.py  -> docs/SA-006/evidence/archive_summary.json"""
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, save  # noqa: E402

out = dict(definitions=dict(
    comb_modified='Metal3 geometry with at least one non-zero stripe extension (e > 0) that was electrically solved',
    distinct='unique canonical Metal3 geometry hash; repeated evaluations of the same geometry are cache hits'))
for bench in ('PS_NG50', 'PS_NG200'):
    recs = [json.loads(Path(f).read_text(encoding='utf8')) for f in glob.glob(str(RAW / bench / 'cache' / '*.json'))]
    ok = [r for r in recs if r.get('status') == 'OK']
    pts = [p for r in ok for p in r['points']]
    comb = {r['geometry_hash'] for r in ok if any(v > 0 for net in (r['candidate']['design'].get('e') or {}).values() for v in net.values())}
    em_st = {}
    for p in pts:
        s = (p.get('em') or {}).get('status'); em_st[s] = em_st.get(s, 0) + 1
    by_search = {}
    for f in glob.glob(str(RAW / bench / '*' / 'archive.json')):
        name = Path(f).parent.name
        a = json.loads(Path(f).read_text(encoding='utf8'))
        ev = [e for e in a if e.get('electrical')]
        by_search[name] = dict(proposals=len(a), electrical=len(ev), new=sum(e.get('cache') == 'MISS' for e in ev),
                               rejected=sum(e['status'] == 'REJECTED_GEOMETRY' for e in a),
                               comb_modified=len({e['geometry_hash'] for e in ev if any(abs(x) > 1e-12 for x in e['requested'][4:])}),
                               superseded='superseded' in name)
    out[bench] = dict(
        distinct_geometries_solved=len({r['geometry_hash'] for r in ok}), records=len(recs), failed_records=len(recs) - len(ok),
        comb_modified_distinct=len(comb), points=len(pts),
        max_setpoint_relative_error=max(p['setpoint_relative_error'] for p in pts),
        max_kcl_relative=max(p['kcl_max_relative'] for p in pts),
        max_power_balance_relative=max(p['power_balance_relative'] for p in pts),
        all_on_state=all((p.get('on_state_check') or {}).get('on_state') for p in pts),
        any_saturated_segment=any((p.get('on_state_check') or {}).get('saturated_fingers') for p in pts),
        em_status_counts=em_st,
        max_unknown_required=max((p['em']['coverage']['unknown_required'] for p in pts), default=None),
        max_flux_check_relative=max((p['em']['flux_max_relative'] or 0) for p in pts),
        invariant_failures=sum(1 for r in recs if not (r.get('invariants') or {}).get('ok', True)),
        wall_s_per_evaluation=dict(min=min(r['wall_s'] for r in ok), max=max(r['wall_s'] for r in ok),
                                   mean=sum(r['wall_s'] for r in ok) / len(ok)),
        peak_rss_bytes_max=max((r.get('peak_rss_bytes') or 0) for r in ok),
        by_search=by_search)
    print(bench, {k: v for k, v in out[bench].items() if k != 'by_search'})
print(save('archive_summary.json', out))
