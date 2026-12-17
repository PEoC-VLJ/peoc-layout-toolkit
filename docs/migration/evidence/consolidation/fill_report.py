"""Fill the regression and final-ref placeholders of the integration report draft."""
from pathlib import Path
d = Path('C:/Users/jduro/peoc_work/consolidation/REPORT_draft.md')
t = d.read_text(encoding='utf8')
t = t.replace('__FULL_VERDICT__', '**PASS**')
t = t.replace('__FULL_MEASURED__', '**654 passed + 8 subtests passed (662 JUnit cases), 0 failed, 0 errors, 0 skipped**, 8 warnings '
              '(FutureWarning of the legacy educational pipeline, as before); 3,182.5 s pytest (53.0 min), on `ece818c`')
t = t.replace('(§3) ;', '(§3);')
reg = """Command (established invocation, `full_suite_run.py`): `C:\\Python313\\python.exe -m pytest tests Testing -q -rfEs -p no:cacheprovider
--durations=30 --junitxml=…` from the clone, child environment `PEOC_REPO` = clone, `PEOC_SA010_WORK` =
`C:\\Users\\jduro\\peoc_work\\sa010`, `KLAYOUT_HOME` = new empty folder (still empty afterwards), PYTHONHOME/PYTHONPATH removed,
`PYTHONDONTWRITEBYTECODE=1`. Real `~/KLayout`: 411 files hashed before and after, **unchanged**. HEAD before = after =
`ece818c8e8598204c486142c64d593f60b3ff116` (develop), `git status` empty before and after.

| Scope | Result |
|---|---|
| Complete suite `tests/` + `Testing/` | **654 passed + 8 subtests, 0 failed, 0 errors, 0 skipped** (662 JUnit cases); wall 3,184.6 s |
| of which SA-010 (`test_sa010_methods` 7, `test_sa010_reference_problems` 16) | 23 passed (= the closeout count) |
| of which the nine S3 electrical files | 89 passed (9/8/2/9/4/14/28/8/7, same distribution as MIGRATION_REPORT §C1) |
| Difference to the last full run (SA-009-C1: 631 + 8 subtests) | +23 = exactly the SA-010 tests; nothing else added or lost |
| S1/S2 (once, `smoke_s1_s2.py --out` outside the tree; historical evidence not touched) | PASS 6.24e-12 / PASS 3.68e-7 |
| rc6 targeted (on 0b4017f, before develop's regression) | 108 passed; PSP AVAILABLE |

Runtime is 53.0 min vs 24.1 min for SA-009-C1. Largest items: `test_windows_delivery` install/upgrade/rollback 516 s,
the two deliberate 300 s timeout tests, `test_cache_aware_release` (two tests 233 s and 220 s). The cause was not
investigated; as for S3, this is recorded, not explained, and timing is not an acceptance criterion.

Provenance: Python 3.13.2 (`C:\\Python313\\python.exe`), numpy 2.4.6, scipy 1.18.1; package
`C:\\GitHub\\peoc-layout-toolkit\\klayout_power_switch_extractor`; klayout module `%APPDATA%\\Python\\Python313\\site-packages\\klayout`;
ngspice-47 `validation\\dev4\\tools\\ngspice47\\Spice64\\bin\\ngspice_con.exe` `22d5cae2bd32…8233ab`; PSP103 OSDI
`validation\\dev4\\compile\\psp103.osdi` `3d00d8fa058e…46bf14` (openvaf 23.5.0, source `9bab5086…95cd50`); OSDI manifest
`a47e0f955495…97c5`; PDK commit 5e6d592; PSP 103.6 model cards with library hashes as in `full_suite_provenance.json`;
`klayout_app.exe` `d3e8d8caf863…60a3` (= SA-003 LVS evidence). All identical to the accepted migration record.

After the regression all 56 integration gates were run again (`16_post_regression_verify.json`): all PASS, working
tree of develop byte-identical to `ece818c` (pilot evidence included), status clean."""
t = t.replace('__REGRESSION_SECTION__', reg)
refs = """| Ref | Local | Remote (`origin`, after `ls-remote`) |
|---|---|---|
| main | c749d8bbc287601261e72816aa5c89418b433300 (unchanged) | c749d8bbc287601261e72816aa5c89418b433300 |
| develop (checked out) | report commit on top of ece818c8e8598204c486142c64d593f60b3ff116 (tested) | — (not pushed) |
| rc6-config-hardening | 0b4017fafc8d2f037f290371ba9437513676ba2c | 5752b26118ebc566aaac36473003bcf27b79e378 |
| sa010-physics-ml-optimisation | ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5 | ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5 (pushed) |
| sa008-release / sa009-multiprofile / sa009-corrections | — | d30580c… / f3164ed… / 6959fc6… (unchanged) |
| 14 tags | unchanged | unchanged, not pushed again |

The report commit changes only `docs/migration/REPOSITORY_INTEGRATION_REPORT.md` and `docs/migration/evidence/consolidation/`
(documentation/evidence). Throwaway work folder: `C:\\Users\\jduro\\peoc_work\\consolidation` (trial clone and autocrlf
clones already deleted; isolated KLayout home and draft files may be deleted)."""
t = t.replace('__FINAL_REFS__', refs)
assert '__' not in t.replace('__init__', '').replace('__pycache__', ''), 'placeholder left'
Path('C:/GitHub/peoc-layout-toolkit/docs/migration/REPOSITORY_INTEGRATION_REPORT.md').write_bytes(t.encode('utf8'))
print('ok', len(t.splitlines()))
