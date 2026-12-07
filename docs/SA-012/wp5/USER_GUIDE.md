# Device + Metal3 co-design: user guide (SA-012 WP5)

The co-design workflow is a separate workflow of the KLayout extractor (Tools → PEoC probe resistance). It sits next to
**Manual probes** and the **Resistance Explorer**; the fixed-device **Metal3 optimisation** tab is unchanged.

## What it is, and what it is not
- **Scope:** the verified SG13G2 LV NMOS PS_NG50 generator family only (`codesign/family.py`, id `SG13G2_LV_NMOS_PS_NG50/1`):
  `sg13_lv_nmos`, official IHP PCell, W_tot = 250 µm, L = 0.13 µm (fixed), 5 unit cells, fixed envelope, pads and feed.
- **Verified organisations:** O50 (50 × 5 µm, the anchor), O25 (25 × 10 µm) and O25V2CAP (O25 with the Via2 count of O50).
  N_f = 40 (6.25 µm) is legal but **LEGAL_NOT_VERIFIED**: it is listed and never generated or evaluated.
- **Contract:** each candidate's source and drain Metal3 are each equal to the O50 anchor in exact DBU²
  (328 295 000 DBU² per net). Lower layers (Metal1, Metal2, Cont, Via1, Via2) are those of the organisation; they are
  disclosed in the resource table, not equalised.
- **Not supported:** arbitrary imported layouts (they are not regenerable here), L sweeps, other devices, ML or
  optimisation geometry outside the two shown kinds, silicon, EM sign-off, efficiency or dynamic claims.

## Workflow
1. **Workflow → Device + Metal3 co-design.** The tab opens with:
   - the legality table (N_f, W_f, VERIFIED / LEGAL_NOT_VERIFIED / EXCLUDED and the reasons);
   - the per-net Metal3 budgets;
   - the lower-layer resource table with deltas vs O50.
   The operating-point line shows the MOSFET conditions (official PSP103, mos_tt, 27 °C, V_GS 1.2 V, V_BS 0).
2. **Prepare designs.** A separate KLayout batch process generates, for each checked organisation:
   - **uniform** collectors (one 5 nm repair jog per net for exactness);
   - the **legal analytic taper** (KKT optimum with the Via2 landing floor, header height in [1, 9] µm).

   Each row shows the geometry hash, GDS SHA-256, per-net area error (must be `S 0 / D 0`) and the DRC/LVS status. A
   design is **VERIFIED** only if a pinned DRC/LVS bundle exists for exactly these GDS bytes.
3. **Preview baseline / Preview selected design.** Opens baseline A or B, or the candidate, read-only in its own view.
   The source layout is never replaced or written.
4. **Evaluate selected designs.** Matched-current FEM-PSP evaluation of VERIFIED designs only.
   - Choose 30 mA (resistance ranking) and/or 3.75 mA (EM screen), and h = 0.15 or 0.075 µm.
   - Each operating point runs in a separate process and can be cancelled. A solve in progress is stopped after a 5 s
     grace period.
   - In this repository each point is charged to the SA-012 corrective ledger before it runs. A point beyond the cap
     is refused (LEDGER_REFUSED).
5. **Rankings.**
   - Choose the study family:
     - **Per-net matched** (primary);
     - **Original total-area study** (shown separately, never mixed).
   - Choose the ranking mesh; mixed meshes are refused.
   - **Load accepted SA-012 results** shows the committed evidence without a solve.
   - Resistance and scoped EM are separate tables. EM_UNKNOWN / UNSUPPORTED designs are listed as "not ranked", never
     shown as a pass.
   - The paired box applies the preregistered rule against A and B (paired mesh indicator, not an error bound).
6. **Show field of selected evaluation.** Opens the candidate in its own view and draws the field with the Field
   analysis tab. The field is re-verified before every redraw and export.
7. **Export selected design.** Writes a byte copy of the verified GDS plus `<file>.manifest.json`, containing:
   - identity, heights, repair jog, targets and DRC/LVS evidence;
   - the evaluation summary, when there is one, and the scope statement.

   Export never overwrites, and never writes over a source, the anchor or a baseline.

## Freshness (fail closed)
Prepared designs, results, fields and exports are refused, and the designs and results are discarded, when any of the
following changed: the technology profile digest, an organisation source SHA-256, a candidate file on disk, or the
evaluated GDS SHA-256 / geometry hash. Checks run at job completion, reuse (Evaluate regenerates each design and compares
its identity), Draw and Export (again after the file dialog).

## Verified example (scripted KLayout session, docs/SA-012/wp5/gui_session/)
| Step | Result |
|---|---|
| Prepare O25 + O25V2CAP | 4 designs, all `S 0 / D 0`, all VERIFIED; CM_O25_taper GDS SHA-256 `b666aebfa576…`, geometry `5b0ed4073a7d…` |
| Evaluate CM_O25_taper, 30 mA, h 0.15 µm | R_DS(on) = 3.015547 Ω (R_ideal 2.552604, R_excess 0.462943 Ω); campaign record 3.0155467505951554 Ω, relative difference ≈ 1e-12; setpoint 2.7e-12, KCL 2.4e-8, power balance 3.2e-8; 161 s |
| Accepted rankings, per-net matched, h 0.075 µm | CM_O25_taper 3.018978 < CM_O25_uniform 3.080057 < CM_O25V2CAP_taper 3.106139 < CM_O25V2CAP_uniform 3.173883 < B 3.272754 < A 3.343801 Ω |
| Field | |K| on Metal3, 0–15.66 mA/µm, on the candidate's own view (screenshot 08) |
| Export | byte copy, SHA-256 equal, manifest with result; overwrite and write-over-source refused |
| Candidate file changed on disk | Draw refused (STALE) and export refused; designs and results discarded |

Screenshots are widget and layout-view renders of that session (no desktop capture).
