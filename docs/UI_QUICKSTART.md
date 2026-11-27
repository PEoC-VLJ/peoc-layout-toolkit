# PEoC Toolkit — simplified navigation

## Main workflow

1. **Workflow** — open a layout in KLayout and follow context-sensitive steps.
2. **Technology** — choose and adjust a technology profile; check for unmapped layers.
3. **2.5D geometry** — optionally generate and inspect a geometric layer stack.
4. **Device analysis** — choose the analysis model and review results.

### Device analysis

- **Power switch analysis** (default): click **Open Power Switch Extractor**. Inside the inspector, select the cell/PDK and run **Solve passive D/S / Legacy estimate**, **2D Delaunay Mesh**, **EM Hotspot Analysis**, **Electro-Thermal**, and **Export Sign-Off Report**. These buttons are intentionally not duplicated on the landing page.
- **Single MOSFET · educational**: original per-finger R_ON + distributed Metal1 teaching model, with bias controls, maps, exported data and experimental 3D projection. Do not confuse its assumed R_ON law with a calibrated PDK compact model.

## More tools

- **XSection** — uses the external XSection Salt package and `.xs` process recipes. PDK-specific process validation required.
- **Technology stack generator** — optional educational `.xs`, `.lym` and JSON generation.
- **Connectivity** — metal/via net discovery without implicit semiconductor channel conduction.
- **DC metal sheet solver** — single-sheet DC model independent of the transistor.

## Installation / update

Close KLayout, extract the full ZIP, execute `tools/install/install.bat`, and restart KLayout. Open **Tools → PEoC Layout Toolkit**. The `peoc_toolkit_navigation.py` module is automatically copied by the installer. User-specific technology profiles are not overwritten.

## Validation

Run `python -m unittest discover -s tests -v` from the extracted package. Native Qt interaction must be verified in KLayout 0.30.12 on Windows.


## 0.4.0.dev1: selected-port passive extraction

Capture all D and S polygons separately. Inspect their equal-scale previews, check metal nets, choose a mesh target that resolves the cut footprints and solve passive D/S. OPEN/SHORT/CONNECTED_PASSIVE refer only to the passive model; MOS R_ON remains unavailable. Native runtime and selection acceptance are listed in docs/NATIVE_MATRIX_040dev1.md.
