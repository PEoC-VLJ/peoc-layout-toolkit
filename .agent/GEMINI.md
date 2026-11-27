# `klayout-power-switch-extractor` Root Project Brain

## Section 1: Project Overview & Current State

The **`klayout-power-switch-extractor`** is a high-precision KLayout Python plugin engineered for automated layout geometry analysis and $R_{ON}$ (on-state resistance) extraction of power switch devices.

### Workspace Assets & Status
- **Legacy Foundation (`Plugins/Custom/`):** Contains iterative versions of the `PEoC_Layout_Toolkit` (v0.1.9 through v0.2.0 patch 3/4), providing multi-technology profile definitions (IHP SG13G2, GF180MCU, Sky130), 2.5D/3D geometry mesh routines, terminal detection, and baseline resistance calculators.
- **Validation Protocols (`Testing/`):** Houses test suites and the `PEoC_IHP_S542_RON_Benchmark` containing measured IC-CAP $I_D$–$V_D$ data (`sample_excerpt.mdm`) from fabricated IHP SG13G2 $S542\_1$ NMOS structures ($W=5\,\mu\text{m}, L=0.13\,\mu\text{m}$), establishing calibrated DC secant resistance references ($R_{DC} = V_{DS} / I_D$).
- **Reference Layouts (`Examples/`):** Contains test vehicles and PDK validation archives including `1.gds`, `FloatingGateDCDC-main.zip`, `gf180mcu_ocd_ip__analog_switches-main.zip`, `IHP-Open-PDK-main.zip`, and toolkit patches.

---

## Section 2: Tech Stack & Architecture Patterns

### Tech Stack
- **Language & Runtime:** Python 3 (3.13+)
- **EDA & Layout API:** KLayout Python Module (`pya` / `klayout.db`, `klayout.rdb`, `klayout.lay`)
- **Testing & Verification:** `pytest` test framework
- **Data & Numeric Processing:** `numpy`, standard library (`math`, `pathlib`, `csv`, `json`, `dataclasses`)

### Architecture Patterns
The project follows a decoupled, modular plugin architecture:
- **`plugin.py` / Entry Points:** Lightweight KLayout integration, menu hooks, and action dispatchers.
- **Geometry Parsers (`geometry/`):** Layer extraction, shape boolean operations, pin/port identification, and contact/via array recognition.
- **Resistance Engine (`resistance/`):**
  - **Sheet / Metal Interconnects:** 2D sheet resistance and finite-element mesh formulations.
  - **Vias & Contacts:** Specific interface contact resistivities and vertical via matrix networks.
  - **Channel Integration:** Compact model channel resistance integration avoiding double-counting extrinsic source/drain series resistance.
- **PDK Profile Manager (`profiles/`):** Technology configuration (layer stack, sheet rho $\Omega/\square$, via cut resistance, temperature coefficients) loaded dynamically via JSON/schema.
- **GUI & Presentation Layer (`ui/`):** Qt-based (`pya.QDialog`, `pya.QWidget`) docking inspectors with strict separation from headless calculation kernels.

---

## Section 3: Strict Coding & Safety Rules

1. **Always Plan Before Modifying Files:** Produce explicit implementation outlines and architectural justifications before generating code diffs.
2. **Never Run Destructive Commands Without Confirmation:** File deletions, Git resets, and directory overwrites require explicit user consent.
3. **Continuous Verification (`pytest Testing/`):** Execute `pytest Testing/` after every code modification. Regression failures must block further commits.
4. **Preserve Backward Compatibility:** Strictly preserve compatibility with existing test protocols, MDM benchmark formats, and legacy test suites in `Testing/`.
5. **Never Hardcode Extraction Constants:** Sheet resistances, via resistances, contact resistivities, and geometry design rules must always be sourced from dynamic PDK profiles or measurement configuration metadata.

---

## Section 4: Subagent Orchestration & Model Routing

All complex tasks coordinate through primary agent routing to specialized subagents:

- **`@architect` (Model: `pro`):**
  - Focus: High-level system architecture, EDA pipeline design, KLayout geometry processing algorithms, mesh convergence strategies, and boundary condition formulation for $R_{ON}$ calculation.
- **`@executor` (Model: `flash`):**
  - Focus: Rapid code implementation, module refactoring, unit test authoring (`pytest Testing/`), and porting legacy logic from `Plugins/Custom`.
- **`@reviewer` (Model: `pro`):**
  - Focus: Comprehensive audit of `git diff`, numerical and algorithmic accuracy checks, physical consistency (conservation of current/power), edge-case handling, and rule compliance.

---

## Section 5: Current Audit State & Known Limitations (@reviewer verified)

1. **Benchmark Circularity:**
   - The `< 5%` benchmark agreement in `Testing/unit/test_pipeline_e2e.py` is a calibration test, not predictive extraction. `channel_sheet_rho_ohm_sq = 4786.15` in `profiles/data/ihp_sg13g2_*.json` directly replicates measured $R_{DC} = 124.44\,\Omega$ of S542_1 at $V_{GS}=1.35\,\text{V}$. Width-normalization scales the $100\,\mu\text{m}$ transistor in `1.gds` back to $5\,\mu\text{m}$.
2. **Synthetic Metal Grid:**
   - Conductor mesh in `resistance/pipeline.py` uses `generate_finger_grid_and_topology` instead of rasterizing drawn layout shapes (`geometry/rasterizer.py`). Parasitics are currently based on a regular geometric approximation.
3. **Hardcoded Extraction Fallbacks (Remediated):**
   - Eliminated hardcoded fallback constants from `core/physics.py` and `resistance/pipeline.py`. Technology profiles now strictly require explicit physical properties (`physical_parameters`) and empirical calibration coefficients (`empirical_calibration`), or raise clear descriptive `ValueError`s. Profiles cite PDK specifications and explicitly disclose empirical curve-fit parameterization.
4. **Packaging Status (Remediated):**
   - Decoupled `resistance/benchmark.py` from `Testing/` by using standalone `resistance/mdm_parser.py`.
   - `pyproject.toml` updated with package discovery and package data.
   - `grain.xml` created at root; full KLayout Salt packaging will benefit from mapping macros to `pymacros/` and package code to `python/`.

