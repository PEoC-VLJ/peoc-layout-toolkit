# 0.4.0.dev4 — First Verified PSP–PEX DC Simulation

Implemented 2026-10-29 on the canonical dev3 sources. Before modifying existing
source, 716 files were snapshotted and every ZIP member verified. Snapshot SHA-256:
`a611f8aa20d70f895e16385bb63bc539baf1c55ffb93a250c09a2415c644f026`.
The real KLayout installation, original GDS, profiles and historical releases were
not changed. The source tree has no identified Git repository, so no commits.

## What actually executed

Native Windows x86-64 ngspice-47 (official portable release), OpenVAF 23.5.0,
OSDI 0.3 build `osdi_0.3-31-gf47d557`, existing MSVC 2022 x64 linker, KLayout
0.30.12. Both PSP103 and NQS were compiled from the unchanged IHP commit
`5e6d592e4002946a4616f798c357f0f3c06cf3b6`. Commands use the official compilation
script's `-D__NGSPICE__` and generic CPU option. PE machine headers were checked
as 0x8664. Archive, executable, runtime DLL, source-closure and OSDI hashes are
recorded. Compilation and simulation logs are in `dev4_evidence/`.

The pinned official `tb_moslv_nmos_id_vd_ng1.sp` was executed unchanged (an outer
loader supplies the OSDI libraries). Its 366 points reproduce the pinned official
reference with zero difference at the reference file's printed precision.
This demonstrates compatibility for this DC benchmark between cards labelled
PSP103.6 and sources labelled 103.8.2. It is not proof for all bias, RF, noise or
transient behavior, and not comparison to a separately implemented compact model.
The normal LV card uses `psp103va`, so the coupled pilot loads the QS OSDI.
Loading only the NQS artifact cannot satisfy that model name; this was detected
and fixed. The RAW parser rejects constant/complex plots left by unsuccessful
ngspice parsing even when the process exits zero.

Separate W=0.6 um, L=0.13 um, mos_tt, 27 C MOS-only sweeps execute 61 points
each for VGS=0..1.2 V at VDS=0.05 V and VDS=0..1.2 V at VGS=1.2 V.
These geometries and voltages are within the card's stated bounds. Actual TT/FF/SS,
VBS=-0.2 V and T=85 C runs are separately archived. Other corners remain available
only when declared by the exact official corner library; GUI listing is not a test claim.

## Coupled circuit and definitions

The constructed GDS is unchanged and recognized by the official LVS rules as one
LV NMOS. Recognition is distinct from LVS signoff against a schematic. Each
G/D/S/B device landing is now a finite footprint contained completely in actual
Contact 6/0 AND Metal1. A single mesh-node contact was replaced because its 2-D
spreading loss depends on refinement. Landing unions are ideal equipotentials;
their finite shape is retained during conforming mesh construction and pin binding.

At VGS=1 V, VDS=0.05 V, VBS=0, 27 C, mos_tt and mesh=0.025 um:

| Quantity | Executed result |
|---|---:|
| External drain current | 27.29166043724529 uA |
| External secant VDS/ID | 1832.061486876934 ohm |
| Incremental dVDS/dID | 2007.2502505329035 ohm |
| Local VGS | 0.9999997561731364 V |
| Local VDS | 0.04999912384101137 V |
| Local VBS | -2.4382665032956417e-7 V |
| Metal/interconnect loss | 2.391183457043012e-11 W |
| Device absorbed power | 1.3645631247046532e-6 W |
| KCL relative residual | 1.746376644304127e-9 |
| Power relative residual | 2.611606122179153e-8 |

Incremental resistance uses a central external VDS perturbation of +/-0.0001 V
at fixed external Gate/Body bias and temperature. It is not the secant resistance.
The historical `terminal_ron_ohm` and intrinsic-RON fields remain null; the actual
computed quantity has the explicit `terminal_secant_resistance_ohm` name.

Meshes 0.05 / 0.025 / 0.0125 um give 1832.06097696 / 1832.06148688 /
1832.06188086 ohm. The last relative current change is about 2.15e-7. Passive
loss changes about 1.27% in the final step; loss convergence is less strong than
terminal-current convergence. Worst fine-mesh KCL is 2.71e-8 and power residual
7.27e-7: within the explicit 1e-6 gate, not evidence of exact arithmetic or a
certified discretization bound. No mesh correction is hidden.

Independent process replay of the exported netlist reproduces all 547 vectors
without differences. A separate MOS-only netlist biased to the solved intrinsic
voltages agrees with device ID to relative 1.01e-10. These are separate circuit
executions with the SAME official compact model. They do not validate its physical
accuracy independently. `interconnect_branches.csv`, RAW vectors, netlists and
model cards permit recalculation of every algebraic branch current and loss.

## PSP/PEX partition and passivity

PEX includes only actual metal sheets and intermetal vias. It excludes Activ,
Gate/poly and Contact 6/0 resistance. The PSP instance keeps the official intrinsic,
diffusion and junction parameters and the LVS AS/AD/PS/PD, each supplied once.
No model parameters are adjusted to fit the PEX result. Ideal Metal1-to-device
footprints are an explicit uncalibrated partition; contact resistance de-embedding
is not claimed. A material-scale/contact-position sensitivity experiment is clearly
constructed (sheet R multiplied by 10000), not a foundry-material prediction.

For P1 FEM the energy integral yields a symmetric PSD nodal operator K. Individual
cotangent edge weights can be negative without negative total energy. Dev4 never
exports those as material resistors. Positive graphs use ordinary resistors; signed
graphs use a complete reciprocal voltage-controlled multiport implementing i=Kv.
Its power is v^T K v. Every exported operator undergoes a scaled eigenvalue PSD
check, with reported floating-point tolerance; no coefficient clipping is allowed.
Uncertifiable/nonfinite operators are rejected, and certification currently refuses
more than 4096 active nodes rather than silently changing representation. This is
a practical size limit; partitioned sparse certification is a future optimization.
The guarantee concerns this discrete resistive operator, not arbitrary material
parameters, unlimited mesh sizes, or nonlinear/transient solver convergence.

Six actual ngspice cases cover right, obtuse and extremely narrow triangles, local
nodal contacts and two layers joined by a positive via. Their voltages match direct
Python assembly to at most 5.48e-10 V. Global power is nonnegative; the multiport
operator and energy are retained without introducing negative material resistors.
The constructed GDS suites separately retain finite-contact, open, short and via
regressions. Signed algebraic edge power is not an individual material dissipation;
only the complete PSD operator's energy has that interpretation.

## Interface and validation levels

`Solve Passive D/S` remains MOS-free. `Solve MOS–PEX R_ON` uses the configured
official backend with actual slider VGS, VDS, VBS, temperature and corner.
The first UI pilot requires one explicit local D and S footprint plus configured
G/B footprints and intrinsic landings; multiple selected metal polygons remain
supported by the passive workflow. The configured GDS must match captured saved
geometry. Unsaved geometry mismatch, model/artifact changes and stale contexts
refuse a result/export.

States are INVALID, PREPARED, EXECUTED_UNVALIDATED, OPEN, SOLVER_ERROR and
VALIDATED_AGAINST_REFERENCE. `Verify MOS–PEX` executes an independent replay and
MOS-only baseline before granting the latter state, whose scope is explicitly
same-model numerical verification. It never displays a generic silicon validation
claim. Bias/profile/contact/mesh changes invalidate both execution and verification.
Exports include terminal footprints, geometry/material/model/tool hashes and bias.

Native Windows viewer/editor tests are archived separately from Python tests.
The GUI test invokes the Gate slider callback and proves real PSP current changes;
it does not execute physical mouse/Shift gestures. Those remain manual checks.

## Ten-finger preparation and remaining science

`multifinger.prepare_device_inventory` preserves all ten original LVS identities,
individual G/D/S/B net clusters, W/L and diffusion areas/perimeters. It creates no
equivalent-width MOS and assumes no equal currents. Simultaneous multifinger
physical-node binding and nonlinear simulation are not enabled yet. Original Source
Metal2 disconnection tests remain OPEN; metallic connectivity, MOS channel current,
and physical leakage are distinct. No missing three-via experimental variant was
invented. There is no new silicon validation, independent PSP-vs-other-model
comparison, calibrated contact partition, thermal feedback, RF or transient validation.

See `BACKEND_SETUP.md` for reproducible setup and isolated KLayout operation.
