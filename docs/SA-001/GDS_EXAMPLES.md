# SA-001 — GDS example audit

**Finding.** No example in `Examples/` qualifies as a scientific benchmark for a
power-transistor extractor. The only real device layout, `1.gds`, is electrically
open at Metal2, has 1,873 DRC markers, no body tie and no gate routing. The
constructed copy that conducts is a numerical fixture, not a reference device.
The best available candidate is IHP's own fabricated and measured test-structure
GDS, which is already in the PDK folder.

Method: geometry read with KLayout 0.30.12 Python (`klayout.db`); LVS/DRC status
taken from the archived runs (official IHP decks, commit `5e6d592`, executed with
KLayout 0.30.12 on this machine); connectivity of Metal2 with
`validation_benchmarks.audit_experimental_gds`. No GDS was modified.

## Summary

| File | Technology | Content | Devices (LVS) | Connectivity | DRC | Benchmark suitability |
|---|---|---|---|---|---|---|
| `Examples/1.gds` | IHP SG13G2 | 10.36 × 5.50 µm, 3 cells | 10 × `sg13_lv_nmos`, W = 10 µm, L = 0.13 µm each (100 µm total), alternating D/S | **OPEN**: one Metal2 plane has 34 Via1 to the fingers, the second Metal2 plane has none. No Gate or Body metal; no pSD body tie | 1,873 markers | **No.** Usable only as a regression fixture for OPEN detection and LVS binding |
| `Examples/constructed_dev5/constructed_five_source_vias.gds` | IHP SG13G2 | `1.gds` + 5 Via1 + 5 Metal1 pads (constructed) | Same 10 devices | Conducts (both Metal2 planes connected) | 1,933 markers | **No** (restricted: not a fabrication-ready reference). Regression fixture for the coupled MOS–PEX path only |
| `Examples/inverter.gds` | GF180MCU (layers 21–34, PCells `nfet_03v3`, `pfet_03v3`) | Inverter 4.29 × 4.15 µm, labels IN/OUT/VDD/VSS; **probe squares on 1000/0 and 1001/0** | Not run: no GF180 LVS deck pinned | Both probes overlap the **same** merged Metal1 island (the VDD net). The probe-to-probe path is metal only | Not run: no GF180 DRC deck pinned | **No** as a device benchmark. Usable as the first probe-layer fixture: a single-net Metal1 resistance |
| `Examples/constructed_dev3/single_nmos_lvs_benchmark.gds` | IHP SG13G2 | One constructed NMOS, 3.10 × 1.80 µm | 1 × `sg13_lv_nmos`, W = 0.6 µm, L = 0.13 µm | G/D/S/B recognized | Not run in archive | Regression fixture for single-device LVS binding |
| `Examples/constructed_dev3/rectangle_/trapezoid_/triangle_constructed.gds` | Generic layer 1/0 | 10 × 6 µm single sheets | None | — | n/a | **Yes, for numerics only**: analytic/FVM sheet-resistance benchmarks |
| `Examples/constructed_dev3/source_no_vias.gds`, `source_three_vias.gds`, `metal_bypass.gds` | IHP layer numbers 8/10/19 | 12 × 2 µm metal-only | None | OPEN / via / bypass cases | n/a | Numerics and topology classification only |
| `IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_S565.gds` (not in `Examples/`) | IHP SG13G2 | 7110 × 1295 µm, 329 cells; full BEOL to TopMetal2 and pads | Test structures S540–S565, incl. `S540` (W = 10 µm, L = 0.13 µm) and `S542` (W = 5 µm) | Fabricated and probed | Fabricated by IHP; not re-run here | **Best available**: real layout with *measured* I–V (`libs.doc/meas/MOS/*.mdm`). Single devices, so it validates access-resistance extraction, not multifinger buses |

SHA-256 of each file (first 16 hex digits): `1.gds` a197f9c56a6cebf8;
`constructed_five_source_vias.gds` 1ad0af718899dff5; `inverter.gds`
912ff0dce0b480f4; `single_nmos_lvs_benchmark.gds` 15c5d2ff21971470;
`S540_S565.gds` 40192ffa801feaba.

## `1.gds` in detail

* Layers present: Activ 1/0 (1 shape), GatPoly 5/0 (10), Cont 6/0 (319),
  Metal1 8/0 (45), Metal2 10/0 (36), Via1 19/0 (34). No implant or well layers,
  no TopMetal.
* LVS device parameters (`Examples/constructed_dev5/original_lvs/recognition.json`):
  W = 10 µm, L = 0.13 µm per finger; AS/AD = 1.9 µm² for inner bands, 3.4 µm² for
  the outer band; PS/PD = 10.38/20.68 µm. Eleven diffusion bands with 319 contacts
  are shared between neighbouring fingers.
* DRC by rule (archived `.lyrdb`): 1,779 off-grid markers (5 nm grid: Cont 1,276,
  Metal1 316, Via1 136, GatPoly 40, Metal2 7, Activ 4). The remaining 94 are real
  geometric violations: M1.b Metal1 space 56, V1.b Via1 space 28, M2.a/M2.b/M2.e
  Metal2 width/space 5, Metal2 acute/45° angles 4, LU.b missing body tie 1.
* Electrical: the external result stays OPEN. Neither the original nor the
  constructed copy may be used as a reference R_on device.

## `inverter.gds` and the probe-layer idea

The two probe squares are on layers **1000/0 and 1001/0**, not 9000/9001.

| Probe | Box [µm] | Touches |
|---|---|---|
| 1000/0 | (4.48, 0.27) – (4.96, 0.76) | Metal1 strap (3.90–4.85, 0.34–0.67), part of the VDD island |
| 1001/0 | (1.27, 0.34) – (1.74, 0.83) | Left edge of the VDD Metal1 rail (1.60–4.20, −0.25–1.25), 0.14 µm overlap |

Both touch one merged Metal1 polygon, the one labelled VDD. The resistance between
the probes is therefore a single-layer Metal1 problem; no transistor lies on the
path. *Correction to the earlier status review (2026-11-27), which said the path
crosses the PMOS channel.*

## What a scientific benchmark set needs (proposal)

1. **Analytic sheets** (exists): rectangle with full-width contacts (exact),
   plus FVM cross-checks for trapezoid and triangle.
2. **Measured single devices with their real access wiring**: cells S540 and S542
   from `S540_S565.gds` against their MDM files (see PSP audit §5).
3. **A DRC-clean multifinger device in SG13G2**, generated with the PDK's own
   `sg13_lv_nmos` PCell (ng > 1) and a declared bus layout, run through the
   official DRC and LVS decks. It is numerical only until a measured multifinger
   device is available.
4. **Probe-layer fixtures**: `inverter.gds` (single-net metal), plus one where the
   probes sit on two different nets joined through a device.
