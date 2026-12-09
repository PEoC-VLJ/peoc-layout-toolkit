"""Copy the legacy-retirement backup set to an off-machine destination and verify it by SHA-256.

Backup set (WP1 of docs/directives/LEGACY_storage_cleanup_closeout.md):
  legacy_onedrive/   ~/peoc_backup/legacy_onedrive (archives, bundles, loose-object pack, release ZIPs, SHA256SUMS)
  repo_files/        pinned PDK ZIP, manifest and evidence folder, restore drill, manifest tool, retirement report
  repo/              a fresh `git bundle --all` of this repository (all branches, tags and refs/archive/*)
  peoc_backup/       optional (--with-repo-bundles): older dated repository bundles and the SA-012 backup

Every file is hashed at the source, copied, then re-read at the destination. The run fails (exit 1) on any mismatch.
OFFMACHINE_SHA256SUMS (sha256sum format) is written at the destination; --verify-only re-checks it later.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOME = os.path.expanduser('~')
LEGACY = os.path.join(HOME, 'peoc_backup', 'legacy_onedrive')
REPO_FILES = [
    'IHP-Open-PDK-main/IHP-Open-PDK-main.zip',
    'docs/migration/evidence/legacy_retirement',
    'docs/migration/LEGACY_RETIREMENT_REPORT.md',
    'tools/maintenance/legacy_evidence_manifest.py',
    'tools/maintenance/offmachine_backup.py',
]
SUMS = 'OFFMACHINE_SHA256SUMS'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def files_under(src, rel_prefix):
    if os.path.isfile(src):
        yield src, rel_prefix
        return
    for r, ds, fs in os.walk(src):
        ds.sort()
        for f in sorted(fs):
            p = os.path.join(r, f)
            yield p, rel_prefix + '/' + os.path.relpath(p, src).replace(os.sep, '/')


def backup_set(with_repo_bundles):
    items = list(files_under(LEGACY, 'legacy_onedrive'))
    for rel in REPO_FILES:
        items += list(files_under(os.path.join(REPO, rel), 'repo_files/' + rel))
    if with_repo_bundles:
        pb = os.path.join(HOME, 'peoc_backup')
        for e in sorted(os.listdir(pb)):
            if e == 'legacy_onedrive':
                continue
            items += list(files_under(os.path.join(pb, e), 'peoc_backup/' + e))
    return items


def git(*a):
    return subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True, check=True).stdout.strip()


def verify_dest(dest):
    bad, n = [], 0
    with open(os.path.join(dest, SUMS), encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            digest, rel = line.rstrip('\r\n').split(None, 1)
            rel = rel.lstrip('*')
            p = os.path.join(dest, rel)
            n += 1
            if not os.path.isfile(p) or sha256(p) != digest:
                bad.append(rel)
    return n, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dest', required=True, help='off-machine folder (created if missing; must be empty unless --verify-only)')
    ap.add_argument('--with-repo-bundles', action='store_true')
    ap.add_argument('--verify-only', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='list the set and its size, copy nothing')
    a = ap.parse_args()
    dest = os.path.abspath(a.dest)
    if a.verify_only:
        n, bad = verify_dest(dest)
        print(json.dumps({'dest_files': n, 'mismatched_or_missing': bad, 'verdict': 'ALL_OK' if not bad else 'FAIL'}, indent=1))
        return 0 if not bad else 1
    if os.path.abspath(dest).lower().startswith(os.path.abspath(HOME).lower() + os.sep + 'peoc_backup'):
        sys.exit('destination must not be inside ~/peoc_backup')
    items = backup_set(a.with_repo_bundles)
    total = sum(os.path.getsize(p) for p, _ in items)
    if a.dry_run:
        for p, rel in items:
            print(os.path.getsize(p), rel)
        print('files', len(items), 'bytes', total, '+ repository bundle (about 0.1 GB)')
        return 0
    os.makedirs(dest, exist_ok=True)
    if os.listdir(dest):
        sys.exit('destination is not empty: ' + dest)
    free = shutil.disk_usage(dest).free
    if free < total + 300 * 2 ** 20:
        sys.exit(f'not enough space at destination: {free} free, {total} needed')
    t0 = time.time()
    rows = []
    for p, rel in items:
        digest = sha256(p)
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copyfile(p, out)
        rows.append((digest, rel))
    head = git('rev-parse', '--short=12', 'HEAD')
    brel = f'repo/peoc_repo_all_refs_{time.strftime("%Y-%m-%d")}_{head}.bundle'
    bpath = os.path.join(dest, brel)
    os.makedirs(os.path.dirname(bpath), exist_ok=True)
    git('bundle', 'create', bpath, '--all')
    git('bundle', 'verify', bpath)
    rows.append((sha256(bpath), brel))
    with open(os.path.join(dest, SUMS), 'w', encoding='utf-8', newline='\n') as f:
        for digest, rel in rows:
            f.write(f'{digest}  {rel}\n')
    n, bad = verify_dest(dest)
    rec = {'dest_files': n, 'bytes': sum(os.path.getsize(os.path.join(dest, r)) for _, r in rows),
           'repository_head': git('rev-parse', 'HEAD'), 'refs_in_bundle': len(git('for-each-ref').splitlines()),
           'sums_sha256': sha256(os.path.join(dest, SUMS)), 'seconds': round(time.time() - t0, 1),
           'mismatched_or_missing': bad, 'verdict': 'ALL_OK' if not bad else 'FAIL'}
    with open(os.path.join(dest, 'OFFMACHINE_BACKUP.json'), 'w', encoding='utf-8') as f:
        json.dump(rec, f, indent=1)
    print(json.dumps(rec, indent=1))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
