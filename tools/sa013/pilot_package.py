"""SA-013 pilot review package: review ZIP (committed SA-013 tree at HEAD) + field-data ZIP (git-ignored field records).

    python tools/sa013/pilot_package.py

Each ZIP carries MANIFEST.sha256 (sha256 of every member); after writing, every member is re-read from the ZIP and checked
against the manifest. Outputs docs/SA-013_pilot_review.zip and validation/sa013/SA-013_pilot_fields.zip (both git-ignored),
plus their SHA-256 in docs/SA-013/pilot/PACKAGE.json (printed; committed afterwards).
"""
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / 'docs/SA-013_pilot_review.zip'
FIELDS = ROOT / 'validation/sa013/SA-013_pilot_fields.zip'
PATHS = ['docs/SA-013', 'docs/directives/SA-013_physics_guided_multilayer_directive.md',
         'docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md',
         'docs/directives/SA-013_interim_assessment_and_team_access.md', 'tools/sa013',
         'klayout_power_switch_extractor/multilayer', 'docs/ai/STATUS.md']


def h(b):
    return hashlib.sha256(b).hexdigest()


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, check=True).stdout


def build(path, members, compress):
    man = ''.join(f'{h(b)}  {n}\n' for n, b in members)
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED) as z:
        for n, b in members:
            z.writestr(n, b)
        z.writestr('MANIFEST.sha256', man)
    with zipfile.ZipFile(path) as z:                       # verify
        lines = z.read('MANIFEST.sha256').decode().splitlines()
        bad = [l for l in lines if h(z.read(l.split('  ', 1)[1])) != l.split('  ', 1)[0]]
        names = set(z.namelist()) - {'MANIFEST.sha256'}
    assert not bad and len(lines) == len(names), (bad, len(lines), len(names))
    return dict(path=str(path.relative_to(ROOT)).replace('\\', '/'), sha256=h(path.read_bytes()), bytes=path.stat().st_size,
                members=len(lines), manifest_verified=True)


def main():
    head = git('rev-parse', 'HEAD').decode().strip()
    files = [f for f in git('ls-tree', '-r', '--name-only', 'HEAD', '--', *PATHS).decode().splitlines()]
    files += [f for f in git('ls-tree', '-r', '--name-only', 'HEAD', '--', 'tests').decode().splitlines() if 'test_sa013_' in f]
    members = [(f, git('show', f'HEAD:{f}')) for f in sorted(set(files))]
    members.append(('PACKAGE_SOURCE.txt', f'git HEAD {head} (branch sa013-multilayer-via-codesign, local only)\n'.encode()))
    rev = build(REVIEW, members, True)
    man = (ROOT / 'docs/SA-013/pilot/FIELDS_MANIFEST.sha256').read_text().splitlines()
    fm = []
    for l in man:
        s, p = l.split(' ', 1)
        b = (ROOT / p.strip()).read_bytes()
        assert h(b) == s, p
        fm.append((p.strip(), b))
    fm.append(('docs/SA-013/pilot/FIELDS_MANIFEST.sha256', (ROOT / 'docs/SA-013/pilot/FIELDS_MANIFEST.sha256').read_bytes()))
    fld = build(FIELDS, fm, False)
    out = dict(schema='peoc.sa013.pilot_package/1', git_head=head, review_zip=rev, field_zip=fld,
               note='field npz members match docs/SA-013/pilot/FIELDS_MANIFEST.sha256 (committed) byte-for-byte')
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    main()
