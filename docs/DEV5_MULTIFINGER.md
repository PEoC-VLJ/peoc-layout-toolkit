# 0.4.0.dev5 — Multifinger MOS–PEX & Physical Bus Analysis

Implemented on canonical dev4, 2026-10-30. Verified pre-edit snapshot: 1061 files,
SHA-256 `643db9f844d6668f51745368dd2b1f46496fa4f8f961fdd962bc203abd5dd369`.
No original GDS, customized profile, historic release or real KLayout installation
was modified. No Git repository was identified; no commits were created.

## Original layout and separate constructed experiment

`Examples/1.gds` remains byte-identical, SHA-256
`a197f9c56a6cebf88330558b30dd421f1a4d9aa9ca55025d8e4703cb92f16e33`.
The official pinned IHP LVS recognizes ten LV NMOS instances. Device identities,
W/L, G/D/S/B net IDs and AS/AD/PS/PD are preserved individually. No total-width
MOS, equal-current constraint or synthetic transistor resistor is inserted.
`LayoutVsSchematic.shapes_of_terminal` supplies each actual diffusion/gate region;
every D/S landing must intersect real Contact 6/0 and Metal1 on the expected net.
The eleven diffusion bands contain 319 physical contact cuts. Shared bands retain
shared terminals. The sum of the official per-device junction areas/perimeters is
checked against each physical band once; the original shared-area partition agrees.

The original external second Metal2 plane has no conductive route to semiconductor
access. Its result remains **OPEN**, with null external secant/R_ON and no invented
finger currents. A complete ten-instance netlist is prepared, but no external DC
conduction simulation is claimed for that topology. Gate and Body have no physical
Contact/Metal1 access in this layout. Examples explicitly declare ideal LVS-net Gate
and Body excitations; these are not presented as physical routing. Missing declarations
are rejected. Gate/bulk metal binding for other multifinger layouts remains future work.

No authentic three-added-Source-via experiment was supplied or found in the searched
Examples/Downloads geometry candidates. A separate **constructed** layout adds five
Via1 cuts and five Metal1 landing pads, one for each otherwise unconnected access
band. It is not that missing experiment. Its SHA-256 is
`1ad0af718899dff5f3b1cf636687a784856372a017acb08e3576640fdcf78548`.
The original is never automatically replaced by this fixture.

## Executed electrical verification

The constructed case executes all ten official PSP instances simultaneously using
the hash-pinned dev4 ngspice-47 / OpenVAF / OSDI 0.3 toolchain and IHP commit
`5e6d592e4002946a4616f798c357f0f3c06cf3b6`. QS instances explicitly use rfmode=0.
Known unused `pspnqs103va` declarations are classified and retained in logs. Unknown
active QS models, other unclassified model types, parser errors and failed operating
points are fatal; no replacement model or result is manufactured.

Representative **constructed** bottom-Source-pad result, mesh 0.2 um, mos_tt,
27 C, ideal Gate=1 V, Body=0 V, external Drain=0.05 V, Source=0 V:

| Quantity | Executed value |
|---|---:|
| External drain current | 5.32836205818 mA |
| External secant resistance | 9.38374672256 ohm |
| Relative global KCL residual | 6.17e-11 |
| Relative power residual | 1.23e-10 |
| Metal2 integrated loss | 5.36024591701 uW |
| Via loss, 39 cuts | 23.2692993995 uW |
| Total interconnect loss | 28.6295453165 uW |
| PSP absorbed power | 237.789548821 uW |
| External-vs-finger current difference | 6.72e-13 A |

Signed finger currents, local VGS/VDS/VBS, power and effective VDS/ID are published
in `dev5_evidence/finger_table.md` and each `finger_currents.csv`. Adjacent LVS
devices have alternating D/S orientation: signed ID is not forced positive or summed
naively. External reconciliation sums the currents on terminals physically connected
to the external Drain component. The ten currents differ; their distribution is solved.
Effective per-finger values and external V/I are **secant** operating-point quantities,
not incremental resistance and not a calibrated RDS(on).

Independent processes replay the exported circuit and solve ten separate MOS-only
references at their respective local biases. This verifies coupling/export with the
**same PSP**, not an independently implemented semiconductor model or silicon.
Per-finger closure and global KCL/power are checked. The low-current regime uses
reported absolute numerical gates (2 pA and 0.2 pW); a small relative leakage error
is not implied by passing an absolute gate. The zero-Gate case executes PSP and is
labelled OFF_LEAKAGE, with about 1.24 nA in this model, never topological OPEN.
Low current alone is not proof of channel OFF. An ideal overlapping external boundary
is SHORT; incompatible imposed voltages are refused. A finite physical metal bypass
is distinct from both SHORT and MOS conduction. Solver/model failures remain errors.

## FEM passivity and bus fields

The old all-behavioral-current representation failed nonlinear OP for the ten-device
case; logs were retained and no result accepted. An exactly equivalent positive
conductance backbone with a reciprocal algebraic correction converged. No negative
material resistors, coefficient clipping, extra conductive paths, gmin fitting or
artificial MOS equations were introduced. A constructive certificate independently
reassembles positive triangle-gradient energies, positive via conductances and exact
node contractions and compares them to the exported graph. This avoids the former
4096-node dense certification limit for actual FEM networks. General uncertified
operators retain the old bounded eigenvalue check. A certificate cannot be reused
after its operator changes.

`bus_fields.json` stores actual conforming mesh coordinates/triangles, potentials,
sheet-current vectors in A/um and nonnegative triangle energy. `interconnect_branches.csv`
contains signed **algebraic** graph currents, not individual material resistances.
`via_currents.csv` records every actual cut's current, drop and loss.
`bus_sections.csv` integrates the FEM sheet current across horizontal physical bus
sections; this spatial flux approximation requires convergence. Integrated triangle
and via power is reconciled independently with graph power.

The study includes 0.3/0.2/0.1 um meshes, bottom/top Source footprints, Gate and
Drain sweeps, OFF behavior and a correlated interconnect-resistance +/-20% scenario.
The latter is an **assumption**, not a foundry tolerance or confidence interval.
The finest pad-position difference is 0.008718 ohm, versus a last-mesh-step change
as large as 0.004564 ohm and an assumed material envelope of 0.408979 ohm.
No robust improvement of the bus is claimed. Mesh differences are not certified
discretization bounds. Contact placement is reported with exact footprints and hashes.

## Physical partition, uncertainty and DRC

Sheet and via values come explicitly from the bundled reference profile and remain
uncalibrated against independent foundry/silicon measurements. Temperature changes
PSP; fixed profile metal/via values are not silently temperature-corrected. The study's
uncertainty scenarios do not cover all PSP, contact or process uncertainty.

Contact 6/0 access and diffusion are **ideal equipotential unions**, explicitly
declared by the configuration. This preserves ten PSP instances, but does not solve
distributed semiconductor/contact impedance. PEX includes metals and intermetal vias;
PSP intrinsic terms and the official junction partition are supplied once. Contact
resistance is omitted as an idealization, not asserted to be fully covered by PSP.
For this layout the idealized contact/via landings shunt lateral Metal1 drops and
computed Metal1 power is essentially zero. This does **not** establish that physical
Metal1/contact spreading resistance is negligible. Calibrated access partition or a
distributed semiconductor formulation is required before claiming that accuracy.

The exact pinned official main DRC rule closure is independently vendored and
hash-verified. Native KLayout DRC completed with **1873 markers for the original**
and **1933 for the constructed copy**. Both have DRC violations; no automatic repair
or fabrication/signoff claim is made. DRC checks geometry; device recognition is not
schematic LVS signoff; electrical numerical consistency is not silicon validation.
Complete `.lyrdb` reports and rule source hashes are shipped.

## Interface, installation and categories

The existing Prepare/Solve/Verify/Export MOS operations dispatch by the explicit pilot
configuration; no redundant solve buttons were added. Result tabs now contain a signed
finger table and actual Metal2 current map. D/S previews, multiple local patches,
holes and bias controls remain. Any bias, contact, geometry, profile or model change
invalidates results; changes during a solve also refuse stale acceptance.

Use `docs/DEV5_INSTALL.md`. Python tests, actual ngspice execution, native Windows
Qt checks and physical limitations are reported separately. Native viewer/editor tests
prove table/map, Gate sensitivity, reference/export and original OPEN; physical Shift
gestures remain manual. Full Python/installer results are in `dist/dev5-validation.*`.

Outstanding physics: authentic three-via data, physical Gate/Body routing in this input,
calibrated contact/diffusion and metal/via uncertainty, distributed semiconductor access,
independent model comparison, experimental/silicon correlation and electrothermal coupling.
