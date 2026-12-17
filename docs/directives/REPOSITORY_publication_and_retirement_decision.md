# Scientific Assessor decision — Repository publication and branch retirement

Date: 2026-12-06

## 1. Acceptance and scope

The local repository integration reported in `docs/migration/REPOSITORY_INTEGRATION_REPORT.md` is accepted for development integration, not production release. The reported 56 integration gates, 654 passing tests plus 8 passing subtests on ece818c, 108 targeted rc6 tests on 0b4017f, S1/S2 reproduction and byte-integrity checks satisfy the consolidation directive. This decision is based on the submitted report; the assessor has not independently executed Git or the tests on the Windows workstation or inspected every raw evidence file.

SA-010 remains a bounded, scientifically accepted pilot. Method C is experimental, not the production default. rc6 remains independent and has not passed release or manual group acceptance. The 53-minute full regression versus 24.1 minutes historically is a non-blocking performance investigation; no causal explanation is accepted and no repeat regression is requested solely for timing.

## 2. Preflight and final decision record

Work only in `C:\GitHub\peoc-layout-toolkit`. Confirm the correct inherited environment, clean tree, private organisation repository, correct origin, and current local tips: develop 02d9984 (resolve and record the full hash), rc6-config-hardening 0b4017fafc8d2f037f290371ba9437513676ba2c, main c749d8bbc287601261e72816aa5c89418b433300, and SA-010 ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5. Confirm the diff from tested ece818c8e8598204c486142c64d593f60b3ff116 to 02d9984 is documentation/evidence only. Fetch without force or prune and compare all live remote refs with the accepted report. Stop on any unexpected changes, divergence, tag collision, unapproved modification, default-branch issue, open PR or collaborator dependency that would be affected by retirement. Confirm no collaborator is still relying on a branch to be retired. Do not modify branch protections or bypass permission prompts. Any required platform/user permission must be obtained directly from the user.

Save this decision verbatim at `docs/directives/REPOSITORY_publication_and_retirement_decision.md` on develop. One separate local documentation-only commit for this decision is authorised (explicit staging only); the decision file may be the sole expected untracked file during preflight. Record its full hash and prove that the entire delta from the tested commit contains only the accepted integration report/evidence and this decision. No full regression is required for this documentation-only delta. Leave STATUS.md historical integration state unchanged for now; final publication state can be recorded in the next separately authorised documentation update.

Scan the new publication payloads for credentials and unnecessary private information, including the integration evidence and local instruction diff; preserve the repository's private visibility. If review fails, stop and report rather than rewriting history. Create and verify a new uniquely named post-integration Git bundle covering all local refs and historical tags before any retirement; record its SHA-256. Retain the verified pre-consolidation bundle and all historical backups. Do not overwrite any backup.

## 3. Publish integrated branches

Normal non-forced explicit refspec pushes of develop (the accepted 02d9984 tip or its sole authorised decision-document descendant) and rc6-config-hardening (0b4017f) are authorised. Publish develop with upstream tracking and rc6 as a fast-forward from the expected 5752b26118ebc566aaac36473003bcf27b79e378. Do not push main or use --all, --tags, --mirror or implicit follow-tags. Example commands after all preflight gates pass:

```powershell
git push --no-follow-tags -u origin refs/heads/develop:refs/heads/develop
git push --no-follow-tags origin refs/heads/rc6-config-hardening:refs/heads/rc6-config-hardening
```

Verify exact remote full hashes using ls-remote and fetched remote refs. Confirm main is unchanged, all 14 original tag objects and peeled targets unchanged, and the 15 SA-010 commits are absent from rc6 ancestry. Verify rc6's expected tree composition and that all four proposed retired tips are ancestors of the actual published develop. Stop if any gate fails.

## 4. Publish scientific checkpoint tags

After successful branch publication and a fresh local and remote collision check, create and publish exactly these two annotated tags (not releases):

- `sa009-c1` -> `6959fc6376f6eaf4c96e451f914bf19609c022b3`, accepted SA-009-C1 scientific checkpoint.
- `sa010-pilot-closeout` -> `f9442577ace32d0ff091be89fea6aa4eee7ef920`, accepted bounded pilot and errata, not a production optimiser.

Use explicit tag names and meaningful annotation messages. Push each by explicit tag refspec, then verify both annotated tag object IDs and peeled targets remotely. All 14 original tags must remain exactly unchanged. No tag movement, replacement or release creation. The expected count is 16 tags.

## 5. Conditional individual branch-retirement approvals

After sections 2–4 pass, each of the following remote deletions is individually authorised ONLY at its exact expected tip, provided it is still an ancestor of the verified published develop and no default branch, protection, open PR, collaborator dependency or concurrent update prevents deletion:

| Remote branch | Expected tip |
|---|---|
| sa008-release | d30580c1531a37f098a5d42d4f7ca4f49144a63e |
| sa009-multiprofile | f3164ede47f2547935ed62b5e4d53d63a2e2b39b |
| sa009-corrections | 6959fc6376f6eaf4c96e451f914bf19609c022b3 |
| sa010-physics-ml-optimisation | ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5 |

Retire one at a time, checking live refs and ancestry immediately before each operation and remote refs immediately afterwards. Prefer an explicit expected-old-tip lease for each deletion (e.g. `git push --no-follow-tags --force-with-lease=refs/heads/BRANCH:EXPECTED_FULL_HASH origin :refs/heads/BRANCH`, with literal branch and hash substituted). This conditional deletion guard is authorised solely for the four listed deletions, not for rewriting or force-updating any live branch. If the guard is unsupported, the operation is rejected, or a permission is missing, stop; do not retry with unconditional force or bypass protections. Do not delete any branch with a changed tip. Do not delete main, develop or rc6. Do not delete any tag. After successful remote verification, local SA-010 deletion with `git branch -d sa010-physics-ml-optimisation` while on develop is authorised if the exact tip is unchanged and merged; no `-D`. If necessary, inspect any stale upstream and report rather than forcing deletion.

The desired remote layout is exactly main, develop and rc6-config-hardening, with 16 tags. If a previously unreported branch appears, do not delete it. Leave develop checked out with upstream tracking and a clean tree.

## 6. Final deliverables and restrictions

Return the final full local and remote branch hashes, original and new tag object IDs and peeled targets, verified bundle path and checksum, decision-document commit hash, privacy-review result, exact deletion results and final working-tree status. Save small command outputs outside the checkout for the next authorised evidence update; do not create an additional unapproved commit or push to record the final publication. No repeated regression or new simulation, source changes, merge into main, rebase, squash, force-update, release, protection change, OneDrive archive deletion or stale KLayout retirement is authorised.

The missing SA-009 final acceptance document on rc6 is not a consolidation blocker. It may later be copied as an explicitly attributed documentation-only change during authorised rc6 work, never by merging SA-010 into rc6. The final manual GUI acceptance, rc6 GUI hardening, full rc6 release regression and hands-on group acceptance, and the legacy GDS redistribution provenance remain open. SA-011 and SA-012 remain on hold until separate start authorisation.

Stop after submitting final publication evidence. If any gate fails, stop safely and report the exact current state.
