# Scientific Assessor decision — Workspace migration (received 2026-12-05, recorded verbatim)

The reported technical migration is provisionally accepted.
The project has successfully transferred its Git history, local runtime dependencies and operational configuration to the new GitHub workspace.
The discovery and correction of the core.autocrlf issue are accepted as necessary migration corrections.

## Final migration verification
Perform the following work from a genuinely new Claude Code session rooted at:
`C:\GitHub\peoc-layout-toolkit`
The expected development baseline is commit `76593fa8a4ee8e465bb005c4b1b63cbefb48facd`.

### Authorised tests
* S1: passive smoke test using the exact historical configuration of drain_bus_probes.gds.
* S2: MOSFET smoke test using NMOS_NG1_W5_L013.gds and the exact historical configuration associated with the reported 181.647278 Ω result.
* S4: native KLayout GUI extraction and field-analysis verification using the same two reference examples.
* S5: verify ML-environment portability, including interpreter paths, sys.prefix, imported package locations and the actual GP-client launch mechanism.

Use a relative resistance reproduction tolerance of 1e-5 under identical physical and numerical conditions.
If a historical value is not reproduced, investigate the configuration and provenance. A matching run from the old workspace may be authorised as a diagnostic control, but do not change physical parameters or solver algorithms.
Record actual module paths, runtime paths, numerical results, execution times and relevant GUI evidence.
Do not claim native manual GUI acceptance unless it has actually been performed. If user interaction is required, provide the exact manual procedure.
The full excluded S3 electrical test suite is not authorised yet. Report its test count, scope and expected computational requirements first.

### Configuration decisions
* Use the persistent PEOC_SA010_WORK variable pointing to `C:\Users\jduro\peoc_work\sa010`.
* Keep the stale KLayout extractor installation until successful GUI verification. Subsequently propose a reversible retirement procedure.
* Prepare a proposed .gitattributes policy that preserves exact historical, PDK, model, binary and scientific-evidence bytes. Do not perform global renormalisation.
* Preserve the original OneDrive folder and all historical raw evidence.
* Record the unreadable scratch file as an explicit archival exception.
* Do not copy the full historical validation archive into the active clone.

## Deliverables
Update MIGRATION_REPORT.md and the associated evidence with the final verification results.
Provide a list of any remaining operational OneDrive dependencies.
Prepare a branch-consolidation proposal based on the actual Git ancestry and divergence between main, SA-009-C1, SA-010 and rc6-config-hardening. This is a proposal only; do not merge or delete branches.
Recommend how to establish a permanent develop branch while preserving main as the reviewed publication and release branch.

## Restrictions
Do not resume scientific optimisation.
Do not start SA-011 or SA-012.
Do not launch the extended electrical regression or optimisation campaigns.
Do not implement rc6 GUI changes yet.
Do not create tags, release candidates or push commits.
Stop after submitting the final migration verification and branch-consolidation proposal.
