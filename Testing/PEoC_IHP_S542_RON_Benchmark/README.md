# PEoC: measured R_ON benchmark — IHP SG13G2 / S542_1

**Goal.** Use an *actual fabricated and measured* single LV NMOS as the electrical reference for a GDS-aware simulation, instead of comparing to a different MOSFET from a commercial datasheet. This is a benchmark data-processing aid, **not yet a validated layout-extracted simulator**.

## Original IHP Open PDK sources (Apache-2.0 repository)

1. [Complete GDS of test structures S540–S565](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_S565.gds) — use GitHub `Download raw file` (1.6 MB).
2. [Test structure documentation S540–S565](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_565.pdf) — device/pad location documentation.
3. [Actual IC-CAP measured Id–Vd curves for W=5 µm, L=0.13 µm, NF=1, S542 device 1, 300 K](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.doc/meas/MOS/SG13_nmosXm1Y3/SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm) — use `Download raw file`.
4. [IHP MOS measurement README and naming convention](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.doc/meas/MOS/README.md).
5. [IHP SG13G2 MOS compact PSP models](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/main/ihp-sg13g2/libs.tech/ngspice/models) — check simulator OSDI and model versions before comparing.

The matching device key is **`S542_1`**, with `MODULE "S542"` and `MAIN.W "5.000u"`, `MAIN.L "130.0n"`, `MAIN.NF "1.000"`. Probe pins recorded in the MDM: `PIN_D=20`, `PIN_G=1`, `PIN_S=2`, `PIN_B=19`. Consult the original GDS and PDF to locate the precise device and access wiring. Matching a segment identifier is not a substitute for verifying connectivity and extraction boundaries.

## Reproducible measured reference

The original measured curves (`dc_idvd`, 300 K) provide, among many other samples:

| VGS (V) | VDS (V) | ID (mA) | R_DC=VDS/ID (ohm) |
|---:|---:|---:|---:|
| 0.918 | 0.05 | 0.23428 | 213.42 |
| 0.918 | 0.10 | 0.42754 | 233.90 |
| 1.134 | 0.05 | 0.34058 | 146.81 |
| 1.134 | 0.10 | 0.64088 | 156.04 |
| 1.350 | 0.05 | 0.41992 | 119.07 |
| 1.350 | 0.10 | 0.80360 | 124.44 |

These are **measured sampled-bias DC resistances**, not a commercial datasheet R_DS(on) guarantee and not intrinsic channel-only resistance. The finite-bias ratio V/I differs from the differential resistance dV/dI; the 50–100 mV slope at 1.35 V VGS is about 130.32 ohm.

## Run without third-party dependencies

In Windows terminal, after downloading the original MDM into a folder:

```powershell
python mdm_ron.py "SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm" --vgs 1.35 --vds 0.1 --csv measured_points.csv
python test_parser.py
```

The parser prints the actual nearest measured bias, without silently interpolating. `sample_excerpt.mdm` and `sample_excerpt_processed.csv` contain only a **nine-sample excerpt copied from the original IHP data**, solely for regression tests. Do **not** use them as a replacement for the complete measured curves.

## What our KLayout Toolkit must do *before* claiming predictive accuracy

1. Import the official GDS, locate S542 device 1 with the PDF/probe mapping, and extract the exact transistor geometry, parameters and terminals.
2. Extract the physical nets to the same electrical reference planes used by the IHP measurement. Confirm whether pad/contact resistances are included or de-embedded in the reference; we have **not** established this yet.
3. Simulate the identical MOS (PSP model for SG13G2, right dimensions, bias, body voltage, temperature and model version) with ngspice. Compare *compact-model only* to measured data first.
4. Extract 2D/3D metal + via + contact resistances, then **avoid double-counting** extrinsic MOS series resistances already present in the compact model.
5. Solve compact models and interconnects together under physical terminal voltages (KCL, coupled Newton iterations or external SPICE netlist). Validate mesh convergence, I and P conservation, and compare measured points over VGS, VDS, T and other W/L options.
6. Export a traceable comparison with process/corner, model hashes/versions, terminal boundary conditions and error metrics. For each point: `error_% = 100*(R_pred-R_measured)/R_measured`.

**Never compare** GF180MCU results against this IHP device. **Never compare** to a commercially packaged discrete MOSFET's R_DS(on) as if its GDS and manufacturing process were the same.

## Scientific limitations

The MOSFET is a fabricated IHP test device, but it is **not a discrete commercial power MOSFET** and the MDM file is measured characterization data, **not a datasheet**. The exact treatment of probe/pad series resistance and measurement uncertainty is to be confirmed with the IHP test-structure documentation. The data alone do not validate a layout extraction algorithm. The current Toolkit's IHP geometry inspector and 2.5D visualization **do not calculate IHP MOS R_ON**; this package only enables a measured reference for a future calibrated solver.
