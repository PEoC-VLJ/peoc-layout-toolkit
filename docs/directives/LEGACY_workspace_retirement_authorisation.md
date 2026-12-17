# Final legacy workspace retirement — Assessor authorisation

Recorded verbatim from the assessor authorisation received 2026-12-09 (after review of the legacy workspace
decommissioning audit).

---

The Scientific Assessor has reviewed the decommissioning audit.
The GitHub workspace is the sole authoritative development workspace:
`C:\GitHub\peoc-layout-toolkit`
The legacy OneDrive workspace must be retired from active use, while preserving historical scientific evidence.
Proceed with the following bounded maintenance task.
1. Recover historical validation scripts

* Recover the six untracked `tools/validation/*.py` scripts.
* Compare them against the historical release ZIPs.
* Inspect their provenance, dependencies, absolute paths and purpose.
* Correct the overly broad `.gitignore` rule so that source validation scripts can be tracked without tracking simulation outputs.
* Version the necessary scripts as historical validation utilities.
* Check compatibility with the documentation and release builder.
* Do not modify numerical algorithms or modernise historical benchmarks unnecessarily.

2. Preserve historical evidence
Prepare a manifest of legacy-only scientific evidence, including file counts, sizes and SHA-256 checksums.
Distinguish:

* Irreplaceable raw scientific evidence.
* Reproducible intermediate data.
* Regenerable solver scratch.
* Historical release archives.
* Third-party resources.

Preserve all essential evidence. Do not copy the entire 14.8 GB to C:, given the limited free space.
Preserve the dropped stash `a9959a8` in a verified archival Git bundle using a named archival reference. Do not merge its contents into production code.
Preserve the historical release ZIPs, checksums and SA-008 archive.
3. Environment independence
Resolve the stale virtual-environment command wrappers or document and verify a reliable alternative.
Confirm that all operational paths resolve outside the legacy directory.
4. Quarantine and smoke testing
Once all legacy sessions and dependent processes are closed, temporarily rename the old directory to `Project_LEGACY_BACKUP`.
Run lightweight independence checks:

* KLayout Tools-menu launch.
* SG13G2 passive extraction.
* PSP MOSFET extraction.
* GF180 passive extraction.
* Field analysis and export.
* Lightweight SA-010, SA-011 and SA-012 functionality checks where applicable.
* Runtime and profile discovery.
* Git repository integrity.

Do not repeat expensive optimisation campaigns or the full historical benchmark suite.
5. Final report
Record the outcome in `docs/migration/LEGACY_RETIREMENT_REPORT.md`.
Include the recovered files, evidence manifest, remaining limitations, test results and recommended archival procedure.
Commit the necessary maintenance changes separately on develop, preserving existing tags.
Do not permanently delete the OneDrive directory, push changes or begin new scientific development as part of this task.
Recommend making the legacy folder online-only after verifying OneDrive synchronisation and completing the independence checks.
