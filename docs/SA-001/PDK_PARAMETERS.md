# SA-001 — SG13G2 technology parameter inventory

**Finding.** None of the project's SG13G2 material values can be traced to the
official process specification, and several differ from it by more than its
min–max window. Via1–4 resistance is 3.5 Ω in the profile but 9 Ω (target) in
the specification, and the metal thicknesses are 30–73% too thin. The archived
multifinger results used these values. Nothing has been changed in the profiles;
this file only records the comparison.

## Reference (pinned)

| Item | Value |
|---|---|
| Document | *SG13G2 Process Specification*, Rev. 1.2 (2023-12-20), IHP, Apache-2.0 |
| Location in PDK | `ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf` |
| PDK revision | IHP-Open-PDK commit `5e6d592e4002946a4616f798c357f0f3c06cf3b6` (zip comment of `IHP-Open-PDK-main/IHP-Open-PDK-main.zip`; the same commit pinned in `third_party/ihp_sg13g2/manifest.json`) |
| SHA-256 of the PDF | `974d505886ee62932a50c52c22fbc290db4a70d8a7ce129c0ca8d7934aee160e` |
| SHA-256 of the PDK zip | `c6a452d434e8de71593eded206df48058831260598ac4fa5a7e1a385984d8da5` |
| Upstream URL | https://github.com/IHP-GmbH/IHP-Open-PDK/blob/5e6d592e4002946a4616f798c357f0f3c06cf3b6/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf |
| Sections used | §2.13 resistances and TCs (p. 14–15), §2.14 contact/via resistance (p. 15), §2.15 max current density (p. 16), §2.16 thickness (p. 17), Attachment A (p. 22–24) |

Measurement conditions (Attachment A): sheet resistance from single-stripe and
multi-stripe structures at 0.5 V (A.i); TCs fitted over −40…125 °C with
T₀ = 300 K (A.af); contact/via values from contact chains at 1 V; current-density
limits from EM qualification for < 0.01% failures after 11 years at 105 °C (A.v).

## Profiles inventoried

| File | SHA-256 (first 16) | Material values? |
|---|---|---|
| `klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json` | `530d74fa4863ac65` | Yes, full set. **Used by the PEX and multifinger runs** |
| `klayout_power_switch_extractor/profiles/data/ihp_sg13g2_educational_profile.json` | `fc54b889c373277b` | Subset (resistivity, thickness, TCR, contact) |
| `peoc_profiles/ihp_sg13g2_reference_v0204.json` | `cc27bd0ce21a1e9a` | Layer z-stack only |
| `peoc_profiles/ihp_sg13g2_educational_profile.json` | `42c03ff3e4a32269` | Layer z-stack only |

All four state: "All Z coordinates and thickness values in this starter profile
are illustrative only; confirm against original PDK documents."

## Comparison

Status: **OK** = inside the spec min–max window; **OUT** = outside it;
**NO REF** = the spec gives no such parameter; **ABSENT** = the spec gives it but
the profile does not. Deviation is relative to the spec target.

### Sheet resistance (profile `sheet_resistances_ohm_per_sq`, spec §2.13)

| Layer | Profile [Ω/□] | Spec name | Spec min / target / max [mΩ/□] | Deviation | Status |
|---|---:|---|---|---:|---|
| Metal1 | 0.100 | RSMET1 | 85 / 110 / 135 | −9% | OK |
| Metal2 | 0.090 | RSMET2 | 73 / 88 / 103 | +2% | OK |
| Metal3 | 0.090 | RSMET3 | 73 / 88 / 103 | +2% | OK |
| Metal4 | 0.090 | RSMET4 | 73 / 88 / 103 | +2% | OK |
| Metal5 | 0.090 | RSMET5 | 73 / 88 / 103 | +2% | OK |
| TopMetal1 | 0.015 | RSTM1 | 15 / 18 / 21 | −17% | OK (at min) |
| TopMetal2 | 0.010 | RSTM2 | 7.5 / 11 / 14.5 | −9% | OK |
| poly | 7.0 | RSNRSIL (salicided n+ GatPoly, §2.7) | 6.2 / 7.0 / 7.8 Ω/□ | 0% | OK, if salicided poly is meant |
| active | 10.0 | — | Spec gives only *unsalicided* nSD 55/67/79 and pSD 69/79/89 Ω/□ | — | **NO REF** (salicided Activ not specified) |

Line-width deltas (DWMET1 −24 nm, DWMET2–5 −16 nm, DWTM1 −100 nm, DWTM2 −140 nm
target) are **ABSENT**. They matter for narrow fingers: a 0.16 µm Metal1 line
loses 15% of its width at target.

### Contact and via resistance (profile `via_resistances_ohm`, spec §2.14)

| Cut | Profile [Ω/cut] | Spec name | Spec min / target / max [Ω/cut] | Deviation | Status |
|---|---:|---|---|---:|---|
| Cont (Metal1–silicide on nSD) | 10.0 | RCM1NSD | 8 / 17 / 22 | −41% | OK (window), far below target |
| Via1 | 3.5 | RVIA1 | 5 / 9 / 20 | −61% | **OUT** |
| Via2 | 3.5 | RVIA2 | 5 / 9 / 20 | −61% | **OUT** |
| Via3 | 3.5 | RVIA3 | 5 / 9 / 20 | −61% | **OUT** |
| Via4 | 3.5 | RVIA4 | 5 / 9 / 20 | −61% | **OUT** |
| TopVia1 | 1.5 | RTV1 | 1 / 2.2 / 4 | −32% | OK |
| TopVia2 | 1.0 | RTV2 | 0.5 / 1.1 / 2.2 | −9% | OK |

`contact_resistance_ohm` = 10.0 (both profiles) is the same Cont value; it is used
only by the older educational pipeline, not by the PEX path (contacts are ideal
there).

### Thickness and resistivity (spec §2.16)

| Quantity | Profile | Spec target | Status |
|---|---|---|---|
| `metal_thickness_um` (cited as "Metal1 0.30 µm nominal") | 0.30 µm | TMET1 = 0.42 µm | **OUT** (−29%); the cited source does not say 0.30 |
| Metal1 height in layer table | 0.30 µm | 0.42 µm | **OUT** |
| Metal2–5 height in layer table | 0.30 µm | 0.49 µm | **OUT** (−39%) |
| TopMetal1 height | 0.80 µm | 2.0 µm | **OUT** (−60%) |
| TopMetal2 height | 0.80 µm | 3.0 µm | **OUT** (−73%) |
| Cont height (Activ→Metal1) | 0.38 µm | TILD0 = 0.64 µm | **OUT** |
| Via1–4 height | 0.35 µm | TILD1–4 = 0.54 µm | **OUT** |
| TopVia1 height | 0.50 µm | TILDTM1 = 0.85 µm | **OUT** |
| TopVia2 height | 0.50 µm | TILTM2 = 2.8 µm | **OUT** |
| `metal_resistivity_ohm_m` | 3.0e-8 | Not given. Implied ρ = R_s·t: M1 4.6e-8, M2 4.3e-8, TM1 3.6e-8, TM2 3.3e-8 Ω·m | **NO REF** (derived only) |

Layer heights feed only the 2.5D/3D viewer; sheet resistance (not thickness)
feeds the PEX solve.

### Temperature coefficients (spec §2.13, A.af)

| Quantity | Profile | Spec | Status |
|---|---|---|---|
| `alpha_metal` (one value for all metals) | 3900 ppm/K | TC1RSMET1 3400; TC1RSMET2–5 3500; TC1RSTM1 3700; TC1RSTM2 3800 ppm/K (T₀ = 300 K) | **OUT** (single value 3–15% high) |
| Via/contact TCs | — | not given | NO REF |

### Current-density limits (profile `em_limits_ma_per_um`, `j_max_ma_per_um`; spec §2.15, 105 °C, 11 y)

| Layer | Profile | Spec | Status |
|---|---:|---|---|
| Metal1 | 1.5 mA/µm | JMAXM1 = 1 mA/µm (w > 0.36 µm); IMAXM1 = 0.36 mA (w = 0.16–0.36 µm) | **OUT** (non-conservative, +50%) |
| Metal2–5 | 1.5 mA/µm | JMAXM2–5 = 2 mA/µm (w > 0.3 µm); 0.6 mA (w = 0.2–0.3 µm) | OUT (conservative) |
| TopMetal1 | 6 mA/µm | JMAXM6 = 15 mA/µm | OUT (conservative) |
| TopMetal2 | 10 mA/µm | JMAXM7 = 16 mA/µm | OUT (conservative) |
| `j_max_ma_per_um` (generic) | 1.5 | — | not a spec quantity |
| Cont, Via1–4, TopVia1–2 | — | 0.3, 0.4, 0.4, 0.4, 0.4, 1.4, 10 mA per cut | **ABSENT** |

## Effect on archived results

The archived multifinger runs (`docs/dev5_evidence`) used Via1 = 3.5 Ω. In the
representative run (h = 0.2 µm, bottom pad), 39 Via1 cuts dissipate 23.3 µW of the
28.6 µW interconnect loss. At the spec target of 9 Ω the via conductance drops by
a factor 2.6, so those archived interconnect numbers are not representative of
SG13G2. The effect has not been re-simulated in SA-001, which is restricted to
reproducing the baseline as it is.

## Recommended profile rules for the next milestone

1. One machine-readable SG13G2 table, each value carrying spec name, section,
   page, min/target/max and the PDF hash above.
2. Use target values as nominal, min/max as the corner envelope.
3. Apply DW (line-width delta) and TC1 per layer; state the temperature.
4. Use per-layer EM limits with their width condition, plus per-cut limits.
5. Do not use any material value that the spec does not give (salicided Activ
   sheet, contact TCs) until another pinned source is identified.
