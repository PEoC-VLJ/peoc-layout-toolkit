"""SA-008 review package: report, directive, status/pitfalls, guides, key evidence, raw GUI screenshots, production diff
since b42bd2e, new modules and tests, small GDS fixtures. Every file is verified against the committed revision.

    python tools/sa008/review_zip.py -> validation/sa008/review/SA-008_review.zip (git-ignored)"""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'validation/sa008/review/SA-008_review.zip'
git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
rel = lambda p: str(p.relative_to(ROOT)).replace('\\', '/')


def main():
    files = ['docs/SA-008/REPORT.md', 'docs/SA-008/USER_GUIDE.md', 'docs/SA-008/DEMO_GUIDE.md', 'docs/SA-008/RELEASE_NOTES.md',
             'docs/directives/SA-008.md', 'docs/ai/STATUS.md', 'docs/ai/PITFALLS.md', 'Examples/README.md', 'README.md',
             'resources/PEoC_Probe_Resistance.lym', 'Examples/library/demo/split_marker_terminal.gds',
             'klayout_power_switch_extractor/resistance/footprint_conformity.py', 'klayout_power_switch_extractor/resistance/presentation.py',
             'klayout_power_switch_extractor/optimisation/capacity_proof.py']
    files += sorted(rel(p) for p in (ROOT / 'docs/SA-008/evidence').iterdir() if p.is_file() and p.stat().st_size < 3_000_000)
    files += sorted(rel(p) for p in (ROOT / 'docs/SA-008/screenshots/raw').glob('*.png'))
    files += sorted(rel(p) for p in (ROOT / 'tests').glob('test_sa008_*.py'))
    files += sorted(rel(p) for p in (ROOT / 'tools/sa008').glob('*.py')) + sorted(rel(p) for p in (ROOT / 'tools/sa008').glob('*.ps1'))
    files = list(dict.fromkeys(files))
    head = git('rev-parse', 'HEAD')
    diff = subprocess.run(['git', 'diff', 'b42bd2e', head, '--', 'klayout_power_switch_extractor', 'resources', 'src', 'pyproject.toml'],
                          cwd=ROOT, capture_output=True).stdout
    rows = []
    for f in files:
        b = (ROOT / f).read_bytes()
        t = subprocess.run(['git', 'show', f'{head}:{f}'], cwd=ROOT, capture_output=True).stdout
        rows.append(dict(path=f, bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), identical_to_head=t == b))
    man = dict(milestone='SA-008', head_commit=head, tag=git('describe', '--tags', '--exact-match', head) or None,
               production_diff=dict(path='production_diff_b42bd2e.patch', bytes=len(diff), sha256=hashlib.sha256(diff).hexdigest(),
                                    command=f'git diff b42bd2e {head} -- klayout_power_switch_extractor resources src pyproject.toml'),
               note='committed files only; no scratch, caches, PDK, credentials or large binaries', files=rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            z.write(ROOT / f, f)
        z.writestr('production_diff_b42bd2e.patch', diff)
        z.writestr('MANIFEST.json', json.dumps(man, indent=1))
    with zipfile.ZipFile(OUT) as z:
        assert z.testzip() is None
        for r in rows:
            assert hashlib.sha256(z.read(r['path'])).hexdigest() == r['sha256']
    print('entries', len(files) + 2, 'bytes', OUT.stat().st_size, 'all identical to HEAD', all(r['identical_to_head'] for r in rows),
          'not identical', [r['path'] for r in rows if not r['identical_to_head']], 'tag', man['tag'])


if __name__ == '__main__':
    main()
