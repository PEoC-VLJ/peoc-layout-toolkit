# Official IHP single-NMOS PSP/PEX pilot

Status: official native LVS recognition and mesh-to-device binding executed;
PSP execution and independent SPICE comparison blocked by missing verified binaries.
No terminal or intrinsic MOS R_ON is published.

`third_party/ihp_sg13g2/manifest.json` pins 75 exact upstream files to IHP-Open-PDK
commit `5e6d592e4002946a4616f798c357f0f3c06cf3b6`, mos_tt corner, Git blob IDs and
SHA-256. Original license/header bytes are retained. Official model cards specify
PSP103.6; vendored Verilog-A sources identify PSP103.8.2/JUNCAP200.6.2. A reviewed
compatible compiled OSDI artifact and build provenance are required, not inferred.
Upstream: https://github.com/IHP-GmbH/IHP-Open-PDK/tree/5e6d592e4002946a4616f798c357f0f3c06cf3b6

The runtime LVS wrapper preserves official rule bodies while registering connected
metal/contact layer names and explicitly serializing LayoutVsSchematic. It disables
device combination/purging. Recognition is not comparison against a golden schematic.
The constructed fixture recognizes exactly one sg13_lv_nmos, W=0.6 um, L=0.13 um,
with actual G/D/S/B nets and diffusion area/perimeter parameters. It is not DRC
qualified or experimental evidence. The original GDS is read only and recognizes
ten devices; multifinger coupling is deferred until a validated single-device solve.

Geometry extraction, passive FEM assembly, LVS pin binding, compact models and
reporting remain distinct modules. Four finite external footprints provide biases;
intrinsic anchors must lie in actual Metal1 AND actual Contact geometry, match the
official LVS net and exist in the physical mesh. A nearest-net query alone is not
accepted. Bindings fingerprint geometry, materials, contacts and mesh. The network
contains real passive conductances; no synthetic MOS resistor or simplified law is
inserted. Signed FEM algebraic weights are preserved, not negative material values.
Ideal metal-to-device landings remain an uncalibrated partition assumption.

Prepare the reproducible configuration (no simulator required):

```
python tools/cli/run_mos_pilot.py --config Examples/constructed_dev3/pilot_config.json --pdk-root third_party/ihp_sg13g2 --klayout "C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe" --output C:\PEoC-tests\single-nmos
```

Use a fresh output directory. The vendored PDK stays in the extracted release; it
is not installed into the personal KLayout profile. `--execute` additionally requires
path/SHA pairs for ngspice, OSDI and OSDI build manifest, and exact ngspice version;
see `run_mos_pilot.py --help` and backend source schema. Provenance must pin source,
compiler and ABI. Preparation is PREPARED_NOT_EXECUTED with null terminal_ron_ohm.
The backend stages official cards, temperature and G/D/S/B biases and would solve
the full network in SPICE self-consistently. It checks local VGS/VDS/VBS, all pin
currents, KCL and power; disconnected external paths remain OPEN before SPICE.

Accounting/parser tests use expressly prescribed data to test the protocol. They
are not PSP execution. Even successful future execution is classified as an
unvalidated pilot until independent SPICE baseline, bias/temperature sweeps and
contact/diffusion partition checks pass. Silicon validation, calibrated parameters,
multifinger association and electrothermal feedback remain scientific milestones.
