"""SA-005 Test A: dedicated acceptance run of the full collected suite.

    python tools/sa004/acceptance.py

1. Verifies the pinned runtime (tools/runtime/verify_psp_runtime.py); UNAVAILABLE is recorded.
2. Runs pytest on tests/ and Testing/ with PEOC_REQUIRE_PSP=1 (missing runtime = FAIL, not skip).
3. Writes passed / failed / errors / skipped / deselected separately to
   docs/SA-005/evidence/test_a_suite.json (+ JUnit XML).
"""
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / 'docs/SA-005/evidence'


def main():
    EVID.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / 'tools/runtime'))
    from verify_psp_runtime import check
    rt = check()
    xml = EVID / 'test_a_junit.xml'
    env = dict(os.environ, PEOC_REQUIRE_PSP='1')
    t0 = time.time()
    run = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-rs', 'tests', 'Testing', f'--junitxml={xml}', '-p', 'no:cacheprovider',
                          '-W', 'ignore::DeprecationWarning'], cwd=ROOT, env=env, capture_output=True, text=True)
    tail = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else ''
    counts = {k: int(v) for v, k in re.findall(r'(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)', tail)}
    root = ET.parse(xml).getroot()
    suites = root if root.tag == 'testsuites' else [root]
    junit = dict(tests=sum(int(s.get('tests', 0)) for s in suites), failures=sum(int(s.get('failures', 0)) for s in suites),
                 errors=sum(int(s.get('errors', 0)) for s in suites), skipped=sum(int(s.get('skipped', 0)) for s in suites))
    skipped = re.findall(r'^SKIPPED \[\d+\] (.*)$', run.stdout, re.M)
    out = dict(schema='peoc.acceptance_suite/1', runtime=dict(status=rt['status'], problems=rt['problems']),
               require_psp=True, command='pytest -q -rs tests Testing (PEOC_REQUIRE_PSP=1)', returncode=run.returncode,
               summary_line=tail, counts=dict(passed=counts.get('passed', 0), failed=counts.get('failed', 0),
                                              errors=counts.get('errors', counts.get('error', 0)), skipped=counts.get('skipped', 0),
                                              deselected=counts.get('deselected', 0)),
               junit=junit, skipped_reasons=skipped, wall_s=time.time() - t0,
               verdict='PASS' if run.returncode == 0 and rt['status'] == 'AVAILABLE' else
                       ('RUNTIME_UNAVAILABLE' if rt['status'] != 'AVAILABLE' else 'FAIL'))
    (EVID / 'test_a_suite.json').write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ('runtime', 'counts', 'verdict', 'summary_line')}, indent=1))
    return 0 if out['verdict'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
