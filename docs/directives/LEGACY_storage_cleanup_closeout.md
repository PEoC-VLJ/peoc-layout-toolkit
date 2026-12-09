# Final storage cleanup and migration closeout — Assessor directive

Recorded verbatim from the assessor directive received 2026-12-09 (follow-up to
`LEGACY_workspace_quarantine_authorisation.md`).

---

Final storage cleanup and migration closeout
The Scientific Assessor accepts the workspace migration and historical evidence preservation within the tested scope.
The sole authoritative development workspace remains:
`C:\GitHub\peoc-layout-toolkit`
The user intends to permanently remove the obsolete OneDrive workspace and recover as much disk space as reasonably possible.
WP1 — Final backup verification

* Identify the exact files and directories required for an independent off-machine backup.
* Include the legacy archives, required Git bundles, manifests, restore utilities, archived Git objects and pinned PDK ZIP.
* Verify the destination copy against SHA-256 checksums before authorising legacy deletion.

WP2 — Project-related storage audit
Inspect:

* `C:\peoc_pytest`
* `%TEMP%`
* `%USERPROFILE%\peoc_work`
* `%USERPROFILE%\peoc_backup`
* `C:\GitHub\peoc-layout-toolkit\validation`
* The legacy `Project - trash` folder
* The stale KLayout Python package copy
* Obsolete project-related virtual environments and distribution archives

Classify the contents as:

1. Essential operational dependencies.
2. Unique scientific evidence.
3. Required archival material.
4. Redundant copies.
5. Regenerable temporary data.
6. Unrelated user or application data.

Provide exact paths, sizes, reasons and proposed deletion actions.
Do not indiscriminately delete TEMP contents, caches, virtual environments, backups or third-party resources. Do not touch unrelated user files.
WP3 — Final verification
Once sufficient disk space has been recovered:

* Repeat the SA-012 test previously blocked by the 3 GB disk-reserve safeguard.
* Confirm the current workspace remains clean and operational.
* Confirm no operational dependency on OneDrive.
* Verify Git history and scientific archive integrity.
* Record actual disk space recovered.

Do not repeat expensive simulations or modify scientific algorithms.
Request explicit user approval before executing permanent deletions. Update the migration report with the final outcome.
Do not start SA-013 as part of this maintenance task.

---

Note: the user's home path in WP2 was written out in the original; it is recorded here as `%USERPROFILE%` (privacy).
