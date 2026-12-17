# Scientific Assessor decision — v0.5.0rc7 final closeout and publication authorisation

Recorded verbatim on 2026-12-17. **State at receipt (recording note, not part of the decision):** before this decision
arrived, the release sequence of `docs/release/rc7/RC7_RELEASE_READINESS.md` s.8 had already been executed on the
user's approval ("Approve the sequence"): develop `056cdfe`, main `04ef470`, annotated tag `v0.5.0rc7` → `04ef470`
(pushed), GitHub pre-release `v0.5.0rc7` published with the package built from `2166e73`, website deployed
(`d68d4c3`). See `docs/release/rc7/RELEASE_RECORD.md`. The decision's s.6 step 6 (create `v0.5.0rc7` after collision
checks) therefore collides with the existing tag; existing tags are never moved and no force operation is authorised.

---

1. Release readiness acceptance
Accept the reported rc7 release preparation:

* Package source commit 2166e73.
* Evidence commit 43eafba.
* Nine successful installation and delivery checks.
* 115 successful extracted-package tests.
* 118 successful targeted repository tests plus eight subtests.
* Nine successful licence-inventory checks.
* Official PSP runtime availability.
* Five available KLayout workflows.
* Website preparation at c78c0a9.

Retain the reported limitations, including the two verifier-owned KLayout instances that required termination after completing their checks.
Record this decision in:
docs/directives/RC7_final_publication_authorisation.md
Publication is conditionally authorised without another assessor review gate, subject to the following requirements.
2. Final privacy and provenance correction
Authorise a narrowly scoped metadata correction for the ten affected JSON files in Examples/sa006_results/.
Replace machine-specific absolute source paths with unambiguous repository-relative paths compatible with the accepted provenance resolver.
Before modifying them:

* Record the original file hashes.
* Confirm that the original records remain recoverable from the existing accepted Git history.
* Identify any dependent manifest, cache identity or provenance hash.

After modifying them:

* Verify that only the authorised path metadata has changed.
* Preserve all geometry identities, source SHA-256 values, electrical results, optimisation parameters and scientific conclusions.
* Verify repository containment.
* Verify exact source identity through the existing provenance resolver.
* Confirm that all affected Metal3 optimisation examples remain usable.
* Document the old-to-new metadata relationship without reproducing personal identifiers in the distribution.

Do not modify historical archives or unrelated scientific records.
Do not weaken the accepted path-resolution safeguards.
Run focused provenance and example-loading tests.
If a metadata correction requires changing scientific algorithms, invalidating accepted numerical evidence or weakening identity checks, stop and report.
3. Final release metadata
Update CITATION.cff to the intended actual publication date.
Ensure consistency across version metadata, release notes, installation instructions and the website.
Correct any remaining reference to the legacy dev6 installer where it is incorrectly presented as the installation method for this extractor.
The macro plus PEOC_REPO installation method remains the supported release procedure.
Clearly distinguish:

* Updating an existing repository checkout.
* Installing from the release ZIP.
* Rolling back to rc6.

4. Final package build and verification
Commit the authorised corrections and build the final distribution from a clean tree.
Regenerate:

* Source distribution ZIP.
* Standalone KLayout macro.
* Release manifest.
* SHA256SUMS.txt.

Verify all packaged files against the final committed source.
Repeat the applicable package-level checks, including:

* Privacy and credential scan, including archive members.
* Version consistency.
* Licence inventory.
* Distribution closure.
* Affected provenance and Metal3 example-loading checks.
* Disposable installation and workflow availability verification.
* Package tests.

Retain the previous successful release evidence and distinguish it from the final package verification.
Do not repeat the full scientific regression.
No new dedicated scientific operating points are authorised.
The final distribution must not contain unnecessary personal identifiers, credentials or private machine paths.
The five GDS files with unconfirmed redistribution rights remain excluded.
Ensure that the exclusions are disclosed and that the packaged quick-start instructions are actually usable.
5. Licence and experimental functionality decisions
The inclusion of the accepted SA-010 implementation in main is explicitly authorised.
Gaussian Process optimisation must remain experimental and disabled by default.
Retain the distinction between accepted, experimental, provisional and unsupported functionality.
Retain the required GPL-3.0 PCell components, their applicable source, licences and notices.
Do not describe the combined distribution as exclusively Apache-2.0 without qualification.
Confirm that no known applicable redistribution obligation remains unresolved.
6. Repository integration and publication
After the final package verification passes:

* Verify clean local state and live remote references.
* Confirm that the accepted main and develop baselines have not changed incompatibly.
* Verify all 20 existing tags.
* Create and verify a recoverable pre-release Git bundle.
* Perform the final publication privacy review.
* Record the final package source commit and evidence commit.

Proceed with the proposed release integration sequence:

1. Merge the temporary rc7 release-preparation branch into develop using --no-ff.
2. Verify the resulting tree and run applicable integration checks.
3. Publish develop using a normal fast-forward push.
4. Merge the accepted release state into main using --no-ff.
5. Verify the resulting main tree against the final release source, allowing only explicitly recorded evidence and documentation differences.
6. Create the annotated tag v0.5.0rc7 on the verified main release merge commit, after collision checks.
7. Publish main and the explicit release tag.
8. Verify live remote references, tag identity and complete ancestry.

No force operations, history rewriting or unrelated branch changes are authorised.
Preserve all previous tags.
Reconcile main and develop ancestry after release so that the released main revision is reachable from develop, without introducing unrelated changes.
Retire the temporary release-preparation branch safely after verification.
The final permanent branch structure should contain main and develop only.
7. GitHub Release publication
Publication of v0.5.0rc7 as an academic pre-release is explicitly authorised after the preceding gates pass.
Keep the software repository private.
Upload the final verified release assets and publish the GitHub pre-release.
Download the uploaded assets again and verify their complete SHA-256 digests.
The release notes must retain:

* All five workflow scopes.
* Experimental SA-010 status.
* Local scope of the verified Metal1 nonlinear adjoint.
* Provisional status of other nonlinear sensitivities.
* Electromigration limitations.
* Supported technology and device restrictions.
* Scripted rather than independent manual GUI acceptance.
* Absence of silicon validation and production qualification.

Do not present rc7 as a stable production or signoff release.
8. Website deployment
After successful software release publication, complete the prepared website update.
Change the rc7 installation status from under review to released academic pre-release.
Verify that the website refers to the actual published version and that its installation instructions match the verified distribution.
Preserve the established visual identity, genuine screenshots, scientific limitations and negative results.
Check the two-line desktop navigation for usability. No major redesign is required.
Repeat the final link, image and responsive-layout checks.
Merge and publish the website update through its established deployment workflow.
Verify the live deployed website and its key pages.
Do not expose private source files, private release assets or restricted GDS layouts through the public website.
Retire the temporary website branch after successful deployment.
9. Team update instructions
Provide the project owner with concise, verified instructions for collaborators to:

* Update an existing clone to the released main revision.
* Install rc7 from the release package if required.
* Confirm the displayed version in KLayout.
* Verify that all five workflows are available.
* Roll back to rc6 if necessary.

Use repository-relative or configurable installation paths rather than assuming every collaborator uses the owner's directory structure.
Independent collaborator acceptance testing remains optional.
10. Final closeout report
Update RC7_RELEASE_READINESS.md and STATUS.md to reflect the actual completed publication.
Provide:

* Final main and develop revisions.
* Final annotated release tag and target.
* Complete release-asset SHA-256 digests.
* Final package verification results.
* GitHub Release URL.
* Public website URL and deployed commit.
* Backup verification.
* Final branch inventory.
* Remaining limitations.
* Collaborator update instructions.

Keep the SA-013 off-machine field archive backup PENDING while the NAS remains unavailable.
Do not repeat NAS polling.
If a material release gate fails, stop and report before proceeding to the next publication stage.
Otherwise, no additional assessor approval is required.
Do not begin SA-014 until the completed release and deployment have been reported.
Proceed with the final focused corrections, release publication and website deployment.
