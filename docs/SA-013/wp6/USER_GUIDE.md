# Multilayer & Via co-design: user guide (SA-013 WP6)

This guide covers the fifth workflow of the PEoC KLayout extractor. Select it with **Workflow → Multilayer & Via co-design**.
The other workflows are unchanged and stay available from the same selector:

- Manual probes
- Metal3 optimisation (in the manual workflow)
- Resistance Explorer
- Device + Metal3 co-design

## What it does and does not do

| Does | Does not |
|---|---|
| Re-generates the Metal1 straps, Via1, Metal2 S/D buses and Via2 of two audited SG13G2 LV NMOS references with audited, legal recipes | Accept arbitrary imported layouts, other devices, other widths or other technologies |
| Keeps devices, Metal3, pads, G/B routing and the envelope fixed (checked byte-for-byte per candidate) | Move vias for representability, relax tolerances or change budgets after generation |
| Evaluates candidates with the production matched-current FEM-PSP solver (official PSP103, nonlinear, never rescaled) | Claim silicon, fabrication, efficiency or dynamic behaviour |
| Ranks resistance and scoped EM separately, per organisation, current and mesh | Treat EM as a reliability sign-off (EM_FAIL and EM_UNKNOWN rows are never EM-ranked) |
| Exports a byte copy of a candidate plus a manifest | Mark a new candidate DRC/LVS-verified (only exact bytes with a pinned bundle are VERIFIED) |

## 1. Configuration (frozen when you press Generate)

- **Reference organisation**
  - **O50_B**: PS_NG50 with the historical SA-010 Method C Metal3.
  - **O25_taper**: the corrected 25-finger taper of SA-012.
  - The identity box shows the pinned GDS SHA-256, the fixed devices, the reference planes and the model scope.
- **Resource contract**
  - **A, fixed resources:** every per-net Metal1/2/3 area (exact DBU²) and Via1/Via2 count equals the reference. The budget table is locked at 0.
  - **B, expanded resources:** set the per-net increments (Metal µm², via cuts). Each value must lie between 0 and the frozen SA-013 Contract B limit shown below the table. Higher, negative or non-numeric values are refused before anything starts.
- **Audited recipes** (only those of the selected contract are listed):
  - A0: reconstruction / consistency check.
  - A6: analytic S/D split from the frozen-current allocation.
  - A2: heuristic interlock.
  - B_M1: Metal1 straps at 0.30 µm.
  - B_M2V2: Metal2 buses +1 µm with the Via2 rows this creates.
  - B_COMB: B_M1 and B_M2V2 combined.

## 2. Generate candidates (geometry only, separate process)

The reference itself is always included (row `…:REF`). Each candidate shows four separate statuses:

| Column | Meaning |
|---|---|
| construction | Rule check of the generator (`proposals.check_rules`); **not** the pinned DRC deck |
| representability | `NOT_REPRESENTABLE`: a Via1 landing touches two finger contact groups. The production network would merge distinct PSP pins, so evaluation is unavailable. This is a documented fail-closed limitation (SA-013 s.5); the via is not moved |
| budget | `OVER_BUDGET` lists every increment above your budget |
| DRC/LVS | `VERIFIED` only if a pinned DRC/LVS bundle exists for exactly these bytes; otherwise `NOT_VERIFIED` |

- `Δ resources` is the increment over the reference.
- `predicted ΔR` is a **frozen-current 1-D screening prediction**, not a measurement.
- The text box under the table lists every rejection and diagnostic reason.
- Only candidates with status `LEGAL` (constructed, representable, within budget) can be evaluated.

## 3. Evaluate (separate process; KLayout stays usable)

1. Choose the drain currents: 30 mA (resistance ranking) and/or 3.75 mA (EM screen).
2. Choose the mesh: h = 0.15 or 0.075 µm.
3. Set the time limit per point, then press **Evaluate selected candidates**.

Accounting:

- **Normal operation** (default) writes an independent job record (`~/.peoc/codesign/job_records.jsonl`). It never uses a campaign ledger or historical allocations.
- **Scientific verification** is refused: the SA-013 pilot ledger (39/41) is closed and holds no interactive allocation.

Safeguards:

- **Cancel** stops between operating points. After a grace period it ends the whole worker process tree.
- Memory, disk and time limits apply; the reserves are checked before each candidate.
- Results whose files, configuration or profile changed while the job ran are refused.

## 4. Rankings, losses, predicted vs measured

**Load archived SA-013 pilot results** shows the pilot records without solving; their source is labelled `ARCHIVED`. Results you evaluate in the session are labelled `SESSION`. The three archived failures (O25 A6/CTRL `EVALUATION_FAILED`) are listed and never ranked.

- **Resistance tables:**
  - Fixed resources (A) and expanded resources (B) are ranked separately, at 30 mA and the chosen ranking mesh.
  - ΔR is measured against the reference row of the same code fingerprint; otherwise it reads `NOT_COMPARABLE`.
  - Expanded rows also show Ω per added µm² and per added cut.
- **Scoped EM:**
  - At 3.75 mA and 30 mA, only `EM_PASS_IN_DECLARED_SCOPE` rows are ranked.
  - Other rows are listed as *not ranked*, with known FAIL counts and unresolved required checks (with their layer, for example `10/0` = Metal2).
- **Loss contributions:** Metal1/2/3, vias and devices, in mW and %.
- **Predicted vs measured:** the frozen-current prediction (from the generated candidate, or from the frozen SA-013 manifest for the same bytes) next to the measured ΔR.

## 5. Sensitivity representations

Select a ranking row (if none is selected, the reference row is used) and press **Show sensitivities**. Categories are never merged:

| Category | Meaning |
|---|---|
| exact passive | Linear networks only. Shown as *not applicable* to MOSFET-mode results |
| frozen-current screening indicator | P_layer / I² with the currents frozen; **not** a derivative |
| verified local nonlinear derivative | Only dR/dln(ρ_Metal1) at the O25 reference, 30 mA, h 0.075 µm. Finite-difference-verified: adjoint 0.025126 Ω vs central FD 0.025135 Ω, 0.037 %. Not a shape derivative |
| provisional nonlinear adjoint value | The same adjoint solve for the other layers and vias; not FD-verified |

Loss-density maps in Field analysis show local dissipation. They are **not** sensitivity maps.

## 6. Preview, field viewer, export

- **Preview reference / Preview selected candidate** opens a separate view. Source layouts and references are never written.
- **Show field of selected evaluation** draws the evaluated field on the candidate's own view.
  - It is re-verified before every redraw and export: files, configuration, and the in-memory geometry.
  - An unsaved edit makes it STALE and refuses draw and export. Undoing the edit (identical geometry) makes it valid again.
  - Switching workflows releases the field.
- **Export selected candidate** writes a byte copy and `<file>.manifest.json`.
  - The manifest holds the recipe, spec, allocation, the four statuses, resources, prediction, configuration, provenance and results.
  - It always states the **actual** DRC/LVS status. Run the pinned SG13G2 DRC and LVS decks on any `NOT_VERIFIED` export before use.
  - Export never overwrites and refuses stale candidates.

## Known limitations

- Only the two audited references and six recipes are supported.
  - O25 A6 (and the O25 control) is NOT_REPRESENTABLE in the production network: a landing merges two contact groups.
  - O25 A2 is rejected by the Contract A resource rule.
- DRC/LVS status is byte-exact. O50 A0, A2 and B_M1 have no pinned bundle.
- The verified nonlinear derivative covers one parameter at one operating point. Every other adjoint value is provisional.
- EM is a scoped screen. At 30 mA every evaluated O50/O25 design has known violations; at 3.75 mA, O50 B variants are EM_UNKNOWN (one Metal2 check).
- Results are static: matched current, mos_tt, 27 °C, V_GS 1.2 V.
