# Scientific Assessor decision — SA-013 final scientific acceptance and corrective regression authorisation

(Recorded verbatim as received, 2026-12-17.)

1. Scientific acceptance
The SA-013 scientific investigation is accepted within its demonstrated scope.
The assessor has reviewed the submitted REPORT.md and the complete progress record.
Accept:

* Corrected reference and resource accounting.
* Negative O50 Contract A results.
* Undetermined electrical performance of the rejected O25 Contract A candidates.
* Bounded Contract B improvements.
* Corrected interaction interpretation: NOT RESOLVED.
* Corrected EM status and Metal2 coverage-mismatch identification.
* Verified Metal1 nonlinear adjoint sensitivity.
* Documented fail-closed contact/landing conformity limitation.

The corrected adjoint verification is accepted at the tested O25 operating point:

* 30 mA.
* h = 0.075 um.
* Logarithmic Metal1 sheet-resistance perturbation.
* Adjoint approximately 0.025125762 ohm.
* Central finite difference approximately 0.025135164 ohm.
* Relative discrepancy approximately 0.037%.
* Both perturbed operating points pass the corrected conservation checks.

Retain the single-bracket, local-parameter and numerical-Jacobian limitations.
Other layer and via adjoint derivatives remain PROVISIONAL.
No geometric shape-derivative validation or demonstrated optimisation-efficiency advantage is claimed.
No further scientific campaign is required.
Record this decision in:
docs/directives/SA-013_final_scientific_acceptance.md
2. WP6 acceptance
The reported WP6 implementation, 10 targeted tests, 12 native scripted GUI checks, exact worker equivalence and delivery verification are provisionally accepted.
The distribution closure correction is accepted on the reported evidence.
Retain all existing restrictions, operational safeguards, immutable scientific ledgers and exact geometry provenance.
The single additional real-device WP6 equivalence solve is retrospectively accepted as a software verification check.
Record explicitly:

* Scientific campaign: 39 charged attempts.
* Additional operational electrical equivalence check: one attempt.
* Total dedicated real-device attempts: 40.

Do not rewrite the historical scientific ledger.
No further dedicated electrical solves are authorised.
3. Regression correction acceptance
The three failures on a791c13 are accepted as identified pre-existing repository-portability defects, on the evidence reported.
They are not unexplained numerical failures.
The correction at 46bb4ad is provisionally accepted, subject to the final regression.
Before launching the regression, confirm that the moved-source resolution:

* Resolves the historical source within the intended repository.
* Does not permit path traversal or unintended escape from the repository through fallback resolution.
* Retains the exact SHA-256 identity requirement.
* Refuses missing or incompatible source files.
* Does not silently choose an ambiguous incorrect source.
* Preserves all historical JSON and GDS bytes.

Use the existing targeted tests and source inspection. Add a narrowly focused test only if a material path-resolution case is uncovered.
No solver modification is authorised.
4. One additional full regression
One additional complete regression of tests/ and Testing/ is explicitly authorised.
Run it on the current clean final branch revision containing 46bb4ad and all subsequent accepted documentation changes.
Record:

* Exact tested commit.
* Complete collected-test count.
* Passed, failed, skipped and error counts.
* Subtests separately.
* Runtime.
* Full JUnit and console evidence.
* PSP runtime verification.

Retain the original failed regression and its original JUnit unchanged.
Use a unique isolated temporary directory and prevent workstation sleep.
The established regression tests are authorised. No additional research campaign is authorised.
If this regression passes without failures, errors or unexpected skips, final SA-013 software acceptance is granted.
If another failure occurs, stop and report it. No further unrestricted rerun is authorised.
5. Evidence and backup
Complete REPORT.md, STATUS.md, the acceptance matrix and the final review manifest.
Clearly distinguish:

* Original failed regression.
* Corrected implementation revision.
* Final passing regression, if achieved.
* Subsequent evidence-only commits.
* Integration commit.

Build and verify the final compact review ZIP before publication, or an immutable pre-integration review archive with a separate integration supplement.
Preserve the original 174-member pilot review archive, the compact field subset and both complete field archives.
The unavailable NAS is not a blocking condition for develop integration, provided the verified local copies remain intact.
Keep off-machine backup status PENDING.
When the NAS becomes available, copy both field archives and verify their complete SHA-256 digests.
Do not claim that a Git bundle contains ignored field archives.
6. Conditional integration
If the corrected full regression passes, proceed directly with the previously authorised integration.

* Verify clean local state and live remote references.
* Confirm origin/develop has not changed incompatibly from 551a9ca.
* Verify a recoverable pre-integration Git bundle.
* Perform the final privacy and credential review.
* Merge sa013-multilayer-via-codesign into develop using --no-ff.
* Preserve all historical evidence and previous tags.
* Run the applicable integration tests.
* Create the annotated scientific checkpoint tag sa013-multilayer-codesign on the accepted closeout commit, after collision checks.
* Push develop and the explicit scientific checkpoint tag.
* Verify the live remote references and complete ancestry.
* Retire the local feature branch using git branch -d only after verification.

No force operation is authorised.
If integration verification fails, stop before remote publication.
No additional assessor approval is needed if all these gates pass.
7. Integrated rc7 preparation
Following successful integration, submit the existing rc7 release proposal and the complete final integration report.
Retain the proposed separation of:

* Accepted user-facing functionality.
* Experimental SA-010 GP functionality.
* Verified Metal1 sensitivity.
* Provisional adjoint functionality.

The GPL-related packaging proposal requires review of the actual dependency and licence inventory. Do not remove required notices or source obligations merely because a component is not loaded at runtime.
No merge into main, release tag, version publication or GitHub Release is authorised yet.
The source repository remains private.
8. Website and team coordination
Keep the website repository separate.
The website content draft may describe the accepted SA-013 findings, including the locally verified Metal1 adjoint, with their limitations.
Do not announce rc7 as released until it is actually released.
Once develop is published, provide the exact remote revision and concise update instructions for collaborators.
Independent collaborator acceptance testing remains optional.
Do not begin SA-014 until the integrated release decision has been made.
Proceed now with the single authorised corrected full regression and, if clean, the conditional integration.
