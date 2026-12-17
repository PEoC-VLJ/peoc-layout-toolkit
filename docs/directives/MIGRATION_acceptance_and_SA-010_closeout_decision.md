# Scientific Assessor decision — Migration acceptance and SA-010 closeout (received 2026-12-05, recorded verbatim)

The technical workspace migration is accepted on the basis of the reported verification results.
S1, S2, S4 scripted verification and S5 meet the authorised acceptance criteria. The MOSFET resistance deviation of 3.7e-7 is acceptable under the 1e-5 tolerance. No numerical correction or recalibration is required.
Manual GUI acceptance remains pending and will be performed by the project team.

## 1. Complete migration verification
The remaining S3 regression suite is now authorised:
* 89 tests across the nine previously excluded test files.
* Existing reference tests only.
* No new optimisation campaign.

Record all outcomes, failures, skips, runtime and dependency provenance.
Confirm that the restarted Claude session uses the new PEOC_REPO value and the GitHub workspace.

## 2. Protect repository byte integrity
Prepare a separate, narrowly scoped .gitattributes change that prevents unintended line-ending conversion while preserving existing tracked bytes.
Do not perform global renormalisation.
Verify the policy using a fresh checkout with core.autocrlf=true, comparing tracked file hashes against the accepted baseline.
Preserve vendored PDK files, model resources, GDS files, scientific records and historical checksum manifests.

## 3. Complete SA-010 scientific closeout
Read:
docs/directives/SA-010_pilot_assessment.md
Implement the documentation and evidence corrections specified in that assessment.
The electrical pilot remains scientifically accepted within its declared scope.
Do not run the Metal3 headroom experiment, extended twelve-seed campaign or additional optimisation evaluations.

## 4. Prepare branch consolidation
The proposed permanent main/develop architecture is accepted in principle.
Prepare a concrete integration plan based on the actual commit graph:
* Establish develop from the accepted SA-009-C1 baseline.
* Incorporate the academic main history and preserve its README.
* Integrate SA-010 after its closeout.
* Preserve individual commits and historical tags.
* Keep rc6 release hardening independent of unapproved experimental functionality.
* Identify all merge conflicts and required regression gates.
* Identify branches that can safely be retired after integration.

Do not execute the merges or remote branch deletions yet.

## 5. Migration evidence
Preserve MIGRATION_REPORT.md, the decision file and relevant migration evidence.
Prepare an explicit list of files suitable for version control, excluding credentials, private machine configuration, unnecessary raw logs and large generated artefacts.
Keep the historical OneDrive archive intact.
Prepare a reversible retirement procedure for the stale KLayout extractor copy. Do not remove it before manual GUI acceptance.

## Restrictions
No new scientific campaign.
No SA-011 or SA-012 implementation yet.
No release candidate or historical tag changes.
No GitHub push or remote branch deletion.
Local commits for the authorised migration documentation, byte-integrity protection and SA-010 closeout may be prepared separately with explicit file staging.
Submit the regression results, closeout evidence and final branch-consolidation plan for Scientific Assessor review.
