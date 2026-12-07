# SA-011 consolidated report: passive Resistance Explorer

**Date and scope**
- Date: 2026-12-07.
- Branch: `sa011-resistance-explorer` (local only; not pushed, not merged, not tagged).
- Directive: `docs/directives/SA-011.md`, plus the decisions recorded in `docs/directives/SA-011_*.md`.
- Checkpoint reports:
  - `CHECKPOINT1.md` (accepted);
  - `CHECKPOINT2.md` (accepted; P3, P4, P7 PARTIAL PASS);
  - `CHECKPOINT3.md` (this gate).
- **Final passive SA-011 scientific review gate: work stops here.**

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

**5. WP5 proposal** for a future nonlinear verification of passive shortlists (`WP5_NONLINEAR_PROPOSAL.md`; not
implemented).

User documentation: `USER_GUIDE.md`, with an end-to-end example on PS_NG10.

## 2. Final acceptance matrix (original directive s.9)

The detail of each row is in `CHECKPOINT3.md` section 6.

| Row | Verdict | Key measured values | Evidence |
|---|---|---|---|
| A — Baseline | PASS | No tag moved. Production solver (`resistance/`) unchanged. The GUI integrates the Explorer through a workflow selector | `CHECKPOINT3.md` §1, §10 |
| B — Analytical networks | PASS | CP1 N1–N6 | `checkpoint1/evidence.json` |
| C — Exact slicing | PASS | S vs M ≤ 1.3e-11; 1/2/4/8 slices in x and y | `checkpoint2/s3.json` |
| D — Physical contacts and independent reference | PASS | Refined M vs FVM: three-cut −0.035 % (finest) / −0.054 % (Richardson); L-path −0.032 % / −0.070 % (target ≤ 0.5 %). Per-cut currents ≤ 1.6e-4·I. Contact size 1.66 % vs mesh 0.051 % | `checkpoint3/closeout.json`, `checkpoint2/s1.json` |
| E — Generality and refusal | PASS | 3 profiles; unknown thickness gives J NOT_AVAILABLE, with K and R available; 7/7 invalid selections refused; wrong profile with compatible IDs documented as undetectable | `checkpoint3/closeout.json` C4, C5 |
| F — Candidate coverage and ranking | PASS | 9 CP2 pilots plus GUI exhaustive (66 pairs) and map (23 queries). Refused, open and cancelled pairs are never ranked; CANCELLED is never OPEN | `checkpoint2/*`, `checkpoint3/gui_session/` |
| G — Performance | PARTIAL PASS | M 0.018–0.084 s per pair (≤ 29k rows). Preflight estimate/measured 1.10–1.27. NG50 full-M runtime 6.9 s is an **extrapolation**. Single-machine timings; OS peak RSS partly missing in CP2 | `checkpoint3/cp2_accounting.json`, `preflight_calibration.json` |
| H — GUI and handoff | PASS (scripted) | 14 row-H items in real KLayout sessions; one defect found and fixed. Hands-on acceptance not performed (not a gate) | `checkpoint3/gui_session/` |
| I — Conditional nonlinear | NOT RUN | Proposal only | `WP5_NONLINEAR_PROPOSAL.md` |
| J — Conditional ML | NOT RUN | Deferred | — |
| K — Final regression | PASS | 781 passed + 8 subtests, 0 failed / errors / skipped (4744f6e, code of 9dc5d3a); PSP runtime AVAILABLE | `checkpoint3/regression/` |

## 3. Main scientific results

1. **Effective resistance needs the full voltage solve.**
   - Shortest-path and "all candidates shorted" give wrong rankings (CP1 counterexamples).
   - The common-mesh pair solve reproduces production exactly when the candidate sets are equal (≤ 8e-12).
   - Otherwise, the difference to the production mesh is ≤ 5.4e-4 (CP2). On the CP3 GUI pair it was 6.0e-6.
2. **Discretisation is small and empirically controlled.**
   - Fixed-footprint refinement over three levels converges monotonically, with observed orders 1.16 (re-entrant
     L-path) and 1.48 (three-cut).
   - The finest level is within 0.035 % of the independent FVM.
   - One three-cut side pair at h = 0.026 failed the production factorisation acceptance check (residual
     1.46e-10 > 1e-10). It is reported FAILED, not relaxed.
3. **Footprint size is a modelling choice that dominates mesh error.**
   - Halving the terminal side changes R by 1.66 %; halving h changes it by ≤ 0.051 %.
   - Rankings with different footprints, planes or access sets are therefore never mixed.
4. **Passive is passive.**
   - Pairs that need the semiconductor are OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
   - No MOS role is inferred.
   - The lowest passive resistance does not imply the lowest R_ON (WP5).

## 4. Limitations (consolidated)

The detailed list is in `CHECKPOINT3.md` section 9 and `CHECKPOINT2.md` section 10.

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

## 6. Review package

`docs/SA-011/SA-011_review.zip` contains the SA-011 reports, guide, proposal, directive records and the evidence folders
`checkpoint1–3`. Its SHA-256 manifest is `SA-011_review_MANIFEST.json`, inside the zip and next to it.
`SA-011_review.zip.sha256` gives the hash of the zip itself.
