# SA-001 — PSP compact-model resistance-boundary audit

**Finding.** The official IHP LV NMOS card already contains an intrinsic
source/drain series resistance (PSP parameter RSW1). It is about 22% of a
10 µm finger's resistance at V_GS = 1 V, V_DS = 50 mV. The card's
diffusion-sheet and contact terms are switched off. Adding explicit contact or
diffusion resistors would therefore double-count whatever part of the access
resistance RSW1 already absorbed during IHP's parameter extraction. That share
cannot be determined from the model files alone.

Sources (all pinned to IHP-Open-PDK commit `5e6d592`):

* Model card: `third_party/ihp_sg13g2/ngspice/models/sg13g2_moslv_parm.lib`
  (header: PSP 103.6, revision 200310), corners in `cornerMOSlv.lib`, subcircuit
  in `sg13g2_moslv_mod.lib`.
* PSP source: `third_party/ihp_sg13g2/verilog-a/psp103/` (PSP 103.8.2):
  `PSP103_parlist.include`, `PSP103_scaling.include`, `PSP103_macrodefs.include`,
  `PSP103_module.include`.

## 1. Resistance terms inside PSP 103, and how IHP sets them

| PSP term | Where in PSP 103 | Topology | IHP `sg13g2_lv_nmos_psp` value | Active? |
|---|---|---|---|---|
| **RSW1** — S/D series resistance of a 1 µm wide channel [Ω] | parlist l. 364; `RS_p = RSW1·iWE·(1+RSW2·iWE)` scaling l. 304, iWE = 1 µm / W_E | *Intrinsic*: no extra node. Enters the drain-current expression as `THER = 2·BET·RS_T` (macrodefs l. 381), with gate- and body-bias modulation RSGO, RSBO and temperature STRSO | `130.0 × sg13g2_lv_nmos_rsw1`; mos_tt multiplier 0.72 → **93.6 Ω·µm**; RSW2 = 0; RSGO = 0.0745 V⁻¹; RSBO = −0.0997 V⁻¹; STRSO = −0.497 | **Yes** |
| RSH / RSHD — source / drain diffusion sheet [Ω/□] | parlist l. 897–898; `RSE = NRS·RSH`, `RDE = NRD·RSHD` (scaling l. 610–611) | *Extrinsic* resistor between external S/D and internal SI/DI nodes (module l. 1719–1720) | RSH = 0, RSHD = 0; NRS/NRD not passed by the subcircuit (default 0) | No |
| RINT, RVPOLY, RSHG, RGO — gate network | parlist l. 893–895; `RG_p` (scaling l. 604) | Gate resistor | RINT = 1.3025e-11 Ω·m², but RSHG and RGO are `rfmode × …` | Only when rfmode = 1 (archived runs: rfmode = 0) |
| RBULKO, RWELLO, RJUNSO, RJUNDO — substrate network | parlist l. 899–902 | Body resistors | `rfmode × …` | Only when rfmode = 1 |

The subcircuit `sg13_lv_nmos` adds no resistor of its own (`sg13g2_moslv_mod.lib`
l. 66–140). With `as > 0` given, junction areas/perimeters pass through
unchanged; they set junction capacitance and leakage, not resistance.

## 2. Electrical boundary of the model

PSP's external D and S terminals sit *outside* RSW1 and *inside* any explicit
RSE/RDE (zero here). With the IHP card as shipped, everything between the channel
and the PSP terminal is lumped into RSW1. That includes LDD/extension, silicided
diffusion, contact and whatever else the extraction fit attributed to series
resistance.

IHP extracted the card from measurements on test structures (`libs.doc/meas/MOS`).
Their measurement reference plane is at the probe pads (pins listed in each MDM
file). The process spec says nothing about de-embedding for these DC data. So:

* RSW1 may also contain part of the test structure's metal/contact access, if the
  extraction absorbed it;
* or the card may fall short of the measured device, leaving access resistance
  outside the model.

The comparison below points to the second case.

## 3. Executed checks (same PSP, ngspice-47, OSDI, mos_tt, 27 °C)

Script: `tools/sa001/run_case.py psp_rs_ablation`. It edits a *copy* of the model
files only (multiplier set to 0); `third_party/` is untouched. Raw output:
`docs/SA-001/evidence/psp_rs_ablation.json`.

### 3a. Share of RSW1 in one 10 µm finger (1.gds geometry: W = 10 µm, L = 0.13 µm, AS = AD = 1.9 µm², PS = PD = 10.38 µm)

| V_GS [V] | V_DS [V] | R_sec, card as shipped [Ω] | R_sec, RSW1 = 0 [Ω] | Difference [Ω] | Share |
|---:|---:|---:|---:|---:|---:|
| 1.0 | 0.05 | 83.60 | 64.95 | 18.64 | 22.3% |
| 1.0 | 0.10 | 90.84 | 72.15 | 18.70 | 20.6% |

18.6 Ω ≈ 2 × 93.6 Ω·µm / 10 µm = 18.7 Ω, as expected for a symmetric S + D series
resistance. 83.60 Ω matches the archived per-finger secant values (83.70–83.81 Ω
in `docs/dev5_evidence/finger_table.md`), so the isolated device reproduces the
coupled run.

### 3b. PSP against IHP silicon measurements (single devices, not layout extraction)

Measured data: IHP-Open-PDK `libs.doc/meas/MOS/SG13_nmosXm1Y3/`, 300 K, files
`SG13_nmos~W10u0_L0u13_S540_2~dc_idvd~300K.mdm` (SHA-256 `1e48f432…`) and
`SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm` (SHA-256 `c7d864e9…`). Instance
geometry (W, L, AS, AD, PS, PD) is taken from each MDM header.

| Device | V_GS [V] | V_DS [V] | Measured R_sec [Ω] | PSP [Ω] | PSP − meas. [Ω] | Error | PSP with RSW1 = 0 [Ω] |
|---|---:|---:|---:|---:|---:|---:|---:|
| S540_2 W = 10 µm | 0.912 | 0.05 | 107.24 | 101.45 | −5.79 | −5.4% | 82.61 |
| S540_2 | 0.912 | 0.10 | 117.38 | 112.36 | −5.02 | −4.3% | 93.36 |
| S540_2 | 1.131 | 0.05 | 73.95 | 67.63 | −6.32 | −8.5% | 49.23 |
| S540_2 | 1.131 | 0.10 | 78.36 | 72.04 | −6.32 | −8.1% | 53.69 |
| S540_2 | 1.350 | 0.05 | 60.29 | 53.74 | −6.55 | −10.9% | 35.70 |
| S540_2 | 1.350 | 0.10 | 62.82 | 56.08 | −6.74 | −10.7% | 38.17 |
| S542_1 W = 5 µm | 0.918 | 0.05 | 213.42 | 214.24 | +0.82 | +0.4% | 176.63 |
| S542_1 | 0.918 | 0.10 | 233.90 | 237.98 | +4.08 | +1.7% | 199.99 |
| S542_1 | 1.134 | 0.05 | 146.81 | 141.26 | −5.55 | −3.8% | 104.52 |
| S542_1 | 1.134 | 0.10 | 156.04 | 150.79 | −5.25 | −3.4% | 114.12 |
| S542_1 | 1.350 | 0.05 | 119.07 | 111.35 | −7.72 | −6.5% | 75.32 |
| S542_1 | 1.350 | 0.10 | 124.44 | 116.40 | −8.04 | −6.5% | 80.58 |

Observations, not conclusions:

* At V_GS ≥ 1.13 V PSP is 5.3–8.0 Ω *below* the measurement for both widths.
  A width-independent offset fits resistance in series *outside* the channel,
  such as the test structure's pad/metal access, better than a width-scaled
  term like RSW1.
* The offset grows as V_GS rises and the channel resistance falls. Its relative
  weight, up to 10.9% at 1.35 V for W = 10 µm, will grow further for the wide,
  low-resistance devices a power switch uses.
* This is a comparison of the compact model with silicon for two single devices.
  It is **not** a validation of the layout extractor, and it says nothing about
  multifinger devices.

## 4. Double-counting analysis

| Candidate explicit term in a future extractor | Already in PSP as used? | Risk |
|---|---|---|
| Metal1 and above, Via1 and above | No | None: must be added (baseline does this) |
| Contact (Cont) cut resistance, 17 Ω target per cut | Possibly, partly in RSW1 | **High**: per-finger contact arrays are inside the test-structure reference plane during extraction |
| Silicided diffusion between contact and gate edge | Yes, lumped in RSW1 (RSH = 0) | **High** if added with RSW1 unchanged |
| LDD / extension under spacer | Yes, RSW1 | Must not be added |
| Lateral spreading in diffusion along W (long fingers) | Partly: RSW1 is a 1D lumped term, no W-direction distribution | Medium: a distributed model would need RSW1 removed or re-fitted |
| Gate resistance | Only with rfmode = 1 | Irrelevant for DC R_on |

**Consequence for the baseline.** Its choice (contacts and diffusion ideal, PSP
as shipped) is the only one of the three options that avoids double counting with
the shipped card. Its known error is the opposite one: any access resistance that
IHP's card does not contain (the offset in §3b) is missing.

## 5. What would settle it (input for the acceptance criteria)

1. Extract the test structures S540 and S542 themselves. They are in
   `IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_S565.gds`,
   cells `S540`/`S542`, with the MDM pad pins. Compute their metal + via (+ contact)
   access resistance with the PEX path and add it to PSP. If that closes the
   5–8 Ω gap at all six bias points, the boundary is defined by measurement, not
   by assumption.
2. Ask IHP, or find in their documentation, whether the DC MOS data were
   de-embedded and which contact/diffusion share RSW1 represents.
3. If a distributed access model is wanted later, fit RSW1 = 0 plus explicit
   access resistors to the same MDM data. Never stack the two.
