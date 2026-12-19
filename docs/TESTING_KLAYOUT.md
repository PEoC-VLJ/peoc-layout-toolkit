# Testing the consolidated toolkit

## Headless regression

From the canonical project root, with Python 3.13:

```powershell
python -m pip install -r requirements-validation.txt
python -B -m pytest Testing tests -p no:cacheprovider -q
python -B build_dist.py
```

Install dependencies in a virtual environment if desired. The implementation did
not install them into the system or embedded KLayout Python. `requirements-validation`
is the verified environment, not an assertion that its wheels fit embedded Python.

The builder refuses to overwrite an existing different archive; use a fresh output
directory during development (`--output-dir PATH`) or increment the release version.
`dist/klayout-power-switch-extractor-v0.4.0.dev1.zip` includes its complete
`release-manifest.json`; the adjacent `.zip.sha256` hashes the complete archive.
Two builds from identical contents on the same Python/zlib toolchain must be
byte-identical. Different compression-library toolchains are not asserted identical.

## Test installation without replacing the existing plugin

**Legacy (v0.4.0.dev toolkit).** `install_windows.ps1`, `tools/install/install.py` and the BAT manager below install the
legacy dev6 toolkit ZIPs, **not** the power-transistor resistance extractor. The extractor is installed with the macro
`resources/PEoC_Probe_Resistance.lym` plus the `PEOC_REPO` user variable: `docs/release/rc7/RELEASE_NOTES.md`, section 5.

Extract the consolidated ZIP to a new folder, for example `C:\PEoC-test\release`.
Choose a new, separate KLayout home, for example `C:\PEoC-test\klayout-home`.
Close existing KLayout windows before installing.

```powershell
cd C:\PEoC-test\release
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 `
  -Destination C:\PEoC-test\klayout-home -DryRun
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 `
  -Destination C:\PEoC-test\klayout-home
```

The Python alternative is `python tools/install/install.py --dest C:\PEoC-test\klayout-home`.
The BAT menu in the source root (`tools/install/gestor_peoc.bat`) selects a verified ZIP from
`dist`, previews actions and requests confirmation before installing/uninstalling.
Older historical ZIPs lack the new manifest and are refused by this manager;
their original installers remain preserved for historical reference.

For an isolated GUI run, set the environment only in a new PowerShell terminal:

```powershell
$env:KLAYOUT_HOME = 'C:\PEoC-test\klayout-home'
$env:KLAYOUT_PATH = 'C:\PEoC-test\klayout-home'
& 'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe' -t
```

Use your actual executable path if it differs. Close that terminal afterward;
these assignments are process-local. The toolkit's state directories and launcher
honor `KLAYOUT_HOME`. KLayout documents `KLAYOUT_HOME`, `KLAYOUT_PATH` and `-t` in
its [official command-line reference](https://www.klayout.de/command_args.html).
The application directory remains in KLayout's search path; review any add-ons
installed there separately. This GUI procedure has not been executed by this task.

Open **Tools > PEoC Layout Toolkit**. Confirm version `0.4.0.dev1`, the four-step
workflow and both Device Analysis modes. Open the retained `Examples/1.gds` from
the release without saving changes. Close/reopen the dialogs; inspect layer/profile
selection; capture D and S separately with native selection and Shift-selection.
Use Check selected D/S metal nets, then Solve passive D/S. A passive result may be finite; MOS terminal R_ON remains unavailable.

In Macro Development run `KLAYOUT_SMOKE_CHECK.py`, then `KLAYOUT_GEOMETRY_CHECK.py`.
The second creates an isolated in-memory polygon-with-hole and passive analytic
sheet. It never edits the active layout or writes profiles. A missing NumPy/SciPy
or ABI error means advanced meshing is unavailable in that embedded runtime;
install appropriate wheels there only after inspecting its exact Python version.

## Real passive PEX API

```python
from klayout_power_switch_extractor.resistance.physical_network import (
    Electrode, extract_passive_resistance, electrical_config_from_profile,
)
from klayout_power_switch_extractor.geometry.connectivity import get_starter_rules
from klayout_power_switch_extractor.profiles.manager import ProfileStore

store = ProfileStore('path/to/reviewed/profile-copies')
profile = store.load('ihp_sg13g2_reference_v0204')
electrical = electrical_config_from_profile(profile, get_starter_rules('IHP SG13G2'))

# Supply ACTUAL local electrode patches, in um, and the actual cell name.
source = Electrode('8/0', ((0,0),(1,0),(1,10),(0,10)), 'source_patch')
drain = Electrode('8/0', ((19,0),(20,0),(20,10),(19,10)), 'drain_patch')
result = extract_passive_resistance(
    'your-layout.gds', electrical, source, drain,
    cell_name='your_cell', mesh_size_um=0.25,
)
print(result.status, result.passive_resistance_ohm)
print(result.provenance)
assert result.terminal_ron_ohm is None  # No MOS model was simulated.
```

The example patch coordinates are illustrative API inputs, not coordinates inferred
for `1.gds`. Start with a small reviewed cell and mesh sufficiently fine to resolve
every contact footprint. Repeat at finer mesh sizes; inspect convergence, KCL and
power error. The profile adapter uses explicit material tables and connectivity
rules, never the illustrative Z stack to infer electrical paths.

The single-sheet inspector requires explicit electrodes on one metal layer and one
island. Programmatic `set_sheet_electrodes(source, drain)` supplies local patches;
captured single polygons on a matching cell/layer can also define them. General
multilayer passive work is now also available through the main captured-port solve action; see PORT_UI_AND_CONNECTIVITY_GUIDE.md. The legacy rectangle
is available only via `set_analysis_mode('teaching_example')`; it is not a fallback
for a real-layout request.

## Uninstallation and recovery

Preview with `python tools/install/install.py --dest PATH --uninstall --dry-run` or PowerShell
`-Destination PATH -Uninstall -DryRun`. Actual uninstall archives only unchanged
owned files to `PATH\_peoc_backups\ID`; unknown or modified user files stay active.
Use the backed-up installation manifest and operation record to identify exact
paths before manually restoring an archived version. Partial-copy failure rollback
is covered by both Python and Windows PowerShell tests. Backups are not purged.

## Native acceptance checklist still pending

- KLayout **application** 0.30.12 / embedded runtime, not only the PyPI DB package.
- Qt clicked(bool), modal/nonmodal lifecycle, combobox/property bindings and timer.
- Transformed multi-selection across hierarchical cells and cellview changes.
- Read-only GDS operation, local electrode placement and expected explicit refusals.
- Optional XSection recipe execution, outside the passive extraction validation.
- Held-out measurement/PDK comparisons after future compact-model integration.

## dev2 contact and adaptive-mesh checks

See [LOCAL_CONTACTS.md](LOCAL_CONTACTS.md) for isolated native GUI checks and exact-contact workflow. `KLAYOUT_DEV2_CHECK.py` creates disposable in-memory shapes and reads temporary rulers. Unit/DB tests and physical Shift-key gestures must be reported separately.
