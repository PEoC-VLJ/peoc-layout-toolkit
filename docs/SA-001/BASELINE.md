# SA-001 — Baseline revision

| Item | Value |
|---|---|
| Baseline commit | `8ecc5513ff4ab9e6e95f79bd6291349e4bbed088` |
| Tree hash | `dcd551fed2c210f4be2fbea0666ccf6f0359c90b` |
| Tag | `v0.4.0.dev6-baseline` (annotated) |
| Branch | `main` (local repository only; no remote) |
| Version in `pyproject.toml` | `0.4.0.dev6` |
| Date | 2026-11-27 |
| Files tracked | 1,043 |

The repository was created for SA-001: the folder had no version control. The
baseline commit is the folder exactly as found, with no file edited. Every
SA-001 file is added in later commits on top of it.

`core.autocrlf` is `false` in this repository so text files keep their original
bytes. Several tests and evidence manifests check SHA-256 of fixtures.

## What is not in Git, and its fingerprint

The existing `.gitignore` excludes `dist/`, `validation/` and
`IHP-Open-PDK-main/`. Two more local files are excluded through
`.git/info/exclude` or left untracked. All are fingerprinted here, so the baseline
remains verifiable.

| Path | Why not tracked | SHA-256 |
|---|---|---|
| `Project.zip` (372 MB) | Archive of an earlier project state; too large for Git. Moved after SA-001 to the parent folder (`../Project.zip`), unchanged | `61e4cdf322bbcd965e769f8c531b984731f052b9dd3823b548689479ffcbce3a` |
| `IHP-Open-PDK-main/IHP-Open-PDK-main.zip` (378 MB) | Upstream PDK, commit `5e6d592e…` (zip comment) | `c6a452d434e8de71593eded206df48058831260598ac4fa5a7e1a385984d8da5` |
| `dist/klayout-power-switch-extractor-v0.4.0.dev6.zip` | Release build | `11db89e1af8302283a76ee69fd3111d1e19e9a577579d05c083df01c8fbf5658` (matches `dist/*.sha256`) |
| `dist/klayout-power-switch-extractor-v0.4.0.dev5.zip` | Previous release | `70ef84950576acfdf28c5d6f479a8c40e08109134cc0f7cc98571d9ece0fabaf` (matches) |
| `validation/` (859 files, 101 MB) | **Active PSP runtime**: ngspice-47, OpenVAF, compiled `psp103.osdi` | per-file list in `evidence/untracked_artifacts_manifest.json`; `psp103.osdi` `3d00d8fa…`, `ngspice_con.exe` `22d5cae2…` (both match `validation/dev4/backend.json`) |
| `KLayout Power-Transistor Resistance Extractor — Project Status Review.docx` | Export of the status review, added after the baseline was found. Moved to the parent folder | `4127ffd9e468e0ebfcf4d0371342ee52667edd66d8b27da363d0fb92a550f08f` |

**Risk.** The PSP runtime in `validation/dev4` is needed for every MOS result but
is untracked, and its folder name suggests it is disposable. It should either be
tracked (Git LFS) or be rebuildable from `tools/backend/` with the hashes above.

## Environment used for SA-001

| Component | Version |
|---|---|
| OS | Windows 11 Home 10.0.26200 |
| Python | 3.13.2 (64-bit) |
| klayout (Python module) | 0.30.12 |
| KLayout application (LVS/DRC) | 0.30.12, `%APPDATA%/KLayout/klayout_app.exe` |
| numpy / scipy / psutil | 2.4.6 / 1.18.1 / 7.2.2 |
| pytest | 9.1.1 |
| ngspice | 47 (from `validation/dev4`) |
| PSP | Verilog-A 103.8.2 compiled with OpenVAF to OSDI; IHP card header PSP 103.6 |
| IHP-Open-PDK | commit `5e6d592e4002946a4616f798c357f0f3c06cf3b6` |
