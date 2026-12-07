# SA-011 consolidated report: passive Resistance Explorer

**Date and scope**
- Date: 2026-12-07.
- Branch: `sa011-resistance-explorer`, integrated into `develop` with `--no-ff` after the closeout.
- Directive: `docs/directives/SA-011.md`, plus the decisions recorded in `docs/directives/SA-011_*.md`.
- Checkpoint reports:
  - `CHECKPOINT1.md` (accepted);
  - `CHECKPOINT2.md` (accepted; P3, P4, P7 PARTIAL PASS);
  - `CHECKPOINT3.md` (accepted with closeout conditions);
  - `docs/directives/SA-011_final_passive_acceptance.md` (final acceptance decision).
- **Status: passive SA-011 accepted.** The focused closeout conditions are met (section 7). Corrections are listed in
  `ERRATA.md`.

**Scope statement.** Every Explorer value is PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL: the DC resistance of the BEOL between
two finite, ideal equipotential footprints, with thin-sheet metals, ideal via landings and lumped cut resistance.

- It is not R_DS(on), a differential resistance or a device on-resistance.
- Contact-interface resistance is NOT_MODELLED.
- Parameters come only from:
  - the canonical SG13G2 profile (IHP spec Rev. 1.2);
  - the verified GF180MCU profile;
  - imported profiles.
- Nothing was fitted.
- Agreement with production or with the independent FVM is numerical agreement under the same model, not silicon
  validation.
- No EM, DRC/LVS or manufacturability claim is made.

## 1. What SA-011 delivers

**1. Reference mathematics (CP1)**
- Port and contact contract with stable candidate IDs and pair classes.
- Grounded-operator effective resistance and the exact pair-equipotential Schur form.
- Exact spatial slicing (method S).
- Counterexamples: "all footprints shorted" and shortest-path are both wrong.
- Analytical networks N1–N6 and slicing checks R1–R9 on constructed fixtures.

**2. Real-layout common mesh (CP2)**
- One conforming mesh for all candidates, with operator caching by identity.
- Three equivalent backends: M (direct pair solve), F (contact-response matrix) and S (spatial reduction). Agreement:
  F vs M ≤ 7.9e-12, S vs M ≤ 1.3e-11.
- Discovery: grid, labels, markers, manual entries, ROI, exclusions, access sets and rejection records.
- **M is the fastest backend at every measured size** and is the only user-facing backend (decision on CP2). F and S
  remain research code.

**3. KLayout integration (CP3, WP4)**
- A *Resistance Explorer* workflow in the extractor window (groups A–G of the CP3 decision).
- External worker with preflight, streaming, cancel and resume, and resource limits.
- Discrete Ω maps.
- Selected-pair verification against the production manual extraction on a derived copy, reusing the field viewer.
- Versioned settings and exports with provenance.
- Every rc6 lifecycle protection is preserved.
- Manual mode is unchanged.

**4. Scientific closeout (CP3).** Refined M study vs the independent FVM, footprint sensitivity, unknown thickness and
fail-closed profile handling (section 3).

**5. WP5 proposal** for a future nonlinear verification: separate drain and source access screens under prescribed
finger-current distributions, then matched-current FEM-PSP verification (`WP5_NONLINEAR_PROPOSAL.md`, corrected in the
closeout; not implemented, deferred).

**6. Final closeout (decision of the final passive acceptance).**
- Richardson sign corrected.
- Evidence JSON made valid.
- Electrical-domain semantics verified.
- Panel layout defect fixed, with Explorer-specific scope statements (section 7).

User documentation: `USER_GUIDE.md`, with an end-to-end example on PS_NG10.

## 2. Final acceptance matrix (original directive s.9)

The detail of each row is in `CHECKPOINT3.md` section 6.

| Row | Verdict | Key measured values | Evidence |
|---|---|---|---|
| A — Baseline | PASS | No tag moved. Production solver (`resistance/`) unchanged. The GUI integrates the Explorer through a workflow selector | `CHECKPOINT3.md` §1, §10 |
| B — Analytical networks | PASS | CP1 N1–N6 | `checkpoint1/evidence.json` |
| C — Exact slicing | PASS | S vs M ≤ 1.3e-11; 1/2/4/8 slices in x and y | `checkpoint2/s3.json` |
| D — Physical contacts and independent reference | PASS | Refined M vs FVM: three-cut −0.035 % (finest, measured) / −0.0153 % (Richardson, corrected); L-path −0.032 % / +0.0064 % (target ≤ 0.5 %). Fine-mesh three-cut side pair m5_6.5–top_3.9 FAILED / UNRESOLVED. Per-cut currents ≤ 1.6e-4·I. Contact size 1.66 % vs mesh 0.051 % | `checkpoint3/closeout.json`, `checkpoint3/closeout_corrected_v2.json`, `checkpoint2/s1.json`, `ERRATA.md` E1 |
| E — Generality and refusal | PASS | 3 profiles; unknown thickness gives J NOT_AVAILABLE, with K and R available; 7/7 invalid selections refused; wrong profile with compatible IDs documented as undetectable | `checkpoint3/closeout.json` C4, C5 |
| F — Candidate coverage and ranking | PASS | 9 CP2 pilots plus GUI exhaustive (66 pairs) and map (23 queries). Refused, open and cancelled pairs are never ranked; CANCELLED is never OPEN | `checkpoint2/*`, `checkpoint3/gui_session/` |
| G — Performance | PARTIAL PASS | M 0.018–0.084 s per pair (≤ 29k rows). Preflight estimate/measured 1.10–1.27. NG50 full-M runtime 6.9 s is an **extrapolation**. Single-machine timings; OS peak RSS partly missing in CP2 | `checkpoint3/cp2_accounting.json`, `preflight_calibration.json` |
| H — GUI and handoff | PASS (scripted evidence + focused usability verification) | 14 row-H items in real KLayout sessions. The closeout found the panel layout defect behind the blank screenshot area (buttons 640 × 480) and fixed it; all 17 listed controls are laid out and reachable; Explorer scope statements checked. Hands-on acceptance not performed (not a gate) | `checkpoint3/gui_session/`, `closeout/gui_usability/`, `ERRATA.md` E4 |
| I — Conditional nonlinear | DEFERRED | Corrected proposal only | `WP5_NONLINEAR_PROPOSAL.md` |
| J — Conditional ML | DEFERRED | — | — |
| K — Final regression | PASS | 781 passed + 8 subtests, 0 failed / errors / skipped (4744f6e, code of 9dc5d3a); PSP runtime AVAILABLE | `checkpoint3/regression/` |

## 3. Main scientific results

1. **Effective resistance needs the full voltage solve.**
   - Shortest-path and "all candidates shorted" give wrong rankings (CP1 counterexamples).
   - The common-mesh pair solve reproduces production exactly when the candidate sets are equal (≤ 8e-12).
   - Otherwise, the difference to the production mesh is ≤ 5.4e-4 (CP2). On the CP3 GUI pair it was 6.0e-6.
2. **Discretisation is small and empirically controlled.**
   - Fixed-footprint refinement over three levels converges monotonically, with observed orders 1.16 (re-entrant
     L-path) and 1.48 (three-cut).
   - The finest level is within 0.035 % of the independent FVM (measured). The corrected empirical Richardson
     estimates are within 0.016 % (three-cut) and 0.007 % (L-path).
   - One three-cut side pair at h = 0.026 failed the production factorisation acceptance check (residual
     1.46e-10 > 1e-10). It is reported FAILED, not relaxed.
3. **Footprint size is a modelling choice that dominates mesh error.**
   - Halving the terminal side changes R by 1.66 %; halving h changes it by ≤ 0.051 %.
   - Rankings with different footprints, planes or access sets are therefore never mixed.
4. **The candidate filter does not change the physics.**
   - Every profile conductor and cut in the connected components of the candidates is meshed.
   - On a synthetic Metal1/Metal2 case, changing the searched layers leaves the operator and R unchanged
     (1.4066398 Ω).
   - The parallel path is included: Metal1 alone gives 2.0393593 Ω.
5. **Passive is passive.**
   - Pairs that need the semiconductor are OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
   - No MOS role is inferred.
   - The lowest passive resistance does not imply the lowest R_ON (WP5).

## 4. Limitations (consolidated)

The detailed list is in `CHECKPOINT3.md` section 9 and `CHECKPOINT2.md` section 10.

**Scientific restrictions of the accepted passive Explorer**
- PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL only.
- Contact-interface resistance NOT_MODELLED.
- No semiconductor conduction.
- No Explorer EM signoff.
- No silicon, DRC/LVS or manufacturability claim.
- Near ties and convergence estimates are empirical.
- A wrong profile with matching layer IDs cannot be detected.
- Performance evidence comes from a single machine.

**Approximated**
- Preflight estimates.
- Richardson extrapolations.
- The near-tie tolerance (empirical).
- The CP2 NG50 full-M runtime (extrapolated).

**Singularity-sensitive**
- Local K/J peaks at footprint and corner edges. They are flagged; converged R does not mean converged local fields.

**Not modelled or unsupported**
- Contact-interface resistance.
- The semiconductor path.
- Nonlinear device behaviour.
- EM screening of Explorer results.
- MOS role inference.

**Not detectable**
- A wrong profile or value set whose layer IDs match the layout.

**Partial evidence**
- P3, P4 and P7 stay PARTIAL PASS in CP2. P4 is resolved by the CP3 refinement; its CP2 verdict is unchanged.
- OS peak RSS is missing for CP2 s1–s6.
- Row H is scripted, not hands-on.
- Timings come from one machine.

**Private evidence**
- `drain_bus_probes` is in the private repository only.

**Solver conditioning**
- The production factorisation acceptance can refuse fine, ill-conditioned common meshes (one case). A remedy changes
  production solver code and needs a directive.

## 5. Budgets

| Checkpoint | Ledger | Use |
|---|---|---|
| CP2 | `checkpoint2/ledger.json` | Closed. RHS 24 788 / 25 000, assemblies 21 / 24, refined references 3 / 3 (aborted) |
| CP3 | `checkpoint3/ledger.json` | Assemblies 12 / 16, direct solves 84 / 300, production 5 / 12, map queries 23 / 63, compute 52 s / 7 200 s; no refusal and no RSS abort |
| Final closeout | `closeout/ledger.json` | Assemblies 3 / 3, direct solves 4 / 8, production 1 / 2, map 0, compute 5.5 s / 600 s; method M only; no electrical rerun for the Richardson correction |

## 6. Review package

`docs/SA-011/SA-011_review.zip` contains the SA-011 reports, guide, proposal, directive records and the evidence folders
`checkpoint1–3`. Its SHA-256 manifest is `SA-011_review_MANIFEST.json`, inside the zip and next to it.
`SA-011_review.zip.sha256` gives the hash of the zip itself.

**Traceability.** This package supersedes the CP3 package:
- commit 3291133, `SA-011_review.zip`;
- sha256 d21647da0ca1bc5ff13bbf78bd2ed0f5d5572e0d75e82e5d58ece9a8294d7e39.

The new manifest records it as `previous_package`. Every JSON and XML file in the package parses
(`tools/sa011/check_package_parse.py`).

## 7. Final closeout (decision `SA-011_final_passive_acceptance.md`)

| Item | Verdict | Measured value | Evidence |
|---|---|---|---|
| s.2 Richardson correction | PASS | Corrected: three-cut p 1.48489, 2.2623942 Ω (−0.0153 % vs FVM); L-path p 1.15827, 0.3596375 Ω (+0.0064 %). The synthetic exact-limit test recovers the limit to 1e-12 relative. CP1 is not affected; the SA-009 FVM helper is correct | `checkpoint3/closeout_corrected_v2.json`, `tests/test_sa011_convergence.py`, `ERRATA.md` E1 |
| s.3 Evidence formatting | PASS | summary.json valid, values unchanged; 34 JSON + 3 XML files parse, 0 failures | `checkpoint3/regression/summary.json`, `ERRATA.md` E2 |
| s.4 Layer vs electrical domain | PASS (documentation error, no code defect) | Same operator identity and R 1.4066398 Ω for filters [Metal1] and [Metal1, Metal2]; Metal2 and 12 vias meshed; Metal1 alone 2.0393593 Ω | `closeout/layer_domain.json`, `tests/test_sa011_layer_domain.py`, `ERRATA.md` E3 |
| s.5 Focused GUI usability | PASS | Cause: a layout defect, not the harness or the scroll area. Layouts without a Python reference were deleted by the binding, so the buttons measured 640 × 480. After the fix, all 17 listed controls are laid out and visible in the scroll viewport. The recorded map payload was re-applied (same operator digest, 23 rows). Selected-pair verification: common mesh 0.10209870 Ω vs production 0.10209808 Ω (6.0e-6). Explorer scope line and capability text checked; manual mode unchanged; save/load/export pass | `closeout/gui_usability/`, `ERRATA.md` E4 |
| s.6 Budget | PASS | See section 5. Electrical assembly is unchanged, so the full regression was not repeated; targeted tests: 111 passed | `closeout/ledger.json` |
| s.9 WP5 correction | PASS | Passive D–S resistance is OPEN. The proposal now uses separate drain and source access screens under prescribed finger currents, then matched-current FEM-PSP verification | `WP5_NONLINEAR_PROPOSAL.md` |

The screenshots in `closeout/gui_usability/` are renders of the KLayout window. Desktop captures are deliberately not
used: they would record other applications' windows.
