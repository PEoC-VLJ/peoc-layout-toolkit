# SA-001 — Complete test report

**Result.** All 270 pytest cases ran without `-x`: 269 passed, 1 failed, 0 skipped,
8 subtests passed, in 812 s on 2026-11-27. The single failure is an
infrastructure check on the repository root, caused by two local files that are
not part of the baseline. All 95 scientific tests passed.

Run on baseline commit `8ecc551` with the environment listed in BASELINE.md:

```powershell
python -m pytest Testing tests -q -p no:cacheprovider --durations=0 -rA --junitxml=docs/SA-001/evidence/pytest_full.xml
```

JUnit report: `evidence/pytest_full.xml`. Per-category summary:
`python tools/sa001/run_tests.py --summarise docs/SA-001/evidence/pytest_full.xml`.

## Results by category

Categories are defined in `tools/sa001/test_categories.json`; every collected test
falls into one (no unclassified cases). The files were not moved.

| Category | What it shows | Passed | Failed | Time [s] |
|---|---|---:|---:|---:|
| scientific_numerical | Solution vs analytic result, independent FVM, convergence, KCL/power, passivity | 45 | 0 | 43.0 |
| scientific_model_contract | OPEN/SHORT classification, LVS binding, no fabricated conduction, artifact checks | 50 | 0 | 44.6 |
| legacy_educational_model | Calibrated R_on model, EM/thermal prototypes, MDM parser | 24 | 0 | 0.4 |
| geometry_io | Layout reading, polygons, holes, rulers, ports | 39 | 0 | 1.5 |
| infrastructure | Installer, packaging, release hashes, repository layout, UI/Qt, profiles schema, reports | 111 | 1 | 720.5 |
| **Total** | | **269** | **1** | **810.1** |

Run one group with `python tools/sa001/run_tests.py --category scientific`
(both scientific groups) or `--category infrastructure`.

## The failure

`tests/test_source_layout.py::test_repository_root_has_only_standard_metadata`
expects only `README.md`, `pyproject.toml` and `.gitignore` at the root. It found
two extra files:

* `Project.zip`: present in the folder as found, so the baseline itself fails this
  test. The earlier run on the same day (before Git) showed the same failure.
* `KLayout Power-Transistor Resistance Extractor — Project Status Review.docx`:
  added after the baseline.

Neither is code. The fix is to move both files out of the project root, not to
change the test. With the project owner's approval, both were moved unchanged to
the parent folder (same SHA-256 as in BASELINE.md). After the move,
`tests/test_source_layout.py` passes (6/6); the full suite is therefore 270/270.

## What the suite does not cover

| Gap | Consequence |
|---|---|
| `tests/native/*.py` (7 KLayout GUI macros) are not collected by pytest | Native viewer/editor behaviour not re-verified in SA-001; archived results in `docs/verification/` |
| Scientific tests run on small fixtures only (≤ ~18,000 nodes) | Solver behaviour at power-device scale untested (see the scaling benchmark) |
| No test compares any extractor result with a measurement | Expected at this stage. The PSP-vs-measurement comparison in the PSP audit concerns the compact model only |
| Legacy tests pass by construction (calibration to S542_1) | Their passing is not evidence for the PEX model |
| EM and electro-thermal tests use unsourced limits | Passing does not validate them against SG13G2 |
| Tests that execute real ngspice/PSP | The coupled PSP runs are covered by the reproduction harness (BENCHMARKS.md), not by the pytest suite |

## Time budget

Infrastructure tests use 89% of the run time. The slowest are the PowerShell
install/upgrade/rollback test (209 s) and the cache-aware release tests (about
80 s and 68 s plus nine cases of about 14 s each). Running only the scientific
groups takes about 90 s.
