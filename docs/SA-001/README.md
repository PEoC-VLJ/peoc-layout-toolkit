# SA-001 — Baseline preservation and scientific model audit

Response to Scientific Assessor Directive SA-001. Baseline: commit `8ecc551`,
tag `v0.4.0.dev6-baseline`. No baseline file was modified; all SA-001 work is in
`docs/SA-001/` and `tools/sa001/`.

## Deliverables

| Directive item | Deliverable | File |
|---|---|---|
| 1, 2 Preserve baseline, version control | Baseline revision identifier, fingerprints of untracked artifacts | [BASELINE.md](BASELINE.md), `evidence/untracked_artifacts_manifest.json` |
| 3 Governing equations, discretisation, units, BCs, vias, terminals | Physical model specification | [PHYSICAL_MODEL.md](PHYSICAL_MODEL.md) |
| 4 SG13G2 parameters vs official spec | PDK parameter comparison table with references | [PDK_PARAMETERS.md](PDK_PARAMETERS.md) |
| 5 PSP electrical boundary, double counting | Compact-model resistance-boundary audit | [PSP_BOUNDARY_AUDIT.md](PSP_BOUNDARY_AUDIT.md), `evidence/psp_rs_ablation.json` |
| 6 Reproduce benchmarks with errors, mesh, residuals, runtime, memory | Reproducible numerical benchmark results | [BENCHMARKS.md](BENCHMARKS.md), `evidence/reproduction.json` |
| 7 Complete test suite, scientific vs infrastructure | Complete test report | [TEST_REPORT.md](TEST_REPORT.md), `evidence/pytest_full.xml`, `tools/sa001/test_categories.json` |
| 8 GDS examples | Connectivity, device parameters, DRC/LVS, suitability | [GDS_EXAMPLES.md](GDS_EXAMPLES.md) |
| — | Module reuse and refactoring plan | [REUSE_PLAN.md](REUSE_PLAN.md) |

## Reproduce

```powershell
python tools/sa001/reproduce.py
```

```powershell
python -m pytest Testing tests --junitxml=docs/SA-001/evidence/pytest_full.xml
```

```powershell
python tools/sa001/run_tests.py --summarise docs/SA-001/evidence/pytest_full.xml
```

```powershell
python tools/sa001/run_tests.py --category scientific
```

The MOS cases need the untracked PSP runtime in `validation/dev4/` (hashes in
BASELINE.md) and KLayout 0.30.12 at `%APPDATA%/KLayout/klayout_app.exe`.

## Compliance with the restrictions

| Restriction | How it is respected |
|---|---|
| No silicon-validation claim from SPICE agreement | Same-model checks are labelled as such. The only silicon comparison (PSP vs IHP measurements of S540_2 and S542_1) is of the compact model for single devices, not of the extractor |
| Constructed 10-finger example is not a reference device | Classified as a regression fixture in GDS_EXAMPLES.md |
| No shortest-path resistance | None is computed; the model specification states the effective-resistance definition |
| No unsupported material parameters | No parameter was added or changed. Unsupported profile values are flagged NO REF |
| No free-form optimisation | Not started; gated in REUSE_PLAN.md |
