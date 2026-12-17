Scientific Assessor decision — SA-011 Checkpoint 2 acceptance and Checkpoint 3 authorisation
1. Acceptance
Checkpoint 2 is accepted within its demonstrated passive linear DC scope.
Accepted local references:

* Implementation: 23fa1ac
* Campaign and evidence: 6686a6d
* Checkpoint 2 report: 45f6455

The reported same-mesh equivalence, partition invariance, independent FVM comparisons, conservation, finite-contact ranking and real-layout workflows provide sufficient evidence to proceed.
Retain P3, P4 and P7 as PARTIAL PASS. Unknown-thickness verification and the other unexecuted acceptance requirements remain open.
Record this decision in:
docs/directives/SA-011_checkpoint2_acceptance_and_checkpoint3.md
Continue directly on sa011-resistance-explorer. No additional implementation-plan approval is required.
2. Computational backend decision
M — repeated direct pair solves on a reusable common mesh — is the default and initially the only user-facing Explorer backend.
Preserve F and S as research implementations with their existing tests and evidence.
Do not remove their code or promote them as faster production methods.
Do not perform another F/S performance campaign. No new contact-response RHS campaign is authorised.
The existing 5,000-contact-row bound was principally motivated by F response storage. Do not silently relax the historical CP2 ledger. For the new M-only workflow, define appropriate mesh, footprint and memory preflight limits without artificially shrinking the user's contact geometry.
Correct the following reporting ambiguities using existing evidence:

* Separate attempted pair queries, connectivity classifications, actual electrical solves and backend assignments in the NG50 map.
* Distinguish F/M subset comparisons from full equal-coverage comparisons.
* Identify the estimated full M runtime for NG50 as an extrapolation from three measured checks.
* Do not claim that every F result has an independently measured M reference where only spot checks were performed.
* Keep the measured coarse-mesh FVM discrepancies distinct from a new refined Explorer validation.

3. Implement WP4 — Resistance Explorer GUI
Integrate the passive Explorer into the existing KLayout extractor.
Provide a mode selector:

* Manual probes (existing default)
* Resistance Explorer

Preserve the accepted manual extraction behaviour, settings, numerical results and rc6 lifecycle protections.
The Explorer must provide:
A. Scope and configuration:

* Explicit source cell and hierarchy.
* Technology profile and electrical value set.
* Mesh parameters.
* Finite contact dimensions in physical units.
* Conductor-layer filters.
* Admissible A/B access sets.
* Candidate pitch, minimum separation and exclusion regions.
* Optional existing markers, labels and manual candidates.

B. Candidate discovery and preview:

* Candidate overlays with stable identities.
* Candidate table containing origin, layer, footprint, access set and validity.
* Reasoned rejected and unsearched records.
* Preview without changing the source GDS or committing electrical terminal constraints.

C. Evaluation modes:

* Exhaustive finite candidate-pair evaluation.
* Role-restricted A/B evaluation.
* Reference-to-candidate resistance map.

The user must see the candidate count, requested pair count, estimated workload and configured limits before computation.
D. Results:

* Verified passive effective resistance.
* Pair classifications and statuses.
* Numerical residuals and provenance.
* Near-tie groups with the stated tolerance basis.
* Explicit separation of disconnected, invalid, overlapping, equivalent, unsearched and cancelled queries.

Never rank a refused pair or report an unsearched pair as OPEN.
The result must state that ranking applies only to the declared finite candidate set, physical contact convention and electrical scope.
E. Visualisation:

* Discrete resistance values over evaluated candidate footprints.
* Reference-candidate highlighting.
* Layer-specific map display and resistance colour scale with units.
* OPEN and invalid states represented separately.
* No unverified interpolation across conductors or disconnected components.
* Selection of a candidate or pair by table and layout interaction.

F. Selected-pair verification and handoff:

* Reverify a selected pair through the existing production manual extraction.
* Use a derived layout copy or equivalent existing safe mechanism for finite probe markers.
* Preserve exact physical footprints, layers, profile and reference planes.
* Show common-mesh and production results separately.
* Report differences as measured differences, not automatically as proven discretisation error.
* Reconstruct selected-pair potential, sheet-current density, via currents and loss contributions.
* Reuse the production field viewer and its singularity warnings.
* Return safely to manual mode.

G. Save, load and export:

* Versioned Explorer configuration.
* Machine-readable candidate and pair tables.
* Resistance-map and selected-pair exports.
* Complete source, profile, mesh and footprint provenance.
* Explicit coverage, verification status and limitations.

Do not modify existing saved manual configuration semantics.
4. Scientific presentation requirements
Always label Explorer results PASSIVE_LINEAR and PAIR_EQUIPOTENTIAL.
Do not display them as transistor R_DS(on), differential resistance or full device on-resistance.
Distinguish:

* Effective resistance.
* Excitation-dependent slice loss contributions.
* Individual route resistance, if separately available.
* MOSFET operating-point resistance.

Unknown physical contact-interface resistance remains NOT_MODELLED.
Passive connectivity is not semiconductor connectivity.
If the production recogniser can safely identify OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH, reuse that diagnostic. Otherwise report passive DISCONNECTED with an explicit statement that semiconductor conduction is not modelled.
Do not infer MOS terminal roles from metal overlap.
Keep rankings with different footprints, reference planes or access resources separate unless their physical comparability is established.
Near-tie tolerances are empirical comparison thresholds, not certified uncertainty intervals.
No EM PASS, DRC/LVS PASS or manufacturability claim may be inferred solely from valid Explorer candidates or low resistance.
5. Worker and GUI lifecycle
Reuse the existing external KLayout worker architecture.
No expensive discovery, assembly or solve may block the GUI thread.
Provide:

* Progress reporting by phase and pair count.
* Bounded resource preflight.
* Streaming pair records.
* Responsive cancellation.
* Explicit partial-result status.
* Safe handling of worker failures.
* Cleanup of owned process trees.

Preserve all rc6 Close, Clear, Help, minimise, maximise, geometry-persistence and shutdown protections.
Closing or minimising the window must not cause automatic overlays or view activation when a job completes.
Switching modes or source layouts must release graphical state safely.
Use frozen analysis inputs and exact source snapshots. Detect unsaved in-memory geometry edits as well as file changes.
Any change of source geometry, cell/hierarchy, profile content, electrical value set, mesh parameters or contact definitions must invalidate incompatible cached operators and results.
Verify freshness at completion, reuse, Draw, Export and manual handoff.
Retain the post-file-dialog export checks introduced during rc6.
Do not overwrite source GDS files.
6. Targeted scientific closeout
A new small M-only verification budget is authorised to address the outstanding CP2 gaps.
Perform:

1. Fixed-footprint common-mesh refinement on the GF180 asymmetric three-cut fixture and one selected irregular or re-entrant layout. Reuse existing coarse results where the complete configuration matches. Use at most three mesh levels per case.
2. Compare with the existing independent FVM references where the boundary/contact models are compatible. Target <= 0.5% refined agreement.
3. A small contact-footprint sensitivity example with three declared finite footprint sizes. Keep these as distinct experiments and separate contact-size effects from mesh effects.
4. Unknown-thickness and unsupported-capability tests on an imported profile. Passive resistance and sheet-current density may remain available; volumetric current density requires documented thickness.
5. Explicit fail-closed behaviour for invalid, incompatible or unsupported technology selections. Document that a wrong profile with compatible layer identifiers cannot always be detected automatically.

Use existing historical references without modifying them.
These tests do not require a repeat of CP2.
7. Additional Checkpoint 3 resource budget
New cumulative limits, separate from the closed CP2 ledger:

* 16 new real-layout common-mesh assemblies.
* 300 direct electrical pair solves, including refinement, GUI verification and selected-pair field recovery.
* 12 new production manual reference extractions, counted separately.
* At most three mesh levels per refinement case.
* One GUI map with up to 64 candidates and 63 reference-to-candidate queries.
* Small exhaustive GUI cases with at most 16 candidates and 120 unordered pairs.
* 6 GiB preflight additional memory estimate.
* 8 GiB hard additional worker RSS limit.
* 30 minutes per scientific fixture run.
* 2 hours additional scientific compute.

Keep the two-million-node assembly bound unless a smaller limit is required by the measured resource preflight.
Use M only for new Explorer electrical evaluations.
Do not rerun NG200/NG1000, launch a new optimiser campaign or introduce new F response evaluations.
Count failed and aborted attempts against the new ledger. Reuse cached or already verified payloads for repeated lifecycle and rendering tests.
Routine synthetic unit tests and the final established repository regression are outside this small scientific campaign ledger, but must be reported separately and must not launch unintended campaigns.
8. GUI acceptance and regression
Complete original acceptance row H through an actual KLayout scripted session covering:

* Existing manual extraction.
* Explorer discovery on an unlabelled supported layout.
* Candidate preview.
* Exhaustive ranking.
* Reference-to-candidate map.
* Selected-pair verification and field drawing.
* Clear and layer restoration.
* Save/load and export.
* Partial results and cancellation.
* Source geometry edits and profile changes.
* Stale-result refusal.
* Mode switching and return to manual extraction.

Use actual KLayout APIs and process lifecycle where practical, rather than only testing mocked GUI states.
Distinguish scripted native interaction from independent hands-on acceptance. Three-member manual acceptance is not a blocking gate under the revised project policy.
Use isolated KLayout homes and copied layouts.
After implementation and targeted verification, run one complete final regression of tests/ and Testing/ on the final recorded implementation commit.
Include the existing SA-010, rc6 GUI, profile, electrical, installation and rollback regressions.
Verify the official PSP runtime availability. No new standalone nonlinear candidate campaign is authorised.
Record the complete test collection, results, warnings, runtime, provenance and source/evidence integrity.
9. Conditional nonlinear extension
Prepare a concise WP5 proposal based on the implemented passive Explorer.
Explain how passive access screening could support SG13G2 LV NMOS terminal configurations while preserving matched external reference planes, bias, contact resources and device geometry.
Define the future full nonlinear verification procedure and the limited candidate-evaluation budget.
The proposal must recognise that the lowest passive access resistance is not necessarily the lowest nonlinear operating-point R_ON.
Do not implement the nonlinear extension or run new PSP candidate evaluations at this checkpoint.
Defer ML. The CP2 measurements do not establish a need for ML acceleration in the current production scope.
10. Deliverables
Submit:

* CHECKPOINT3.md and consolidated SA-011 REPORT.md.
* Functional KLayout Resistance Explorer.
* Targeted refinement and capability-gate results.
* Corrected CP2 query and performance accounting.
* GUI verification logs and actual screenshots.
* Example candidate tables, resistance matrices and maps.
* Selected-pair manual verification and reconstructed field evidence.
* Save/load and export examples.
* Resource ledger and cancellation evidence.
* Final complete regression and PSP verification.
* Updated original A–K acceptance matrix.
* Concise user guide with an end-to-end practical example.
* Conditional WP5 nonlinear-extension proposal.
* Exact local commit hashes and changed-file inventory.
* Compact SA-011_review.zip with a SHA-256 manifest.

Local implementation, test, documentation and evidence commits are authorised.
No additional planning approval is required.
No remote push, merge into develop, milestone tag, release, SA-012 implementation, nonlinear campaign or ML training is authorised.
Stop at the final passive SA-011 scientific review gate.
The immediate objective is a useful, robust passive Resistance Explorer that project members can operate through KLayout, without unnecessary additional research into alternative computational backends.
