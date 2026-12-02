# Manual user-acceptance test, 0.5.0rc5 (about 25 minutes)

Run this yourself, in your normal KLayout, in **one session**: never close the extractor or KLayout between steps (if you
close the dialog, **Tools** brings the same one back with your settings). Record PASS / FAIL and any remark in the last column.
- **Rule.** A step passes only if the stated result appears. Small differences in the last digit are acceptable.
- **Sign-off.** The stable 0.5.0 designation requires this test plus the Scientific Assessor's approval.
- **Copies.** Before the test, copy the four example files (`drain_bus_probes.gds`, `drain_bus_probes_metal2_plus_0p1um.gds`,
  `NMOS_NG1_W5_L013.gds`, `PS_NG50.gds`) into a folder of your own and open the copies. The tool never writes a layout, but
  step A10 edits one in KLayout.

| # | Action | Expected result | PASS / FAIL, remark |
|---|---|---|---|
| A1 | Start KLayout. `File > Open` your copy of `drain_bus_probes.gds`. **Tools > Power-transistor resistance extractor (...)** | Dialog *... 0.5.0rc5* on the right, about 40 % of the screen wide; the layout stays usable beside it. Task box: *Recognised example: Passive drain-bus example ...* with *Expected: R = 8.171 Ohm*. A line *Operating point: ...* sits under the result line | |
| A2 | Look at **Layout check** (under the markers) | `[!] A marker 9000/0: lies over Metal1 (red outline), Metal2 (blue outline) ...`; red and blue outlines in the layout; A's conductor box framed orange | |
| A3 | **Load verified settings**, then **Extract** | Layout check green. The result line shows *Running the passive extraction in the background (… s): …* and KLayout stays usable (you can zoom); then `Passive resistance R = 8.171 Ω`. Operating point: *passive, physical current I_A = 1 mA ... (the result shown uses these settings)* | |
| A4 | Press **Load verified settings** again | `[OK] The verified settings ... are already in use: the result below belongs to them.`; the result stays | |
| A5 | **Field analysis**, **Draw** (defaults), with the whole layout in view | *Sheet current \|K\|* on **Metal1 (96 % of the Joule power)**, other metals hidden (outlines only), numeric colour bar 0 … 6.46 mA/µm; white arrows along the one current-carrying Metal1 finger, also at this full-layout zoom | |
| A6 | Zoom into the finger with the mouse wheel (do **not** press Draw) | after about half a second the arrows are re-placed for the new zoom; the legend's arrow line gives the scale (*an arrow 0.85 × … µm long = … mA/µm*) | |
| A7 | Layer box **Metal2**, Draw; Layer **All layers**, Draw; back to **Metal1**, Draw; switch to the Extraction tab and back | each Draw shows the chosen layer; no stale overlay; the legend always names the layer shown | |
| A8 | **Clear (restore layout)** | overlay gone; the layout shows its normal layer colours and fill again | |
| A9 | **Export image with legend...** (right after Clear) and save | the field is drawn again and a PNG with map, arrows, colour bar, arrow scale and the full legend is written | |
| A10 | `File > Open` your copy of `drain_bus_probes_metal2_plus_0p1um.gds`. **Load verified settings**, **Extract** | the dialog followed the new layout (old results cleared); `R = 8.116 Ω`. Then in the **Layers** panel select `10/0`, choose **Box** in the toolbar (or `Edit > Mode > Box`) and draw a small box anywhere: within about a second `[!] The layout changed after the extraction ...` and the overlay is cleared. Then undo the edit (`Edit > Undo` or Ctrl+Z; do not save) and press **Extract** again | the result is valid again: `R = 8.116 Ω`, Operating point *(the result shown uses these settings)* | |
| A11 | Only after the new extraction of A10: **Field analysis**, **Draw**, then **Open native 2.5D view** | a 2.5D window opens; its list names each entry (*Metal1 \|K\| [a, b) mA/µm*, *ideal patch (terminal / via landing, no field)*, *Via1 lumped ...*). The main window shows your layout again (not the analysis layout). Close the 2.5D window | |
| A12 | Click the tab of the analysis layout (`field_analysis.gds`) in the main window, then press **Draw** | the main window switches back to your layout and draws there | |
| A13 | Open your copy of `NMOS_NG1_W5_L013.gds`; **Load verified settings**; **Extract** | background run; `R_DS(on) = 141.5 Ω ... I_D 706.5 µA`; the details show the LOSS SPLIT table (devices ≈ 96.9 %, vias, metals per layer, gate/body term, R_DS(on) = 100 %) | |
| A14 | Open your copy of `PS_NG50.gds` | Layout check: conductor choices that are not under the markers in this layout are set back to auto (`[i] ...`) | |
| A15 | **Load verified settings**, **Extract**; while it runs, pan and zoom the layout; then press **Cancel run** | KLayout stays responsive (no "Not Responding"); the result line shows the stage and the elapsed time; after Cancel: `[!] Extraction cancelled by the user ...` | |
| A16 | **Extract** again and wait (about 1 minute) | `R_DS(on) = 3.341 Ω ...` (PS_NG50 at V_DS 0.1 V). When the result arrives the window may pause for about 5 s while the field map is drawn (the result line says so) | |
| A17 | **Metal3 optimisation** tab, **Validate layout** (this checks the layout for the optimiser; it is not an extraction) | `[OK] SUPPORTED: PS_NG50 ...`; capacity proof 30 mA PROVEN (23.48 mA) | |
| A18 | Field analysis on any result: draw a ruler (Ruler tool) diagonally across an area, press **Region from last ruler** | region average for that rectangle (no coordinates typed). Typing `x0, y0, x1, y1` in the Region field and **Region average** is the advanced alternative | |
| A19 | Close all layouts (File > Close) | `No layout open: ...`; the dialog stays usable; reopening a layout is followed again | |
| A20 | `git status` in the project folder | no modified file under `Examples/` | |

**Optional.**
- Metal3 optimisation of PS_NG50 with budget 8 (about 15 min), then **Compare baseline / optimised** (about 3 min in the
  background; KLayout stays usable): 3.3415 → 3.2794 Ω;
  both layouts use the same locked colour range and the same arrow scale (the legend says *SHARED*).
- Your own layout: draw a Metal1 or Metal2 strap, put a box on 9000/0 at one end and on 9001/0 at the other end (each over one
  metal only), set I_A = 1 mA and **Extract**: the conductors are selected automatically and the tool needs no example settings.

**If a step fails.**
- Note the exact message and take a screenshot.
- Run **Export JSON...** and keep the file.
- See `docs/SA-008/USER_GUIDE.md`, section 7 (troubleshooting).
