"""SA-010 pilot review package: docs/SA-010/SA-010_pilot_review.zip with MANIFEST.json (SHA-256 per file).
Contains (Checkpoint 1 decision, section 6): CHECKPOINT1.md and its data, the decision, the amended preregistration, the
offline split manifest and GP validation, the analytical replay, the pilot evidence (both cases), figures, the pilot report,
the new code, tests and scripts. Raw solver scratch is not included (deleted per the scratch policy)."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-010/SA-010_pilot_review.zip'
INCLUDE = ['docs/directives/SA-010.md', 'docs/directives/SA-010_checkpoint1_decision.md', 'docs/SA-010/CHECKPOINT1.md',
           'docs/SA-010/checkpoint1', 'docs/SA-010/pilot', 'klayout_power_switch_extractor/optimisation/sa010_methods.py',
           'klayout_power_switch_extractor/optimisation/gp_service.py', 'klayout_power_switch_extractor/optimisation/physics_reference.py',
           'tests/test_sa010_methods.py', 'tests/test_sa010_reference_problems.py', 'tools/sa010']


def files():
    for inc in INCLUDE:
        p = ROOT / inc
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob('*') if x.is_file())):
            if '__pycache__' in f.parts or f.suffix == '.pyc' or f == OUT or f.stat().st_size > 5_000_000:
                continue
            yield f


def main():
    rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    entries = []
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files():
            rel = str(f.relative_to(ROOT)).replace('\\', '/'); data = f.read_bytes()
            z.writestr(rel, data); entries.append(dict(path=rel, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        z.writestr('MANIFEST.json', json.dumps(dict(schema='peoc.review_manifest/1', milestone='SA-010 pilot', branch='sa010-physics-ml-optimisation',
                                                    base='6959fc6 (SA-009/C1 accepted)', revision_at_packaging=rev, files=entries), indent=1))
    print(OUT, OUT.stat().st_size, 'bytes,', len(entries), 'files')


if __name__ == '__main__':
    main()
