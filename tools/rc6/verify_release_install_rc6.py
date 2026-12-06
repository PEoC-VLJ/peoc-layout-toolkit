"""Verify the rc6 release packages in disposable environments (SA decision rc6_closeout_and_SA-011_readiness, s.2).

Uses only new temporary folders: an extracted copy of the package (PEOC_REPO) and a new empty KLAYOUT_HOME per launch.
The user's real KLayout home and stored PEOC_REPO variable are not used or changed (process variables take precedence).

Steps:
  1 checksums      SHA256SUMS.txt matches the built files
  2 contents       ZIP entries == manifest; excluded files absent; required plug-in files present
  3 python         the extracted package imports from the extracted folder in clean CPython; reports the version
  4 install        fresh KLayout + macro from the package + PEOC_REPO=extracted rc6: menu entry, dialog title = version
  5 rollback       same home, PEOC_REPO -> git archive of v0.5.0rc5: title reports 0.5.0rc5
  6 reinstall      PEOC_REPO -> rc6 again: title reports the rc6 version
  7 uninstall      macro removed: no menu entry
  8 package tests  a targeted pytest selection run inside the extracted package (no excluded layout needed)
Writes docs/rc6_hardening/release/install_verification.json.
"""
import hashlib, io, json, os, shutil, subprocess, sys, tarfile, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / 'validation' / 'rc6' / 'release'
DOC = ROOT / 'docs' / 'rc6_hardening' / 'release'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
CHECK = ROOT / 'tools' / 'rc6' / 'release_install_check.py'
REQUIRED = ['klayout_power_switch_extractor/ui/probe_tool.py', 'klayout_power_switch_extractor/__init__.py',
            'resources/PEoC_Probe_Resistance.lym', 'klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json',
            'tools/runtime/verify_psp_runtime.py', 'runtime/psp_ngspice_runtime_manifest.json', 'LICENSE', 'NOTICE',
            'third_party/THIRD_PARTY_NOTICES.md', 'README.md', 'CITATION.cff']
PKG_TESTS = ['tests/test_rc6_settings_validation.py', 'tests/test_rc6_gui_state.py', 'tests/test_rc6_optimisation_stop.py',
             'tests/test_source_layout.py']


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


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONHOME', 'PYTHONPATH', 'KLAYOUT_HOME', 'PEOC_REPO')}
    env.update(extra)
    return env


def launch(home, repo, out, macro=True, gds=None):
    pm = home / 'pymacros'; pm.mkdir(parents=True, exist_ok=True)
    m = pm / 'PEoC_Probe_Resistance.lym'
    if macro:
        shutil.copyfile(REL / 'PEoC_Probe_Resistance.lym', m)
    elif m.exists():
        m.unlink()
    chk = str(CHECK).replace('\\', '/')
    (pm / 'zz_release_check.lym').write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<klayout-macro><description>rc6 release check</description><category>pymacros</category><autorun>true</autorun>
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
    env = clean_env(KLAYOUT_HOME=str(home), PEOC_REPO=str(repo), PEOC_CHECK_OUT=str(out), PEOC_CHECK_GDS=gds or '')
    t = time.time()
    p = subprocess.Popen([str(EXE), '-e'], env=env, cwd=str(home))
    while time.time() - t < 180 and not out.exists():
        time.sleep(0.5)
    try:
        p.wait(30)
    except subprocess.TimeoutExpired:
        p.kill()                                                        # our own test instance only
    r = json.loads(out.read_text(encoding='utf8')) if out.exists() else dict(error='no record written')
    r['wall_s'] = round(time.time() - t, 1)
    r['exit_code'] = p.returncode
    return r


def main():
    rec = dict(schema='peoc.rc6_release_install_verification/1', real_home_before=tree_hash(REAL_HOME), steps={})
    man = json.loads((REL / 'release-manifest.json').read_text(encoding='utf8'))
    ver = man['version']; zname = f'peoc-layout-toolkit-{ver}.zip'
    rec['manifest'] = dict(version=ver, source_commit=man['source_commit'], source_tree=man['source_tree'])
    # 1 checksums
    sums = [l.split('  ') for l in (REL / 'SHA256SUMS.txt').read_text().splitlines() if l]
    rec['steps']['1_checksums'] = dict(files={n: h == sha(REL / n) for h, n in sums})
    rec['steps']['1_checksums']['PASS'] = all(rec['steps']['1_checksums']['files'].values()) and len(sums) == 3
    # 2 contents
    work = Path(tempfile.mkdtemp(prefix='peoc_rc6_release_'))
    with zipfile.ZipFile(REL / zname) as z:
        names = z.namelist(); z.extractall(work / 'pkg')
    prefix = man['packages'][zname]['root_folder'] + '/'
    rel = {n[len(prefix):] for n in names}
    pkg = work / 'pkg' / prefix.rstrip('/')
    content_ok = all(sha(pkg / f) == d['sha256'] for f, d in man['files'].items())
    rec['steps']['2_contents'] = dict(entries=len(names), equals_manifest=rel == set(man['files']), content_hashes_match=content_ok,
                                      excluded_absent={f: f not in rel for f in man['excluded_unconfirmed_rights']},
                                      required_present={f: f in rel for f in REQUIRED},
                                      all_under_root=all(n.startswith(prefix) for n in names),
                                      macro_identical_to_package_copy=sha(pkg / 'resources/PEoC_Probe_Resistance.lym') == sha(REL / 'PEoC_Probe_Resistance.lym'))
    s2 = rec['steps']['2_contents']
    s2['PASS'] = (s2['equals_manifest'] and content_ok and all(s2['excluded_absent'].values()) and all(s2['required_present'].values())
                  and s2['all_under_root'] and s2['macro_identical_to_package_copy'])
    # 3 clean CPython import from the package
    r = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import klayout_power_switch_extractor as k; '
                        'from pathlib import Path; print(k.__version__); print(Path(k.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()))',
                        str(pkg)], capture_output=True, text=True, env=clean_env(), cwd=str(work))
    lines = r.stdout.split()
    rec['steps']['3_python'] = dict(version=lines[0] if lines else None, from_package=lines[1:2] == ['True'], stderr=r.stderr[-500:])
    rec['steps']['3_python']['PASS'] = rec['steps']['3_python']['version'] == ver and rec['steps']['3_python']['from_package']
    # rc5 for rollback: committed tree of the existing tag (not modified)
    old = work / 'rc5'
    data = subprocess.run(['git', 'archive', '--format=tar', 'v0.5.0rc5'], cwd=ROOT, capture_output=True, check=True).stdout
    tarfile.open(fileobj=io.BytesIO(data)).extractall(old, filter='data')
    home = work / 'klayout_home'; home.mkdir()
    gds = str(pkg / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds')
    out = work / 'check.json'
    want = f'Power-transistor resistance extractor {ver}'
    r4 = launch(home, pkg, out, gds=gds)
    r4['PASS'] = bool(r4['checks'].get('tools_menu_entry')) and r4['checks'].get('dialog_title') == want and r4['checks'].get('package_from_peoc_repo') is True
    rec['steps']['4_install'] = r4
    r5 = launch(home, old, out, gds=gds)
    r5['PASS'] = r5['checks'].get('dialog_title') == 'Power-transistor resistance extractor 0.5.0rc5' and r5['checks'].get('package_from_peoc_repo') is True
    rec['steps']['5_rollback_to_rc5'] = r5
    r6 = launch(home, pkg, out, gds=gds)
    r6['PASS'] = r6['checks'].get('dialog_title') == want and r6['checks'].get('package_from_peoc_repo') is True
    rec['steps']['6_reinstall_rc6'] = r6
    r7 = launch(home, pkg, out, macro=False, gds=gds)
    r7['PASS'] = r7['checks'].get('tools_menu_entry') is False and not r7.get('error')
    rec['steps']['7_uninstall'] = r7
    # 8 targeted tests inside the extracted package
    t = time.time()
    r = subprocess.run([sys.executable, '-m', 'pytest', *PKG_TESTS, '-q', '-p', 'no:cacheprovider'], cwd=str(pkg),
                       capture_output=True, text=True, env=clean_env(KLAYOUT_HOME=str(work / 'pytest_home')))
    tail = [l for l in r.stdout.splitlines() if l.strip()][-1:]
    rec['steps']['8_package_tests'] = dict(tests=PKG_TESTS, exit_code=r.returncode, summary=tail[0] if tail else '',
                                           seconds=round(time.time() - t, 1), PASS=r.returncode == 0)
    rec['real_home_after'] = tree_hash(REAL_HOME)
    rec['real_home_unchanged'] = rec['real_home_after'] == rec['real_home_before']
    rec['PASS'] = all(s['PASS'] for s in rec['steps'].values()) and rec['real_home_unchanged']
    txt = json.dumps(rec, indent=1).replace(str(work), '<TEMP_WORK>').replace(str(work).replace('\\', '/'), '<TEMP_WORK>')
    txt = txt.replace(str(work).replace('\\', '\\\\'), '<TEMP_WORK>')
    DOC.mkdir(parents=True, exist_ok=True)
    (DOC / 'install_verification.json').write_text(txt, encoding='utf8')
    print(json.dumps({k: (v['PASS'] if isinstance(v, dict) and 'PASS' in v else v) for k, v in rec['steps'].items()}, indent=1))
    print('real home unchanged', rec['real_home_unchanged'], 'PASS', rec['PASS'])
    shutil.rmtree(work, ignore_errors=True)
    return 0 if rec['PASS'] else 1


if __name__ == '__main__':
    sys.exit(main())
