# User guide addendum (SA-009): technology profiles and general passive layouts

Applies to the `sa009-multiprofile` branch. It adds to `docs/SA-008/USER_GUIDE.md`; everything there still applies.

## 1. Select an existing profile

**Technology** lists the profiles that can be used. Each entry names its value set and status:

| Entry | Status | What it supports |
|---|---|---|
| IHP SG13G2, target / min / max | verified (canonical) | passive R, sheet current K, volume current J, native 2.5D, EM screening, MOSFET R_DS(on) (`sg13_lv_nmos`), Metal3 optimisation (PS_NG family) |
| GF180MCU 1P6M, MetalTop 9 kÅ, MIM option B, nominal / max | verified (canonical, passive) | passive R, K, J. **Not available:** EM screening, native 2.5D (no elevations published), MOSFET, optimisation |
| your imported profiles | USER-DEFINED, unverified | whatever its data supports (see below) |

- Open **What this technology profile supports** to see the status, value set, digest and capabilities, with a reason
  for every unavailable feature.
- Missing features are refused, never guessed. EM shows `NOT_AVAILABLE`, never PASS; the 2.5D button and MOSFET mode
  explain why they are refused.
- Silicon validation is **not established** for any profile.
- **Choose the profile that matches the process the layout was drawn for.** The tool never infers a process from GDS
  numbers.
  - If the markers lie over no conductor of the selected profile, the Layout check says so and Extract stops with
    `EMPTY_INTERSECTION`.
  - If two processes use the same layer numbers, a wrong choice **cannot** be detected automatically; check the
    profile name.
- **GF180MCU scope.**
  - The profile covers only the 6-metal option with the 9 kÅ top metal (DRM 2.10 #16). In 2–5-metal GF180 designs, the
    top drawn metal follows MetalTop rules and is not modelled correctly by this profile.
  - Dummy fill (datatype 4) and metal slots (datatype 3) are not modelled.
  - The `min` value set is not offered because the source publishes no minimum via resistance.

## 2. Import your own passive profile

1. Copy `klayout_power_switch_extractor/profiles/templates/passive_profile_template.json` and fill every `REPLACE` field
   from a documented source:
   - conductor names, `layer/datatype`, stack level, sheet resistance (`ohm/sq` or `mohm/sq`);
   - via layers with their lower/upper conductor and resistance per cut (`ohm/cut` or `ohm/via`);
   - optional thickness (`um`/`nm`, enables J) and elevation (`um`);
   - the reference temperature (or `null`).

   Leave `min` / `max` `null` if they are not published. The template cannot be loaded until it is complete.
2. Press **Import profile...** next to **Technology** and choose the file.
   - The file is read as data and validated. If anything is wrong, the dialog lists every problem
     (`PROFILE REFUSED`), and nothing changes.
   - An accepted profile appears as `[USER-DEFINED, unverified]`, one entry per complete value set, and is selected.
3. Every result records the profile digest (`Export JSON`). If you edit the profile file after importing it, Extract
   refuses ("profile file changed since it was selected"): import it again.

The rules that are checked:
- positive, finite values;
- known units;
- no duplicate names or `layer/datatype` numbers;
- every via connects two defined conductors, lower level below upper level;
- elevations in stack order;
- no EM rules: user profiles cannot carry EM rules in this release.

A file cannot claim verified status: imports are always `USER_DEFINED_UNVERIFIED` (or a lower state the file
declares). A layer that is also a terminal-marker layer is refused in the input check.

## 3. Analyse an arbitrary passive layout

1. Open the layout. Draw a box on the A marker layer (default `9000/0`) and one on the B marker layer (`9001/0`), each
   over the terminal metal. Marker layers must not be process layers of the profile.
2. Select the profile. The Layout check shows which conductor lies under each marker; choose it explicitly if several
   do.
3. Set a physical current I_A > 0 for physical fields, then press **Extract**. No example preset is needed.
4. **Field analysis.** |K| works for every profile. |J| works only on layers with a thickness: layers without one are
   drawn as unavailable (grey), never with invented values.

## 4. Change the profile or the layout safely

- **Changing the profile changes the inputs:** the shown result is marked *differs from the result shown*, and the
  overlay is refused until you press Extract.
- **Editing the geometry clears the result** within about a second. This includes moves or resizes inside a layer's
  existing area, and edits in sub-cells or of instance placement (full geometry snapshot, checked again when a
  background result arrives).
- **Undo, then Extract again** to obtain a valid result on the restored geometry.

## 5. Save and load analysis settings

**Save settings...** writes a JSON file (`peoc.analysis_config/1`). It contains:
- the source identity (file, SHA-256, cell);
- the profile key and digest;
- markers, conductors, mode, current/bias, mesh, solver and field display.

It is **settings, not a result**: press Extract after loading. **Load settings...**:
- refuses the file if its profile is not available with the same digest (import the profile first);
- warns prominently when the layout differs from the one it was saved for;
- resets conductors the profile does not have to auto, and reports it.

## 6. Limitations

- The passive model only: thin metal sheets, ideal equipotential terminal and via-landing footprints, lumped vias. No
  semiconductor current, no capacitance, no temperature model for user profiles.
- Numerical verification only, not silicon validation, for every profile.
- **GF180MCU:** no EM rules applied (the Design Manual 14.2 rules are recorded but not used), no 2.5D, no MOSFET, no
  optimisation.
- The GUI checks were scripted (`docs/SA-009/session/`). A personal hands-on test is still required before a stable
  release.
