"""Restore drill for the legacy-workspace archives, using only the backup folder and this repository (no OneDrive path).

    python docs/migration/evidence/legacy_retirement/verify_restore.py <backup folder> <work folder>

1. every ZIP member of the archives re-hashed and matched to the manifest (raw evidence by path; deduplicated archive by
   content hash; release/SA-008/PCell/validation-script copies by their recorded hashes);
2. full logical coverage: every legacy-only path of the manifest is restorable from (a) a raw-evidence member, (b) a
   deduplicated member with its hash, (c) a tracked PDK file with the same hash (excluded_pinned_pdk_copies.txt),
   (d) a release-archive copy, or (e) the restored PDK ZIP in the workspace; anything else is listed as NOT_COVERED;
3. a physical restore of complete folders (all files of three operating-point folders, the nine report-cited files)
   into <work folder>, compared byte-for-byte with the manifest;
4. git bundles: `git bundle verify` and a fetch of the archival stash ref into an empty repository.
Writes restore_check.json next to this script (no absolute user path).
"""
import gzip, hashlib, json, os, random, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main(backup, work):
    backup, work = Path(backup), Path(work)
    rows = [l.rstrip('\n').split('\t') for l in gzip.open(HERE / 'legacy_evidence_manifest.tsv.gz', 'rt', encoding='utf8')][1:]
    pinned = {l.split()[0]: l.split()[1].split(':', 1)[1] for l in open(HERE / 'excluded_pinned_pdk_copies.txt', encoding='utf8')}
    out = dict(schema='peoc.legacy_restore_check/1', onedrive_used=False)

    raw = zipfile.ZipFile(backup / 'legacy_raw_evidence.zip')
    dd = zipfile.ZipFile(backup / 'legacy_regenerable_dedup.zip')
    raw_names = set(raw.namelist())
    dd_by_hash = {n.split('/')[1].split('.')[0]: n for n in dd.namelist()}
    out['raw_zip_members_verified'] = sum(sha(raw.read(r[4])) == r[2] for r in rows if r[4] in raw_names)
    out['raw_zip_members'] = len(raw_names)
    out['dedup_members_verified'] = sum(sha(dd.read(n)) == h for h, n in dd_by_hash.items())
    out['dedup_members'] = len(dd_by_hash)

    copies = {}
    for sub, prefix in (('dist', 'dist/'), ('docs', 'docs/'), ('pycell_downloads', 'third_party/ihp_sg13g2_pycell/_downloads/'),
                        ('tools_validation', 'tools/validation/')):
        for f in (backup / sub).iterdir():
            copies[prefix + f.name] = sha(f.read_bytes())
    pdk_zip = ROOT / 'IHP-Open-PDK-main/IHP-Open-PDK-main.zip'
    pdk_sha = sha(pdk_zip.read_bytes()) if pdk_zip.is_file() else None
    tracked = {h: sha((ROOT / p).read_bytes()) == h for h, p in pinned.items()}

    cover, missing = {}, []
    for cat, size, digest, inc, rel in rows:
        if inc == 'identical':
            how = 'identical copy in current workspace'
        elif rel in raw_names:
            how = 'raw evidence ZIP'
        elif digest in dd_by_hash:
            how = 'deduplicated ZIP'
        elif digest in pinned and tracked[digest]:
            how = 'tracked pinned PDK file'
        elif copies.get(rel) == digest:
            how = 'backup copy'
        elif rel == 'IHP-Open-PDK-main/IHP-Open-PDK-main.zip' and pdk_sha == digest:
            how = 'restored PDK ZIP in workspace'
        else:
            how = 'NOT_COVERED'
            missing.append(rel)
        cover[how] = cover.get(how, 0) + 1
    out['coverage'] = cover
    out['not_covered'] = missing[:50]

    # physical restore of complete folders
    random.seed(2026)
    op_dirs = sorted({r[4].rsplit('/', 1)[0] for r in rows if '/op_' in r[4] and r[3] != 'identical'})
    pick = random.sample(op_dirs, 3)
    cited = ['validation/sa006/gui_demo/export/PS_NG50_gui_optimised.gds', 'validation/sa007/review/SA-007_review.zip',
             'validation/sa008/gui/PS_NG50_optimised_export.gds', 'validation/sa008/gui/d25/field_analysis.lyd25',
             'validation/sa008/review/SA-008_review.zip', 'validation/sa008/session/d25/field_analysis.lyd25',
             'validation/sa009/session/drain_bus_probes.gds', 'validation/sa009/session/two_metal_synthetic_layers.gds',
             'validation/sa006/PS_NG200/Eref2/runs/b00a3376e695485c/op_001/eval/it02_03_c0/operating_point.raw']
    targets = [r for r in rows if r[4] in cited or r[4].rsplit('/', 1)[0] in pick]
    ok = 0
    for cat, size, digest, inc, rel in targets:
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel in raw_names:
            data = raw.read(rel)
        elif digest in dd_by_hash:
            data = dd.read(dd_by_hash[digest])
        elif digest in pinned:
            data = (ROOT / pinned[digest]).read_bytes()
        else:
            continue
        dst.write_bytes(data)
        ok += sha(dst.read_bytes()) == digest and dst.stat().st_size == int(size)
    out['physical_restore'] = dict(op_folders=pick, files=len(targets), byte_identical=ok)

    bundles = {}
    for b in sorted([*backup.glob('*.bundle'), *backup.parent.glob('*.bundle'), *backup.parent.glob('sa012/*.bundle')]):
        v = subprocess.run(['git', 'bundle', 'verify', str(b)], cwd=ROOT, capture_output=True, text=True)
        bundles[b.name] = v.returncode == 0
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['git', 'init', '-q', td], check=True)
        f = subprocess.run(['git', '-C', td, 'fetch', '-q', str(backup / 'archive_stash_a9959a8_sa008_field_analysis_wip.bundle'),
                            'refs/archive/*:refs/archive/*'], capture_output=True, text=True)
        tip = subprocess.run(['git', '-C', td, 'for-each-ref', '--format=%(objectname) %(refname)', 'refs/archive'],
                             capture_output=True, text=True).stdout.strip()
    out['bundles_verify'] = bundles
    out['stash_restore'] = dict(fetch_ok=f.returncode == 0, refs=tip)
    out['zip_sha256'] = {z: sha((backup / z).read_bytes()) for z in ('legacy_raw_evidence.zip', 'legacy_regenerable_dedup.zip')}
    (HERE / 'restore_check.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    print(json.dumps({k: out[k] for k in ('raw_zip_members', 'raw_zip_members_verified', 'dedup_members',
                                          'dedup_members_verified', 'coverage', 'physical_restore')}))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
