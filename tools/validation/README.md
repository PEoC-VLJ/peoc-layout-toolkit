# Historical validation utilities (v0.4.0.dev5 / dev6)

These six scripts drove the dev5 delivery validation described in `docs/DEV5_INSTALL.md`. They were never versioned:
the old `.gitignore` rule `validation/` also matched `tools/validation/`. They were recovered on 2026-12-09 from the
retired OneDrive workspace (`docs/migration/LEGACY_RETIREMENT_REPORT.md`) and are byte-identical (SHA-256) to the copies
inside the historical release ZIPs `klayout-power-switch-extractor-v0.4.0.dev5.zip` and `...dev6.zip`, whose hashes are
frozen in `docs/SA-001/BASELINE.md`. They are kept unmodified as historical utilities; their numerical settings are not
maintained and they are not part of the test suites.

| Script | Purpose | Writes to |
|---|---|---|
| `cases.py` | multifinger PSP pilot cases from `Examples/*.json` | `validation/dev5/` |
| `study.py` | multifinger DC study and verification | `validation/dev5/` |
| `drc.py` | DRC preflight of a layout with the vendored SG13G2 deck | `validation/dev5/` |
| `native.py` | native KLayout check (`tools/cli/run_native_validation.py`) | `validation/dev5/` |
| `deliver.py` | build, deploy and re-test a release (`tools/packaging/build_dist.py`) | `dist/` and a work folder |
| `publish.py` | figures and tables of the dev5 results | `validation/dev5/` |

KLayout is taken from `PEOC_KLAYOUT_EXE`, else `%APPDATA%/KLayout/klayout_app.exe`; the PSP runtime from
`validation/dev4/backend.json`. No absolute user path is embedded. All imported modules and called signatures exist in
the current package (checked 2026-12-09); the scripts were not executed during recovery.
