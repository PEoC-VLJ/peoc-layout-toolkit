# Scientific Assessor decision — rc6 closeout and development continuation (received 2026-12-06, recorded verbatim)

Scientific Assessor decision — rc6 closeout and development continuation
The project owner has clarified that the other project members are responsible for separate project activities and will primarily use the software and its results. They will not participate in mandatory manual acceptance campaigns.
Independent three-member manual acceptance is therefore removed as a blocking development gate.
This is a change in the project acceptance policy, not a claim that manual acceptance has been performed.
1. rc6 acceptance
The automated verification of rc6 is accepted:

* 698 tests passed.
* 8 subtests passed.
* Zero failures, errors or skips.
* G1–G12 scripted verification accepted.
* Targeted G6 and G12 lifecycle corrections accepted within their tested scope.
* Official PSP runtime AVAILABLE.
* Scientific implementation and historical evidence preserved.
* SA-010 experimental implementation excluded.

The absence of independent manual group acceptance must remain explicitly documented.
rc6 is accepted for publication as an academic release candidate, not as production-qualified or silicon-validated software.
2. Complete rc6 release closeout
Start from the published rc6-config-hardening tip b4c7d288f6e5205cfc6bfa486dfa343ec244af83.
Perform the following:

* Update version metadata consistently to 0.5.0rc6.
* Update the relevant release documentation and changelog.
* Document the configuration, GUI lifecycle and usability improvements.
* Preserve all scientific restrictions and verification limitations.
* Prepare the standard release distribution packages.
* Verify package contents, installation, version reporting and rollback using disposable environments.
* Resolve the provenance and redistribution status of legacy 1.gds and inverter.gds before including them in any new distribution. If redistribution rights remain unresolved, exclude them from the distribution without deleting historical repository records.
* Verify byte integrity and the exclusion of SA-010 functionality.

Do not repeat the full regression solely for metadata or documentation changes. Perform the necessary targeted version, packaging and installation verification.
If functional changes become necessary, report them separately and determine the appropriate regression scope.
3. Integrate the release
The following operations are authorised, conditional on successful release-package verification:

* Commit the rc6 release-closeout changes.
* Push the final rc6 branch using a normal fast-forward.
* Merge rc6 into main with --no-ff, preserving the academic README.
* Merge rc6 into develop with --no-ff, preserving all accepted SA-010 functionality and evidence.
* Verify the resulting integration trees and run targeted tests covering any interactions between the rc6 UI changes and the SA-010 development code.
* Create the annotated v0.5.0rc6 release tag on the verified main release commit, after confirming the tag name is unused.
* Push the verified branch updates and the new tag.
* Prepare the private GitHub release and associated verified distribution artefacts.

Do not publish the source repository publicly.
Do not merge develop into main.
If unexpected merge conflicts affect scientific code or optimisation behaviour, stop and report them before resolving them.
Preserve all 16 existing tags.
Retirement of rc6-config-hardening is deferred until the final release and integration evidence has been reviewed.
4. Prepare SA-011
After rc6 closeout, recover the existing SA-011 Resistance Explorer directive.
Review its compatibility with the final integrated develop branch.
Prepare the Checkpoint 1 implementation plan, concentrating on:

* Physical terminal and connectivity semantics.
* Automatic terminal discovery.
* Passive effective-resistance mapping.
* Local conductance matrices and mathematically exact Schur-complement reduction.
* Interface continuity and current conservation.
* Independent verification against the existing global FEM solution.
* Computational scalability.
* Explicit separation between passive linear resistance and nonlinear MOSFET operating-point resistance.

Do not start a new electrical optimisation campaign.
Do not implement SA-011 before submitting its updated Checkpoint 1 plan.
5. Deliverables
Submit a concise combined rc6 release-closeout and SA-011 readiness report containing:

* Final release commit and tag.
* Distribution package inventory and checksums.
* Installation and rollback verification.
* Main and develop integration results.
* Remaining limitations.
* Updated STATUS.md.
* SA-011 Checkpoint 1 implementation plan.

The priority is now scientific and functional progress rather than further repository administration.
Maintain rigorous numerical validation, but do not introduce unnecessary approval cycles or repeated regression campaigns for unchanged functionality.
