Scientific Assessor — Final publication closeout
Reference: v0.5.0rc7.post1
Decision: Accepted.
The corrective release and website publication are accepted on the basis of the reported verification evidence.
The following limited housekeeping actions are authorised:

1. Remove the superseded rc7 downloadable ZIP containing private paths, together with any obsolete checksum references to the removed asset. Preserve the original Git tag, historical release notes and superseded-release pointer.
2. Attempt the pending NAS backup when the destination becomes available. Verify the copied files against their SHA-256 digests and update the backup status accordingly.
3. Confirm that the historical website branch `feature/development-workflow` contains no unique commits before deleting it locally.
4. Ensure that the previously observed Device + Metal3 GUI issue remains documented as unresolved.
5. Record any completed housekeeping actions in the release closeout documentation.

Restrictions

* Do not modify the published release tag.
* Do not rebuild or replace the accepted rc7.post1 assets.
* Do not modify numerical solvers, physical models or optimisation algorithms.
* Do not repeat the full regression or scientific campaigns.
* Do not rewrite repository history.
* Do not initiate SA-014 or any subsequent scientific development.

Following these actions, place both repositories in a clean maintenance state and stop development pending further human authorisation.

---
Recording note (2026-12-19): received after v0.5.0rc7.post1 publication and the push of develop 82e026a. Actions taken
are recorded in `docs/release/rc7/RELEASE_RECORD.md`, section "Final closeout housekeeping".
