"""Extract the full scoped-EM section counts of the accepted SA-012 records from the raw evaluator cache (no solve).

The committed summaries (docs/SA-012/corrective/{coarse,fine,low}.json, pilot/{init,fine,emfine}.json) keep only the EM status,
utilisation and coverage. The raw cache records under validation/sa012 (git-ignored) also hold the per-class counts
(required Metal3 sections PASS/FAIL/UNKNOWN, other-layer PASS/FAIL/UNRESOLVED, vias). This script copies those counts,
keyed by record label, current and mesh, into docs/SA-012/em_counts.json, so that known violations are reported together
with unresolved checks (final decision s.2). Nothing is recomputed.

    python tools/sa012/em_counts.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'validation/sa012'
OUT = ROOT / 'docs/SA-012/em_counts.json'


def main():
    rows = {}
    for f in sorted(SRC.rglob('cache/*.json')):
        try:
            d = json.loads(f.read_text(encoding='utf8'))
        except (OSError, ValueError):
            continue
        h = (d.get('mesh') or {}).get('h_um') or (d.get('settings') or {}).get('h_um')
        for p in d.get('points') or []:
            e = p.get('em') or {}
            if not e.get('counts'):
                continue
            key = f"{d.get('label')}|{p.get('I_target_a')}|{h}"
            rows[key] = dict(label=d.get('label'), I_target_a=p.get('I_target_a'), mesh_h_um=h, geometry_hash=d.get('geometry_hash'),
                             em_status=e.get('status'), max_utilisation=e.get('max_utilisation'), counts=e.get('counts'),
                             coverage=e.get('coverage'), metal3_failures=len(e.get('metal3_failures') or []),
                             code_fingerprint=(d.get('fingerprints') or {}).get('code'), settings=d.get('settings'),
                             source=str(f.relative_to(ROOT)).replace('\\', '/'), source_sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    out = dict(schema='peoc.sa012.em_counts/1', note=__doc__.split('\n\n')[1].replace('\n', ' '), records=rows)
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + '\n', encoding='utf8', newline='\n')
    print(f'{len(rows)} records -> {OUT.relative_to(ROOT)}')
    for k, r in sorted(rows.items()):
        c = r['counts']
        print(f"{k:70s} {r['em_status']:28s} M3 {c.get('metal3_required')} other {c.get('other_layers')}")


if __name__ == '__main__':
    main()
