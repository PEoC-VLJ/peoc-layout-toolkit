# Legacy workspace quarantine — Assessor authorisation

Recorded verbatim from the assessor authorisation received 2026-12-09 (follow-up to
`LEGACY_workspace_retirement_authorisation.md`; supersedes its online-only recommendation).

---

The Scientific Assessor authorises the temporary quarantine of the legacy OneDrive workspace.
The final objective is permanent removal of the legacy folder from both OneDrive and the local disk, rather than retaining it as an online-only archive.
Complete the following:

1. Finish the deterministic-build retest without concurrent repository modifications.
2. Confirm that the legacy sessions and dependent processes are closed.
3. Rename the legacy directory to `Project_LEGACY_BACKUP`.
4. Execute the previously defined independence smoke tests.
5. Review the evidence classification conservatively. Confirm that discarded ngspice logs, opvars, intermediate outputs and caches are genuinely regenerable and contain no unique scientific results required for reproducibility.
6. Resolve or explicitly assess the unreadable `operating_point.raw` file.
7. Verify that every essential archive can be restored independently of OneDrive.
8. Complete the legacy retirement report.

Additionally, report:

* Total size of the newly preserved archives.
* Actual net disk space recoverable.
* Exact directories that can safely be deleted.
* Any remaining dependencies or unique scientific evidence.
* Whether permanent deletion of the quarantined OneDrive folder is safe.

Do not permanently delete anything yet. Do not start new scientific development or repeat expensive optimisation campaigns.
The next decision will be the final deletion authorisation.
