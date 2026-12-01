# Manual user-acceptance test, 0.5.0rc2 (about 25 minutes)

Run this yourself, without help, in your normal KLayout. Record PASS / FAIL and any remark in the last column.
- **Rule.** A step passes only if the stated result appears. Small differences in the last digit are acceptable.
- **Sign-off.** The stable 0.5.0 designation requires this test plus the Scientific Assessor's approval.

| # | Action | Expected result | PASS / FAIL, remark |
|---|---|---|---|
| U1 | In PowerShell, in the project folder: `python tools/runtime/verify_psp_runtime.py` | ends with AVAILABLE | |
| U2 | Start KLayout from the Start menu; open the **Tools** menu | entry *Power-transistor resistance extractor (passive R, MOSFET R_DS(on), fields, Metal3 optimisation)* | |
| U3 | `File > Open` `Examples/sa002_demo/drain_bus_probes.gds`; Tools > the entry above | dialog *Power-transistor resistance extractor 0.5.0rc2 - IHP SG13G2*, three tabs, fits on the screen; under the markers a **Layout check** says: `[!] A marker 9000/0: over Metal1, Metal2 - choose the conductor for probe A` (orange frame on A's conductor box) and `[OK] B marker 9001/0: on Metal1` | |
| U4 | Press **Check inputs** with both conductors on *auto* | `[!] INPUT: A marker 9000/0 lies over Metal1, Metal2: choose its conductor ...`; then set A's conductor to **Metal2 (10/0)** and B's to **Metal1 (8/0)**: the Layout check turns green, **Check inputs** gives `[OK] Inputs ready` | |
| U5 | Passive, conductors as in U4, mesh 0.1 µm, I_A 1 mA; **Extract** | green line `Passive resistance R = 8.171 Ω`; details: RESULT, TERMINALS (conforming), NUMERICAL CHECKS, MODEL, EM SCREENING sections | |
| U6 | With the dialog open, `File > Open` `Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds` | the dialog follows the new layout by itself: *Layout* line shows the new file, result line says the previous results were cleared; then **Extract** with the same settings: `R = 8.116 Ω` | |
| U7 | Field analysis: Sheet current \|K\|, Lock range, **Draw** | colour overlay on the layout, colour bar and range in mA/µm | |
| U8 | Draw a ruler across a Metal1 lead (both ends outside), **Cross-section along last ruler** | *complete cross-section*, current about 1 mA, consistent flux, an EM line | |
| U9 | Ruler ending inside the metal, **Cross-section along last ruler** | *partial cut*, line integral, *EM: not evaluated* | |
| U10 | **Open native 2.5D view** | 2.5D window with binned layers; close it | |
| U11 | **Region average** with an empty region box | a message explaining the expected input (no error dialog) | |
| U12 | Open `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`; Mode MOSFET; set both conductors back to *auto*; gate 9999/0, **Extract** | orange line `[!] INPUT: gate marker layer 9999/0 has no shapes ...`, nothing runs | |
| U13 | Gate 9002/0, body 9003/0, mesh 0.15, V_DS 0.1, V_GS 1.2, 27 °C, mos_tt; **Extract** | `R_DS(on) = 141.5 Ω ... I_D 706.5 µA`; LOSS SPLIT and NUMERICAL CHECKS shown | |
| U14 | Open `Examples/sa005_benchmarks/PS_NG50.gds`; Metal3 optimisation; **Validate layout** | `[OK] SUPPORTED: PS_NG50 ...`; capacity proof: 30 mA PROVEN (23.48 mA), 3.75 mA not decided | |
| U15 | Set budget 3, **Start optimisation**; after one new evaluation press **Cancel** | KLayout stays responsive; status `[!] cancelled by the user ...`; source GDS unchanged: True | |
| U16 | Open `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`; Metal3 optimisation; **Validate layout** | `[!] UNSUPPORTED_LAYOUT ...` with an explanation | |
| U17 | **Model scope / help** | list of what is modelled and not established | |
| U18 | Check that the original files are unchanged: `git status` in the project folder | no modified file under `Examples/` | |
| U19 | Open `docs/SA-008/DEMO_GUIDE.md` and rehearse the 7 parts once | completed in under 10 minutes | |

**Optional extended check.** A full optimisation of PS_NG50 with
`Examples/library/configs/optimiser_PS_NG50_stage1_R.json` takes about 15 minutes. Expected: 3.3415 -> 3.2794 Ω,
BUDGET_EXHAUSTED.

**If a step fails.**
- Note the exact message.
- Run **Export JSON...** and keep the file.
- See `docs/SA-008/USER_GUIDE.md`, section 7 (troubleshooting).
