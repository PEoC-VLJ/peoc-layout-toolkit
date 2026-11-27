# SA-001 — Reproduced numerical benchmarks

**Result.** Every archived numerical result was reproduced on baseline `8ecc551`.
The coupled 10-finger PSP/ngspice runs are bit-identical to the archive (same
network SHA-256, same terminal and finger currents). Sheet resistances match the
archive within 3.6e-6 relative, and the analytic case within 6e-11. FEM and the
independent finite-volume method agree within 0.05% after Richardson
extrapolation. Their finest-mesh values still differ by 1.2–2.1%. The pure-Python
solver scales as about N^1.45 in time, which rules out power-device-sized meshes.

Command: `python tools/sa001/reproduce.py` (cases in `tools/sa001/run_case.py`).
Raw results: `evidence/reproduction.json`; run folders in `validation/sa001/`
(untracked). Host: Intel 12th-gen (family 6 model 154), 20 logical CPUs, 31.7 GiB
RAM, Windows 11, Python 3.13.2. Each case ran alone in its own process.
Peak memory is the summed RSS of the case process and its children (ngspice,
KLayout), sampled every 20 ms, so it is a lower bound.

## Run summary

| Case | What it reproduces | Exit | Wall time [s] | Peak RSS, process tree [MiB] | Peak RSS, Python [MiB] |
|---|---|---:|---:|---:|---:|
| dev2_benchmarks | `docs/dev2_benchmarks.json` (analytic contacts, local pad, sub-grid via) | 0 | 29.8 | 145 | 145 |
| dev3_distributed | `docs/dev3_distributed_benchmarks.json` (FEM vs FVM, 3 shapes × 2 positions) | 0 | 126.5 | 418 | 418 |
| scaling | New: analytic rectangle at 4 mesh sizes, solver scaling | 0 | 53.1 | 249 | 249 |
| psp_rs_ablation | New: PSP series-resistance share and PSP vs measurement (PSP audit) | 0 | 1.6 | 117 | 109 |
| multifinger_0.3 | `docs/dev5_evidence/convergence/h0.3_bottom` | 0 | 29.3 | 495 | 154 |
| multifinger_0.2 | `docs/dev5_evidence/convergence/h0.2_bottom` | 0 | 25.2 | 497 | 156 |
| multifinger_0.1 | `docs/dev5_evidence/convergence/h0.1_bottom` | 0 | 48.2 | 497 | 215 |

## 1. Analytic sheet (exact solution)

10 × 2 µm sheet, R_s = 1 Ω/□, full-width S and D contacts: R = R_s·(x − 0.2)/2.

| Drain position x [µm] | h [µm] | Nodes | R [Ω] | Analytic [Ω] | Error | Max KCL residual | Power residual | Δ vs archive |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4.8 | 0.5 | 598 | 2.3000000000 | 2.3 | 1.1e-12 | 2.8e-11 | 1.1e-12 | 1.1e-12 |
| 4.8 | 0.25 | 854 | 2.3000000000 | 2.3 | 1.8e-12 | 5.2e-11 | 1.8e-12 | 1.8e-12 |
| 4.8 | 0.125 | 2,383 | 2.2999999999 | 2.3 | 5.7e-11 | 1.1e-10 | 5.7e-11 | 0 |
| 9.8 | 0.5 | 601 | 4.8000000000 | 4.8 | 6.7e-12 | 3.6e-11 | 6.7e-12 | 6.7e-12 |
| 9.8 | 0.25 | 861 | 4.8000000000 | 4.8 | 1.3e-14 | 7.7e-11 | 1.3e-14 | 8.8e-13 |
| 9.8 | 0.125 | 2,383 | 4.8000000000 | 4.8 | 7.4e-12 | 1.4e-11 | 7.4e-12 | 0 |

P1 FEM reproduces a linear potential exactly, so this case checks assembly and
solver, not discretisation error.

## 2. FEM vs independent finite volume (no closed form)

Local 0.4 × 0.6 µm contact patches on 10 × 6 µm sheets, R_s = 1 Ω/□. FEM at
h = 0.5/0.25/0.125/0.0625 µm; FVM (Cartesian, stair-step boundary, direct sparse
solve) at 0.1/0.05/0.025 µm. Observed order p and extrapolated R∞ come from the
last three meshes of each method (Richardson).

| Shape | Drain | FEM finest [Ω] (nodes) | FEM p | FEM R∞ [Ω] | FVM finest [Ω] | FVM p | FVM R∞ [Ω] | R∞ difference | Finest-mesh FEM–FVM difference |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rectangle | near | 1.09208 (17,755) | 1.17 | 1.09792 | 1.11566 | 1.00 | 1.09739 | 4.9e-4 | 2.1e-2 |
| rectangle | far | 1.94892 (17,755) | 1.16 | 1.95488 | 1.97254 | 1.01 | 1.95428 | 3.0e-4 | 1.2e-2 |
| trapezoid | near | 1.10426 (12,680) | 1.17 | 1.11013 | 1.12806 | 1.00 | 1.10958 | 4.9e-4 | 2.1e-2 |
| trapezoid | far | 2.18469 (12,680) | 1.16 | 2.19073 | 2.21054 | 1.00 | 2.19015 | 2.6e-4 | 1.2e-2 |
| triangle | near | 1.11666 (10,118) | 1.17 | 1.12255 | 1.14066 | 1.00 | 1.12200 | 4.9e-4 | 2.1e-2 |
| triangle | far | 2.55305 (10,118) | 1.15 | 2.55976 | 2.58351 | 1.00 | 2.55892 | 3.3e-4 | 1.2e-2 |

All values equal the archive exactly (relative difference 0). Max KCL residual
≤ 1.9e-10. FEM approaches from below, FVM from above. Both orders are near 1
(not the smooth-solution order 2), as expected from the field singularities at
the patch corners. The finest FEM mesh is still 0.5% below its extrapolated value.

## 3. Local pad and sub-grid via (archive dev2)

| Case | h sequence [µm] | Finest R [Ω] (nodes) | Last increment | p | R∞ [Ω] | Max Δ vs archive |
|---|---|---:|---:|---:|---:|---:|
| Local pad, x = 4.8 | 0.5 … 0.0625 | 2.41290 (7,533) | 2.2e-3 | 1.26 | 2.41666 | 3.6e-6 (h = 0.25) |
| Local pad, x = 9.8 | 0.5 … 0.0625 | 4.95678 (7,533) | 1.3e-3 | 1.33 | 4.96086 | 3.2e-6 (h = 0.25) |
| Sub-grid via (M1–Via1–M2) | 0.5 … 0.0625 | 1.51623 (14,460) | 1.5e-3 | 1.03 | 1.51848 | 1.0e-10 |

The 3e-6 differences at h = 0.25 µm are the only non-zero deviations from the
archive. They are well above solver tolerance (1e-11), so the mesh differs slightly
from the archived one, while all other meshes match exactly. A likely cause is
floating-point-order sensitivity in mesh generation (scipy/Qhull version); it is
not established and is an open item for R1.

## 4. Coupled 10-finger MOS–PEX (constructed fixture)

`Examples/constructed_dev5/constructed_five_source_vias.gds`, bottom Source pad,
mos_tt, 27 °C, ideal V_G = 1 V, V_B = 0, V_D = 50 mV, V_S = 0, PSP via
ngspice-47/OSDI. Profile values as archived (Via1 = 3.5 Ω; see PDK_PARAMETERS.md).

| h [µm] | Network nodes / edges | I_D [A] | R_sec [Ω] | Archive R_sec [Ω] | Δ | KCL residual | Power residual | Network hash = archive | Max finger-current Δ | Prepare / solve [s] |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 0.3 | 1,630 / 3,293 | 5.33096138072e-3 | 9.37917130310 | 9.37917130310 | 0 | 2.2e-11 | 3.3e-11 | yes | 0 | 25.4 / 2.8 |
| 0.2 | 2,487 / 5,345 | 5.32836205818e-3 | 9.38374672256 | 9.38374672256 | 0 | 6.2e-11 | 1.2e-10 | yes | 0 | 20.8 / 3.3 |
| 0.1 | 5,974 / 15,205 | 5.32639226134e-3 | 9.38721700295 | 9.38721700295 | 0 | 3.8e-11 | 8.5e-11 | yes | 0 | 39.5 / 7.6 |

Mesh dependence: +0.049% from 0.3 to 0.2 µm, +0.037% from 0.2 to 0.1 µm. The
sequence is not a constant-ratio refinement and the increments shrink slowly, so
no extrapolation or error bound is claimed. Most time goes to preparation (LVS in
KLayout, meshing, passivity certificate), not to ngspice.

This is a same-model numerical reproduction on a constructed fixture. It is not a
silicon validation, and the device is not a fabrication-ready reference.

## 5. Solver scaling (new case)

10 × 2 µm sheet, full-width contacts (exact R = 4.8 Ω).

| h [µm] | Nodes | R error | KCL residual | Wall time [s] | Time exponent vs previous |
|---:|---:|---:|---:|---:|---:|
| 0.2 | 1,029 | 2.1e-11 | 4.2e-11 | 0.17 | — |
| 0.1 | 3,453 | 1.8e-14 | 2.1e-12 | 0.61 | 1.03 |
| 0.05 | 13,305 | 6.5e-16 | 1.7e-11 | 6.26 | 1.73 |
| 0.025 | 52,209 | 1.9e-15 | 1.2e-11 | 45.0 | 1.44 |

Peak memory for the whole case was 249 MiB. Extrapolating the last exponent to
10⁶ nodes gives roughly an hour per solve and several GiB. That is an estimate,
not a measurement. The 8,000-iteration cap of the CG solver may also be reached
first. A single 1 mm wide power device with a 0.1 µm mesh on one metal layer
already exceeds 10⁶ nodes. This is the quantitative basis for replacing the
solver (REUSE_PLAN.md, step R1).

## Acceptance-relevant observations

1. Solver and assembly are exact to round-off on the analytic case (≤ 6e-11).
2. Discretisation error at the meshes used in the archive is about 0.5–2%, from
   corner singularities. Any accuracy target below 1% needs graded refinement
   near electrode corners, or extrapolation, plus a stated error estimate.
3. Coupled results are deterministic and reproducible bit-for-bit on this machine.
4. Runtime is dominated by Python-level work (mesh, CG, preparation), not by
   SPICE.
