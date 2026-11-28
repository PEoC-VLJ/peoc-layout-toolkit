"""Verify an installed PSP/ngspice runtime against the tracked manifest (SA-004 s.12).

    python tools/runtime/verify_psp_runtime.py [path/to/backend.json]

Exit code 0 = AVAILABLE (every pinned hash matches and the backend self-check passes),
2 = UNAVAILABLE (reason printed as JSON). No network access, no download.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
MANIFEST = ROOT / 'runtime/psp_ngspice_runtime_manifest.json'


def check(backend=ROOT / 'validation/dev4/backend.json'):
    man = json.loads(MANIFEST.read_text())
    backend = Path(backend)
    out = dict(manifest=str(MANIFEST), backend=str(backend), problems=[])
    if not backend.is_file():
        out['problems'].append(f'backend configuration missing: {backend} (see docs/runtime/BOOTSTRAP.md)')
        return dict(out, status='UNAVAILABLE')
    cfg = json.loads(backend.read_text())
    base = backend.parent
    pinned = man['backend_json']
    for key in ('ngspice', 'osdi', 'osdi_build_manifest'):
        if cfg[key]['sha256'] != pinned[key]['sha256']:
            out['problems'].append(f'{key}: configured hash differs from the manifest')
        p = (base / cfg[key]['path'])
        if not p.is_file():
            out['problems'].append(f'{key}: file missing {p}')
        elif hashlib.sha256(p.read_bytes()).hexdigest() != pinned[key]['sha256']:
            out['problems'].append(f'{key}: file hash mismatch {p}')
    for a in pinned.get('runtime_artifacts', []):
        p = base / a['path']
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != a['sha256']:
            out['problems'].append(f'runtime artifact missing or modified: {p}')
    if not out['problems']:
        try:
            from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime
            out['backend_self_check'] = PspRuntime(backend).verify()
        except Exception as exc:
            out['problems'].append(f'backend self-check failed: {type(exc).__name__}: {exc}')
    return dict(out, status='AVAILABLE' if not out['problems'] else 'UNAVAILABLE')


if __name__ == '__main__':
    r = check(*sys.argv[1:2])
    print(json.dumps({k: v for k, v in r.items() if k != 'backend_self_check'}, indent=1))
    sys.exit(0 if r['status'] == 'AVAILABLE' else 2)
