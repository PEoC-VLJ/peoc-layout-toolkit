"""Build and verify the rc6 release distribution (SA decision rc6_closeout_and_SA-011_readiness, s.2).

Packages (written to validation/rc6/release/, git-ignored; the manifest and checksums are copied to
docs/rc6_hardening/release/):
  peoc-layout-toolkit-<version>.zip    committed source tree of HEAD (the plug-in runs from this folder: PEOC_REPO),
                                       minus the files whose redistribution rights are UNCONFIRMED
  PEoC_Probe_Resistance.lym            the KLayout entry macro (byte-identical to resources/)
  release-manifest.json                commit, tree, version, exclusions, SHA-256 of every packaged file
  SHA256SUMS.txt                       checksums of the three files above

Checks: clean tree; version metadata consistent; every packaged file byte-identical to its git blob; excluded files
absent; no SA-010 path or reference in packaged code; deterministic ZIP (fixed timestamps, sorted entries).

    C:\\Python313\\python.exe tools/rc6/build_release_rc6.py
"""
import hashlib, io, json, re, subprocess, sys, tarfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'validation' / 'rc6' / 'release'
DOC = ROOT / 'docs' / 'rc6_hardening' / 'release'
MACRO = 'resources/PEoC_Probe_Resistance.lym'
UNCONFIRMED = {   # third_party/THIRD_PARTY_NOTICES.md: redistribution rights UNCONFIRMED (kept in the private repository)
    'Examples/1.gds': 'external layout, source repository and licence not recorded',
    'Examples/inverter.gds': 'external demo, origin unknown',
    'Examples/constructed_dev5/constructed_five_source_vias.gds': 'derived from Examples/1.gds',
    'Examples/sa002_demo/drain_bus_probes.gds': 'derived from Examples/1.gds',
    'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds': 'derived from Examples/1.gds',
}
SA010 = re.compile(rb'SA-010|sa010|method_c', re.I)


def git(*a, binary=False):
    r = subprocess.run(['git', *a], cwd=ROOT, capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode('utf8').strip()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def blob_id(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def version():
    v = re.search(r'__version__ = "([^"]+)"', (ROOT / 'klayout_power_switch_extractor/__init__.py').read_text()).group(1)
    checks = {
        'pyproject.toml': f'version = "{v}"', 'src/peoc_toolkit_core.py': f'VERSION = "{v}"',
        'resources/PEoC_Layout_Toolkit.lym': f'<version>{v}</version>', 'resources/grain.xml': f'<version>{v}</version>',
        'CITATION.cff': f'version: {v}',
    }
    bad = [f for f, t in checks.items() if t not in (ROOT / f).read_text(encoding='utf8')]
    if bad:
        raise SystemExit(f'version metadata inconsistent: {bad}')
    return v


def main():
    if git('status', '--porcelain'):
        raise SystemExit('working tree not clean')
    ver = version()
    commit, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
    blobs = {}
    for line in git('ls-tree', '-r', '-z', 'HEAD').split('\0'):
        if line:
            meta, path = line.split('\t', 1)
            mode, typ, oid = meta.split()
            if typ == 'blob':
                blobs[path] = (mode, oid)
    missing_excl = [p for p in UNCONFIRMED if p not in blobs]
    if missing_excl:
        raise SystemExit(f'excluded paths not in the tree (list out of date): {missing_excl}')
    tar = tarfile.open(fileobj=io.BytesIO(git('archive', '--format=tar', 'HEAD', binary=True)))
    prefix = f'peoc-layout-toolkit-{ver}/'
    files, problems = {}, []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        members = sorted((m for m in tar.getmembers() if m.isfile()), key=lambda m: m.name)
        for m in members:
            if m.name in UNCONFIRMED:
                continue
            data = tar.extractfile(m).read()
            if m.name not in blobs or blob_id(data) != blobs[m.name][1]:
                problems.append(f'not byte-identical to git blob: {m.name}')
            info = zipfile.ZipInfo(prefix + m.name, (2026, 12, 6, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if blobs.get(m.name, ('',))[0] == '100755' else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
            files[m.name] = dict(sha256=sha(data), bytes=len(data))
    not_packaged = sorted(set(blobs) - set(files) - set(UNCONFIRMED))   # e.g. export-ignore attributes
    if not_packaged:
        problems.append(f'tracked files missing from the archive: {not_packaged[:10]}')
    code = ('klayout_power_switch_extractor/', 'src/', 'tests/', 'Testing/', 'resources/', 'tools/', 'Examples/', 'runtime/')
    named = [p for p in files if 'sa010' in p.lower() or 'sa-010' in p.lower()]
    sa010_paths = [p for p in named if p.startswith(code)]
    sa010_doc_paths = [p for p in named if not p.startswith(code)]   # documentation that records the exclusion
    sa010_refs = []
    for p in files:
        if p.startswith(code) and p.endswith(('.py', '.lym', '.json')) and not p.startswith('tools/rc6/'):
            if SA010.search(git('cat-file', 'blob', blobs[p][1], binary=True)):
                sa010_refs.append(p)
    if sa010_paths or sa010_refs:
        problems.append(f'SA-010 content: paths {sa010_paths}, references {sa010_refs}')
    OUT.mkdir(parents=True, exist_ok=True); DOC.mkdir(parents=True, exist_ok=True)
    zname = f'peoc-layout-toolkit-{ver}.zip'
    zbytes = buf.getvalue()
    (OUT / zname).write_bytes(zbytes)
    macro = (ROOT / MACRO).read_bytes()
    if blob_id(macro) != blobs[MACRO][1]:
        problems.append('macro differs from git blob')
    (OUT / 'PEoC_Probe_Resistance.lym').write_bytes(macro)
    with zipfile.ZipFile(OUT / zname) as z:   # re-read: CRC and content
        if z.testzip() is not None:
            problems.append('ZIP CRC failure')
        for n in z.namelist():
            if sha(z.read(n)) != files[n[len(prefix):]]['sha256']:
                problems.append(f'ZIP content mismatch {n}')
    manifest = dict(
        schema='peoc.rc6_release_manifest/1', version=ver, tag=f'v{ver}', source_commit=commit, source_tree=tree,
        note='The release tag is placed on the main merge commit; its tree must equal source_tree.',
        packages={zname: dict(sha256=sha(zbytes), bytes=len(zbytes), entries=len(files), root_folder=prefix.rstrip('/')),
                  'PEoC_Probe_Resistance.lym': dict(sha256=sha(macro), bytes=len(macro), source=MACRO)},
        excluded_unconfirmed_rights=UNCONFIRMED,
        sa010=dict(paths_in_code=sa010_paths, references_in_code=sa010_refs, documentation_only=sa010_doc_paths),
        byte_integrity='every packaged file equals its git blob (SHA-1 blob id recomputed from the packaged bytes)',
        problems=problems, verified=not problems,
        files=files)
    mtext = json.dumps(manifest, indent=1, sort_keys=False)
    (OUT / 'release-manifest.json').write_text(mtext, encoding='utf8')
    sums = ''.join(f'{sha((OUT / n).read_bytes())}  {n}\n' for n in (zname, 'PEoC_Probe_Resistance.lym', 'release-manifest.json'))
    (OUT / 'SHA256SUMS.txt').write_text(sums, encoding='ascii', newline='\n')
    (DOC / 'release-manifest.json').write_text(mtext, encoding='utf8')
    (DOC / 'SHA256SUMS.txt').write_text(sums, encoding='ascii', newline='\n')
    print(json.dumps({k: v for k, v in manifest.items() if k != 'files'}, indent=1))
    print(sums)
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
