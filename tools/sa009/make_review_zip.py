"""SA-009 review package: docs/SA-009/SA-009_review.zip with MANIFEST.json (SHA-256 and size of every file).
Small by design: reports, evidence JSON, session screenshots, profiles, fixtures, scripts and tests; no solver scratch,
no caches, no large raw field exports."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-009/SA-009_review.zip'
INCLUDE = ['docs/SA-009/REPORT.md', 'docs/SA-009/CHECKPOINT1.md', 'docs/SA-009/USER_GUIDE_ADDENDUM.md', 'docs/SA-009/FEASIBILITY.md',
           'docs/directives/SA-009.md', 'docs/SA-009/evidence', 'docs/SA-009/session',
           'klayout_power_switch_extractor/profiles/technology.py', 'klayout_power_switch_extractor/profiles/registry.py',
           'klayout_power_switch_extractor/profiles/verified', 'klayout_power_switch_extractor/profiles/templates',
           'klayout_power_switch_extractor/ui/geometry_snapshot.py', 'third_party/gf180mcu_docs_excerpt', 'Examples/sa009', 'tools/sa009']
INCLUDE += [str(p.relative_to(ROOT)).replace('\\', '/') for p in sorted((ROOT / 'tests').glob('test_sa009_*.py'))]
MAX_FILE = 3_000_000


def files():
    for inc in INCLUDE:
        p = ROOT / inc
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob('*') if x.is_file())):
            if '__pycache__' in f.parts or f.suffix == '.pyc' or f == OUT or f.stat().st_size > MAX_FILE:
                continue
            yield f


def main():
    rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    entries = []
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files():
            rel = str(f.relative_to(ROOT)).replace('\\', '/')
            data = f.read_bytes()
            z.writestr(rel, data)
            entries.append(dict(path=rel, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        manifest = dict(schema='peoc.review_manifest/1', milestone='SA-009', branch='sa009-multiprofile', revision_at_packaging=rev,
                        note='Revision at packaging time; the tag sa009-implementation names the final commit.', files=entries)
        z.writestr('MANIFEST.json', json.dumps(manifest, indent=1))
    print(OUT, OUT.stat().st_size, 'bytes,', len(entries), 'files')


if __name__ == '__main__':
    main()
