"""SA-009-C1 review package: docs/SA-009/corrections_c1/SA-009-C1_review.zip with MANIFEST.json (SHA-256 per file).
Contains the corrective report, before/after findings, C1 evidence, GUI session, the changed production files, the new
tests and scripts. The original SA-009 package (docs/SA-009/SA-009_review.zip) stays unchanged."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-009/corrections_c1/SA-009-C1_review.zip'
INCLUDE = ['docs/directives/SA-009_assessor_review.md', 'docs/SA-009/corrections_c1', 'docs/SA-009/REPORT.md',
           'klayout_power_switch_extractor/profiles/technology.py', 'klayout_power_switch_extractor/profiles/registry.py',
           'klayout_power_switch_extractor/profiles/canonical.py', 'klayout_power_switch_extractor/resistance/probe_extraction.py',
           'klayout_power_switch_extractor/resistance/field_display.py', 'klayout_power_switch_extractor/resistance/presentation.py',
           'klayout_power_switch_extractor/ui/probe_tool.py', 'klayout_power_switch_extractor/ui/field_panel.py',
           'tests/test_sa009_c1_profiles.py', 'tests/test_sa009_c1_reporting.py', 'tools/sa009_c1', 'tools/sa009/gf180_references.py',
           'tools/sa009/fvm_reference.py', 'Examples/sa009/gf180/asymmetric_three_cuts.gds']


def files():
    for inc in INCLUDE:
        p = ROOT / inc
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob('*') if x.is_file())):
            if '__pycache__' in f.parts or f.suffix == '.pyc' or f == OUT or f.stat().st_size > 3_000_000:
                continue
            yield f


def main():
    rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    entries = []
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files():
            rel = str(f.relative_to(ROOT)).replace('\\', '/'); data = f.read_bytes()
            z.writestr(rel, data); entries.append(dict(path=rel, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        z.writestr('MANIFEST.json', json.dumps(dict(schema='peoc.review_manifest/1', milestone='SA-009-C1', branch='sa009-corrections',
                                                    base='f3164ed (sa009-implementation)', revision_at_packaging=rev, files=entries), indent=1))
    print(OUT, OUT.stat().st_size, 'bytes,', len(entries), 'files')


if __name__ == '__main__':
    main()
