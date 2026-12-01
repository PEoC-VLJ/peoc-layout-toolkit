"""SA-008 Test I: summary of the full regression JUnit (collection, pass/fail/skip/error, durations, new SA-008 tests).

    python tools/sa008/regression_summary.py <junit.xml> <log> <wall_s> -> docs/SA-008/evidence/test_i_full_regression.json"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    junit, log, wall = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    t = ET.parse(junit).getroot()
    cases = list(t.iter('testcase'))
    res = dict(passed=0, failed=0, error=0, skipped=0)
    failed, skipped = [], []
    for c in cases:
        name = f"{c.get('classname')}::{c.get('name')}"
        if c.find('failure') is not None:
            res['failed'] += 1; failed.append(name)
        elif c.find('error') is not None:
            res['error'] += 1; failed.append(name)
        elif c.find('skipped') is not None:
            res['skipped'] += 1; skipped.append(dict(test=name, reason=c.find('skipped').get('message')))
        else:
            res['passed'] += 1
    sa008 = [f"{c.get('classname')}::{c.get('name')}" for c in cases if 'test_sa008' in (c.get('classname') or '')]
    slow = sorted(((float(c.get('time') or 0), f"{c.get('classname')}::{c.get('name')}") for c in cases), reverse=True)[:10]
    tail = log.read_text(encoding='utf8', errors='replace').strip().splitlines()[-3:]
    out = dict(schema='peoc.sa008.test_i/1', revision=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True,
                                                                     text=True).stdout.strip(),
               command='python -m pytest tests Testing -q -p no:cacheprovider --junitxml=docs/SA-008/evidence/test_i_full_junit.xml',
               collected=len(cases), **res, wall_s=wall, failed_tests=failed, skipped_tests=skipped, sa008_tests=len(sa008),
               slowest=[dict(seconds=s, test=n) for s, n in slow], log_tail=tail,
               baseline_expected='459 (SA-006) + 9 (SA-007) = 468 before SA-008 tests')
    (ROOT / 'docs/SA-008/evidence/test_i_full_regression.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    print({k: out[k] for k in ('collected', 'passed', 'failed', 'error', 'skipped', 'sa008_tests')}, failed[:5])


if __name__ == '__main__':
    main()
