"""SA-010 checkpoint 1: inventory and compatibility audit of the historical SA-006 optimisation dataset (read-only).

Sources: validation/sa006/PS_NG{50,200}/cache/*.json (one record per solved geometry, all its operating points) and the
search archives validation/sa006/PS_NG{50,200}/<search>/archive.json (every proposal incl. rejected and cache hits).
Nothing in validation/ or docs/SA-006 is modified. Output: docs/SA-010/checkpoint1/archive_inventory.json

Grouping key (SA-010 s.4): physical geometry hash (canonical Metal3 region hash) + design family + operating point +
profile/stack fingerprint + segmentation/model settings + mesh + code fingerprint. Compatibility with the CURRENT code is
checked, never assumed."""
import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import evaluate as E  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402

SRC = ROOT / 'validation/sa006'
OUT = ROOT / 'docs/SA-010/checkpoint1'; OUT.mkdir(parents=True, exist_ok=True)
REQUIRED = ('geometry_hash', 'candidate', 'settings', 'fingerprints', 'points', 'status', 'invariants')


def family_of(design):
    h = design.get('h', {}); e = design.get('e', {})
    n = len(h.get('S', [])); groups = sorted({g for v in e.values() for g in v})
    sym = h.get('S') == h.get('D') and e.get('S') == e.get('D')
    return f"stations={n};groups={','.join(groups) or '-'};symmetric={sym}"


def point_row(p):
    em = p.get('em') or {}
    return dict(I_target_a=p.get('I_target_a'), status=p.get('status'), control=p.get('control'), R_DS_on_ohm=p.get('R_DS_on_ohm'),
                setpoint_rel=p.get('setpoint_relative_error'), kcl=p.get('kcl_max_relative'), power_balance=p.get('power_balance_relative'),
                em_status=em.get('status') or em.get('overall'), solve_s=p.get('solve_s'))


def main():
    cur_code = E.code_fingerprint(); cur_stack = E.stack_fingerprint(load_canonical())
    out = dict(schema='peoc.sa010.archive_inventory/1', source=str(SRC.relative_to(ROOT)).replace('\\', '/'),
               current_fingerprints=dict(code=cur_code, stack=cur_stack), cases={})
    for case in ('PS_NG50', 'PS_NG200'):
        cdir = SRC / case / 'cache'
        if not cdir.is_dir():
            out['cases'][case] = dict(available=False); continue
        recs, rejected = [], []
        for f in sorted(cdir.glob('*.json')):
            try:
                d = json.loads(f.read_text(encoding='utf8'))
            except Exception as exc:
                rejected.append(dict(file=f.name, reason=f'unreadable: {exc}')); continue
            miss = [k for k in REQUIRED if k not in d]
            if miss:
                rejected.append(dict(file=f.name, reason=f'missing fields {miss}')); continue
            recs.append((f, d))
        by_geom = collections.defaultdict(list); by_sha = collections.defaultdict(set)
        fams, settings_keys, code_fps, stack_fps, statuses = (collections.Counter() for _ in range(5))
        points, op_keys = [], collections.Counter()
        for f, d in recs:
            by_geom[d['geometry_hash']].append(f.name); by_sha[d.get('gds_sha256')].add(d['geometry_hash'])
            fams[family_of(d['candidate'].get('design', {}))] += 1
            s = d['settings']
            settings_keys[json.dumps(dict(currents_a=s['currents_a'], vgs_v=s['vgs_v'], vbs_v=s['vbs_v'], h_um=s['h_um'], backend=s['backend'],
                                          segments=s['segments'], corner=s['corner'], temperature_c=s['temperature_c'],
                                          beol=s['beol_temperature_model']), sort_keys=True)] += 1
            code_fps[d['fingerprints']['code']] += 1; stack_fps[d['fingerprints']['stack']] += 1; statuses[d['status']] += 1
            for p in d['points']:
                r = point_row(p); r.update(geometry_hash=d['geometry_hash'], invariants_ok=d['invariants'].get('ok'),
                                           area_error_um2=d['candidate'].get('area_error_by_net_um2'))
                points.append(r); op_keys[r['I_target_a']] += 1
        searches = {}
        for sd in sorted(p for p in (SRC / case).iterdir() if p.is_dir() and p.name != 'cache'):
            a = sd / 'archive.json'
            if not a.is_file():
                continue
            arc = json.loads(a.read_text(encoding='utf8'))
            st = collections.Counter(r.get('status') for r in arc)
            searches[sd.name] = dict(proposals=len(arc), statuses=dict(st), electrical=sum(1 for r in arc if r.get('electrical')),
                                     cache_hits=sum(1 for r in arc if r.get('cache') == 'HIT'), superseded='superseded' in sd.name,
                                     archive_sha256=hashlib.sha256(a.read_bytes()).hexdigest())
        ok_pts = [p for p in points if p['status'] == 'OK' and p['R_DS_on_ohm'] is not None]
        out['cases'][case] = dict(
            available=True, cache_records=len(recs), rejected_records=rejected,
            distinct_geometry_hashes=len(by_geom), repeated_geometry_hashes={k: v for k, v in by_geom.items() if len(v) > 1},
            gds_sha_aliases={k: sorted(v) for k, v in by_sha.items() if len(v) > 1},
            operating_point_records=len(points), points_by_current_a=dict(op_keys), points_ok=len(ok_pts),
            families=dict(fams), settings_variants={k: v for k, v in settings_keys.items()},
            record_status=dict(statuses), invariant_failures=sum(1 for _, d in recs if not d['invariants'].get('ok')),
            code_fingerprints=dict(code_fps), stack_fingerprints=dict(stack_fps),
            compatible_with_current_code=sum(v for k, v in code_fps.items() if k == cur_code),
            compatible_with_current_stack=sum(v for k, v in stack_fps.items() if k == cur_stack),
            em_status_counts=dict(collections.Counter(p['em_status'] for p in points)),
            R_range_by_current={str(i): [min(p['R_DS_on_ohm'] for p in ok_pts if p['I_target_a'] == i),
                                         max(p['R_DS_on_ohm'] for p in ok_pts if p['I_target_a'] == i)] for i in op_keys},
            max_setpoint_rel=max(abs(p['setpoint_rel'] or 0) for p in ok_pts), max_kcl=max(p['kcl'] or 0 for p in ok_pts),
            solve_s=dict(min=min(p['solve_s'] for p in ok_pts), max=max(p['solve_s'] for p in ok_pts)),
            searches=searches)
    (OUT / 'archive_inventory.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    for case, c in out['cases'].items():
        print(case, {k: c[k] for k in ('cache_records', 'distinct_geometry_hashes', 'operating_point_records', 'points_ok', 'families',
                                       'invariant_failures', 'compatible_with_current_code', 'compatible_with_current_stack', 'em_status_counts')})
        print('  settings variants', len(c['settings_variants']), '| code fps', list(c['code_fingerprints'].values()), '| stack fps', list(c['stack_fingerprints'].values()))
        print('  aliases', len(c['gds_sha_aliases']), 'repeats', len(c['repeated_geometry_hashes']), '| R range', c['R_range_by_current'])
        print('  searches', {k: (v['proposals'], v['electrical'], v['cache_hits'], v['superseded']) for k, v in c['searches'].items()})


if __name__ == '__main__':
    main()
