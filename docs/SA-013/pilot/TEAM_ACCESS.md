# SA-013 interim — remote availability and collaborator update instructions

Decision: `docs/directives/SA-013_interim_assessment_and_team_access.md` (team software availability).

## 1. Remote availability (read-only check, `git ls-remote origin`, 2026-12-11)

| Item | Result |
|---|---|
| Remote branches on origin | `develop`, `main` (no other heads) |
| Current origin/develop | `551a9ca8dc7a04e99d76d19cfaa2fdc5591112fc` (2026-12-09, "Legacy workspace deleted with user approval …") |
| SA-011 accepted implementation | tag `sa011-passive-implementation` → `98bfc9e` — ancestor of origin/develop (`git merge-base --is-ancestor`) |
| SA-012 accepted implementation | tag `sa012-joint-codesign` → `1e272b8` — ancestor of origin/develop |
| SA-013 experimental implementation | local branch `sa013-multilayer-via-codesign` only; no SA-013 ref on origin; local tip not an ancestor of origin/develop |
| Official main / release | origin/main = `15332cac` = tag `v0.5.0rc6` (package version `0.5.0rc6`; develop reports the same package version) |

The check used `git ls-remote` and local ancestry tests only (no fetch into the operational checkout, no checkout switch, no push).

## 2. Update an existing checkout to develop (Windows PowerShell)

Run in the collaborator's clone. Stop if `git status` shows local changes (commit or stash them first).

```powershell
cd C:\GitHub\peoc-layout-toolkit
git status
git config core.autocrlf false
git fetch origin
git switch develop
git pull --ff-only origin develop
git log -1 --oneline
```

The last line must start with `551a9ca` (or a later develop commit).

## 3. PEOC_REPO and the KLayout macro

```powershell
[Environment]::SetEnvironmentVariable('PEOC_REPO', 'C:\GitHub\peoc-layout-toolkit', 'User')
```

```powershell
Copy-Item C:\GitHub\peoc-layout-toolkit\resources\PEoC_Probe_Resistance.lym "$env:USERPROFILE\KLayout\pymacros\" -Force
```

Check that the installed macro is the tracked one (both hashes must be identical):

```powershell
Get-FileHash C:\GitHub\peoc-layout-toolkit\resources\PEoC_Probe_Resistance.lym, "$env:USERPROFILE\KLayout\pymacros\PEoC_Probe_Resistance.lym" | Format-Table Hash, Path
```

Restart KLayout. **Tools > Power-transistor resistance extractor …** must open and show version *0.5.0rc6*. If the project folder is not found, the dialog lists what it checked.

## 4. Official PSP runtime check

```powershell
python C:\GitHub\peoc-layout-toolkit\tools\runtime\verify_psp_runtime.py
```

`"status": "AVAILABLE"` (exit code 0) means MOSFET R_DS(on) mode can be used. `UNAVAILABLE` lists the reasons. Passive resistance mode works without the runtime.

## 5. Not obtained by `git pull` (prerequisites and ignored dependencies)

| Item | Needed for | How |
|---|---|---|
| KLayout 0.30.x | everything | install from klayout.de |
| CPython ≥ 3.10 (3.13 used) with `numpy`, `scipy`, `klayout>=0.30.12,<0.31` | optimiser/worker processes, scripts, runtime check | `python -m pip install numpy scipy "klayout>=0.30.12,<0.31"`. The GUI uses `PEOC_PYTHON` if set, otherwise `python` on PATH |
| `psutil` (optional) | memory reporting in the optimiser/explorer (falls back without it) | `python -m pip install psutil` |
| PSP/ngspice runtime `validation\dev4\` (git-ignored, about 100 MB): ngspice-47 Windows x64 + `psp103.osdi` + `backend.json`, `osdi_build.json` | MOSFET mode | build per `docs/runtime/BOOTSTRAP.md`, or copy the verified `validation\dev4` folder from the project owner's clone (paths are relative; every file is hash-checked by step 4) |
| `IHP-Open-PDK-main\` (git-ignored, pinned commit 5e6d592) | only the S540/S565 measured-structure example (chip loader) and some developer/legacy tools | not needed for extraction or DRC/LVS; unpack the pinned PDK commit into the clone only if that example is used |

Model cards, the vendored PCell code and the pinned DRC/LVS decks are tracked in git (`third_party/`), so they arrive with the pull.

No manual acceptance test is required of the collaborator: they use the software; scientific acceptance remains with the assessor.
