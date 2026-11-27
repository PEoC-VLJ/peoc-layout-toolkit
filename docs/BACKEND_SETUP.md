# Reproduce dev4 without changing the real KLayout installation

Extract the entire release to a local writable directory outside OneDrive and
outside linked/reparse-point paths, for example `C:\PEoC-tests\dev4-source`.
The PowerShell installer intentionally refuses reparse-point ancestors; the
development project itself is in OneDrive, so release acceptance is performed on
a separate local extraction without weakening that guard. Use a separate Python venv
and install `requirements/requirements-benchmarks.txt` for tests/figures. Windows prerequisites:
existing MSVC x64 build tools and 7-Zip CLI in PATH. For another MSVC installation,
set `PEOC_VCVARS64` to its `vcvars64.bat` only in the terminal used for this run.
No admin installer, WSL installation, user spiceinit or global PATH change is used.

```
python tools/backend/bootstrap.py
```

The script downloads only the official archives pinned in `toolchain.lock.json`,
verifies SHA-256 before extraction/execution, compiles official PSP sources locally,
creates hash-pinned `validation/dev4/backend.json` and runs the single-device
pilot, convergence, independent replay and MOS-only comparison. Build products stay
under `validation/dev4`. Executable/tool archives are deliberately not duplicated
in the source ZIP: the isolated environment created during development remains
available locally, and the lock regenerates it on another machine. A different
MSVC/linker can change OSDI bytes; actual rebuilt hashes are recorded and bound to
that run. ZIP reproducibility does not imply identical DLL bytes across toolchains.

```
python tools/backend/dev4_official.py
python tools/backend/dev4_official_run.py
python tools/backend/dev4_psp.py
python tools/backend/dev4_passive_spice.py
python tools/backend/dev4_sensitivity.py
python -m pytest Testing tests -q
```

The official retrieval script fetches only the exact pinned commit. It changes no
vendored source. The official reference bench is a same-model verification, not
experimental validation. Evidence in `docs/dev4_evidence` can be inspected without
installing or running simulators. It includes actual RAW/logs/netlists/curves and
an independent SHA manifest; absolute runtime paths in archived logs are evidence,
not dependencies of the regenerable configuration.

For complete build/test/install/rebuild acceptance from the canonical source,
use `python tools/backend/deliver.py --work-root C:\PEoC-tests\release-acceptance`.
This keeps extraction and temporary installation off cloud/reparse-point paths.

For a fresh standalone command-line solve:

```
python tools/cli/run_mos_pilot.py --config Examples/constructed_dev3/pilot_config.json --pdk-root third_party/ihp_sg13g2 --klayout "C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe" --backend-config validation/dev4/backend.json --output C:\PEoC-tests\dev4-single --execute
```

Use a new output directory. Without `--execute`, this only prepares the circuit.
To repeat native GUI acceptance after bootstrap:

```
python tools/backend/dev4_native.py
```

For interactive installation, run `python tools/install/install.py --dest C:\PEoC-tests\dev4-home`
and launch KLayout with KLAYOUT_HOME and KLAYOUT_PATH pointing to that isolated
directory. Keep the extracted source release: models/toolchain are referenced
explicitly there, not installed into a personal profile.

Open `Examples/constructed_dev3/single_nmos_lvs_benchmark.gds`. Use the IHP reference
profile, capture Source and Drain Metal1 islands, then create/capture local ruler
rectangles S=(0.20,0.15)..(0.23,0.45) um and D=(1.52,0.15)..(1.55,0.45) um.
Configure the pilot JSON, generated backend JSON and an isolated result directory.
Set mesh=0.025 um, VGS=1 V, VDS=0.05 V, VBS=0, T=27 C, mos_tt.
Click Prepare or Solve MOS–PEX explicitly. Verify MOS–PEX runs the independent
same-model check; export records its limited verification scope. Changing the Gate
slider invalidates results until the next explicit solve. Corner and temperature
also require a new solve. Test manually that previews match all selected geometry.

On another machine provide its KLayout executable to the CLI; the shipped native
helper uses the development machine's known path. Change that helper's explicit
path if needed, without pointing installation at an existing user profile.
