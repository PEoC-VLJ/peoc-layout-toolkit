# Manual user-acceptance test, 0.5.0rc3 (about 20 minutes)

Run this yourself, in your normal KLayout, **without closing the extractor between steps**. Record PASS / FAIL and any
remark in the last column.
- **Rule.** A step passes only if the stated result appears. Small differences in the last digit are acceptable.
- **Sign-off.** The stable 0.5.0 designation requires this test plus the Scientific Assessor's approval.
- **Files.** Open copies if you intend to edit; the tool itself never writes to an opened layout.

| # | Action | Expected result | PASS / FAIL, remark |
|---|---|---|---|
| A1 | Start KLayout from the Start menu. `File > Open` `Examples/sa002_demo/drain_bus_probes.gds`. Tools > **Power-transistor resistance extractor (...)** | Dialog *Power-transistor resistance extractor 0.5.0rc3* opens (no import error). Task box: *Recognised example: Passive drain-bus example ...* with verified settings and *Expected: R = 8.171 Ohm*; a profile note says what the selected technology supports | |
| A2 | Look at the Layout check (do not load the settings yet) | `[!] A marker 9000/0: lies over Metal1 (red outline), Metal2 (blue outline) ...`; orange frame on A's conductor box; red and blue outlines in the layout | |
| A3 | Press **Load verified settings**, then **Extract** | Layout check turns green (A on Metal2, B on Metal1); headline `Passive resistance R = 8.171 Ω` | |
| A4 | **Field analysis** tab, **Draw** (defaults) | Quantity *Sheet current \|K\| [mA/µm]* on **Metal1 (96 % of the Joule power)**; other layers hidden; colour bar with numbers 0 … 6.46; white arrows along the probe-B finger pointing in the current direction; legend lists range, operating point (V_AB = 8.171 mV, I_A = 1.000 mA), counts and arrow scale | |
| A5 | Zoom onto the finger and press **Draw** again | arrows re-sampled for the zoom; arrows only inside the metal, none on the hatched probe patches | |
| A6 | Layer box: **Metal2**, Draw; then **Clear (restore layout)** | Metal2 map (low, smooth current); after Clear the original layer display is back | |
| A7 | **Export image with legend...** to a file of your choice | a PNG with the map, colour bar and legend | |
| A8 | With the dialog open, `File > Open` `Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds` | the dialog follows by itself: new layout line, *previous results were cleared*, example recognised (expected 8.116 Ω). **Load verified settings**, **Extract**: `R = 8.116 Ω` | |
| A9 | Draw any box on Metal2 (10/0) in the layout (Edit > Box) | within about a second: `[!] The layout changed after the extraction ...`, results and overlay cleared | |
| A10 | Open `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`; **Load verified settings**; **Extract** | `R_DS(on) = 141.5 Ω ... I_D 706.5 µA` | |
| A11 | Field analysis, **Draw**, then **Open native 2.5D view** | Metal2 \|K\| map (76 % of the Joule power) with arrows along both leads, in the conventional current direction; 2.5D window with binned layers in mA/µm. The Layout line still names the NMOS file (*an analysis view is shown; the source layout is unchanged*) | |
| A12 | Open `Examples/sa005_benchmarks/PS_NG50.gds`; Metal3 optimisation; **Validate layout** | `[OK] SUPPORTED: PS_NG50 ...`; capacity proof 30 mA PROVEN (23.48 mA) | |
| A13 | Close every layout (File > Close, all tabs) | `No layout open: open a layout in KLayout (File > Open).`; no error; the dialog stays usable | |
| A14 | Reopen `drain_bus_probes.gds` | recognised again; nothing loaded until you press Load verified settings | |
| A15 | `git status` in the project folder | no modified file under `Examples/` | |

**Optional.**
- Metal3 optimisation of PS_NG50 with budget 8 (about 15 min), then **Compare baseline / optimised**: 3.3415 → 3.2794 Ω,
  the same locked colour range on both layouts.
- Cancel test: budget 3, **Start optimisation**, **Cancel** after one evaluation: KLayout stays responsive, status
  `[!] cancelled by the user ...`.

**If a step fails.**
- Note the exact message.
- Run **Export JSON...** and keep the file.
- See `docs/SA-008/USER_GUIDE.md`, section 7 (troubleshooting).
