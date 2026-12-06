"""rc6 release regression (SA decision rc6_GUI_implementation_assessment, s.4).

Runs, on the committed implementation, the official PSP runtime verification and ONE complete
pytest run of tests/ and Testing/ with KLAYOUT_HOME = an empty temporary folder, and records:
tested commit, clean tree before and after, dependency provenance, junit totals, the pytest summary
line (passes, subtests, skips, warnings), runtime, and that the real user's KLayout home and the
tracked scientific evidence are unchanged. No standalone S1 solve, no SA-010 content.

    C:\\Python313\\python.exe tools/rc6/run_release_regression_rc6.py
"""
import hashlib, json, os, platform, re, subprocess, sys, tempfile, time
import xml.etree.ElementTree as ET
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs' / 'rc6_hardening' / 'release_regression'
REAL_HOME = Path(os.environ['USERPROFILE']) / 'KLayout'
EXE = Path(os.environ.get('PEOC_KLAYOUT_EXE') or Path(os.environ['APPDATA']) / 'KLayout' / 'klayout_app.exe')


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def tree_hash(d):
    h = hashlib.sha256()
    if not d.exists():
        return 'absent'
    for p in sorted(d.rglob('*')):
        if p.is_file():
            h.update(str(p.relative_to(d)).encode() + b'\0' + p.read_bytes())
    return h.hexdigest()


def evidence_hash():
    """Hash of the tracked historical evidence (docs/SA-00N, runtime manifest, canonical profile) as committed."""
    files = git('ls-files', 'docs/SA-*', 'runtime', '*ihp_sg13g2_spec_rev1p2.json').splitlines()
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(f.encode() + b'\0' + (ROOT / f).read_bytes())
    return dict(files=len(files), sha256=h.hexdigest())


def versions():
    pk = {}
    for n in ('pytest', 'numpy', 'scipy', 'klayout', 'matplotlib', 'pluggy', 'packaging'):
        try:
            pk[n] = metadata.version(n)
        except Exception:
            pk[n] = 'not installed'
    return pk


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rec = dict(commit=git('rev-parse', 'HEAD'), branch=git('rev-parse', '--abbrev-ref', 'HEAD'),
               status_before=git('status', '--porcelain'),
               python=sys.version, executable_is_C_Python313=sys.executable.lower().startswith('c:\\python313'),
               platform=platform.platform(), packages=versions(),
               klayout_exe=dict(name=EXE.name, sha256=hashlib.sha256(EXE.read_bytes()).hexdigest() if EXE.exists() else 'absent'),
               real_klayout_home_before=tree_hash(REAL_HOME), evidence_before=evidence_hash())
    try:
        rec['klayout_version'] = subprocess.run([str(EXE), '-v'], capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception as exc:
        rec['klayout_version'] = f'unavailable: {exc}'
    t = time.time()
    r = subprocess.run([sys.executable, 'tools/runtime/verify_psp_runtime.py'], cwd=ROOT, capture_output=True, text=True)
    rec['psp_runtime'] = dict(exit_code=r.returncode, output=r.stdout[-4000:], stderr=r.stderr[-2000:],
                              seconds=round(time.time() - t, 1))
    home = Path(tempfile.mkdtemp(prefix='rc6_release_klayout_home_'))
    env = dict(os.environ, KLAYOUT_HOME=str(home))
    junit = OUT / 'full_regression_junit.xml'
    log = OUT / 'full_regression_pytest.log'
    t = time.time()
    with open(log, 'w', encoding='utf8') as fh:
        r = subprocess.run([sys.executable, '-m', 'pytest', 'tests', 'Testing', '-q', '-p', 'no:cacheprovider', '-rfEs',
                            f'--junitxml={junit}'], cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT)
    rec['pytest'] = dict(exit_code=r.returncode, wall_seconds=round(time.time() - t, 1),
                         klayout_home_was_empty_temp=True, klayout_home_entries_after=len(list(home.rglob('*'))))
    txt = log.read_text(encoding='utf8', errors='replace')
    lines = [l for l in txt.splitlines() if re.search(r'\d+ (passed|failed)', l)]
    rec['pytest']['summary_line'] = lines[-1].strip() if lines else 'not found'
    s = ET.parse(junit).getroot()
    suites = [s] if s.tag == 'testsuite' else list(s)
    tot = dict(tests=0, failures=0, errors=0, skipped=0, time=0.0)
    for su in suites:
        for k in tot:
            tot[k] += float(su.get(k, 0)) if k == 'time' else int(su.get(k, 0))
    rec['pytest']['junit_totals'] = tot
    rec['pytest']['skipped_cases'] = [f"{c.get('classname')}::{c.get('name')}: {c.find('skipped').get('message', '')[:200]}"
                                      for su in suites for c in su.iter('testcase') if c.find('skipped') is not None]
    rec['pytest']['collected_files'] = sorted({c.get('classname', '').rsplit('.', 1)[0] for su in suites for c in su.iter('testcase')})
    rec['real_klayout_home_after'] = tree_hash(REAL_HOME)
    rec['real_klayout_home_unchanged'] = rec['real_klayout_home_after'] == rec['real_klayout_home_before']
    rec['evidence_after'] = evidence_hash()
    rec['evidence_unchanged'] = rec['evidence_after'] == rec['evidence_before']
    rec['status_after'] = git('status', '--porcelain')
    rec['head_after'] = git('rev-parse', 'HEAD')
    (OUT / 'full_regression_summary.json').write_text(json.dumps(rec, indent=1), encoding='utf8')
    print(json.dumps({k: rec[k] for k in ('commit', 'real_klayout_home_unchanged', 'evidence_unchanged')}))
    print(rec['psp_runtime']['exit_code'], rec['pytest']['summary_line'], rec['pytest']['junit_totals'])


if __name__ == '__main__':
    main()
