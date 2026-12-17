# SA-011 Checkpoint 3: Resistance Explorer in KLayout (backend M), scientific closeout, row H

**Date and scope**
- Date: 2026-12-07.
- Branch: `sa011-resistance-explorer` (local only).
- Authorisation: decision `docs/directives/SA-011_checkpoint2_acceptance_and_checkpoint3.md`, which accepted CP2
  (23fa1ac, 6686a6d, 45f6455).
- Evidence folder: `docs/SA-011/checkpoint3/`.
- Commits: listed in section 10.
- **Review gate: work stops here.** No push, no merge into develop, no tag, no release, no SA-012, no nonlinear
  campaign, no ML.

**Scope statement.** Every Explorer value is PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL:
- thin-sheet conductors;
- ideal via landings plus lumped cut resistance;
- ideal equipotential finite footprints.

It is never R_DS(on), a differential resistance or a device on-resistance. Contact-interface resistance is NOT_MODELLED.
Parameters come only from the canonical SG13G2 Rev. 1.2 profile, the verified GF180MCU profile and the imported
synthetic profile. Nothing was fitted. Agreement with production or with the independent FVM is numerical agreement
under the same model, not silicon validation. Ties are empirical. Nothing here is an EM, DRC/LVS or manufacturability
claim.

## 1. What was built (WP4, backend M only)

| Part | Files | Content |
|---|---|---|
| Service (no Qt) | `explorer/service.py` | Configuration schema `peoc.explorer_config/1` (validated; limits can only be lowered); discovery preview; requested pairs; preflight (rows / memory / time model, calibrated on 7 CP2 models, estimate/measured 1.10–1.27, `checkpoint3/preflight_calibration.json`); M evaluation with streamed records, cancel, resume and limit stops; summaries with comparability groups and near ties; selected-pair verification (common mesh + production on a derived copy); exports |
| Worker | `ui/explorer_job.py`, `ui/explorer_worker.py` | External `klayout_app -b` process. Atomic result, streamed `records.jsonl`, cooperative cancel, 5 s grace then process-tree stop, RSS and time limits. Optional CP3 ledger charging |
| GUI | `ui/explorer_panel.py`, `ui/explorer_logic.py`, `ui/probe_tool.py`, `ui/field_panel.py` | *Workflow* selector (Manual probes default / Resistance Explorer); groups A–G of decision s.3; pick tool; discrete map with Ω legend; freshness checks; field viewer reuse |
| Tests | `tests/test_sa011_cp3_explorer.py` | 15 tests (section 7) |

**Status vocabulary**

| Status | Meaning |
|---|---|
| OK | Solved; R reported |
| OPEN | No passive path |
| OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH | Reuses the production rule; the explorer no longer reports DISCONNECTED for such pairs (a CP2 limitation, now resolved) |
| TRIVIAL_ZERO | Electrically equivalent footprints |
| REFUSED_* | Invalid, overlapping or limit cases |
| FAILED | Solver acceptance not met |
| CANCELLED | Requested, not attempted; never OPEN, never ranked |

**Unchanged behaviour**
- Manual mode keeps its behaviour, settings files and results.
- The rc6 protections apply to the Explorer too:
  - non-modal window;
  - no automatic overlay while the window is closed or minimised;
  - layer restore;
  - freshness checks at completion, reuse, Draw, Export (also after the folder dialog) and handoff;
  - worker cleanup at shutdown.
- F and S stay in the package as research code, not reachable from the GUI. `CP3_CAPS` sets their RHS and reduced
  budgets to 0.

## 2. Corrected CP2 accounting (decision s.2)

`checkpoint3/cp2_accounting.json`, computed read-only from the unchanged CP2 evidence.

**Comparison coverage**

| Fixtures | Coverage |
|---|---|
| GF180 three-cut (36/36), parallel-four (6/6), L-path (6/6) | EQUAL COVERAGE: F and M on every VALID_DISTINCT pair |
| explorer_bus SG13G2 | SUBSET: F 45 of 65 |
| drain_bus_probes | SUBSET: F 24 of 34 |
| NMOS_NG1 | SUBSET: F 3 of 12 |
| PS_NG10 | SUBSET: F 15 of 25 |
| explorer_bus GF180 / synthetic | M only |

The CP2 report rows that said "F vs M" for the subset fixtures describe subset comparisons, not equal-coverage
comparisons.

**PS_NG50 map**
- Queries: 63 attempted = 28 connectivity classifications (DISCONNECTED, no solve) + 35 electrical solves.
- Electrical solves: 33 F bordered + 2 M outside the F contact set.
- Spot checks: 3 M spot checks of F results (smallest, median, largest). The other 30 F results have **no** independent
  M reference.
- F setup: 3312 RHS solves and 2 grounded factorisations; measured setup 19.7 s and queries 15.8 s.
- Full-M runtime: **6.87 s, an EXTRAPOLATION, not a measurement** (mean of the 3 measured M solves, 0.196 s × 35
  queries).

**Coarse FVM comparisons.** The CP2 values (−0.167 %, −0.118 %, −0.184 %) are coarse values at one level
(h = 0.104 µm), not a refined validation. The refined study is in section 4.

## 3. Row H: scripted KLayout sessions

These are real KLayout GUI processes driven by script. **This is scripted evidence, not the hands-on acceptance (not a
gate).**

**Setup**
- Disposable KLAYOUT_HOME; the user's KLayout home was hashed and found unchanged.
- Layout copies under `validation/sa011/cp3_gui/`; the original GDS hashes are unchanged.
- The CP3 ledger was charged through `PEOC_EXPLORER_LEDGER`.
- Runner: `tools/sa011/run_cp3_gui_session.py [full|lifecycle]`.
- Session script: `tools/sa011/cp3_gui_session.py`.
- Evidence: `docs/SA-011/checkpoint3/gui_session/{attempt1_full,lifecycle}/`, with `session.json`, `runner.json`,
  screenshots and example exports.

**Attempt 1 (full, 68.8 s).**
- All solve-heavy steps passed: discovery, exhaustive with cancel/resume, map, selection, pair verification and field,
  clear and layer restore.
- It exposed **one product defect**: a loaded map-mode settings file blocked Discover, because the map reference cannot
  exist before discovery. Fixed in `service.validate_config` (null reference allowed before discovery; the request
  itself is still refused without a reference); a unit test was added.
- It also exposed two **wrong gate criteria in the script**:
  - the layer baseline was taken after the manual overlay;
  - cross-pad PS_NG10 pairs were expected as DISCONNECTED, but the product correctly reports
    OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
- Steps 04 and 05 are re-graded from their recorded values (`attempt1_full/regrade.json`, `tools/sa011/cp3_gui_regrade.py`).
  Steps 02 and 09–14 are superseded by the lifecycle run.
- The lifecycle run repeats no map and no 66-pair evaluation, so the decision's "1 GUI map" stays respected. It reuses
  attempt-1 evidence for those steps (decision s.7: reuse cached payloads for lifecycle tests).

| # | Step (row H item) | Verdict | Measured value / evidence |
|---|---|---|---|
| 1 | Manual extraction (explorer_bus copy, SG13G2, 9000/0 Metal2 → 9001/0 Metal3, h 0.25) | PASS | R = 0.95909 Ω (both runs); `01_manual_dialog.png` |
| 2 | Mode switching; round trip keeps the manual result; layers restored | PASS (lifecycle) | Tabs swap; manual buttons disabled; R unchanged after the round trip |
| 3 | Discovery on an unlabelled layout (PS_NG10 copy, Metal3, pitch 3, side 0.3) and preview | PASS | 24 GRID candidates, rejected 42 FOOTPRINT_LEAVES_ROI + 66 NOT_INSIDE_CONDUCTOR, unsearched stated, GDS unchanged; `02_discovery_preview.png` |
| 4 | Exhaustive ranking (12 selected rows, 66 pairs), cancel → partial → resume | PASS (re-graded) | See the note under this table |
| 5 | Reference map (C18, 23 queries) and drawing | PASS (re-graded) | 12 OK (0.0812–0.170 Ω scale) + 11 OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH, 24 markers, Ω legend; `05_map_view.png` |
| 6 | Selection from the table and from the layout | PASS | Table row → pair; pick at C13 → (C18, C13), R = 0.102099 Ω; miss → no change |
| 7 | Selected-pair verification and field | PASS | Common mesh 0.1020987 Ω, production 0.1020981 Ω, measured difference +6.0e-6 (not a proven discretisation error); both fields shown in the field viewer, losses reported; `07_field_view.png` |
| 8 | Clear and layer restore | PASS | 0 markers; 21 layer properties identical to the baseline |
| 9 | Save / load / export | PASS (lifecycle) | See section 3a |
| 10 | Completion while minimised | PASS (lifecycle) | See section 3a |
| 11 | Geometry edit → stale refusal | PASS (lifecycle) | See section 3a |
| 12 | Profile change and file change → stale refusal | PASS (lifecycle) | See section 3a |
| 13 | Back to manual | PASS (lifecycle) | See section 3a |
| 14 | Shutdown with a running worker | PASS (lifecycle) | See section 3a |

**Step 4 in detail (attempt 1)**
- Preflight: 66 pairs, estimate 21 844 rows, 1.24 GiB, 7.7 s.
- Cancel kept 9 attempted records (5 OK + 4 open-state). 57 pairs were CANCELLED, never OPEN, never ranked;
  *Evaluate remaining* was enabled.
- Resume: 25 new solves; 9 records reused. Final state COMPLETE: 30 OK (ranked) and 36 OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH
  (not ranked).
- One comparability group; near-tie groups listed.
- Screenshots: `03_partial_panel.png`, `04_exhaustive_panel.png`.

### 3a. Lifecycle run

Lifecycle run: 87.8 s, exit 0, all 10 steps PASS. Evidence: `gui_session/lifecycle/`.

| Step | Verdict | Measured value |
|---|---|---|
| 01 Manual extraction | PASS | R = 0.95909 Ω (identical to attempt 1) |
| 02 Mode switch and round trip | PASS | Layers equal the load-time baseline after the switch (the manual overlay had 5233 markers). Manual → Explorer → Manual keeps R and passes the reuse check |
| 03 Discovery | PASS | 24 GRID candidates (as in attempt 1) |
| 04b One exhaustive pair, so that the export carries a result | PASS | C12–C13: R = 0.0894781 Ω, residual 2.5e-15 |
| 09 Save, load, export | PASS | See the notes under this table |
| 10 Discovery completing while the window is minimised | PASS | 0 markers while minimised; layers untouched; result kept; Draw after restore → 24 markers |
| 11 Unsaved geometry edit (a Metal3 box) | PASS | Candidates and overlays cleared at the next watch tick; Draw and Export refused; source copy unchanged |
| 12 Profile change; file change on disk | PASS | Selecting `sg13g2:min` invalidated the analysis at once, and Draw was refused. A change of the analysed file on disk refused Export: "the layout file on disk changed". The original is unchanged |
| 13 Back to manual | PASS | Tabs restored, Explorer graphics released, Extract enabled. As in rc6, selecting another layout cleared the manual result; the same-layout round trip (02) keeps it |
| 14 Shutdown with a running discovery worker | PASS | Job cleared; worker PID gone after KLayout exit |

Step 09 notes:
- **Export:** 6 files, every SHA-256 in `MANIFEST.json` verified.
- **Save:** a settings file saved in map mode with reference C18.
- **Refused file:** invalid mesh and layer, refused with nothing changed.
- **Load:** round trip of mesh, layers and pitch; Discover works after loading the map settings (the defect fix); the
  reference C18 is restored.
- **Manual settings files:** carry no Explorer schema.

**Runner checks (both runs)**
- The user's KLayout home is unchanged (564 files, same hash).
- The original GDS hashes are unchanged.
- No worker is left after exit.

**Ledger charges**

| Run | Assemblies | Direct solves | Map queries | Production |
|---|---|---|---|---|
| Attempt 1 | 1 | 43 | 23 | 2 |
| Lifecycle | 1 | 1 | 0 | 1 |

## 4. Scientific closeout (decision s.6), method M only

Script `tools/sa011/cp3_campaign.py`; result `checkpoint3/closeout.json`; ledger `checkpoint3/ledger.json`. The original
GDS hashes were unchanged before and after.

### 4.1 Fixed-footprint refinement, and comparison with FVM (target ≤ 0.5 %)

- Three mesh levels: h = 0.104, 0.052 and 0.026 µm.
- The CP2 candidate sets are reused: their identities are asserted equal to CP2.
- The h = 0.104 values are reused from the CP2 records, not re-solved.
- FVM references are the CP2/SA-009 independent finite-volume Richardson values: 2.2627393 Ω (three-cut) and
  0.3596144 Ω (L-path).

| Fixture, pair | R(0.104) | R(0.052) | R(0.026) | Observed order | Richardson R | Finest vs FVM | Extrapolated vs FVM | Verdict |
|---|---|---|---|---|---|---|---|---|
| GF180 asymmetric three-cut, A–B (9 candidates on the common mesh) | 2.258960 | 2.261167 | 2.261956 | 1.48 | 2.261517 | **−0.035 %** | **−0.054 %** | PASS |
| GF180 L-path (re-entrant), A–B (4 candidates) | 0.358953 | 0.359331 | 0.359500 | 1.16 | 0.359363 | **−0.032 %** | **−0.070 %** | PASS |

> **Erratum E1 (final passive acceptance s.2, `ERRATA.md`).** The *Richardson R* and *Extrapolated vs FVM* columns
> above used the wrong correction sign. They are kept here as submitted. Corrected values
> (`checkpoint3/closeout_corrected_v2.json`): three-cut 2.2623942 Ω, **−0.0153 %**; L-path 0.3596375 Ω, **+0.0064 %**.
> The raw values, the observed orders, the finest-level comparisons and the verdicts are unchanged.

**Other pairs**
- These have no FVM reference; they are internal refinement only.
- Three-cut: A–top_9.1, m5_2.6–B and m5_3.9–top_6.5 are monotone, with Richardson estimates (`closeout.json`).
  **m5_6.5–top_3.9 at h = 0.026 is FAILED.** The production factorisation acceptance check rejected the solve (probe
  residual 1.46e-10 and 1.56e-10 > tolerance 1e-10). The tolerance was **not** relaxed. That pair's sequence is
  UNRESOLVED.
- L-path: all 6 pairs are monotone and extrapolated.

**Interpretation**
- Observed orders below 2 are consistent with the corner and footprint singularities. They are empirical estimates, not
  error bounds.
- The common-mesh A–B values equal the SA-009-C1 production refinement levels to about 1e-11 relative. The unused
  candidates did not change the A–B discretisation measurably on these fixtures.

### 4.2 Footprint sensitivity: 3 sizes × 2 levels

- Fixture: three-cut A–B, two-candidate models.
- Terminals: square terminals centred on the CP2 marker centres.
- Side 0.52 µm is the marker footprint itself.

| Side (µm) | R at h = 0.052 | R at h = 0.026 | Mesh effect (h 0.052 → 0.026) |
|---|---|---|---|
| 0.26 | 2.298295 | 2.299466 | 5.1e-4 |
| 0.39 | 2.278274 | 2.279328 | 4.6e-4 |
| 0.52 | 2.261167 | 2.261956 | 3.5e-4 |

- **Contact-size effect (0.26 → 0.52 µm, same h): 1.64–1.66 %.** It is about 30 times larger than the mesh effect
  (≤ 0.051 %). Footprint size is a property of the idealised terminal definition, not a discretisation error. Rankings
  with different footprints are therefore kept separate.
- Verdict: PASS. The two effects are separated and quantified.

### 4.3 Unknown thickness and capability on an imported profile

The synthetic profile has LowerMetal 0.5 µm and UpperMetal thickness missing. The test ran the selected-pair workflow
on `Examples/sa011/synthetic/explorer_bus.gds` (markers, h 0.25, 1 mA).

**Results**
- Passive R:
  - common mesh 0.3838151 Ω;
  - production 0.3838151 Ω;
  - measured difference 4.1e-14 (same electrode model).
- K is reported on both layers.
- J is reported on LowerMetal (6.56e-4 A/µm²) and is **None / NOT_AVAILABLE on UpperMetal**: it is never estimated.
- Both maxima carry SINGULARITY_NEIGHBOURHOOD flags.

**Capability report**

| Capability | State |
|---|---|
| passive_extraction | AVAILABLE |
| sheet_current | AVAILABLE |
| volume_current | PARTIAL (missing UpperMetal) |
| native_2p5d | NOT_AVAILABLE |
| em_screening | NOT_AVAILABLE |
| nonlinear_device | NOT_AVAILABLE |
| optimisation | NOT_AVAILABLE |

Verdict: PASS.

### 4.4 Fail-closed technology selection

All seven invalid selections were refused, and the valid control was accepted:
- a layer that is not a conductor of the profile;
- a marker conductor not in the profile;
- an unknown value set;
- an unknown technology key;
- a raised resource limit;
- a settings file of another schema;
- an imported profile without conductors.

In the GUI, a refused profile blocks discovery and clears results; no technology is substituted.

**Wrong-profile demonstration (discovery only, no solve)**
- GF180 uses different layer IDs for Metal2/Metal3 (36/0, 42/0 vs 10/0, 30/0). It finds no candidates on the SG13G2
  bus; this is fail-closed only by accident of numbering.
- SG13G2 *max* instead of *target* finds **identical** candidates (same stable IDs) with sheet resistance 0.103 instead
  of 0.088 Ω/□.
- **A wrong profile or value set with compatible layer IDs is not detectable from the layout.** The profile key, value
  set and digest are recorded in every result and export for review.

Verdict: PASS, with this documented limitation.

## 5. CP3 ledger (decision s.7; failed and aborted attempts included)

`docs/SA-011/checkpoint3/ledger.json`, separate from the closed CP2 ledger.

| Counter | Used | Cap | Of which |
|---|---|---|---|
| Common-mesh assemblies | 12 | 16 | Closeout 10: three-cut h 0.026 (h 0.052 was a verified cache hit from CP2), L-path 2, footprint 6, synthetic 1. GUI 2 |
| Direct solves | 84 | 300 | Closeout 40, including the 10 of the failed first three-cut attempt; GUI 44 |
| Production extractions | 5 | 12 | Synthetic 2 (one per C4 run); GUI manual 2, pair 1 |
| Mesh levels per case | ≤ 3 | 3 | Three-cut and L-path use 3 (0.104 reused); footprint 2 |
| GUI map | 1 map, 24 candidates, 23 queries | 1 / 64 / 63 | |
| Exhaustive GUI | 12 candidates, 66 pairs | 16 / 120 | |
| Preflight memory (largest estimate) | 2.04 GiB | 6 GiB | |
| Peak additional RSS (campaign process) | 0.03 GiB | 8 GiB | |
| Compute time | 52.0 s | 7200 s | |
| F RHS / reduced / refined references | 0 | 0 | |

- The first closeout attempt stopped on the FAILED three-cut solve before recording its run end; this was a script bug,
  since fixed.
- Its solves and assembly stay charged, and its wall time was added afterwards as an upper bound (10.9 s, ledger event
  NOTE / CHARGE).
- The GUI runner crash of the first lifecycle launch happened before KLayout started (path typo) and charged nothing.

## 6. Updated SA-011 acceptance matrix (original directive s.9)

| Row | Verdict | Basis (CP3 changes in bold) |
|---|---|---|
| A — Baseline | **PASS** | **Full regression of `tests/` and `Testing/` on the final implementation commit** (section 8); no tag moved; production modules unchanged except the GUI integration of decision s.3 |
| B — Analytical networks | PASS | CP1 N1–N6 |
| C — Exact slicing | PASS | CP1 R1–R9, CP2 P1/P2 (S stays research code) |
| D — Physical contacts and independent reference | **PASS** | **Refined M study: three-cut −0.035 % (finest) / −0.054 % (extrapolated; corrected −0.0153 %, ERRATA E1), L-path −0.032 % / −0.070 % (corrected +0.0064 %) vs FVM (≤ 0.5 %); footprint sensitivity 1.66 % size vs 0.051 % mesh**; per-cut currents (CP2) |
| E — Generality and refusal | **PASS** | SG13G2, GF180 and imported fixtures; **unknown thickness (J NOT_AVAILABLE, K and R available), capability report, 7/7 fail-closed selections, wrong-profile limitation documented**; OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH reused |
| F — Candidate coverage and ranking | PASS | CP2 pilots + **GUI exhaustive (66 pairs) and map with refused pairs never ranked, CANCELLED never OPEN** |
| G — Performance | **PARTIAL PASS** | **Preflight model calibrated (1.10–1.27); streaming cancel and resume measured in the worker and the GUI; CP2 accounting corrected (NG50 full-M runtime an extrapolation).** No speed-up claim; timings from one machine |
| H — GUI and handoff | **PASS (scripted evidence)** | **14 row-H items in real KLayout sessions (attempt 1 + lifecycle), one product defect found and fixed.** Hands-on acceptance not performed (not a gate) |
| I — Conditional nonlinear | NOT RUN | **WP5 proposal only** (`WP5_NONLINEAR_PROPOSAL.md`) |
| J — Conditional ML | NOT RUN | Deferred (decision s.9) |
| K — Final regression | **PASS** | **781 passed + 8 subtests, 0 failed / errors / skipped on 4744f6e (code = 9dc5d3a); PSP AVAILABLE** |

## 7. Tests

- `tests/test_sa011_cp3_explorer.py`: 15 tests (about 26 s), covering:
  - configuration validation, including a null map reference before discovery;
  - parsers; operator digest; staleness;
  - discovery identities; preflight refusal;
  - evaluate vs direct solve and never ranking refused pairs;
  - cancel and resume;
  - open states;
  - selected pair with unknown thickness;
  - fail-closed profiles;
  - CP3 ledger;
  - export and map scale;
  - worker streaming and cancel;
  - bounded worker stop and RSS limit.
- Final full regression: section 8.

## 8. Final regression and PSP check

- **Commit tested:** 4744f6e. Its code equals the final implementation commit 9dc5d3a; 4744f6e only adds tools and
  evidence.
- **Command:** `C:\Python313\python.exe -m pytest tests Testing -q -p no:cacheprovider --junitxml=…`, with KLAYOUT_HOME
  set to an empty temp folder.
- **Run time:** 2026-12-07 12:40–13:46 (3 952 s).
- **Result: 781 passed and 8 subtests passed; 0 failed, 0 errors, 0 skipped.** In the JUnit file: tests 789,
  failures 0, errors 0, skipped 0.
- **Evidence:** `checkpoint3/regression/junit.xml` (hostname redacted), `summary.json`, `commit.txt`.
- **PSP runtime:** `python tools/runtime/verify_psp_runtime.py` returns status **AVAILABLE**, problems [], exit 0
  (`regression/psp_runtime_check.txt`).
- The previous full run (rc6, a705418) had 698 passed + 8 subtests. The difference is the SA-009-C1, SA-010, rc6 and
  SA-011 tests on this branch.

## 9. Limitations

**Resolved in CP3**
- The explorer now reports OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
- A refined M study exists (section 4.1).
- Contact-size sensitivity has been quantified.
- The unknown-thickness and wrong-profile cases have been exercised.
- Streaming cancel is tested in the worker and in the GUI.

**Approximated**
- Preflight row, memory and time figures are empirical estimates (ratio 1.10–1.27 on CP2 models). The hard limits are
  enforced again during the run.
- Richardson extrapolations are empirical, with observed orders 1.16–1.48.
- The tie tolerance is an empirical threshold.

**Singularity-sensitive**
- Local peaks of K and J at footprint and corner edges are flagged SINGULARITY_NEIGHBOURHOOD. Converged total R does
  not mean converged local fields.

**Unsupported or not modelled**
- Contact-interface resistance.
- The semiconductor path (passive mode only).
- MOS role inference.
- EM screening of Explorer results.
- Nonlinear R_ON (WP5 is a proposal only).

**Solver conditioning**
- One three-cut pair failed the production factorisation acceptance at h = 0.026; this is reported as FAILED.
- A conditioning-robust factorisation (for example scaling or iterative refinement under the same acceptance criterion)
  would need a directive, because it changes production solver code.

**Scope of the GUI evidence**
- Row H is scripted: one Windows machine, one KLayout version, Qt via pya.
- The hands-on acceptance has not been performed; it is not a gate.

**Wrong profile with compatible layer IDs:** not detectable (section 4.4).

**Private fixture.** `drain_bus_probes` (CP2) is private-repository-only evidence.

## 10. Commits and changed files (since 45f6455)

| Commit | Content |
|---|---|
| 5d15b9c | WP4: `explorer/service.py` (new); `explorer/ledger.py` (CP3_CAPS, `cp3_ledger`); `ui/explorer_{job,worker,logic,panel}.py` (new); `ui/probe_tool.py` (workflow selector, lifecycle hooks); `ui/field_panel.py` (Explorer-owned field checks); `tests/test_sa011_cp3_explorer.py`; `tools/sa011/cp3_preflight_calibration.py` and `checkpoint3/preflight_calibration.json`; directive record `docs/directives/SA-011_checkpoint2_acceptance_and_checkpoint3.md` |
| 21d2a2d | `tools/sa011/cp3_cp2_accounting.py`, `checkpoint3/cp2_accounting.json` |
| 0e21694 | `tools/sa011/cp3_campaign.py`, `checkpoint3/closeout.json`, `checkpoint3/ledger.json` |
| 9dc5d3a | `explorer/service.py` (null map reference before discovery), `tests/test_sa011_cp3_explorer.py` (+ assertions). **Final implementation commit** |
| 4744f6e | `tools/sa011/{cp3_gui_session,run_cp3_gui_session,cp3_gui_regrade}.py`, `checkpoint3/gui_session/**`, ledger |
| (docs commit) | This report, `REPORT.md`, `USER_GUIDE.md`, `WP5_NONLINEAR_PROPOSAL.md`, `checkpoint3/regression/`, `docs/ai/STATUS.md`, `docs/SA-011/SA-011_review.zip` + `.sha256` |

Unchanged: `IHP-Open-PDK-main/`, `third_party/`, every original GDS (hashes checked by the campaign and both GUI runners),
the project root, the production solver (`resistance/`), and the CP2 evidence and ledger.

Reproduce:
1. `python tools/sa011/cp3_cp2_accounting.py`
2. `python tools/sa011/cp3_campaign.py [stage …]`
3. `python tools/sa011/run_cp3_gui_session.py full|lifecycle`
4. `python tools/sa011/cp3_gui_regrade.py`

The ledger accumulates: a rerun is charged and is refused once a cap is exhausted.
