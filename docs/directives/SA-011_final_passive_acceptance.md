Scientific Assessor decision — SA-011 final passive acceptance and development continuation
1. Scientific acceptance
The passive Resistance Explorer is scientifically accepted within its demonstrated scope, subject to the focused closeout conditions below.
Accepted references:

* Final implementation: 9dc5d3a
* Tested commit: 4744f6e
* Submitted branch tip: 3291133

The assessor independently inspected the submitted SA-011_review.zip, verified ZIP integrity, its SHA-256, all 63 manifest entries, the original directive hash, numerical records, JUnit XML, GUI session records and screenshots.
The reported full regression of 781 tests and 8 subtests, with zero failures, errors or skips, is accepted.
Retain:

* Row G: PARTIAL PASS.
* Row H: scripted evidence; final focused usability verification required.
* Rows I and J: DEFERRED.
* The failed fine-mesh three-cut side pair: FAILED / UNRESOLVED.

Independent hands-on group acceptance is not a blocking gate.
Record this decision in:
docs/directives/SA-011_final_passive_acceptance.md
2. Correct Richardson extrapolation
The assessor independently recalculated the values from checkpoint3/closeout.json.
For refinement ratio 2, use:
p = log2(abs((R_coarse - R_medium)/(R_medium - R_fine)))
R_extrapolated = R_fine + (R_fine - R_medium)/(2**p - 1)
The current implementation uses the wrong correction sign.
Corrected A-B reference values:
Three-cut:

* p = 1.4848919940491634
* R_extrapolated = 2.2623941988712217 ohm
* Relative discrepancy vs FVM = -0.0152513031 percent

L-path:

* p = 1.1582690413779282
* R_extrapolated = 0.3596375495077516 ohm
* Relative discrepancy vs FVM = +0.0064416697 percent

Correct the post-processing function and all affected existing sequences.
Inspect whether the same helper or sign error affects CP1 or other SA-011 derived results. Do not silently overwrite previously accepted historical evidence.
Preserve the original records and raw resistance values. Record corrections through explicit errata or versioned corrected derived records.
Add a synthetic unit test with a known asymptotic limit and convergence order.
No electrical rerun is authorised for this correction.
3. Evidence formatting
checkpoint3/regression/summary.json contains invalid JSON escapes in Windows paths.
Correct its serialisation and verify that every JSON and XML file in the final review package parses successfully.
Do not change numerical values or test counts.
Preserve the original JUnit results.
4. Candidate-layer and electrical-domain semantics
USER_GUIDE.md states that only the searched conductor layers and their vias are meshed.
Verify whether this describes actual behaviour or is a documentation error.
Candidate-layer filters must not silently remove legitimate conducting paths through other layers.
Use a small synthetic multilayer reference case with two candidate footprints on one layer and a parallel path through another layer and vias.
Changing only the candidate-search filter, while preserving the same selected pair and full electrical domain, must not change its physical resistance problem.
If electrical-domain restriction is supported intentionally, it must be a separate explicit configuration, with visible scope, provenance and an appropriate warning.
Correct the documentation if the implementation already preserves the complete applicable electrical domain.
If a defect is confirmed, a narrowly scoped Explorer adapter/service correction is authorised. Preserve the existing production solver.
5. Focused GUI usability verification
The submitted discovery, exhaustive and map panel screenshots contain a large blank area, and the expected controls and candidate/pair tables are not visible.
Determine whether this is a screenshot-harness artefact, a scroll-area issue or an actual widget-layout defect.
Demonstrate that the following are accessible in the actual KLayout window:

* Candidate configuration.
* Discover and Preflight.
* Candidate table.
* Evaluation mode and reference selection.
* Evaluate and Cancel.
* Pair ranking table.
* Draw and selected-pair verification.
* Save, Load and Export.

Capture screenshots showing the actual visible controls and results.
Check that the Explorer mode does not display misleading inherited manual-mode operating-point or EM statements. Distinguish general profile capabilities from capabilities implemented specifically for the Explorer.
Minimal UI-only corrections are authorised.
Reuse existing verified payloads. Do not repeat the complete GUI campaign.
6. Restricted closeout budget
For the focused corrections only:

* At most 3 new common-mesh assemblies.
* At most 8 direct electrical pair solves.
* At most 2 production manual reference extractions.
* At most 10 minutes additional scientific compute.

Keep the existing memory and mesh limits.
Use method M only.
No new F/S campaign, standalone PSP campaign, ML, optimisation or device-wide map.
Do not change the production factorisation tolerance to address the failed side pair.
Run relevant targeted tests.
The accepted full regression need not be repeated for reporting, documentation or narrowly scoped presentation-only corrections.
If a material change to electrical assembly is necessary, run the affected production and Explorer regressions, and determine whether the final regression evidence must be refreshed before integration.
7. Final review package
Update the consolidated report, acceptance matrix, user guide and status.
Rebuild SA-011_review.zip and its SHA-256 manifest.
Retain traceability to the previously submitted review package.
Keep the scientific restrictions explicit:

* PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL.
* Unknown contact-interface resistance NOT_MODELLED.
* No semiconductor conduction in the passive Explorer.
* No Explorer EM signoff.
* No silicon, DRC/LVS or manufacturability claim.
* Empirical near ties and convergence estimates.
* Wrong-profile limitation.
* Single-machine performance evidence.

If the focused closeout checks pass, passive SA-011 is finally accepted without another intermediate approval cycle.
8. Integration into develop
After successful closeout:

* Verify local and live remote references.
* Verify a recoverable Git backup.
* Confirm all outgoing evidence is appropriate for the private repository.
* Commit the final corrections and acceptance evidence.
* Merge sa011-resistance-explorer into the current develop using --no-ff.
* Preserve all rc6 and SA-010 functionality and evidence.
* Verify the integration tree and applicable interaction tests.
* Create an annotated scientific checkpoint tag named sa011-passive-implementation, after collision checks, on the accepted SA-011 implementation/closeout commit.
* Publish develop and the explicit scientific checkpoint tag.
* Verify all 17 previous tags are unchanged.
* Verify the merged SA-011 branch history is reachable from published develop.

These operations are authorised conditionally on the stated verification gates.
No merge into main, no release tag or GitHub Release, no public repository publication.
The accepted rc6 release remains unchanged.
Retire the local SA-011 feature branch with git branch -d only after its complete ancestry is verified in develop. No force operation is authorised.
9. Defer WP5 and ML
Correct WP5_NONLINEAR_PROPOSAL.md.
Passive drain-to-source resistance is OPEN when the semiconductor is not modelled. Direct passive D-side x S-side resistance cannot serve as the proposed screening metric.
A future screen may evaluate drain and source access losses separately under explicitly prescribed finger-current distributions, followed by matched-current full FEM-PSP verification.
Retain the manual/reference configuration and physically equivalent external reference planes.
WP5 remains deferred. No nonlinear candidate campaign is authorised.
ML remains deferred.
10. Proceed to SA-012
After successful SA-011 integration, read the existing:
docs/directives/SA-012_directive.md
Recover its full scientific requirements and reconcile them with the current integrated develop baseline.
Prepare a focused SA-012 scientific implementation and experimental plan covering:

* Legal official-PCell finger organisation.
* Fixed total channel width W_tot and channel length L_ch.
* Variable finger count and finger width.
* Equivalent external reference planes and access resources.
* Fixed physical resource budgets.
* Uniform metallisation, analytical taper and joint finger/metallisation optimisation.
* Matched-current nonlinear PSP verification.
* Mesh uncertainty.
* EM feasibility and limitations.
* Area, loss and current-distribution metrics.
* Explicit computational evaluation budgets.

Keep the initial study focused on a small SG13G2 LV NMOS benchmark.
Do not execute the SA-012 nonlinear optimisation campaign until the scientific design-space definition and budget have been accepted.
Report the completed SA-011 integration and the SA-012 plan together.
Avoid another administrative checkpoint between the SA-011 closeout and SA-012 preparation.
