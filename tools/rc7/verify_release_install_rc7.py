"""Verify the rc7 release packages in disposable environments (decision RC7_integrated_release_preparation, s.5-s.6).

Uses only new temporary folders: an extracted copy of the package (PEOC_REPO) and a new empty KLAYOUT_HOME. The user's
real KLayout home and stored PEOC_REPO user variable are not used or changed (process variables take precedence); both are
fingerprinted before and after.

Steps:
  1 checksums      SHA256SUMS.txt (LF only) matches the built files
  2 contents       ZIP entries == manifest; every excluded file absent; required, licence and closure files present
  3 python         the extracted package imports from the extracted folder in clean CPython; reports the version
  4 closure        tools/rc7/closure_probe.py inside the package: pinned data of all five workflows (no solve)
  5 install        fresh KLayout home + macro + PEOC_REPO=extracted rc7: menu entry, title, four selector workflows,
                   Metal3 optimisation tab, switching to every workflow
  6 rollback       same home, PEOC_REPO -> git archive of v0.5.0rc6: title reports 0.5.0rc6
  7 upgrade        PEOC_REPO -> rc7 again (rc6 -> rc7 upgrade): title and workflows as in step 5
  8 uninstall      macro removed: no menu entry
  9 package tests  targeted release tests run inside the extracted package (none needs an excluded file)
 10 privacy scan   independent scan of every ZIP entry and of the members of packaged archives: private machine
                   information and credential patterns (final decision s.4)
 11 quick start    the release-ZIP quick start: the pinned PSP runtime is placed in <package>/validation/dev4 as
                   docs/runtime/BOOTSTRAP.md describes (hash-pinned files copied from this machine's runtime), verified
                   there, and the registry example NMOS_NG1 is extracted with the dialog's compute function; it must
                   reproduce the recorded R_DS(on) = 141.5 Ohm (accepted SA-003 operating point, not a new one)
Writes docs/release/rc7/install_verification.json.
"""
import hashlib, io, json, os, shutil, subprocess, sys, tarfile, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / 'validation' / 'rc7' / 'release'
DOC = ROOT / 'docs' / 'release' / 'rc7'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
CHECK = ROOT / 'tools' / 'rc7' / 'release_install_check.py'
MODES = ['manual', 'explorer', 'codesign', 'mlcodesign']
PKG_TESTS = ['tests/test_source_layout.py', 'tests/test_rc6_settings_validation.py', 'tests/test_rc6_gui_state.py',
             'tests/test_rc6_optimisation_stop.py', 'tests/test_provenance_moved_clone.py', 'tests/test_sa013_mlcodesign.py',
             'tests/test_sa012_codesign.py', 'tests/test_sa011_cp3_explorer.py']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree_hash(d):
    h = hashlib.sha256()
    if not d.exists():
        return 'absent'
    for p in sorted(d.rglob('*')):
        if p.is_file():
            h.update(str(p.relative_to(d)).encode() + b'\0' + p.read_bytes())
    return h.hexdigest()


def stored_peoc_repo():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
            return hashlib.sha256(str(winreg.QueryValueEx(k, 'PEOC_REPO')[0]).encode()).hexdigest()
    except OSError:
        return 'absent'


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONHOME', 'PYTHONPATH', 'KLAYOUT_HOME', 'PEOC_REPO')}
    env.update(extra)
    return env


def launch(home, repo, out, macro=True, gds=None, workflows=False):
    pm = home / 'pymacros'; pm.mkdir(parents=True, exist_ok=True)
    m = pm / 'PEoC_Probe_Resistance.lym'
    if macro:
        shutil.copyfile(REL / 'PEoC_Probe_Resistance.lym', m)
    elif m.exists():
        m.unlink()
    chk = str(CHECK).replace('\\', '/')
    (pm / 'zz_release_check.lym').write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<klayout-macro><description>rc7 release check</description><category>pymacros</category><autorun>true</autorun>
<autorun-early>false</autorun-early><priority>10</priority><show-in-menu>false</show-in-menu><interpreter>python</interpreter>
<text>import pya
_peoc_rel_timer = pya.QTimer()
_peoc_rel_timer.setSingleShot(True)
_peoc_rel_timer.timeout = lambda: exec(open(r'{chk}', encoding='utf8').read(), {{'__name__': '__peoc_release_check__'}})
_peoc_rel_timer.start(4000)
</text></klayout-macro>
''', encoding='utf8')
    if out.exists():
        out.unlink()
    env = clean_env(KLAYOUT_HOME=str(home), PEOC_REPO=str(repo), PEOC_CHECK_OUT=str(out), PEOC_CHECK_GDS=gds or '',
                    PEOC_CHECK_WORKFLOWS='1' if workflows else '0')
    t = time.time()
    p = subprocess.Popen([str(EXE), '-e'], env=env, cwd=str(home))
    while time.time() - t < 240 and not out.exists():
        time.sleep(0.5)
    try:
        p.wait(60)
    except subprocess.TimeoutExpired:
        p.kill()                                                        # our own test instance only
    r = json.loads(out.read_text(encoding='utf8')) if out.exists() else dict(error='no record written', checks={})
    r['wall_s'] = round(time.time() - t, 1)
    r['exit_code'] = p.returncode
    return r


def workflows_ok(r):
    w = r['checks'].get('workflows') or {}
    return (w.get('modes') == MODES and 'Metal3 optimisation' in (w.get('tabs') or [])
            and all((w.get('panels') or {}).get(k) for k in ('explorer', 'codesign', 'mlcodesign'))
            and all(v is True for v in (w.get('switched') or {}).values()) and len(w.get('switched') or {}) == len(MODES)
            and w.get('mlcodesign_identity_shown') is True)


def main():
    rec = dict(schema='peoc.rc7_release_install_verification/1', real_home_before=tree_hash(REAL_HOME),
               stored_peoc_repo_before=stored_peoc_repo(), steps={})
    man = json.loads((REL / 'release-manifest.json').read_text(encoding='utf8'))
    ver = man['version']; zname = f'peoc-layout-toolkit-{ver}.zip'
    rec['manifest'] = dict(version=ver, source_commit=man['source_commit'], source_tree=man['source_tree'])
    # 1 checksums
    raw = (REL / 'SHA256SUMS.txt').read_bytes()
    sums = [l.split('  ') for l in raw.decode('ascii').split('\n') if l]
    s1 = dict(files={n: h == sha(REL / n) for h, n in sums}, lf_only=b'\r' not in raw and raw.endswith(b'\n'),
              committed_copy_identical=(DOC / 'SHA256SUMS.txt').read_bytes() == raw)
    s1['PASS'] = all(s1['files'].values()) and len(sums) == 3 and s1['lf_only'] and s1['committed_copy_identical']
    rec['steps']['1_checksums'] = s1
    # 2 contents
    work = Path(tempfile.mkdtemp(prefix='peoc_rc7_release_'))
    with zipfile.ZipFile(REL / zname) as z:
        names = z.namelist(); z.extractall(work / 'pkg')
    prefix = man['packages'][zname]['root_folder'] + '/'
    rel = {n[len(prefix):] for n in names}
    pkg = work / 'pkg' / prefix.rstrip('/')
    excl = [p for grp in man['excluded'].values() for p in grp]
    s2 = dict(entries=len(names), equals_manifest=rel == set(man['files']),
              content_hashes_match=all(sha(pkg / f) == d['sha256'] for f, d in man['files'].items()),
              excluded_absent=all(f not in rel for f in excl), excluded_count=len(excl),
              licence_present=all(f in rel for f in man['licence_files']), closure_all_packaged=man['closure']['all_packaged'],
              all_under_root=all(n.startswith(prefix) for n in names),
              macro_identical_to_package_copy=sha(pkg / 'resources/PEoC_Probe_Resistance.lym') == sha(REL / 'PEoC_Probe_Resistance.lym'),
              no_field_archives=not [n for n in rel if n.startswith('validation/')], builder_problems=man['problems'])
    s2['PASS'] = all(v is True for k, v in s2.items() if isinstance(v, bool)) and not man['problems']
    rec['steps']['2_contents'] = s2
    # 3 clean CPython import from the package
    r = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import klayout_power_switch_extractor as k; '
                        'from pathlib import Path; print(k.__version__); print(Path(k.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()))',
                        str(pkg)], capture_output=True, text=True, env=clean_env(), cwd=str(work))
    lines = r.stdout.split()
    s3 = dict(version=lines[0] if lines else None, from_package=lines[1:2] == ['True'], stderr=r.stderr[-500:])
    s3['PASS'] = s3['version'] == ver and s3['from_package']
    rec['steps']['3_python'] = s3
    # 4 closure probe inside the package
    t = time.time()
    r = subprocess.run([sys.executable, str(pkg / 'tools/rc7/closure_probe.py'), str(pkg), str(work / 'closure')],
                       capture_output=True, text=True, env=clean_env(KLAYOUT_HOME=str(work / 'probe_home')), cwd=str(work))
    try:
        s4 = json.loads(r.stdout)
        s4 = dict(probes={k: dict(PASS=v['PASS'], value=v.get('value'), error=v.get('error')) for k, v in s4['probes'].items()},
                  PASS=s4['PASS'])
    except Exception:
        s4 = dict(PASS=False, stdout=r.stdout[-1000:], stderr=r.stderr[-1500:])
    s4['seconds'] = round(time.time() - t, 1)
    rec['steps']['4_closure'] = s4
    # rc6 for rollback: committed tree of the existing tag (not modified)
    old = work / 'rc6'
    data = subprocess.run(['git', 'archive', '--format=tar', 'v0.5.0rc6'], cwd=ROOT, capture_output=True, check=True).stdout
    tarfile.open(fileobj=io.BytesIO(data)).extractall(old, filter='data')
    home = work / 'klayout_home'; home.mkdir()
    gds = str(pkg / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds')
    out = work / 'check.json'
    want = f'Power-transistor resistance extractor {ver}'
    r5 = launch(home, pkg, out, gds=gds, workflows=True)
    r5['PASS'] = (bool(r5['checks'].get('tools_menu_entry')) and r5['checks'].get('dialog_title') == want
                  and r5['checks'].get('package_from_peoc_repo') is True and workflows_ok(r5) and not r5.get('error'))
    rec['steps']['5_install'] = r5
    r6 = launch(home, old, out, gds=gds)
    r6['PASS'] = r6['checks'].get('dialog_title') == 'Power-transistor resistance extractor 0.5.0rc6' and r6['checks'].get('package_from_peoc_repo') is True
    rec['steps']['6_rollback_to_rc6'] = r6
    r7 = launch(home, pkg, out, gds=gds, workflows=True)
    r7['PASS'] = r7['checks'].get('dialog_title') == want and r7['checks'].get('package_from_peoc_repo') is True and workflows_ok(r7)
    rec['steps']['7_upgrade_rc6_to_rc7'] = r7
    r8 = launch(home, pkg, out, macro=False, gds=gds)
    r8['PASS'] = r8['checks'].get('tools_menu_entry') is False and not r8.get('error')
    rec['steps']['8_uninstall'] = r8
    # 9 targeted tests inside the extracted package
    need_repo = set(man['tests_needing_repository_checkout'])
    t = time.time()
    r = subprocess.run([sys.executable, '-m', 'pytest', *PKG_TESTS, '-q', '-p', 'no:cacheprovider'], cwd=str(pkg),
                       capture_output=True, text=True, env=clean_env(KLAYOUT_HOME=str(work / 'pytest_home')))
    tail = [l for l in r.stdout.splitlines() if l.strip()][-1:]
    rec['steps']['9_package_tests'] = dict(tests=PKG_TESTS, needing_repository=sorted(need_repo & set(PKG_TESTS)),
                                           exit_code=r.returncode, summary=tail[0] if tail else '', failures=[l for l in r.stdout.splitlines() if l.startswith('FAILED')][:20],
                                           seconds=round(time.time() - t, 1), PASS=r.returncode == 0 and not (need_repo & set(PKG_TESTS)))
    # 10 independent privacy / credential scan of the built ZIP, archive members included
    sys.path.insert(0, str(ROOT / 'tools' / 'rc7'))
    import build_release_rc7 as B
    hits, scanned, members = [], 0, 0
    with zipfile.ZipFile(REL / zname) as z:
        for i in z.infolist():
            data = z.read(i); scanned += 1
            inner = B.archive_members(i.filename, data); members += len(inner)
            for member, mdata in [(None, data)] + inner:
                if member == '<unreadable>' or B.CREDENTIAL.search(mdata) or any(r.search(mdata) for r in B.PRIVATE):
                    hits.append(i.filename + (f'!{member}' if member else ''))
    rec['steps']['10_privacy_scan'] = dict(entries=scanned, archive_members=members, hits=hits, PASS=not hits and scanned == len(names))
    # 11 release-ZIP quick start (after the package tests, so the runtime copy cannot influence them)
    t = time.time()
    src_rt = ROOT / 'validation' / 'dev4'
    be = json.loads((src_rt / 'backend.json').read_text(encoding='utf8'))
    rels = ['backend.json', be['ngspice']['path'], be['osdi']['path'], be['osdi_build_manifest']['path']] + \
        [a['path'] for a in be.get('runtime_artifacts', [])]
    for rp in rels:
        (pkg / 'validation' / 'dev4' / rp).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_rt / rp, pkg / 'validation' / 'dev4' / rp)
    r = subprocess.run([sys.executable, str(pkg / 'tools/rc7/quickstart_check.py'), str(pkg), str(work / 'qs')], cwd=str(pkg),
                       capture_output=True, text=True, env=clean_env(KLAYOUT_HOME=str(work / 'qs_home')))
    try:
        s11 = json.loads([l for l in r.stdout.splitlines() if l.startswith('{')][-1])
    except Exception:
        s11 = dict(PASS=False, stdout=r.stdout[-800:], stderr=r.stderr[-1500:])
    s11.update(runtime_files_copied=len(rels), seconds=round(time.time() - t, 1))
    rec['steps']['11_quick_start'] = s11
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['stored_peoc_repo_after'] = stored_peoc_repo()
    rec['real_home_unchanged'] = rec['real_home_after'] == rec['real_home_before']
    rec['stored_peoc_repo_unchanged'] = rec['stored_peoc_repo_after'] == rec['stored_peoc_repo_before']
    rec['PASS'] = all(s['PASS'] for s in rec['steps'].values()) and rec['real_home_unchanged'] and rec['stored_peoc_repo_unchanged']
    txt = json.dumps(rec, indent=1)
    for w in (str(work), str(work).replace('\\', '/'), str(work).replace('\\', '\\\\')):
        txt = txt.replace(w, '<TEMP_WORK>')
    for u in (str(Path.home()), str(Path.home()).replace('\\', '/'), str(Path.home()).replace('\\', '\\\\')):
        txt = txt.replace(u, '~')
    DOC.mkdir(parents=True, exist_ok=True)
    (DOC / 'install_verification.json').write_text(txt, encoding='utf8', newline='\n')
    print(json.dumps({k: v['PASS'] for k, v in rec['steps'].items()}, indent=1))
    print('real home unchanged', rec['real_home_unchanged'], 'stored PEOC_REPO unchanged', rec['stored_peoc_repo_unchanged'], 'PASS', rec['PASS'])
    shutil.rmtree(work, ignore_errors=True)
    return 0 if rec['PASS'] else 1


if __name__ == '__main__':
    sys.exit(main())
