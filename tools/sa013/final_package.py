"""SA-013 final delivery packages (decision s.9).

    python tools/sa013/final_package.py archives   field supplement, backups, compact field subset, pilot review ZIP, cross-reference
    python tools/sa013/final_package.py review     compact final review ZIP of the committed SA-013 tree at HEAD (+ manifest)

Every ZIP carries MANIFEST.sha256; after writing, every member is re-read and checked. Large field archives stay out of git
(validation/, backup folder); only their cross-reference manifest is committed. Paths in committed records are redacted
(home folder -> '~'). The off-machine NAS copy is attempted; an unreachable NAS is recorded as such, never as success."""
import hashlib
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS_DIR = ROOT / 'validation/sa013/pilot/fields'
FIELD_ZIP = ROOT / 'validation/sa013/SA-013_pilot_fields.zip'
SUPP_ZIP = ROOT / 'validation/sa013/SA-013_pilot_fields_supplement.zip'
ARCH = ROOT / 'docs/SA-013/archive'
BACKUP = Path.home() / 'peoc_backup' / 'sa013_20261211'
NAS = Path(r'\\HOMENAS\storage\PEoC_SA013_backup_20261211')
SUPPLEMENT = ['O25_taper_REF_30mA_M1p005.raw.npz', 'O25_taper_REF_30mA_M1p005.state.npz',
              'O25_taper_REF_30mA_M1m005.raw.npz', 'O25_taper_REF_30mA_M1m005.state.npz']
SUBSET = ['O50_B_REF_30mA.state.npz', 'O25_taper_REF_30mA.state.npz', 'O25_taper_REF_30mA.adjoint.npz',
          'O25_taper_REF_30mA_M1p005.state.npz', 'O25_taper_REF_30mA_M1m005.state.npz', 'O50_B_B_COMB_30mA.state.npz']
REVIEW_PATHS = ['docs/SA-013', 'docs/directives', 'tools/sa013', 'klayout_power_switch_extractor/multilayer',
                'klayout_power_switch_extractor/mlcodesign', 'klayout_power_switch_extractor/ui/mlcodesign_panel.py',
                'klayout_power_switch_extractor/ui/mlcodesign_worker.py', 'tests/test_sa013_mlcodesign.py',
                'tests/test_sa013_perturbation.py', 'tests/test_sa013_conformity_semantics.py', 'docs/ai/STATUS.md',
                'klayout_power_switch_extractor/optimisation/provenance.py', 'tests/test_provenance_moved_clone.py',
                'docs/release/v0.5.0rc7_PROPOSAL.md']
REVIEW_EXCLUDE = ('docs/SA-013/archive/',)
DIRECTIVES = 'docs/directives/SA-013'


def h(b):
    return hashlib.sha256(b).hexdigest()


def hf(p):
    d = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            d.update(c)
    return d.hexdigest()


def red(p):
    s = str(p)
    home = str(Path.home())
    return s.replace(home, '~').replace('\\', '/')


def build(path, members, compress=False):
    """members: [(name, bytes)]. -> dict(path, sha256, bytes, members, manifest_verified)."""
    man = ''.join(f'{h(b)}  {n}\n' for n, b in members)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED) as z:
        for n, b in members:
            z.writestr(n, b)
        z.writestr('MANIFEST.sha256', man)
    ok = True
    with zipfile.ZipFile(path) as z:
        for line in z.read('MANIFEST.sha256').decode().splitlines():
            d, n = line.split('  ', 1)
            ok &= h(z.read(n)) == d
        ok &= z.testzip() is None
    return dict(path=red(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path), sha256=hf(path), bytes=path.stat().st_size,
                members=len(members), manifest_verified=bool(ok))


def copy_verified(src, dst_dir):
    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        if not dst.is_file() or hf(dst) != hf(src):
            shutil.copyfile(src, dst)
        return dict(location=red(dst), verified=hf(dst) == hf(src))
    except OSError as exc:
        return dict(location=red(dst_dir / src.name), verified=False, error=f'{type(exc).__name__}: {exc}')


def archives():
    ARCH.mkdir(parents=True, exist_ok=True)
    fm = {}
    for line in (ROOT / 'docs/SA-013/pilot/FIELDS_MANIFEST.sha256').read_text().splitlines():
        d, n = line.split(' ', 1)
        fm[Path(n.strip()).name] = d
    supp = build(SUPP_ZIP, [(n, (FIELDS_DIR / n).read_bytes()) for n in SUPPLEMENT])
    with zipfile.ZipFile(FIELD_ZIP) as z:
        names = [n for n in z.namelist() if n != 'MANIFEST.sha256']
    with zipfile.ZipFile(SUPP_ZIP) as z:
        names2 = [n for n in z.namelist() if n != 'MANIFEST.sha256']
    covered = {Path(n).name for n in names} | {Path(n).name for n in names2}
    nas_reachable = False
    try:
        nas_reachable = NAS.parent.exists()
    except OSError:
        pass
    loc = {}
    for z in (FIELD_ZIP, SUPP_ZIP):
        loc[z.name] = dict(primary=dict(location=red(z.relative_to(ROOT)), sha256=hf(z)), local_backup=copy_verified(z, BACKUP),
                           off_machine=copy_verified(z, NAS) if nas_reachable else
                           dict(location=red(NAS / z.name), verified=False, status='PENDING: NAS unreachable at packaging time '
                                f"({time.strftime('%Y-%m-%d %H:%M')}); copy when reachable and verify the SHA-256"))
    subset = build(ARCH / 'SA-013_field_subset.zip', [(n, (FIELDS_DIR / n).read_bytes()) for n in SUBSET])
    src = ROOT / 'docs/SA-013_pilot_review.zip'
    prev = ARCH / 'SA-013_pilot_review.zip'
    shutil.copyfile(src, prev)
    pkg = json.loads((ROOT / 'docs/SA-013/pilot/PACKAGE.json').read_text())
    out = dict(schema='peoc.sa013.archive_crossref/1', created=time.strftime('%Y-%m-%dT%H:%M:%S'),
               field_archives=dict(main=dict(name=FIELD_ZIP.name, sha256=hf(FIELD_ZIP), bytes=FIELD_ZIP.stat().st_size, members=len(names),
                                             in_git=False),
                                   supplement=dict(supp, name=SUPP_ZIP.name, in_git=False,
                                                   purpose='adjoint verification perturbed states (s.4 corrective attempts), added after the main archive')),
               fields_manifest='docs/SA-013/pilot/FIELDS_MANIFEST.sha256',
               fields_manifest_entries=len(fm), fields_manifest_covered_by_archives=sorted(set(fm) - covered) == [],
               fields_manifest_not_in_archives=sorted(set(fm) - covered),
               locations=loc,
               compact_subset=dict(subset, in_git=True, members_list=SUBSET,
                                   purpose='representative numerical/field subset: reference states (both organisations, 30 mA, fine), the '
                                           'adjoint vectors, the two consistent perturbed states and the O50 B_COMB state; raw.npz omitted'),
               previous_pilot_review_zip=dict(path=red(prev.relative_to(ROOT)), sha256=hf(prev), bytes=prev.stat().st_size,
                                              equals_delivered=hf(prev) == pkg['review_zip']['sha256'], members=pkg['review_zip']['members']),
               repository_policy='field archives (493 MB + 72 MB) are NOT in git; only this cross-reference, the 174-member pilot review '
                                 'ZIP and the compact subset are committed (repository-size review in the SA-013 REPORT)')
    (ARCH / 'BACKUP_CROSSREF.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(out, indent=1))


def review():
    head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    files = subprocess.run(['git', 'ls-files', *REVIEW_PATHS], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    files = [f for f in files if not f.startswith(REVIEW_EXCLUDE) and (not f.startswith('docs/directives') or f.startswith(DIRECTIVES))]
    members = [(f, subprocess.run(['git', 'show', f'HEAD:{f}'], cwd=ROOT, capture_output=True, check=True).stdout) for f in files]
    r = build(ROOT / 'docs/SA-013_final_review.zip', members, compress=True)
    shutil.copyfile(ROOT / 'docs/SA-013_final_review.zip', ARCH / 'SA-013_final_review.zip')
    man = dict(schema='peoc.sa013.final_review_manifest/1', git_head=head, review_zip=dict(r, path='docs/SA-013/archive/SA-013_final_review.zip'),
               member_sha256={f: h(b) for f, b in members})
    (ARCH / 'SA-013_final_review_manifest.json').write_text(json.dumps(man, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(dict(git_head=head, **r), indent=1))


if __name__ == '__main__':
    dict(archives=archives, review=review)[sys.argv[1]]()
