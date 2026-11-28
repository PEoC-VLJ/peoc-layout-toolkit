# Pinned PSP / ngspice runtime: bootstrap and verification

The MOSFET mode (SA-003/SA-004) uses one pinned simulator backend. Its binaries are **not**
in git (mixed third-party licences; see `runtime/psp_ngspice_runtime_manifest.json`,
`licences`). The tracked manifest pins every file by SHA-256.

## Contents (all pinned in the manifest)

| Item | Pin |
|---|---|
| ngspice | `ngspice-47`, Windows 64-bit distribution layout `Spice64/bin/ngspice_con.exe` + 3 runtime DLLs |
| PSP 103.8.2 compact model | `psp103.osdi`, compiled from `third_party/ihp_sg13g2/verilog-a/psp103/psp103.va` (PDK commit 5e6d592) |
| Compiler (build only) | OpenVAF `23.5.0 / osdi_0.3-31-gf47d557`, MSVC x64 environment |
| Model cards | tracked in git under `third_party/ihp_sg13g2/ngspice/models` |

## Bootstrap (operator steps, no automatic download)

1. Obtain the official ngspice-47 Windows 64-bit binary distribution and unpack it so
   that `validation/dev4/tools/ngspice47/Spice64/bin/ngspice_con.exe` exists.
2. Obtain the OpenVAF build reporting `openvaf 23.5.0` (OSDI 0.3) and place it at
   `validation/dev4/tools/openvaf03/openvaf.exe`.
3. In an MSVC x64 developer prompt, from `validation/dev4/compile/` (containing a copy of
   the pinned `psp103/` source directory):
   `openvaf -D__NGSPICE__ --target_cpu generic -o psp103.osdi psp103/psp103.va`
4. Copy `backend.json` and `osdi_build.json` from `runtime/psp_ngspice_runtime_manifest.json`
   (`backend_json`, `osdi_build`) into `validation/dev4/`.
5. Verify: `python tools/runtime/verify_psp_runtime.py` must print `"status": "AVAILABLE"`.
   Any hash difference (different ngspice build, compiler or flags) is reported as
   UNAVAILABLE; results from a different runtime are not covered by the SA-003/SA-004 evidence.

## Acceptance run

`python tools/sa004/acceptance.py` runs the complete collected suite (`tests/` and
`Testing/`) with `PEOC_REQUIRE_PSP=1`. In that mode a missing runtime or KLayout makes the
dependent tests FAIL with `RUNTIME_UNAVAILABLE` / `KLAYOUT_UNAVAILABLE` instead of skipping.
An ordinary developer `pytest` run still skips them, visibly.
