"""Builds docs/SA-011/SA-011_review.zip with a SHA-256 manifest (decision s.10).

Contents: the SA-011 reports, user guide and WP5 proposal (docs/SA-011/*.md), the directive and decision records
(docs/directives/SA-011*.md), and the evidence folders docs/SA-011/checkpoint1..3. The manifest
SA-011_review_MANIFEST.json (path -> sha256, size, git commit) is written inside the zip and next to it; the zip's own
SHA-256 goes to SA-011_review.zip.sha256. Deterministic order and timestamps (1980-01-01) so a rebuild of unchanged
inputs gives the same zip."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / 'docs/SA-011'
ZIP = D / 'SA-011_review.zip'
MAN = D / 'SA-011_review_MANIFEST.json'


def files():
    out = sorted(D.glob('*.md')) + sorted((ROOT / 'docs/directives').glob('SA-011*.md'))
    for sub in ('checkpoint1', 'checkpoint2', 'checkpoint3'):
        out += sorted(p for p in (D / sub).rglob('*') if p.is_file())
    return out


def main():
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    fs = files()
    man = dict(schema='peoc.sa011.review_manifest/1', head_commit_at_build=commit,
               note='SHA-256 of every file in SA-011_review.zip (paths relative to the repository root)',
               files={str(p.relative_to(ROOT)).replace('\\', '/'): dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                                                                         bytes=p.stat().st_size) for p in fs})
    text = json.dumps(man, indent=1) + '\n'
    MAN.write_text(text, encoding='utf8', newline='\n')
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(man['files']):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, (ROOT / name).read_bytes())
        zi = zipfile.ZipInfo('docs/SA-011/SA-011_review_MANIFEST.json', date_time=(1980, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, text.encode('utf8'))
    h = hashlib.sha256(ZIP.read_bytes()).hexdigest()
    (D / 'SA-011_review.zip.sha256').write_text(f'{h}  SA-011_review.zip\n', encoding='utf8', newline='\n')
    # verify
    with zipfile.ZipFile(ZIP) as z:
        bad = [n for n, v in man['files'].items() if hashlib.sha256(z.read(n)).hexdigest() != v['sha256']]
    print(f'{len(fs)} files, zip {ZIP.stat().st_size / 1e6:.1f} MB, sha256 {h}, verify mismatches: {len(bad)}')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
