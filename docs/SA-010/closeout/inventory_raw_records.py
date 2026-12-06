"""SA-010 closeout, point 5: reconstruct the solved-record count from the retained raw records (read only).

    python docs/SA-010/closeout/inventory_raw_records.py > docs/SA-010/closeout/raw_record_inventory.json

Scans every JSON file under the retained pilot work folders that carries an 'invariants' field (a solver record) and
groups them by case and by folder (cache_init / cache_fine / method_A|B|C cache ...). Counts files, unique geometry hashes
and invariant failures. The folders are only read; the NG50 folder is the OneDrive archive (kept intact)."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOTS = {'PS_NG50': Path('C:/Users/jduro/OneDrive - KU Leuven/2.- Master/1.3 PEC/Project/validation/sa010/pilot/PS_NG50'),
         'PS_NG200': Path('C:/Users/jduro/peoc_work/sa010/PS_NG200')}


def scan(root):
    recs = []
    for f in sorted(root.rglob('*.json')):
        try:
            d = json.loads(f.read_text(encoding='utf8'))
        except Exception as e:                       # unreadable file: reported, not skipped silently
            recs.append(dict(path=str(f.relative_to(root)), error=f'{type(e).__name__}: {e}'[:200])); continue
        if not isinstance(d, dict) or 'invariants' not in d:
            continue
        recs.append(dict(path=str(f.relative_to(root)), folder=f.relative_to(root).parts[0], geometry_hash=d.get('geometry_hash'),
                         status=d.get('status'), invariants_ok=(d.get('invariants') or {}).get('ok'),
                         h_um=(d.get('settings') or {}).get('mesh_size_um') or (d.get('mesh') or {}).get('h_um'),
                         points=len(d.get('points') or []), sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
    return recs


out = {}
for case, root in ROOTS.items():
    if not root.is_dir():
        out[case] = dict(root=str(root), available=False); continue
    recs = scan(root)
    ok = [r for r in recs if 'error' not in r]
    by_folder = defaultdict(list)
    for r in ok:
        by_folder[r['folder']].append(r)
    out[case] = dict(root=str(root), available=True, solver_record_files=len(ok), unreadable=[r for r in recs if 'error' in r],
                     unique_geometries=len({r['geometry_hash'] for r in ok}),
                     invariant_failures=sum(1 for r in ok if r['invariants_ok'] is False),
                     invariants_missing=sum(1 for r in ok if r['invariants_ok'] is None),
                     status=dict(Counter(r['status'] for r in ok)), points_per_record=dict(Counter(r['points'] for r in ok)),
                     by_folder={k: dict(files=len(v), unique_geometries=len({r['geometry_hash'] for r in v}),
                                        h_um=sorted({str(r['h_um']) for r in v})) for k, v in sorted(by_folder.items())},
                     records=ok)
out['_total_solver_record_files'] = sum(v.get('solver_record_files', 0) for v in out.values() if isinstance(v, dict))
print(json.dumps(out, indent=1))
