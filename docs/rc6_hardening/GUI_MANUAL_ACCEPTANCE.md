# rc6 GUI hardening: manual GUI acceptance procedure (three project members)

Status: **PENDING.** Scripted sessions (docs/rc6_hardening/gui_session/, docs/rc6_hardening/lifecycle_checks/) and the
automated regression (docs/rc6_hardening/release_regression/) are not manual GUI acceptance and are reported separately
(docs/rc6_hardening/RELEASE_VERIFICATION.md). Each of the three
project members runs this procedure independently, on their own Windows machine, with the mouse and keyboard, and fills in
one copy of the record table at the end. About 25 minutes.

## Preparation

1. Use KLayout 0.30.12 and a checkout of `rc6-config-hardening` at the commit under review (`git log -1` shows the hash;
   write it into the record).
2. Install or update the plug-in as described in docs/rc6_hardening/RELEASE_VERIFICATION.md, section "Team installation
   and update".
3. Optional: to keep your own window settings untouched, start KLayout once with a separate home:
   `set KLAYOUT_HOME=%TEMP%\peoc_manual_home` then `klayout_app.exe -e`. Otherwise the extractor stores one entry,
   `peoc-extractor-window`, in your KLayout configuration (that is the new feature).
4. Copy `Examples/sa002_demo/drain_bus_probes.gds` to a scratch folder and open the **copy** (File > Open).
5. Note the layer list in the Layers panel (take a screenshot): this is the reference for "layers restored".

## Steps

Record OK / NOT OK and a comment for each step.

| # | Action | Expected |
|---|--------|----------|
| M1 | Tools > Power-transistor resistance extractor. | Window opens next to the layout; title bar has minimise, maximise and close; there is **no "?"** button. |
| M2 | Click "Load verified settings" (or set: IHP SG13G2 Rev 1.2, A 9000/0 Metal2, B 9001/0 Metal1, mesh 0.1 µm, I_A 10 mA). Press Extract and wait. | Headline shows the passive resistance, about 8.171 Ω. The Field analysis map is drawn and the layout fill is hidden (analysis view). |
| M3 | Press the bottom **Clear overlay**. | Map gone; Layers panel identical to the reference screenshot; the result text stays. |
| M4 | Field analysis tab: press **Draw**, then **Clear (restore layout)**. | Map drawn, then removed; layers identical to the reference. |
| M5 | Press **Draw**, then the bottom **Close** button. | Window closes without an error message; map gone; layers identical to the reference. |
| M6 | Tools > extractor again. | Same window with your settings and the result; Details say the result was verified; **no map is drawn automatically**. Press Draw: map appears. |
| M7 | With the map drawn, close the window with the title-bar **X**. Reopen from Tools. | As M5 and M6. |
| M8 | With the window open, press **Esc** (click into the window first). | The window stays open; nothing changes. |
| M9 | Press **Model scope / help**. Then click into the extractor and change the mesh value. Press Model scope / help again. Press Esc in the Help window. | Help opens as a separate window; the extractor stays usable while Help is open; a second click does not open a second Help window; Esc closes Help only. Restore the mesh to 0.1. |
| M10 | With the map drawn: title-bar **minimise**, then restore from the taskbar. | Map, layers, settings and result unchanged. |
| M11 | Title-bar **maximise**, then restore (double-click the title bar). | Map, layers, settings and result unchanged. |
| M12 | Move and resize the window, close it, exit KLayout (File > Exit), start KLayout again, open the copy, Tools > extractor. | Window opens at the last position and size. Repeat with the window maximised before exit: it opens maximised. |
| M13 | Optional (only with a second monitor): move the window to the second monitor, exit KLayout, disconnect the monitor, start KLayout. | Window opens on the remaining screen (default position), fully reachable. |
| M14 | Press Extract; while it runs, close the extractor window; wait until the run has finished (about the same time as M2); reopen from Tools. | During the closed period no map appears and the layers stay unchanged; after reopening, the result is shown and verified, no map until Draw. |
| M15 | With a result, close the window; in the layout, move or delete one shape of Metal2 in the copy; reopen from Tools. | The result is refused as stale and cleared ("Reuse after reopening refused ..."); no map. Undo the edit. |
| M16 | Exit KLayout while an extraction is running (start Extract, then File > Exit). Open Task Manager. | KLayout exits; no `klayout_app.exe` worker remains after a few seconds. |
| M17 | Finally: open the original `Examples/sa002_demo/drain_bus_probes.gds` hash (`certutil -hashfile <file> SHA256`). | Unchanged: `git status` shows no change of the example. |
| M18 | Only with two monitors: move the open extractor window (map drawn) from one monitor to the other and back; if the monitors use different Windows display scaling, note both values. Then press Draw, Clear overlay, and close/reopen. | Window stays usable and fully reachable on both monitors; map, layers, settings and result unchanged; no error. A size change when crossing monitors with different scaling is recorded as an observation (not yet established as platform behaviour). |
| M19 | MOSFET (only where `python tools/runtime/verify_psp_runtime.py` ends with AVAILABLE; otherwise record "NOT RUN: PSP runtime unavailable" and the check's last line). Copy `Examples/sa003_nmos/NMOS_NG1_W5_L013.gds` to the scratch folder, open and save the copy. Extraction mode *MOSFET*: drain 9000/0, source 9001/0, gate 9002/0, body 9003/0, mos_tt, 27 °C, width segments *contacts*, mesh 0.15 µm, V_DS 0.1 V, V_GS 1.2 V. Press Extract. | `R_DS(on) = 141.5 Ω at V_DS 100.0 mV, V_GS 1.2 V, I_D 706.5 µA` (simulation reference, not a silicon value). No crash. |
| M20 | After M19: Draw, then Clear overlay; Draw, then Close; reopen. | As M3, M5 and M6 for the MOSFET result: layers restored, no map drawn automatically after reopening. |
| M21 | Throughout M1–M20 | No crash, no stale result shown as current, no change to a view other than the extractor's own overlay and analysis view. Record any such event, with a screenshot and the Details text, even if the step passed otherwise. |

## Record (one per member; manual results only, separate from scripted results)

Header:

| Field | Value |
|-------|-------|
| Member | |
| Date | |
| Commit (`git log -1 --format=%H` of rc6-config-hardening) | |
| Windows version / display scaling / number of monitors (scaling per monitor) | |
| KLayout version | |
| PSP runtime check (last line of `verify_psp_runtime.py`) | |
| Overall: ACCEPTED / NOT ACCEPTED | |

Per step (OK / NOT OK / NOT RUN; give the reason for NOT RUN, e.g. "no second monitor", "PSP runtime unavailable"):

| Step | Result | Observed behaviour / comment |
|------|--------|------------------------------|
| M1 | | |
| M2 (passive R value) | | |
| M3 | | |
| M4 | | |
| M5 | | |
| M6 | | |
| M7 | | |
| M8 | | |
| M9 | | |
| M10 | | |
| M11 | | |
| M12 | | |
| M13 | | |
| M14 | | |
| M15 | | |
| M16 | | |
| M17 | | |
| M18 (multi-monitor) | | |
| M19 (MOSFET R_DS(on) value) | | |
| M20 | | |
| M21 (crash / stale result / unexpected view change) | | |

A NOT OK step is reported to the Scientific Assessor with a screenshot and the text of the Details panel. Any member's
NOT ACCEPTED blocks the GUI part of the release gate. A NOT RUN step is not a pass; unavailable capabilities (second
monitor, PSP runtime) are recorded as such.
