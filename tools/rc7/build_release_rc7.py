"""Build and verify the rc7 release distribution (decision docs/directives/RC7_integrated_release_preparation.md, s.4-s.5).

Packages (validation/rc7/release/, git-ignored; manifest and checksums also copied to docs/release/rc7/):
  peoc-layout-toolkit-<version>.zip   committed source tree of HEAD (the plug-in runs from this folder: PEOC_REPO) minus
                                      (a) layouts whose redistribution rights are UNCONFIRMED (as rc6),
                                      (b) historical review/archive ZIPs under docs/ (kept in the private repository),
                                      (c) files that contain private machine paths or host names, except the runtime files
                                          the plug-in reads (disclosed in the manifest as an open privacy item)
  PEoC_Probe_Resistance.lym           the KLayout entry macro (byte-identical to resources/)
  release-manifest.json               commit, tree, version, exclusions, closure, licence files, SA-010 inventory,
                                      SHA-256 of every packaged file
  SHA256SUMS.txt                      checksums of the three files above (LF line endings)

Checks (any failure -> problems, exit 1): clean tree; consistent version metadata; every packaged file byte-identical to its
git blob; no excluded file in the ZIP; every runtime file the plug-in names (closure) packaged; licence and notice files and
the complete vendored PCell folder packaged; no credential pattern in packaged files; deterministic ZIP.

    C:\\Python313\\python.exe tools/rc7/build_release_rc7.py
"""
import hashlib, io, json, re, subprocess, sys, tarfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'validation' / 'rc7' / 'release'
DOC = ROOT / 'docs' / 'release' / 'rc7'
MACRO = 'resources/PEoC_Probe_Resistance.lym'
STAMP = (2026, 12, 19, 0, 0, 0)
UNCONFIRMED = {   # third_party/THIRD_PARTY_NOTICES.md: redistribution rights UNCONFIRMED (unchanged from rc6)
    'Examples/1.gds': 'external layout, source repository and licence not recorded',
    'Examples/inverter.gds': 'external demo, origin unknown',
    'Examples/constructed_dev5/constructed_five_source_vias.gds': 'derived from Examples/1.gds',
    'Examples/sa002_demo/drain_bus_probes.gds': 'derived from Examples/1.gds',
    'Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds': 'derived from Examples/1.gds',
}
# Private machine information (local account in absolute paths, host name, personal mail). The public website URL in
# README.md is intentional attribution and does not match (it is not a path).
_ACC, _HOST = b'jdu' + b'ro', b'laptop-' + b'javier'      # split so that this file does not match its own scan
PRIVATE = [re.compile(rb'(?i)users(?:\\\\|\\|/)+' + _ACC + rb'\b'), re.compile(rb'(?i)' + _HOST),
           re.compile(rb'(?i)' + _ACC + rb'ncortiz@|@gmail\.com')]
# Runtime files that contain such a path but are read by the plug-in (Metal3 optimisation library examples: provenance
# sidecars of Examples/sa006_results/*.gds). Kept, disclosed as an open item; changing historical records needs a decision.
RETAIN_RUNTIME = re.compile(r'^Examples/sa006_results/[^/]+\.json$')
CREDENTIAL = re.compile(rb'(?i)(api[_-]?key|secret|passw(?:or)?d|token)\s*[:=]\s*[\'"][A-Za-z0-9_\-]{16,}[\'"]|ghp_[A-Za-z0-9]{30,}'
                        rb'|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----')
LICENCE_FILES = ['LICENSE', 'NOTICE', 'third_party/THIRD_PARTY_NOTICES.md', 'third_party/ihp_sg13g2/LICENSE',
                 'third_party/ihp_sg13g2_drc/LICENSE', 'third_party/ihp_sg13g2_pycell/SOURCES.json',
                 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/pycell4klayout-api/LICENSE',
                 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/pypreprocessor/LICENSE',
                 'third_party/ihp_sg13g2/verilog-a/psp103/releasenotesPSP103.8.2.txt', 'CITATION.cff', 'README.md']
REQUIRED = ['klayout_power_switch_extractor/ui/probe_tool.py', 'klayout_power_switch_extractor/ui/explorer_panel.py',
            'klayout_power_switch_extractor/ui/codesign_panel.py', 'klayout_power_switch_extractor/ui/mlcodesign_panel.py',
            'klayout_power_switch_extractor/ui/mlcodesign_worker.py', 'klayout_power_switch_extractor/__init__.py', MACRO,
            'klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json',
            'tools/runtime/verify_psp_runtime.py', 'runtime/psp_ngspice_runtime_manifest.json',
            'docs/release/rc7/RELEASE_NOTES.md', 'docs/SA-013/wp6/USER_GUIDE.md', 'docs/SA-012/wp5/USER_GUIDE.md',
            'docs/SA-011/USER_GUIDE.md', 'docs/runtime/BOOTSTRAP.md']
LITERAL = re.compile(rb'[\'"]((?:docs|Examples|runtime|third_party|resources)/[A-Za-z0-9_./-]+)[\'"]')
SA010 = re.compile(rb'SA-010|sa010|sa010_methods|method_c', re.I)
USER_DOCS = ['README.md', 'docs/DELIVERY.md', 'docs/release/rc7/RELEASE_NOTES.md', 'docs/SA-008/USER_GUIDE.md',
             'docs/SA-008/DEMO_GUIDE.md', 'docs/SA-008/ACCEPTANCE_TEST.md', 'docs/SA-008/RELEASE_NOTES.md',
             'docs/SA-011/USER_GUIDE.md', 'docs/SA-012/wp5/USER_GUIDE.md', 'docs/SA-013/wp6/USER_GUIDE.md',
             'Examples/README.md', 'docs/runtime/BOOTSTRAP.md', 'docs/SA-013/pilot/TEAM_ACCESS.md']
MDLINK = re.compile(r'\]\(([^)#\s]+)(?:#[^)]*)?\)')


def archive_members(name, data):
    """(member, bytes) of a packaged .zip / .gz (one level, which is all the tree contains); [] for other files."""
    import gzip
    low = name.lower()
    try:
        if low.endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                return [(i.filename, z.read(i)) for i in z.infolist() if not i.is_dir()]
        if low.endswith('.gz'):
            return [(name[:-3], gzip.decompress(data))]
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        return [('<unreadable>', str(exc).encode())]
    return []


def doc_links(files, blobs, excluded):
    """Relative links in the packaged user documents: to an excluded file (disclosed) or to nothing (problem)."""
    to_excluded, broken = {}, {}
    for d in USER_DOCS:
        if d not in files:
            continue
        text = git('cat-file', 'blob', blobs[d][1], binary=True).decode('utf8', 'replace')
        for t in MDLINK.findall(text):
            if '://' in t or t.startswith('mailto:'):
                continue
            target = (Path(d).parent / t).as_posix()
            parts = []
            for x in target.split('/'):
                if x == '..' and parts:
                    parts.pop()
                elif x not in ('', '.'):
                    parts.append(x)
            target = '/'.join(parts)
            if target in files or any(f.startswith(target + '/') for f in files):
                continue
            (to_excluded if target in excluded or any(e.startswith(target + '/') for e in excluded) else broken).setdefault(d, []).append(target)
    return to_excluded, broken


def git(*a, binary=False):
    r = subprocess.run(['git', *a], cwd=ROOT, capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode('utf8').strip()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def blob_id(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def version():
    v = re.search(r'__version__ = "([^"]+)"', (ROOT / 'klayout_power_switch_extractor/__init__.py').read_text()).group(1)
    checks = {'pyproject.toml': f'version = "{v}"', 'src/peoc_toolkit_core.py': f'VERSION = "{v}"',
              'resources/PEoC_Layout_Toolkit.lym': f'<version>{v}</version>', 'resources/grain.xml': f'<version>{v}</version>',
              'CITATION.cff': f'version: {v}', 'README.md': f'`v{v}`', 'docs/CHANGELOG.md': f'# {v} ',
              'docs/release/rc7/RELEASE_NOTES.md': f'# Release notes: {v} '}
    bad = [f for f, t in checks.items() if t not in (ROOT / f).read_text(encoding='utf8')]
    if not (ROOT / 'docs/CHANGELOG.md').read_text(encoding='utf8').startswith(f'# {v} '):
        bad.append('docs/CHANGELOG.md (first entry)')
    return v, sorted(checks), bad


def closure(blobs):
    """Files the plug-in names in its own code (paths, and every file below a named directory)."""
    names = set()
    for p in blobs:
        if p.startswith(('klayout_power_switch_extractor/', 'src/')) and p.endswith('.py'):
            names.update(m.decode() for m in LITERAL.findall(git('cat-file', 'blob', blobs[p][1], binary=True)))
    files = set()
    for n in names:
        n = n.rstrip('/')
        if n in blobs:
            files.add(n)
        else:
            files.update(p for p in blobs if p.startswith(n + '/'))
    files.update(p for p in blobs if RETAIN_RUNTIME.match(p))   # Metal3 optimisation library examples (provenance)
    files.update(p for p in blobs if p.startswith('Examples/sa006_results/') and p.endswith(('.gds', '.json')))
    files.update(p for p in blobs if p.startswith('Examples/sa005_benchmarks/') and p.endswith(('.gds', '.cdl')))
    return sorted(files), sorted(names)


def main():
    problems = []
    if git('status', '--porcelain'):
        raise SystemExit('working tree not clean')
    ver, version_files, bad = version()
    if bad:
        problems.append(f'version metadata inconsistent: {bad}')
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
        problems.append(f'excluded paths not in the tree (list out of date): {missing_excl}')
    archives = {p: 'historical review/archive ZIP (kept in the private repository)' for p in blobs
                if p.startswith('docs/') and p.endswith('.zip')}
    private, retained = {}, {}
    for p, (_, oid) in blobs.items():
        data = git('cat-file', 'blob', oid, binary=True)
        hits = [r.pattern.decode() for r in PRIVATE if r.search(data)
                or any(r.search(md) for _, md in archive_members(p, data))]   # also inside archives (final decision s.4)
        if hits:
            (retained if RETAIN_RUNTIME.match(p) else private)[p] = 'contains private machine information (' + ', '.join(
                'local account path' if 'users' in h else 'host name' if 'laptop' in h else 'personal mail'
                for h in hits) + ')'
    if retained:   # final decision s.2/s.4: the final distribution carries no private machine path, not even in runtime data
        problems.append(f'runtime files with private machine information would be packaged: {sorted(retained)}')
    excluded = {**{p: 'UNCONFIRMED redistribution rights: ' + r for p, r in UNCONFIRMED.items()}, **archives, **private}
    need, named = closure(blobs)
    hit = [p for p in need if p in excluded]
    if hit:
        problems.append(f'closure files would be excluded: {hit[:20]}')
    tar = tarfile.open(fileobj=io.BytesIO(git('archive', '--format=tar', 'HEAD', binary=True)))
    prefix = f'peoc-layout-toolkit-{ver}/'
    files, buf, cred = {}, io.BytesIO(), []
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for m in sorted((m for m in tar.getmembers() if m.isfile()), key=lambda m: m.name):
            if m.name in excluded:
                continue
            data = tar.extractfile(m).read()
            if m.name not in blobs or blob_id(data) != blobs[m.name][1]:
                problems.append(f'not byte-identical to git blob: {m.name}')
            if CREDENTIAL.search(data):
                cred.append(m.name)
            for member, mdata in archive_members(m.name, data):      # decision s.4: scan inside packaged archives too
                if member == '<unreadable>':
                    problems.append(f'packaged archive cannot be scanned: {m.name}')
                if CREDENTIAL.search(mdata):
                    cred.append(f'{m.name}!{member}')
                if any(r.search(mdata) for r in PRIVATE):
                    problems.append(f'private machine information inside packaged archive member: {m.name}!{member}')
            info = zipfile.ZipInfo(prefix + m.name, STAMP)
            info.create_system = 3
            info.external_attr = (0o100755 if blobs.get(m.name, ('',))[0] == '100755' else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
            files[m.name] = dict(sha256=sha(data), bytes=len(data))
    if cred:
        problems.append(f'credential pattern in packaged files: {cred}')
    not_packaged = sorted(set(blobs) - set(files) - set(excluded))
    if not_packaged:
        problems.append(f'tracked files missing from the archive: {not_packaged[:10]}')
    for group, lst in (('required', REQUIRED), ('licence', LICENCE_FILES), ('closure', need)):
        miss = [p for p in lst if p not in files]
        if miss:
            problems.append(f'{group} files not packaged: {miss[:20]}')
    pycell = [p for p in blobs if p.startswith('third_party/ihp_sg13g2_pycell/')]
    if [p for p in pycell if p not in files]:
        problems.append('vendored PCell folder incomplete (GPL source/notices must stay)')
    links_excluded, links_broken = doc_links(files, blobs, excluded)
    if links_broken:
        problems.append(f'user documents link to files that do not exist: {links_broken}')
    # SA-010: inventory, not a failure (experimental, non-default research code since develop integration)
    code = ('klayout_power_switch_extractor/', 'src/', 'resources/')
    sa010_refs = sorted(p for p in files if p.startswith(code) and p.endswith(('.py', '.lym', '.json'))
                        and SA010.search(git('cat-file', 'blob', blobs[p][1], binary=True)))
    # tests that name an excluded file need the repository checkout
    tests_need_repo = {}
    for p in files:
        if p.startswith(('tests/', 'Testing/')) and p.endswith('.py'):
            data = git('cat-file', 'blob', blobs[p][1], binary=True)
            names = [e for e in excluded if e.encode() in data or e.endswith('.gds') and re.search(
                rb'(?<![A-Za-z0-9_.-])' + re.escape(Path(e).name.encode()), data)]
            if names:
                tests_need_repo[p] = sorted(names)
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
            if not n.startswith(prefix) or sha(z.read(n)) != files[n[len(prefix):]]['sha256']:
                problems.append(f'ZIP content mismatch {n}')
        if len(z.namelist()) != len(files):
            problems.append('ZIP entry count differs from manifest')
    manifest = dict(
        schema='peoc.rc7_release_manifest/1', version=ver, proposed_tag=f'v{ver}', status='academic pre-release package (published only after verification)',
        source_commit=commit, source_tree=tree,
        note=('Package built from source_commit. The manifest, checksums and verification records are committed afterwards '
              '(evidence-only, docs/release/rc7/); the proposed release tag goes on the main merge commit, whose tree must '
              'equal that evidence commit\'s tree and differ from source_tree only under docs/release/rc7/.'),
        version_files=version_files,
        packages={zname: dict(sha256=sha(zbytes), bytes=len(zbytes), entries=len(files), root_folder=prefix.rstrip('/')),
                  'PEoC_Probe_Resistance.lym': dict(sha256=sha(macro), bytes=len(macro), source=MACRO)},
        excluded=dict(unconfirmed_rights=UNCONFIRMED, archives=sorted(archives), private_machine_information=private),
        open_items=dict(private_machine_information_retained_runtime=retained),
        tests_needing_repository_checkout=tests_need_repo,
        user_doc_links_to_excluded=links_excluded,
        closure=dict(named_by_code=named, files=len(need), all_packaged=not [p for p in need if p not in files]),
        licence_files=LICENCE_FILES, pycell_folder_files=len(pycell),
        sa010=dict(status='experimental, non-default research code (decision s.3)', code_files_referencing=sa010_refs),
        byte_integrity='every packaged file equals its git blob (SHA-1 blob id recomputed from the packaged bytes)',
        problems=problems, verified=not problems, files=files)
    mtext = json.dumps(manifest, indent=1)
    (OUT / 'release-manifest.json').write_text(mtext, encoding='utf8', newline='\n')
    sums = ''.join(f'{sha((OUT / n).read_bytes())}  {n}\n' for n in (zname, 'PEoC_Probe_Resistance.lym', 'release-manifest.json'))
    (OUT / 'SHA256SUMS.txt').write_bytes(sums.encode('ascii'))
    (DOC / 'release-manifest.json').write_text(mtext, encoding='utf8', newline='\n')
    (DOC / 'SHA256SUMS.txt').write_bytes(sums.encode('ascii'))
    print(json.dumps({k: v for k, v in manifest.items() if k not in ('files', 'excluded', 'tests_needing_repository_checkout', 'closure')},
                     indent=1)[:4000])
    print('excluded:', {k: len(v) for k, v in manifest['excluded'].items()}, 'closure files:', len(need),
          'tests needing repo:', len(tests_need_repo))
    print(sums)
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
