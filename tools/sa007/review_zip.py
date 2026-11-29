"""SA-007 review package: key documents, all SA-007 evidence, figures, representative configs (no scratch, caches or PDK).

    python tools/sa007/review_zip.py  -> validation/sa007/review/SA-007_review.zip (git-ignored)"""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'validation/sa007/review/SA-007_review.zip'
git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    files = ['docs/SA-007/REPORT.md', 'docs/SA-007/SA-006_ERRATA.md', 'docs/SA-007/USER_GUIDE.md', 'docs/directives/SA-007.md',
             'docs/ai/STATUS.md', 'docs/ai/PITFALLS.md', 'Examples/README.md']
    files += sorted(str(p.relative_to(ROOT)).replace('\\', '/') for p in (ROOT / 'docs/SA-007/evidence').iterdir() if p.is_file())
    files += sorted(str(p.relative_to(ROOT)).replace('\\', '/') for p in (ROOT / 'docs/SA-007/figures').glob('*.png'))
    files += sorted(str(p.relative_to(ROOT)).replace('\\', '/') for p in (ROOT / 'Examples/library/configs').glob('*.json'))
    files += sorted(str(p.relative_to(ROOT)).replace('\\', '/') for p in (ROOT / 'tools/sa007').glob('*.py'))
    head = git('rev-parse', 'HEAD')
    rows = []
    for f in files:
        b = (ROOT / f).read_bytes()
        t = subprocess.run(['git', 'show', f'{head}:{f}'], cwd=ROOT, capture_output=True).stdout
        rows.append(dict(path=f, bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), identical_to_head=t == b))
    man = dict(milestone='SA-007', head_commit=head, tag=git('describe', '--tags', '--exact-match', head) or None,
               note='Existing committed files only; repository-relative paths; no scratch, caches, PDK or large binaries.', files=rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            z.write(ROOT / f, f)
        z.writestr('MANIFEST.json', json.dumps(man, indent=1))
    with zipfile.ZipFile(OUT) as z:
        assert z.testzip() is None
        for r in rows:
            assert hashlib.sha256(z.read(r['path'])).hexdigest() == r['sha256']
    print('entries', len(files) + 1, 'bytes', OUT.stat().st_size, 'all identical to HEAD', all(r['identical_to_head'] for r in rows), 'tag', man['tag'])


if __name__ == '__main__':
    main()
