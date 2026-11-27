# Install and reproduce dev5 in isolation

Extract outside OneDrive/reparse-point paths, e.g. `C:\PEoC-tests\dev5-source`.
Install Python validation/plot dependencies in a separate venv using
`requirements/requirements-benchmarks.txt`. Keep your real KLayout home unchanged.

The existing project already has a hash-pinned PSP runtime in
`validation/dev4/backend.json`. After workspace cleanup this active runtime remains;
historical run directories have been deleted; frozen reference evidence remains in docs. For a fresh extracted release,
the dev4 bootstrap recipe remains available:

```
python tools/backend/bootstrap.py
```

It requires existing MSVC x64 build tools and 7-Zip and downloads only hash-locked
portable tools. It writes inside the extracted project, not into KLayout. See the
dev4 installation guide for compiler configuration. On another machine provide its
KLayout executable through `PEOC_KLAYOUT_EXE` for dev5 helper runners; the primary
CLI always accepts an explicit path.

```
python tools/cli/run_multifinger_pilot.py --config Examples/constructed_dev5/original_open.json --backend-config validation/dev4/backend.json --klayout "C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe" --output C:\PEoC-tests\dev5-original --drc-root third_party/ihp_sg13g2_drc
```

The original returns OPEN and exports ten PSP instances without inventing conduction.
For the explicitly constructed connection test use a different fresh output directory:

```
python tools/cli/run_multifinger_pilot.py --config Examples/constructed_dev5/constructed_connected.json --backend-config validation/dev4/backend.json --klayout "C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe" --output C:\PEoC-tests\dev5-constructed --verify --drc-root third_party/ihp_sg13g2_drc
python tools/validation/study.py
python tools/validation/native.py
python -m pytest Testing tests -q
```

Each run uses a new directory. The constructed fixture has five added Via1 cuts
and five landing pads, not the missing authentic three-via experiment. Both layouts
have official DRC violations; the solver does not fix or certify them.

Interactive installation:

```
python tools/install/install.py --dest C:\PEoC-tests\dev5-home
```

Start KLayout 0.30.12 with KLAYOUT_HOME and KLAYOUT_PATH pointing to that isolated
home. Open the chosen original/constructed GDS and use the IHP reference profile.
Capture left Metal2 as external D and right Metal2 as external S, retaining all
selected pieces. Add local ruler footprints D=(-5.6,-0.8)..(-5.4,-0.6) um and
S=(-1.5,-0.8)..(-1.25,-0.6) um. Choose the matching pilot JSON and backend JSON.
Set mesh=0.3 or 0.2 um, VGS=1 V, VDS=0.05 V, VBS=0, 27 C, mos_tt.
The pilot explicitly declares ideal Gate/Body net biases; the layout does not supply
physical Gate/Body metal routes. Inspect the Finger currents and Physical current map
tabs. Verify invokes independent same-model processes; export preserves exact scope.
Changing bias or footprints clears the table/map until another solve.

Complete acceptance from canonical development source:

```
python tools/validation/deliver.py --work-root C:\PEoC-tests\dev5-acceptance
```

Frozen evidence is under `docs/dev5_evidence`, with its own SHA manifest, all finger
and via results, netlists, logs, mesh/pad studies and actual DRC reports. Detailed
fields are included for representative/fine meshes; all original run fields remain
recoverable in development archives. Artifact runtime paths in old logs are evidence,
not dependencies of the relative pilot configuration.


Workspace organization: see the root README. Historical versions and snapshots were deleted at the user's request. The previous archive-restoration commands no longer apply. Source UI modules are in src/ and native macros in tests/native/. Build and extract the current ZIP before installing.
