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
- **Fixed scope, enforced:** W_tot and L are shown as fixed values, not inputs. Any request for another width, length,
  organisation, profile, value set, current (only 30 and 3.75 mA), mesh (only h = 0.15 and 0.075 µm) or time limit
  (60–1800 s) is refused with its reasons, in the tab and again in the worker, before anything is generated or evaluated.
  The verified family is never substituted for a different request.
- **Profile:** the workflow is bound to the canonical `ihp_sg13g2_spec_rev1p2` profile ('target' values); its digest is
  shown at the top of the tab. The technology selector of the other workflows is not used here; if another profile is
  active, the tab says so.
- **Not supported:** arbitrary imported layouts (they are not regenerable here), L sweeps, other devices, ML or
  optimisation geometry outside the two shown kinds, silicon, EM sign-off, efficiency or dynamic claims.

## Workflow
1. **Workflow → Device + Metal3 co-design.** The tab opens with the fixed-scope line and:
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
   - **Accounting** (one selector):
     - **Normal operation** (default): ordinary use. Nothing is charged to a campaign ledger. Each job writes a start and
       an end line to an independent job record (`~/.peoc/codesign/job_records.jsonl`, or the file named by
       `PEOC_CODESIGN_RECORDS`).
     - **Scientific verification**: obeys the historical SA-012 corrective ledger. That ledger is closed (16/16), so this
       mode is refused before any worker starts. The historical campaign is not reopened.
   - **Resource safeguards** (both modes): before every operating point at least 2 GB available memory and 3 GB free disk
     in the work folder (otherwise the point is REFUSED_RESOURCES and not run); time limit per point; the additional
     memory of the worker process tree is sampled every 0.4 s and limited to 8 GiB; Cancel and the end of the worker's own
     process tree as above. The progress line reports the measured peak worker-tree memory.
5. **Rankings.**
   - Choose the study family:
     - **Per-net matched** (primary);
     - **Original total-area study** (shown separately, never mixed).
   - Choose the ranking mesh; mixed meshes are refused.
   - **Load accepted SA-012 results** shows the committed evidence without a solve.
   - Every row says whether it is **ARCHIVED** (accepted SA-012 evidence, loaded without a solve, evaluator code
     fingerprint 73756e23) or **SESSION** (evaluated now, with its own code fingerprint and accounting mode).
   - Resistance and scoped EM are separate tables, both showing the drain current and the mesh. The EM table uses
     3.75 mA at the selected ranking mesh only; a design without an EM result at that mesh is listed
     NOT_AVAILABLE_AT_THIS_MESH, never filled in from another mesh. EM_FAIL, EM_UNKNOWN and UNSUPPORTED designs are
     "not ranked", never shown as a pass.
   - Known violations are always shown together with unresolved checks. Example: CM_O25V2CAP_taper at 30 mA is
     EM_UNKNOWN **with** 28 required Metal3 sections FAIL, 5 UNKNOWN and 720 other-layer checks FAIL (box "EM at 30 mA").
   - The paired box applies the preregistered rule against A and B (paired mesh indicator, not an error bound).
6. **Show field of selected evaluation.** Opens the candidate in its own view and draws the field with the Field
   analysis tab. The field is re-verified before every redraw and export.
7. **Export selected design.** Only a successfully generated, VERIFIED design. Writes a byte copy of the GDS plus
   `<file>.manifest.json`, containing:
   - identity, full geometry hash and geometry snapshot, heights, repair jog, targets and DRC/LVS evidence;
   - profile, source identity and solver provenance (code fingerprint, accounting, evaluator);
   - the evaluation summary, when there is one, and the scope statement.

   Export never overwrites, and never writes over a source, the anchor or a baseline.

## Freshness (fail closed)
**In-memory geometry.** At Prepare the geometry snapshot of every candidate is recorded. Before Show field, every field
redraw, every field export and every design export, the candidate shown in its view is compared with it, unsaved edits
included. Any difference is refused ("the in-memory candidate geometry differs from the evaluated candidate"); undo the
edits or close the view. Edit + undo, and a fresh view of the verified GDS, are accepted.

**Files and profile.**
Prepared designs, results, fields and exports are refused, and the designs and results are discarded, when any of the
following changed: the technology profile digest, an organisation source SHA-256, a candidate file on disk, or the
evaluated GDS SHA-256 / geometry hash. Checks run at job completion, reuse (Evaluate regenerates each design and compares
its identity), Draw and Export (again after the file dialog).

## Closeout verification (scripted KLayout session, docs/SA-012/closeout/gui_session/)
Stub evaluator only (no solve; enabled by `PEOC_CODESIGN_ALLOW_STUB=1` for that process); the field is a controlled test
field from an accepted rc6 payload, labelled as such. 10/10 steps PASS: fixed scope and operational default; O40,
another profile and (in the worker) W_tot 200 µm refused; Prepare 4 VERIFIED designs with snapshots; Scientific
verification refused (ledger 16/16); ordinary job with job records and 20 worker-tree memory samples (3 MiB peak for the stub); cancel during a
point (stopped in 0.22 s); in-memory edit refused for Show field, Draw, field export and design export, then accepted after undo; fresh
view usable; ARCHIVED rankings with current and mesh, EM per mesh with known violations; shutdown with a running worker.
Protected layouts and both ledgers unchanged.

## Verified example (scripted KLayout session, docs/SA-012/wp5/gui_session/, before the closeout corrections)
| Step | Result |
|---|---|
| Prepare O25 + O25V2CAP | 4 designs, all `S 0 / D 0`, all VERIFIED; CM_O25_taper GDS SHA-256 `b666aebfa576…`, geometry `5b0ed4073a7d…` |
| Evaluate CM_O25_taper, 30 mA, h 0.15 µm | R_DS(on) = 3.015547 Ω (R_ideal 2.552604, R_excess 0.462943 Ω); campaign record 3.0155467505951554 Ω, relative difference ≈ 1e-12; setpoint 2.7e-12, KCL 2.4e-8, power balance 3.2e-8; 161 s |
| Accepted rankings, per-net matched, h 0.075 µm | CM_O25_taper 3.018978 < CM_O25_uniform 3.080057 < CM_O25V2CAP_taper 3.106139 < CM_O25V2CAP_uniform 3.173883 < B 3.272754 < A 3.343801 Ω |
| Field | |K| on Metal3, 0–15.66 mA/µm, on the candidate's own view (screenshot 08) |
| Export | byte copy, SHA-256 equal, manifest with result; overwrite and write-over-source refused |
| Candidate file changed on disk | Draw refused (STALE) and export refused; designs and results discarded |

Screenshots are widget and layout-view renders of that session (no desktop capture).
