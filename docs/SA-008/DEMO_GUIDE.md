# Demonstration guide (5–10 minutes)

**Purpose.** An academic demonstration of what the extractor computes and of what it does not claim.

**Rehearsal.** Every step was rehearsed in the real KLayout GUI. Evidence: `docs/SA-008/evidence/test_f_gui_*.json`. Raw
screenshots: `docs/SA-008/screenshots/raw/`.

**Live vs frozen data.**
- *Live* steps run in seconds; the slowest is the MOSFET at about 5 s.
- *Frozen* data are SA-006 results with the SA-007 errata, shown from saved files and clearly labelled. No long solve runs
  during the presentation.

**Before the audience arrives.**
- **Runtime check.** Run `python tools/runtime/verify_psp_runtime.py`; it must report AVAILABLE.
- **KLayout set-up.**
  - Start KLayout and load `third_party/ihp_sg13g2_pycell/libs.tech/klayout/tech/sg13g2.lyp`.
  - Copy the three example layouts to a scratch folder; never demo on the originals.
- **Fallback.** The static slides are the screenshots listed at the end, with the numbers below. They are the same verified
  data.

## Sequence

| # | Time | Do | Show / expected | Say |
|---|---|---|---|---|
| 1 | 1 min | Open copy of `drain_bus_probes.gds`; Tools > Power-transistor resistance extractor; passive, A 9000/0 Metal2, B 9001/0 Metal1, h 0.1 µm, I_A 1 mA; **Extract** | `Passive resistance R = 8.171 Ω`; footprints conforming; KCL ~1e-12 (live) | full 2-D voltage solve of the metal sheets with lumped vias; not shortest-path; R from SG13G2 Rev. 1.2 sheet values |
| 2 | 1 min | On the copy widen Metal2 by 0.1 µm per side, save as new name, **Extract** | `R = 8.116 Ω` (-0.67 %); source SHA-256 unchanged (live) | wider bus -> lower sheet resistance per length; the tool never edits the source |
| 3 | 1.5 min | Field analysis: Sheet current \|K\|, Lock range, Draw; ruler across the Metal1 lead (both ends outside) -> Cross-section; then a ruler ending mid-metal | complete cut: `+1.000 mA [consistent (KCL) flux]`, EM FAIL utilisation 2.78 at the arbitrary 1 mA demo current; partial: `+500.0 µA [line integral]`, no EM check (live) | estimator and scope are always stated; a partial ruler is never an EM check (SA-007 finding F-C1 corrected) |
| 4 | 0.5 min | Open native 2.5D view | binned layers, physical scale | display of 2-D sheet fields, not a 3-D solution |
| 5 | 1.5 min | Open `NMOS_NG1_W5_L013.gds`; MOSFET, gate marker 9999/0, **Extract**; correct to 9002/0, **Extract** | `[!] INPUT: gate marker layer 9999/0 has no shapes ...`, then `R_DS(on) = 141.5 Ω at V_DS 100.0 mV, V_GS 1.2 V, I_D 706.5 µA`; loss split; KCL 2e-9 (live) | static V_DS/I_D at the bias, not differential; PSP unmodified; contact/diffusion plane unresolved |
| 6 | 0.5 min | In the step-1 result, point at *Terminal footprints: conforming (worst shape mismatch 0 %, limit 0.5 %)* | every terminal patch is compared with the drawn footprint before the solve | a terminal the mesh cannot represent is refused (FOOTPRINT_MISMATCH / FOOTPRINT_TOPOLOGY) instead of returning a wrong number; the root cause of SA-007 F-C2 is fixed, the gate stays as a safety net (refusal path covered by `tests/test_sa008_footprint.py`) |
| 7 | 1.5 min | Open copy of `PS_NG50.gds`; Metal3 optimisation, **Validate layout** | proof text: 30 mA *EM infeasibility PROVEN* (stage 1 capacity 23.48 mA), 3.75 mA *not decided by the bound* (live, geometry only) | KCL on the drain side with a prescribed current; no leakage assumption (SA-007 E1) |
| 8 | 1 min | Show the finished saved run `validation/sa008/demo_ng50` (or start it and cancel) | uniform 3.3415 Ω -> 3.2794 Ω in 8 evaluations, *local improvement within the budget*; export with provenance sidecar (precomputed, 15 min) | local search in a fixed family at equal Metal3 area; not a global optimum; EM fails at 30 mA as proven |
| 9 | 1.5 min | Showcase (frozen SA-006): `Examples/sa006_results/PS_NG200_*`, `docs/SA-007/figures/fig1_R_vs_taper.png`, `fig2_em_15mA_scenarios.png` | NG200 Elow2: -5.35 % vs uniform, -0.464 % vs manual taper at 120 mA (h 0.075 µm; 439x the empirical numerical budget); at 15 mA EM utilisation 0.769 (taper 0.969, uniform 1.078 FAIL); NG50: automated 0.051 % WORSE than manual; NG1000 transfer -14.6 % at 600 mA (coarse h 0.15, unrefined), EM INFEASIBLE_PROVEN | comparisons within one model and one family; physical-model uncertainty not included; the negative NG50 result is reported |
| 10 | 0.5 min | Model scope / help | the limitation list | silicon validation not established; EM is screening at 105 °C / 11 y; not sign-off; no fabrication-ready layout |

**Verified numbers.** Every frozen number above was checked by `tools/sa008/showcase.py`
(`docs/SA-008/evidence/test_g_showcase_numbers.json`). Every live number comes from the release revision (Test F/E
evidence).

## Screenshots (raw, unedited grabs from the real KLayout GUI)

| File | Content |
|---|---|
| `00_fresh_launch_dialog.png` | dialog opened from the Tools menu in a fresh KLayout with an empty configuration |
| `01_passive_extraction.png` | passive extraction, result line, layout |
| `02_passive_modified_copy.png` | modified copy re-extracted |
| `03_mosfet_invalid_gate_marker.png` | input check message |
| `04_mosfet_result.png` | MOSFET result with loss split and conservation |
| `05_field_K_locked_with_rulers.png` | \|K\| with locked range, complete and partial ruler results |
| `06_native_2p5d.png` | native 2.5D view |
| `07_footprint_conformity.png` | footprint conformity line of a two-piece terminal (1 nm gap), conforming |
| `08_optimiser_validated_with_proof.png` | supported layout with capacity proof |
| `09_optimiser_finished.png` | finished run: counts, best R / feasible / violation |
| `10_compare_baseline_locked.png` | baseline vs optimised at the same current and locked range |
| `11_optimiser_cancelled.png` | cancelled run, incumbent kept |
| `12_optimiser_unsupported.png` | unsupported layout refused |

For longer sessions, the exercises in `Examples/README.md` (section *Exercises*) extend steps 1–8.
