"""Migration S3 (NOT run): historical durations of the excluded electrical test files from the JUnit evidence.

    python docs/migration/evidence/s3_durations.py > docs/migration/evidence/s3_durations.json
For each excluded file: tests and summed time in the latest JUnit file that contains it (SA-009 full suite first)."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILES = ['test_ihp_backend', 'test_legacy_migration_windows', 'test_mos_gui_states', 'test_multifinger_physics', 'test_rc4_extraction_job',
         'test_sa003_layout', 'test_sa003_mos', 'test_sa004_mos', 'test_sa005_mos']
XMLS = ['docs/SA-009/evidence/full_suite_junit.xml', 'docs/SA-008/evidence/test_i_full_junit.xml', 'docs/SA-006/evidence/test_a_junit.xml',
        'docs/SA-005/evidence/test_a_junit.xml', 'docs/SA-004/evidence/test_a_junit.xml', 'docs/SA-003/evidence/pytest_full.xml']
out = {}
suites = {}
for x in XMLS:
    root = ET.parse(ROOT / x).getroot()
    suites[x] = [(c.get('classname', ''), c.get('name'), float(c.get('time') or 0), [e.tag for e in c]) for c in root.iter('testcase')]
for f in FILES:
    for x in XMLS:
        cases = [c for c in suites[x] if c[0].split('.')[-1] == f]
        if cases:
            slow = sorted(cases, key=lambda c: -c[2])[:3]
            out[f] = dict(source=x, tests=len(cases), total_s=round(sum(c[2] for c in cases), 1),
                          outcomes=sorted({(t[0] if t else 'passed') for *_, t in cases}),
                          slowest=[(c[1], round(c[2], 1)) for c in slow])
            break
    else:
        out[f] = dict(source=None)
out['_sum_s'] = round(sum(v.get('total_s', 0) for v in out.values() if isinstance(v, dict)), 1)
print(json.dumps(out, indent=1))
