# PEoC Extractor

**Distributed power-transistor resistance extraction, current-density analysis and constrained layout optimisation in KLayout.**

## Academic website

[PEoC Extractor — Academic Website](https://peoc-vlj.github.io/peoc-layout-toolkit-website/)

Scientific background, user manual, examples, design discussion,
validation results and software demonstration.

Academic research project developed in the context of *Power Electronics on Chip*, KU Leuven.

**Current software:** `v0.5.0rc7.post1` — academic pre-release candidate (19 Dec 2026), research use only; a corrected re-publication of `v0.5.0rc7` (provenance-path privacy correction and release metadata; no change to code behaviour or scientific results) (release notes: [docs/release/rc7/RELEASE_NOTES.md](docs/release/rc7/RELEASE_NOTES.md)). The previous candidate is `v0.5.0rc6` ([notes](docs/SA-008/RELEASE_NOTES.md)). Automated and scripted verification only; independent manual group acceptance was not performed. This project is not silicon-validated, not a production sign-off tool and not an official university or foundry product.

![Actual current-density maps of uniform and modified NG50 Metal3 routing at matched current and common colour range](https://peoc-vlj.github.io/peoc-layout-toolkit-website/assets/F2_current_density_uniform_vs_optimised.png)

*Actual KLayout-derived fields from the earlier eight-evaluation NG50 demonstration: fixed 30 mA, VGS = 1.2 V, h = 0.15 µm; both designs exceed the reference EM limits. The fine-mesh optimisation campaign is reported separately below.*

## Motivation

In integrated power transistors, the metal network is not an ideal equipotential connection. Sheet resistance, via resistance and local current crowding increasingly affect the external on-resistance as more device fingers are connected in parallel. This toolkit studies those effects directly on editable IC layouts, combining a distributed metal model with nonlinear semiconductor coupling and a controlled shape-optimisation experiment.

## Capabilities

| Analysis | What the toolkit implements |
|---|---|
| Passive resistance | Marker-defined, multilayer thin-sheet finite element model with explicit lumped inter-metal vias and sparse solvers. |
| MOSFET on-resistance | Official SG13G2 LV NMOS LVS and unmodified PSP model via ngspice/OSDI; local finger/contact-row bias; fixed-voltage extraction and fixed-current analysis through the optimisation/API path. |
| Field analysis | Potential, voltage drop, sheet current, thickness-averaged volume-current density, Joule power and EM screening; calculated current direction, numerical legends, ruler/region measurements and JSON/image export. |
| Native 2.5D | Colour-binned thin-sheet field extrusion with metal layers and lumped vias in KLayout's native viewer. Not a full 3D solution. |
| Layout optimisation | Bounded, deterministic, fixed-area Metal3 shape search for the supported PS_NG comb/header family; resistance minimisation or scoped EM feasibility-first search. |
| Resistance Explorer (SA-011) | Passive candidate search for terminal pairs on one common mesh (PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL); effective resistance from a full voltage solve, never shortest path. |
| Device + Metal3 co-design (SA-012) | Finger organisation and Metal3 bus for the verified SG13G2 LV NMOS PS_NG50 generator family at matched current, with exact-geometry DRC/LVS status. |
| Multilayer & Via co-design (SA-013) | Lower-layer (Metal1/Via1/Metal2/Via2) recipes for two audited references; fixed-resource (Contract A) and expanded-resource (Contract B) results kept apart; NOT_REPRESENTABLE, EM_FAIL and EM_UNKNOWN shown, never counted as pass. |
| Sensitivity | One verified local nonlinear derivative (R_DS(on) w.r.t. ln Metal1 sheet resistance at one O25 operating point); other adjoint values provisional; frozen-current indicators labelled approximate. No shape derivative. |
| Integration | Active-layout tracking, optional example presets, guided terminal selection, background extraction/comparison, cancellation, and saved results/provenance. |

### Technology support

The numerical engine is not intrinsically tied to a foundry. Physical layer mappings, material parameters, device models and EM limits are technology dependent.

| Capability | IHP SG13G2 | GF180MCU |
|---|---|---|
| Passive extraction and fields | Numerically verified within studied scope | Illustrative workflow profile only |
| Semiconductor extraction | `sg13_lv_nmos` only | Not supported |
| EM screening | Published reference limits | Not available |
| Optimisation / co-design | PS_NG family Metal3; PS_NG50 organisation; two audited multilayer references | Not supported |
| Resistance Explorer | Passive, verified profile | Passive only (illustrative profile) |

## Principal results

Preserved matched-current optimisation benchmarks (SA-006 archive), VGS = 1.2 V, VBS = 0, 27 °C, `mos_tt`, equal per-net Metal3 area. NG50/NG200 are refined to h = 0.075 µm; NG1000 is a coarse h = 0.15 µm **transfer study**, not a full search.

| Benchmark | Current | Uniform R | Manual taper R | Automatic / transferred R | Reduction vs uniform |
|---|---:|---:|---:|---:|---:|
| NG50 | 30 mA | 3.343800 Ω | 3.279135 Ω | 3.280816 Ω | 1.88% |
| NG200 | 120 mA | 1.167984 Ω | 1.110642 Ω | 1.105492 Ω | 5.35% |
| NG1000 | 600 mA | 0.747163 Ω | — | 0.637983 Ω | 14.6% |

- NG50's automated layout is 0.051% worse than the manual taper: a verified negative result within the model.
- NG200 Elow2 is 0.464% better than the manual taper. At 15 mA its Metal3 EM utilisation is 0.769 vs 0.969 for the manual taper and 1.078 for uniform, using the published reference limits. This is scoped screening, not reliability validation.
- All three reference loads exceed the conservative drain-side Metal3 capacity for the studied family. NG1000 at 75 mA also exceeds its capacity. Lower resistance does not establish EM feasibility.
- The optimisation archive contains 263 distinct solved geometries and 526 fixed-current points. Analytical and independently assembled finite-volume reference cases, coupled-network checks, mesh refinement and one-at-a-time sensitivity studies underpin the numerical conclusions.

![Resistance changes for the three studied benchmark sizes](https://peoc-vlj.github.io/peoc-layout-toolkit-website/assets/F5_resistance_comparison.png)

The full interpretation, exact conditions and caveats are in the website's **Validation & Results** page, the [SA-006 report](docs/SA-006/REPORT.md), and the [SA-007 scientific errata](docs/SA-007/SA-006_ERRATA.md). The numbers are historical scientific evidence, not reruns on rc5.

## Comparison with fabricated silicon (exploratory)

The IHP S542_1 measured NMOS and the educational NG1 GDS share nominal W = 5 µm, L = 0.13 µm and one finger. At VDS = 100 mV and VGS = 1.2 V, the historical simulated result is 141.54 Ω; linear interpolation of the supplied measured currents gives an estimated 144.80 Ω (-2.25% relative discrepancy). The measured point at 1.2 V is **interpolated, not directly measured**. The access geometry, reference plane and process conditions are not established as equivalent, and the official PSP model is calibrated on related foundry structures. This is not a silicon-accuracy claim. See [the full comparison](https://peoc-vlj.github.io/peoc-layout-toolkit-website/validation.html#silicon-comparison).

## Quick start

Reference environment: Windows, KLayout 0.30.12 with embedded Python 3.11 and numpy/scipy available, and external CPython 3.13 for the optimiser/test tools. The PDK is pinned to IHP Open PDK commit `5e6d592`, process specification Rev. 1.2. The MOS runtime uses pinned ngspice and PSP/OSDI. See [runtime setup](docs/runtime/BOOTSTRAP.md) rather than substituting model cards.

There are two ways to get the software: a **repository checkout** (authorised collaborators; contains every example) or the **release ZIP** (GitHub pre-release; five layouts are excluded, see below). Installation, update and rollback for both: [rc7 release notes](docs/release/rc7/RELEASE_NOTES.md), section 5. From the repository or extracted ZIP folder in PowerShell:

```powershell
python -m pip install numpy scipy "klayout>=0.30.12,<0.31" pytest
python tools/runtime/verify_psp_runtime.py
```

The runtime check must end with `AVAILABLE` for MOSFET mode. Close KLayout. Back up any existing same-named macro before installing `resources/PEoC_Probe_Resistance.lym` into `%USERPROFILE%\KLayout\pymacros\`. Set the user environment variable `PEOC_REPO` to that folder (the repository checkout or the extracted ZIP folder) and restart KLayout.

```powershell
$repo = (Get-Location).Path
$macroDir = Join-Path $env:USERPROFILE 'KLayout\pymacros'
New-Item -ItemType Directory -Force $macroDir | Out-Null
# Back up any existing same-named macro first.
Copy-Item resources\PEoC_Probe_Resistance.lym $macroDir
[Environment]::SetEnvironmentVariable('PEOC_REPO', $repo, 'User')
```

**Repository checkout:** open a **copy** of `Examples/sa002_demo/drain_bus_probes.gds`. In KLayout select **Tools → Power-transistor resistance extractor (passive R, MOSFET R_DS(on), fields, Metal3 optimisation)**. Confirm the title is 0.5.0rc7.post1. Press **Load verified settings**, then **Extract**. Expected R ≈ **8.171 Ω** at h = 0.1 µm and 1 mA. The preset selects A on Metal2 and B on Metal1; arbitrary supported layouts use the general marker workflow.

**Release ZIP:** `drain_bus_probes.gds` derives from `Examples/1.gds`, whose redistribution rights are unconfirmed, so it is not in the ZIP. Open a **copy** of `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds` instead, press **Load verified settings**, then **Extract**. Expected R_DS(on) ≈ **141.5 Ω** at V_DS 0.1 V, V_GS 1.2 V (MOSFET mode: needs the runtime check above to report `AVAILABLE`). This quick start was reproduced from the extracted release ZIP (`docs/release/rc7/install_verification.json`, step 11). Without the MOSFET runtime, try the Resistance Explorer example on `Examples/sa005_benchmarks/PS_NG10.gds` ([guide](docs/SA-011/USER_GUIDE.md), section 10).

To inspect the field, select **Field analysis**, choose sheet current and the required layer, and press **Draw**. Use **Clear (restore layout)** to restore visibility. After every geometry edit, explicitly re-extract; a same-bounds move or resize in an already-edited layout may escape the current stale detection. For MOSFET mode use a saved layout, as the official LVS reads the file on disk.

The legacy dev6 installer does not install this extractor. See [delivery instructions](docs/DELIVERY.md), the [user guide](docs/SA-008/USER_GUIDE.md), the workflow guides ([SA-011 Explorer](docs/SA-011/USER_GUIDE.md), [SA-012](docs/SA-012/wp5/USER_GUIDE.md), [SA-013](docs/SA-013/wp6/USER_GUIDE.md)) and the [rc7 release notes](docs/release/rc7/RELEASE_NOTES.md) for installation, upgrade, rollback and the supported workflows.

## Documentation and examples

The static project website is maintained in a separate repository and published at [https://peoc-vlj.github.io/peoc-layout-toolkit-website/](https://peoc-vlj.github.io/peoc-layout-toolkit-website/). It includes Home, Background, Manual, Examples, Design Discussion, Validation & Results and References, plus a demonstration page linked from Home and a separate discussion worksheet. No network or JavaScript framework is required to read it.

| Repository path | Contents |
|---|---|
| [`Examples/README.md`](Examples/README.md) | Editable layouts, saved fields and configurations |
| [`docs/DELIVERY.md`](docs/DELIVERY.md) | Academic delivery entry point |
| [`docs/SA-008/DEMO_GUIDE.md`](docs/SA-008/DEMO_GUIDE.md) | Rehearsable demonstration |
| [`docs/SA-008/ACCEPTANCE_TEST.md`](docs/SA-008/ACCEPTANCE_TEST.md) | Manual acceptance protocol |
| [`docs/SA-007/REPORT.md`](docs/SA-007/REPORT.md) | Independent numerical validation, prior art, physical limitations |
| [`docs/SA-008/REPORT.md`](docs/SA-008/REPORT.md) | Scientific consolidation and full regression at its own revision |
| [`docs/SA-008/RELEASE_CORRECTION.md`](docs/SA-008/RELEASE_CORRECTION.md) | Interface, worker and release-candidate corrections |
| `klayout_power_switch_extractor/` | Active extraction, numerical and optimisation implementation |
| `resources/` | KLayout entry macro and resources |
| `tools/`, `tests/`, `Testing/` | Reproduction, runtime setup and tests |

### Validation and reproduction

The 500-test full suite passed on the scientific consolidation revision `38763aa` (`sa008-implementation`). The final developer update for rc5 reports 93 targeted tests passed, zero failed/skipped; 17 continuous-session scripted checks; equivalent EM classifications and utilisations for five in-process/worker cases; and repeated export, zoom and view-switch checks. The full 500-test suite was not rerun on rc4 or rc5. The rc5 raw records should be retained under `docs/SA-008/session_rc4/` (historical directory name). For rc6, the complete suite passed on the final implementation `a705418`: 698 passed and 8 subtests, with 0 failures, errors or skips, and the PSP runtime AVAILABLE ([verification report](docs/rc6_hardening/RELEASE_VERIFICATION.md)). For rc7, the complete suite passed on `4b1bf2c` (SA-013 final): 956 passed and 8 subtests, with 0 failures, errors or skips, and the PSP runtime AVAILABLE; the integration tests on develop passed (275 + 8 subtests); release-specific checks are in [`docs/release/rc7/`](docs/release/rc7/) (readiness report, install verification, licence inventory). Independent manual group acceptance was not performed.

```powershell
# With the required pinned dependencies and PSP runtime available:
python -m pytest Testing tests -q
# Close KLayout before the Windows delivery test:
python -m pytest tests/test_windows_delivery.py -q
```

Use the accepted revision and appropriate runtime for reproducing historical comparisons. Preserved benchmark evidence is not a cache hit on a new code revision. Runtime binaries and temporary solver/cache files may be git-ignored; follow the bootstrap guide. Never overwrite source layouts; use generated copies and retain provenance. A clean checkout and full final regression have not been independently demonstrated for rc5. For rc6 the full regression ran in the development clone with an empty temporary KLayout home.

## Limitations and future work

- **No compatible silicon validation.** The available measurement reference plane and de-embedding are not sufficiently documented. A Kelvin measurement programme is needed.
- Explicit contact/diffusion resistances are excluded; semiconductor contact-row segmentation has not demonstrated convergence of local Metal1 loss. Contact-level EM is not modelled.
- Isothermal DC thin sheets and lumped vias, not switching, electrothermal or volumetric field simulation.
- EM screening uses published reference limits, not a lifetime prediction; unknown checks never mean pass.
- The fixed-area optimiser only supports the declared Metal3 PS_NG family. It is not a global optimiser or a full-stack route synthesis tool. The transferred NG1000 geometry is coarse-mesh evidence only.
- No isolated example is fabrication-ready. DRC/LVS claims concern the documented device/routing scope, not full chip-level density/fill or industrial sign-off.
- The co-design workflows cover only the verified PS_NG50 family (SA-012) and two audited references with six recipes (SA-013); O25 Contract A proposals are NOT_REPRESENTABLE (contact-landing semantics, fail-closed). At 30 mA every evaluated co-design reference has known EM violations. The SA-010 Gaussian-process search remains experimental and is not a default or accepted general-purpose optimiser.
- Independent manual usability acceptance was not performed for rc5, rc6 or rc7; GUI behaviour was verified by scripted, not mouse-driven, sessions. Large rendering can temporarily pause KLayout; explicitly re-extract after edits to avoid stale displays.

Future research: Kelvin structures, contact/reference-plane modelling, electrothermal coupling, thick-metal and full-stack optimisation, broader device/PDK adapters and optional accelerated solvers.

## Scientific context and attribution

Distributed metal resistance extraction, PSP compact modelling, EM analysis and direct search have substantial prior art. The contribution here is a reproducible integrated engineering workflow and a controlled case study. No priority claim, industrial superiority claim or peer-reviewed status is asserted. See the website's [References](https://peoc-vlj.github.io/peoc-layout-toolkit-website/references.html) for the bibliography and the [SA-007 report](docs/SA-007/REPORT.md) for the scope of the prior-art search.

The project relies on KLayout, NumPy/SciPy, ngspice/OSDI and the official IHP Open PDK. Their respective licences and notices remain applicable. Project-owned code is licensed Apache-2.0 in publication-preparation commit `d30580c` (copyright 2026 J. Duron). IHP Open PDK components retain their respective Apache-2.0 or GPL-3.0 licences; PSP retains its CMC redistribution terms. We acknowledge NXP Semiconductors, Delft University of Technology and CEA for PSP; see `NOTICE` and `third_party/THIRD_PARTY_NOTICES.md`. Two legacy example files (`Examples/1.gds`, `Examples/inverter.gds`) still have unconfirmed provenance; the repository must remain private and their hosting/redistribution rights must be cleared. The complete historical source repository is to be preserved privately pending review; the upstream PDK licence does not automatically licence the project or third-party components. Course teaching materials are not part of this public documentation bundle.

The project used AI-assisted software engineering and scientific review under student direction. Development records are retained; publication of the full history is subject to rights and privacy review.

## Engineering interpretation and technology extensions

The academic website includes [Design Discussion](https://peoc-vlj.github.io/peoc-layout-toolkit-website/design-insights.html), covering distributed resistance scaling, physics-informed tapering, manual versus automated routing and reliability limits. The Manual explains the existing illustrative GF180MCU passive workflow and the data and validation required to add another PDK. These are not claims of additional capabilities.

## Technology extension (in development)

rc6 and rc7 include the accepted SA-009 work: a documented GF180MCU passive stack (passive R/K/J only) and user-defined passive profile import (unverified user data). Do not assume GF180 device, EM, 2.5D or optimisation support.

## Development roadmap (proposed, not released)

SA-010 (physics-guided search with optional CPU-local Gaussian-process candidate selection) was closed as a bounded one-seed pilot. Its code is present in rc7 only as experimental research tooling, used non-interactively to reconstruct a historical reference geometry; it is not a default and not accepted general-purpose optimisation. SA-011 to SA-013 are accepted and included in rc7. No further milestone (SA-014) has started; it awaits the integrated release decision. No LLM is required or included. rc7 is the current published academic pre-release.
