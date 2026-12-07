"""SA-012 pilot review package: compact ZIP + SHA-256 manifest of the committed evidence.

    python tools/sa012/package.py  -> validation/sa012/review/SA-012_pilot_review.zip (+ .sha256)
                                      docs/SA-012/review_manifest.json"""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ['docs/directives/SA-012_plan_acceptance.md', 'docs/directives/SA-012_interim_assessment.md', 'docs/SA-012', 'tools/sa012',
           'klayout_power_switch_extractor/optimisation/finger_model.py', 'tests/test_sa012_analytic.py', 'Examples/sa012']
OUT = ROOT / 'validation/sa012/review'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    files = []
    for inc in INCLUDE:
        p = ROOT / inc
        files += sorted(f for f in (p.rglob('*') if p.is_dir() else [p]) if f.is_file() and '__pycache__' not in f.parts
                        and f.name != 'review_manifest.json')
    rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    man = dict(schema='peoc.sa012.review_manifest/1', revision=rev, files={str(f.relative_to(ROOT)).replace('\\', '/'): sha(f) for f in files})
    mp = ROOT / 'docs/SA-012/review_manifest.json'
    mp.write_text(json.dumps(man, indent=1) + '\n', encoding='utf8', newline='\n')
    OUT.mkdir(parents=True, exist_ok=True)
    z = OUT / 'SA-012_pilot_review.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in files + [mp]:
            zi = zipfile.ZipInfo(str(f.relative_to(ROOT)).replace('\\', '/'), date_time=(2026, 12, 7, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, f.read_bytes())
    h = sha(z)
    (OUT / 'SA-012_pilot_review.zip.sha256').write_text(f'{h}  SA-012_pilot_review.zip\n', encoding='utf8', newline='\n')
    print(len(files) + 1, 'files', z.stat().st_size, h)


if __name__ == '__main__':
    main()
