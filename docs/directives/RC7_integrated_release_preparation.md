# Scientific Assessor decision — SA-013 closeout and integrated rc7 release preparation

(Recorded verbatim as received, 2026-12-17.)

1. Final SA-013 acceptance
SA-013 is formally accepted and closed within its demonstrated scientific and software scope.
Accept the reported:

* Repository portability and path-containment corrections.
* SHA-256 verification of all 14 historical source records.
* Full regression on 4b1bf2c: 956 passed plus 8 subtests, zero failures, errors or skips.
* PSP runtime availability.
* Integration regression: 275 passed plus 8 subtests.
* Verified backup bundle.
* Integration merge bce016d.
* Scientific checkpoint tag sa013-multilayer-codesign on d52083f.
* Remote develop revision 52d85e64d4f0d0f06d73475f4cb0d13d2d9735cb.
* Safe feature-branch retirement.

No further SA-013 scientific campaign is authorised or required.
Record this decision in:
docs/directives/RC7_integrated_release_preparation.md
2. Repository baseline
Use the accepted develop revision as the release-preparation baseline.
Verify the live remote references, clean working tree, complete ancestry and all 20 existing tags.
Record the previously reported post-push verification and branch retirement in the durable integration documentation.
Preserve the two permanent branches, main and develop.
Use a temporary rc7-release-preparation branch for release-specific changes. Do not introduce another permanent development branch.
3. Integrated release scope
Prepare v0.5.0rc7 as an academic pre-release.
The release must include the accepted functionality through SA-013:

* Manual probes.
* Metal3 optimisation.
* Resistance Explorer.
* Device + Metal3 co-design.
* Multilayer & Via co-design.

Preserve all existing technology, device, operating-point and resource-contract restrictions.
Keep SA-010 Gaussian Process functionality experimental and non-default. Experimental research tools must not be presented as accepted general-purpose optimisation functionality.
Preserve the distinction between verified, provisional, approximated and unsupported sensitivities.
The verified Metal1 nonlinear adjoint result is local to the demonstrated operating point. No general shape-derivative validation is claimed.
Do not modify the scientific algorithms or production solver for release preparation.
4. Dependency and licence inventory
Review and complete the existing rc7 release proposal.
Accept the revised recommendation to retain the PCell components required by the reproducibility tools, subject to the applicable redistribution obligations.
Identify:

* Runtime dependencies.
* Developer and layout-generation dependencies.
* Vendored third-party source.
* Applicable licences and copyright notices.
* Source-distribution obligations.
* GDS and derived-layout redistribution restrictions.

Correct THIRD_PARTY_NOTICES.md to include the actual users of the PCell components, including the SA-005 and SA-012 generation tools.
Do not remove required GPL source, notices or licence files.
Do not imply that the entire combined distribution is exclusively Apache-2.0 without qualification.
Retain the existing exclusions for layouts with unconfirmed redistribution rights.
Check that these exclusions do not silently break any advertised workflow or tutorial.
Report any unresolved licensing or provenance issue before release publication.
5. Release metadata and packages
Update version metadata consistently to 0.5.0rc7.
Prepare:

* Release notes.
* Updated installation and upgrade instructions.
* Source distribution ZIP.
* Standalone KLayout macro.
* Release manifest.
* SHA256SUMS.txt with LF line endings.
* Concise collaborator update instructions.

Build from a clean committed tree.
Verify every packaged file against its committed source and the manifest.
Verify distribution closure for all five workflows, including pinned reference layouts, rule-value files and required runtime assets.
Do not package credentials, private machine information, temporary files, ignored scientific field archives or unnecessary research scratch data.
Preserve scientific evidence and historical archives in the private repository.
6. Release verification
The full regression on 4b1bf2c and the integration regression on develop are accepted.
Do not repeat the complete scientific regression merely because version metadata, documentation or packaging has changed.
Instead, run the applicable:

* Version consistency tests.
* Distribution closure tests.
* Packaging and licence-inventory checks.
* Installation, upgrade, rollback and uninstall tests in disposable KLayout homes.
* Targeted release-specific regression tests.
* Scripted workflow availability and launch checks.
* PSP runtime verification.

Verify that the actual user KLayout home remains unchanged.
Use existing accepted fixtures and evidence. No additional dedicated scientific operating points are authorised.
If a material implementation change becomes necessary, stop and report it for assessment before expanding the verification scope.
Independent collaborator acceptance testing is not a mandatory release gate. Retain the distinction between scripted GUI verification and hands-on user acceptance.
7. Website preparation
Prepare the corresponding website update in the separate website repository.
Use the existing SA-012 and SA-013 documentation, the accepted scientific reports and actual GUI screenshots.
Update the Home, Background, Manual, Examples, Design Discussion, Validation & Results, Demonstration, References and Installation content where applicable.
Provide practical instructions for all five workflows.
Explain:

* Effective resistance versus shortest-path resistance.
* Resistance Explorer scope and common-mesh limitations.
* Device organisation versus metallisation optimisation.
* Fixed-resource versus expanded-resource contracts.
* Verified versus provisional sensitivity results.
* EM_FAIL, EM_UNKNOWN and NOT_REPRESENTABLE statuses.
* Exact-geometry DRC/LVS verification.

Present negative results and limitations alongside improvements.
Do not introduce fabricated screenshots, unsupported performance claims or claims of silicon validation.
Maintain the established website visual identity and navigation.
Verify internal links, equations, images, responsive layout and installation instructions.
Do not expose private repository content or restricted distribution assets through the public website.
Prepare the website update locally, but do not publish it yet.
8. Backup status
Preserve the verified local copies of both SA-013 field archives.
If the NAS is reachable, complete the off-machine copy and verify both SHA-256 digests.
Otherwise retain PENDING status without blocking release preparation.
Do not repeatedly poll the NAS or perform unrelated backup operations.
9. Release review gate
Submit a consolidated RC7_RELEASE_READINESS.md containing:

* Exact baseline and release-preparation commits.
* Implementation diff classification.
* Release scope and exclusions.
* Dependency and licence inventory.
* Package inventory and complete checksums.
* Installation and delivery evidence.
* Regression evidence.
* Website update summary.
* Proposed main/develop integration sequence.
* Proposed release tag target.
* Remaining limitations.
* Collaborator installation and update instructions.

Provide the actual rc7 release proposal and the consolidated readiness report to the assessor.
Stop at the release review gate.
No merge into main, release tag creation, GitHub Release publication or public website deployment is authorised by this preparation decision.
Do not begin SA-014 yet.
Proceed with integrated rc7 release preparation.
