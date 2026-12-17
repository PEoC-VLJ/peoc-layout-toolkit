# SA-013 integration supplement (decision 2026-12-17 s.6)

This supplements the immutable pre-integration review archive. That archive is `docs/SA-013/archive/SA-013_final_review.zip`: sha256 c2a8bb260da4958a569738bf36b13cebc81d038623b35b5695767e2ce4c8ba4d, 224 members of the tree at 966adab, verified member by member against the git blobs. It was committed in the closeout commit d52083f.

| Gate | Result | Value / evidence |
|---|---|---|
| Clean local state | PASS | `git status` empty before the merge; `core.autocrlf=false` |
| Live remote references | PASS | `git ls-remote origin`: develop 551a9ca8dc7a04e99d76d19cfaa2fdc5591112fc, main 15332cac52c876432aadc07adf5271917b3d2dc8, no `sa013*` tag, no remote feature branch |
| origin/develop unchanged since 551a9ca | PASS | identical; develop is an ancestor of the feature branch |
| Pre-integration git bundle | PASS | `~/peoc_backup/sa013_pre_integration_20261217/peoc-layout-toolkit_pre_sa013_integration.bundle`: `--all`, 111,891,787 B, sha256 5450fd14e20865c0c63541b1f35b9d3fb397413f9c6011e7c1e0aba9ead2bb17. `git bundle verify` okay; mirror clone restored develop 551a9ca, feature d52083f, main 15332ca and 19/19 tags; `fsck` clean. **The bundle contains git history only, not the git-ignored field archives** |
| Privacy and credential review | PASS | 237 changed files plus the three committed ZIPs: no user name, e-mail or home path, no credential pattern. The hostname in the new integration JUnit was redacted |
| Merge | PASS | `git merge --no-ff sa013-multilayer-via-codesign` → **bce016d** (parents 551a9ca, d52083f). The merge tree equals the feature tip tree (3dab47da…), so the corrected final regression (4b1bf2c → evidence-only commits) applies to identical code |
| Integration tests on develop | PASS | 275 passed + 8 subtests, 0 failed / errors / skipped, 149 s, empty KLayout home. Scope: source layout, distribution audit, provenance, SA-007 drain cut-set, SA-010, SA-011, SA-012 and SA-013 tests. `integration/integration_junit.xml`, `integration_console.log` |
| Historical evidence and tags | PASS | no existing tag moved; the original failed regression (`final/regression/`) is unchanged |
| Checkpoint tag | see below | annotated `sa013-multilayer-codesign` on the closeout commit d52083f (same practice as `sa012-joint-codesign`, `sa011-passive-implementation`, `sa010-pilot-closeout`), after the collision checks |
| Push | see below | `git push --no-follow-tags origin refs/heads/develop:refs/heads/develop refs/tags/sa013-multilayer-codesign:refs/tags/sa013-multilayer-codesign`; no force |

**Not done:**
- no `main` change, no release tag, no GitHub Release;
- the feature branch was not pushed;
- the off-machine (NAS) copy of the field archives stays **PENDING**. The local copies were re-verified on 2026-12-17.

## Post-push verification and branch retirement (2026-12-17, recorded afterwards on `rc7-release-preparation`)

The push and the checks below happened after the supplement commit 52d85e6, so they are recorded here afterwards. The values come from that session and were re-checked at the start of rc7 preparation.

| Check | Result | Value |
|---|---|---|
| Push | PASS | `551a9ca..52d85e6 develop -> develop`; `[new tag] sa013-multilayer-codesign`; explicit refspec, `--no-follow-tags`, no force |
| Live remote develop | PASS | `refs/heads/develop` = 52d85e64d4f0d0f06d73475f4cb0d13d2d9735cb = local develop = fetched `origin/develop` |
| Live remote tag | PASS | `refs/tags/sa013-multilayer-codesign` = annotated tag object a926dae7228ead9cc038df70becaba629dba7063 → `^{}` d52083f5176f1c0cfbe8f4b99ede18e55a8344b7 (equal to local) |
| main untouched | PASS | `refs/heads/main` = 15332cac52c876432aadc07adf5271917b3d2dc8 (unchanged) |
| Feature branch not on the remote | PASS | no `refs/heads/sa013-multilayer-via-codesign` on origin |
| Complete ancestry | PASS | 551a9ca, 22dafaf, a791c13, 46bb4ad, 4b1bf2c, d52083f and bce016d are all ancestors of origin/develop; the whole feature branch is contained |
| Tags | PASS | 20 remote = 20 local, every tag points to the same object (re-checked 2026-12-17 for rc7 preparation) |
| Branch retirement | PASS | `git branch -d sa013-multilayer-via-codesign` succeeded (was d52083f; fully merged); local branches afterwards: develop, main |
