"""SA-012 closeout archive (decision docs/directives/SA-012_final_scientific_acceptance.md s.6).

    python tools/sa012/package_closeout.py

Writes into docs/SA-012/archive/ (committed, so the archive is recoverable from the repository) and copies the same files
to ~/peoc_backup/sa012/ (second copy outside the repository):
  * the ORIGINAL submitted packages, byte-identical: SA-012_final_review.zip (sha256 3e5eed7b…be7, the package the assessor
    reviewed) and SA-012_pilot_review.zip, each with its .sha256; their hashes are checked before copying;
  * SA-012_closeout_review.zip: all SA-012 decisions, docs/SA-012 (without the archive folder), the SA-012 tools, the
    co-design, exact-area and evaluator code, the SA-012 and closeout tests, the packaging and regression harness, the
    SA-012 example layouts, AND the complete raw records of every SA-012 phase from the git-ignored validation/sa012
    (evaluator cache records, candidate GDS and JSON, run logs, ngspice netlists and outputs, DRC/LVS reports, instance
    and PCell audits, GUI session work folders). Excluded raw files: copies of the pinned PDK / runtime (osdi, model
    libraries, executables, PDK scripts and rule decks, venvs), disposable KLayout homes, earlier review ZIPs and the
    unredacted pytest JUnit / log copies (their redacted versions are committed under docs/SA-012/final/);
  * SA-012_closeout_review_manifest.json (sha256 and size of every archived file, its origin, the commit) and the ZIP's
    .sha256. The ZIP is re-opened and every entry verified against the manifest.
Privacy gate: no archived file may contain the user or host name, an e-mail address or a credential pattern; the script
stops otherwise (nothing is written)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCH = ROOT / 'docs/SA-012/archive'
BACKUP = Path.home() / 'peoc_backup' / 'sa012'
ORIGINALS = {'SA-012_final_review.zip': '3e5eed7b79ce32346de58feb9af5258e557626c1d831d5384b0aaac89ae48be7',
             'SA-012_pilot_review.zip': None}
INCLUDE = ['docs/directives/SA-012_plan_acceptance.md', 'docs/directives/SA-012_interim_assessment.md',
           'docs/directives/SA-012_pilot_assessment.md', 'docs/directives/SA-012_final_scientific_acceptance.md',
           'docs/SA-012', 'tools/sa012', 'Examples/sa012', 'klayout_power_switch_extractor/codesign',
           'klayout_power_switch_extractor/ui/codesign_panel.py', 'klayout_power_switch_extractor/ui/codesign_worker.py',
           'klayout_power_switch_extractor/ui/explorer_job.py', 'klayout_power_switch_extractor/optimisation/exact_area.py',
           'klayout_power_switch_extractor/optimisation/finger_model.py', 'klayout_power_switch_extractor/optimisation/evaluate.py',
           'tools/packaging/build_dist.py', 'tools/maintenance/run_full_regression.py',
           'tests/test_sa012_analytic.py', 'tests/test_sa012_exact_area.py', 'tests/test_sa012_codesign.py',
           'tests/test_sa012_closeout.py', 'tests/test_release_write_diagnostics.py', 'tests/test_reproducible_delivery.py',
           'tests/test_sa006_mos.py']
RAW = ROOT / 'validation/sa012'
RAW_EXCL_EXT = {'.osdi', '.lib', '.exe', '.bat', '.tcl', '.py', '.pyc', '.lvs', '.drc', '.lyp', '.lyt', '.dll', '.zip'}
RAW_EXCL_NAMES = {'spinit', 'LICENSE', 'junit_raw.xml', 'pytest.log', 'job_records.jsonl'}   # job records: redacted copy in session.json
RAW_EXCL_PREFIX = ('review/', 'closeout_gui/klayout_home/', 'codesign_gui/klayout_home/')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rel(p):
    return str(p.relative_to(ROOT)).replace('\\', '/')


def raw_files():
    out = []
    for p in sorted(RAW.rglob('*')):
        if not p.is_file():
            continue
        r = p.relative_to(RAW).as_posix()
        if (r.startswith(RAW_EXCL_PREFIX) or '/tech/' in r or '/venv/' in r or p.suffix.lower() in RAW_EXCL_EXT
                or p.name in RAW_EXCL_NAMES or re.match(r'final/rerun_delivery_\d+\.xml$', r)):
            continue
        out.append(p)
    return out


def privacy_findings(files):
    pats = [re.compile(re.escape(os.environ[k]).encode(), re.I) for k in ('USERNAME', 'COMPUTERNAME') if len(os.environ.get(k, '')) > 2]
    pats += [re.compile(rb'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]*(com|org|net|de|edu)\b'),
             re.compile(rb'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}'),
             re.compile(rb'(password|passwd|api[_-]?key|secret)\s*[=:]\s*["\']?[A-Za-z0-9/+_-]{8,}', re.I)]
    allowed = re.compile(rb'noreply@anthropic\.com')
    bad = []
    for f in files:
        if f.suffix.lower() in ('.png', '.gds', '.gz', '.zip', '.raw'):
            continue                                       # binary; PNGs are widget renders checked visually
        b = allowed.sub(b'', f.read_bytes())
        for i, p in enumerate(pats):
            if p.search(b):
                bad.append((rel(f), ('user', 'host', 'email', 'credential', 'secret')[i] if len(pats) == 5 else i))
    return bad


def main():
    src = ROOT / 'validation/sa012/review'
    for n, h in ORIGINALS.items():
        b = (src / n).read_bytes()
        rec = (src / f'{n}.sha256').read_text(encoding='utf8').split()[0]
        if sha(b) != rec or (h and rec != h):
            print(f'REFUSED: {n} differs from its recorded hash'); return 2
    files = []
    for inc in INCLUDE:
        p = ROOT / inc
        files += sorted(f for f in (p.rglob('*') if p.is_dir() else [p]) if f.is_file() and '__pycache__' not in f.parts
                        and ARCH not in f.parents)
    raw = raw_files()
    bad = privacy_findings(files + raw)
    if bad:
        print('REFUSED by the privacy gate:'); [print('  ', b) for b in bad[:40]]; return 3
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    entries = {}
    for f in files:
        entries[rel(f)] = dict(sha256=sha(f.read_bytes()), bytes=f.stat().st_size, origin='repository')
    for f in raw:
        entries[rel(f)] = dict(sha256=sha(f.read_bytes()), bytes=f.stat().st_size, origin='raw record (git-ignored validation/sa012)')
    ARCH.mkdir(parents=True, exist_ok=True)
    for n in ORIGINALS:
        for suf in ('', '.sha256'):
            shutil.copyfile(src / f'{n}{suf}', ARCH / f'{n}{suf}')
    orig = {n: sha((ARCH / n).read_bytes()) for n in ORIGINALS}
    man = dict(schema='peoc.sa012.closeout_archive/1', parent_commit=commit,
               built_from='working tree of the SA-012 closeout documentation commit (child of parent_commit)', decision='docs/directives/SA-012_final_scientific_acceptance.md',
               original_packages={n: dict(sha256=h, file=f'docs/SA-012/archive/{n}') for n, h in orig.items()},
               counts=dict(repository=len(files), raw=len(raw)), files=entries,
               excluded_raw='pinned PDK / runtime copies (osdi, model libraries, executables, PDK scripts, rule decks, venvs), disposable '
                            'KLayout homes, earlier review ZIPs (archived separately), unredacted pytest JUnit/log copies (redacted '
                            'versions committed in docs/SA-012/final/), the stub job-record file of the closeout GUI session '
                            '(temporary paths; its records are in the redacted docs/SA-012/closeout/gui_session/session.json)',
               privacy='no user or host name, e-mail address or credential pattern in any archived text file (gate in this script)')
    mpath = ARCH / 'SA-012_closeout_review_manifest.json'
    mtext = json.dumps(man, indent=1, sort_keys=True) + '\n'
    mpath.write_text(mtext, encoding='utf8', newline='\n')
    z = ARCH / 'SA-012_closeout_review.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(entries):
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 8, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, (ROOT / name).read_bytes())
        zi = zipfile.ZipInfo('SA-012_closeout_review_manifest.json', date_time=(2026, 12, 8, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(zi, mtext.encode('utf8'))
    with zipfile.ZipFile(z) as zf:                       # verify every entry against the manifest
        assert zf.testzip() is None
        bad = [n for n, e in entries.items() if sha(zf.read(n)) != e['sha256']]
        assert not bad and len(zf.namelist()) == len(entries) + 1, bad[:5]
        assert zf.read('SA-012_closeout_review_manifest.json').decode('utf8') == mtext
    hz = sha(z.read_bytes())
    (ARCH / 'SA-012_closeout_review.zip.sha256').write_text(f'{hz}  SA-012_closeout_review.zip\n', encoding='utf8', newline='\n')
    BACKUP.mkdir(parents=True, exist_ok=True)
    for f in ARCH.iterdir():
        shutil.copyfile(f, BACKUP / f.name)
    same = all(sha((BACKUP / f.name).read_bytes()) == sha(f.read_bytes()) for f in ARCH.iterdir())
    print(json.dumps(dict(parent_commit=commit, repository_files=len(files), raw_files=len(raw), zip_bytes=z.stat().st_size, zip_sha256=hz,
                          originals=orig, backup_copy_verified=same), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
