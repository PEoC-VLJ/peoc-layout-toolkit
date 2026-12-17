# Scientific Assessor decision — SA-013 pilot assessment, WP6 implementation and integrated release preparation

(Recorded verbatim as received, 2026-12-11.)

1. Pilot acceptance
The bounded SA-013 multilayer pilot is accepted within its reported geometry, numerical and model scope.
Accepted local branch tip: 22dafaf.
Accept:

* Exact reference reproduction at the evaluated operating points.
* The negative O50 Contract A result.
* The bounded Contract B resistance improvements.
* Six scoped DRC/LVS bundles with reported clean device/routing DRC and LVS match.
* The 80-test targeted regression.
* Reported resource-budget compliance.

The real-device nonlinear adjoint remains provisionally accepted pending the conservation verification below.
The assessor has received the complete progress report but not the actual SA-013 review ZIP or field-data ZIP. Archive integrity and raw numerical records have therefore not been independently verified.
Record this decision in:
docs/directives/SA-013_pilot_assessment_and_wp6_authorisation.md
2. Preserve the completed scientific campaign
Preserve the original 39/41 attempt ledger, all evaluated geometries, raw records, rejected proposals, original conservation failures and DRC/LVS evidence.
Do not reopen Contract A or B optimisation.
Do not launch a new search, GP campaign or resource-expansion experiment.
O25 A6 and CTRL were rejected by the numerical preparation path. Their electrical performance is undetermined.
Do not describe numerical preparation failure as proof of physical infeasibility or inferior electrical performance.
The negative O50 result does not establish global optimality.
3. Correct scientific reporting
Using existing numerical records only:

* Identify the exact mesh basis of each Contract B improvement.
* Recalculate the interaction terms using comparable operating points and numerical settings.
* Distinguish same-mesh repeatability, regenerated-layout variation and paired mesh sensitivity.
* Do not claim interaction effects are below numerical noise without supporting evidence.
* Retain the absence of a complete fine-mesh interaction comparison.
* Resolve the discrepancy between the reported unresolved Metal3 and Metal2 EM cross-sections.
* Preserve actual EM statuses, known violations and unresolved required checks.
* Report the precise resource increments and improvements per additional resource.

Do not manufacture more favourable results by changing historical records.
4. Final adjoint verification
First attempt to reconstruct the required verification from retained states:

* Perturbed nonlinear residual.
* Actual drain current.
* Recovered KCL.
* Passive power using the perturbed conductance values.
* Four-terminal energy conservation.
* Adjoint-system residual.

Apply the existing numerical acceptance criteria.
Recovering V_DS/I_D alone does not establish verified finite-difference reference results.
If retained states are insufficient, up to two corrective operating-point attempts are conditionally authorised within the existing cumulative 41-attempt ceiling.
Before any such attempt:

* Demonstrate consistent perturbation handling in synthetic tests.
* Preserve the original failed records.
* Verify that the remaining adjoint and diagnostic allocations are available.
* Record the purpose of both attempts.
* Maintain the original geometry, mesh, perturbation parameterisation, official PSP model and solver tolerances.
* Remain within the original cumulative time, memory and disk limits.

No additional attempt beyond 41 is authorised.
If corrected verification passes, accept the real-device adjoint as a local numerically approximated derivative with respect to Metal1 sheet-resistance scaling.
If verification cannot be completed, preserve PROVISIONAL status.
Neither outcome establishes a verified geometric shape derivative.
Failure to close the optional adjoint experiment does not prevent integration of the independently verified multilayer functionality.
5. Mesher-conformity defect
Preserve the minimal reproducible FOOTPRINT_MISMATCH case.
Confirm the distinction between:

* Physical geometry legality.
* Contact and landing semantics.
* Numerical footprint conformity.
* Electrical solve status.

Perform a focused source audit and synthetic diagnostic tests if useful.
Do not relax conformity tolerances, move legal vias merely to satisfy the mesher, or silently modify physical resource budgets.
A broad production mesher redesign is not authorised within SA-013.
Keep affected geometries unavailable for electrical ranking, with a precise diagnostic.
A fail-closed, documented limitation is acceptable for the integrated release.
6. WP6 — Implement Multilayer & Via Co-design
Continue locally on sa013-multilayer-via-codesign.
Add a separate user-facing workflow while preserving:

* Manual probes.
* Existing Metal3 optimisation.
* Passive Resistance Explorer.
* Device + Metal3 co-design.

Limit the initial implementation to the supported audited SG13G2 LV NMOS layout families and legal routing recipes.
Do not imply arbitrary imported layouts can be regenerated or optimised safely.
Provide:
A. Configuration

* Reference organisation and exact geometry identity.
* Fixed active-device structures.
* Explicit Contract A or Contract B selection.
* Per-layer/per-net area budgets.
* Per-type/per-net via budgets.
* Fixed reference planes and physical envelope.
* Supported model and profile scope.
* Actual operating point and mesh settings.

B. Candidate generation

* Deterministic analytical allocation.
* Legal physically constrained proposals.
* Separate fixed-resource and expanded-resource candidates.
* Explicit rejection and unsupported-case diagnostics.
* Resource delta and geometry preview.

C. Evaluation and results

* Matched-current nonlinear electrical evaluation.
* Separate resistance and scoped EM rankings.
* Known violations and unresolved checks.
* Individual loss contributions.
* Predicted versus measured changes.
* Exact provenance and numerical status.

D. Field and sensitivity analysis

* Reuse existing current-density and power-loss viewers.
* Add supported sensitivity representations.
* Distinguish exact passive sensitivities, frozen-current screening indicators and verified or provisional nonlinear derivatives.
* Do not label loss maps as exact nonlinear sensitivity maps.

E. Export

* Non-destructive selected-candidate GDS export.
* Exact resource and geometry manifest.
* Electrical and validation provenance.
* Machine-readable result export.

Only exact verified candidate geometries may inherit historical scoped DRC/LVS evidence.
New operational candidates must retain their actual verification status.
7. Operational safeguards
Reuse all accepted rc6, SA-011 and SA-012 protections.
In particular:

* Independent operational accounting.
* Closed scientific campaign ledgers remain immutable.
* External workers and responsive cancellation.
* Available-memory, disk and timeout safeguards.
* Process-tree cleanup.
* Frozen input configurations.
* In-memory and on-disk geometry freshness.
* Safe completion, Draw, Clear, Export and mode switching.
* Fail-closed handling of unsupported profile, geometry and device selections.

Do not repeat the exhausted-scientific-ledger defect identified during SA-012.
Normal user evaluation must not depend on remaining historical campaign allocations.
Use verified existing payloads and stubbed jobs for GUI testing. No new standalone electrical GUI campaign is authorised.
8. Final SA-013 verification
Run targeted sensitivity, resource-allocation, geometry, worker and GUI regressions.
Perform a short native scripted KLayout acceptance session using existing payloads and controlled stub jobs.
After completing implementation, run one complete final regression of tests/ and Testing/ on the recorded implementation commit.
Verify:

* Official PSP runtime availability.
* Accepted SA-010, SA-011 and SA-012 behaviour.
* Existing installation and delivery regressions.
* Source and historical evidence integrity.
* Complete JUnit and diagnostic output.

Do not conceal failed tests or enter an unrestricted rerun loop.
Independent three-member manual acceptance remains optional.
9. Review package and durable evidence
Submit:

* Consolidated REPORT.md and explicit errata.
* Final scientific acceptance matrix.
* WP6 implementation and actual GUI screenshots.
* Practical user guide.
* Corrected adjoint verification or explicit provisional status.
* Updated resource ledger.
* Full regression records.
* Exact local commit hashes and source-change inventory.
* Actual compact SA-013 review ZIP and SHA-256 manifest.

The previous 174-member review ZIP must be supplied to the assessor, not merely referenced by a workstation path.
Preserve the original review archive and field-data archive.
The reported 493 MB field archive must have a durable verified backup and a committed cross-reference manifest.
Do not add the entire large binary archive to ordinary Git history without reviewing repository-size and storage implications.
Provide a compact representative numerical and field subset for independent scientific review.
10. Conditional repository integration
After successful WP6 verification and a clean full regression:

* Confirm clean local state and live remote references.
* Reconcile the current origin/develop revision 551a9ca with the previously accepted baseline.
* Verify a recoverable pre-integration Git bundle.
* Perform a privacy and credential review.
* Merge SA-013 into develop using --no-ff.
* Preserve all accepted historical evidence and previous tags.
* Run applicable integration tests.
* Create an annotated scientific checkpoint tag named sa013-multilayer-codesign after collision checks.
* Publish develop and that explicit scientific tag.
* Verify complete ancestry from published develop.
* Retire the local SA-013 feature branch safely using git branch -d.

These operations are conditionally authorised without an additional planning checkpoint.
Do not modify main or create a release tag during this integration.
11. Team access
The reported live remote check confirms:

* origin/develop: 551a9ca.
* Accepted SA-011 and SA-012 implementations are reachable.
* origin/main: 15332ca, v0.5.0rc6.
* SA-013 remains local.

Provide the actual TEAM_ACCESS.md separately to the project owner now.
Ensure that the collaborator instructions are available from an accepted branch or a standalone document, rather than only from the unpublished SA-013 branch.
Do not make collaborators responsible for scientific acceptance testing.
12. Prepare integrated rc7 release
Following successful SA-013 integration, prepare the release candidate scope for v0.5.0rc7.
Include:

* Accepted SA-011 Resistance Explorer.
* Accepted SA-012 Device + Metal3 co-design.
* Accepted SA-013 Multilayer & Via Co-design.
* Verified sensitivity functionality.
* Existing passive, nonlinear, field and EM workflows.
* Explicit limitations and unsupported configurations.

Review experimental SA-010 GP functionality and provisional adjoint functionality separately. Neither should become an unrestricted production default.
Prepare release packaging, version metadata, installation/update instructions, rollback verification, dependency manifests and checksums.
Review redistribution rights and exclude restricted layouts or evidence as required.
The source repository remains private.
Prepare the release proposal but do not merge the release into main, create v0.5.0rc7 or publish a GitHub Release until the release candidate has been reviewed.
13. Website coordination
The public website remains a separate repository.
Prepare the final SA-013 scientific content update after implementation verification, using publication-approved evidence.
Do not advertise the provisional adjoint result as a fully verified derivative.
Distinguish fixed-resource and expanded-resource results.
Preserve the documented EM limitations.
Do not publish rc7 installation instructions as a released version before actual release publication.
14. Progression
Proceed directly with the authorised focused closeout and WP6 implementation.
No further optimisation research, SA-014 implementation, dynamic extraction, TTC synthesis or ML campaign is authorised at this stage.
Submit the completed SA-013 software verification, integration evidence and integrated rc7 release proposal together.
The immediate objective is to make the accepted scientific developments available in reliable, usable software for the project team.
