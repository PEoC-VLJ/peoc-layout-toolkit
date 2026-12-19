# v0.5.0rc7 release record (2026-12-17)

Approval: the user approved the proposed sequence of `RC7_RELEASE_READINESS.md` s.8 ("Approve the sequence"). The
open items of s.10 were not decided, so the release ships as built (sidecars disclosed, CITATION date unchanged).

| Step | Result | Verification |
|---|---|---|
| 1. develop merge + push | `056cdfe` (`--no-ff`, parents 52d85e6 + 43eafba); pushed `52d85e6..056cdfe` | tree `7c0e76d…` = evidence commit 43eafba tree; remote develop = 056cdfe |
| 2. main merge | `04ef470` (`--no-ff`, parents 15332ca + 056cdfe) | staged merge identical to develop (empty diff); tree `7c0e76d…` |
| 3. tag + push | annotated `v0.5.0rc7` (object `06220b8…`) → 04ef470; `git push --no-follow-tags origin refs/heads/main:refs/heads/main refs/tags/v0.5.0rc7:refs/tags/v0.5.0rc7` | remote main = 04ef470; remote tags 21; existing tags unchanged |
| 4. GitHub Release | pre-release `v0.5.0rc7`, not a draft, 4 assets (ZIP, macro, manifest, SHA256SUMS) | downloaded assets pass `sha256sum -c`; SHA256SUMS identical to the committed copy. Release body: RELEASE_NOTES with a released-status header (the committed notes keep the pre-release status text) |
| 5. Website | repository PEoC-VLJ/peoc-layout-toolkit-website: `c78c0a9` (prepared) + `2697eb8` (status text: released) merged `--no-ff` as `d68d4c3` into main, pushed; Pages workflow run 50085224115 success | live at https://peoc-vlj.github.io/peoc-layout-toolkit-website/ (pages 200, rc7 footer and images served); 714 links/anchors resolved before deploy |
| 6. Branch deletion | `rc7-release-preparation` deleted locally (`git branch -d`, merged; never pushed) | branches: main, develop |

Notes:
- `develop` is an ancestor of `main` after the release merge.
- The old website address `https://jduroncortiz.github.io/peoc-layout-toolkit-website/` (README, earlier docs) returns
  404 since the repository moved to the organisation; links need updating in a later commit.
- README, DELIVERY and RELEASE_NOTES in the tagged tree still describe rc7 as "prepared and under review"; the release
  page and the website give the released status.


## Final publication: v0.5.0rc7.post1 (2026-12-19, decision `RC7_final_publication_authorisation.md`)

The final decision's step "create `v0.5.0rc7`" collided with the existing tag (readiness s.11). Owner decision
2026-12-19: publish the corrected package as **`v0.5.0rc7.post1`**; `v0.5.0rc7` stays unmoved and is marked superseded.

| Step | Result | Evidence |
|---|---|---|
| Version bump 0.5.0rc7 -> 0.5.0rc7.post1 | 6 version files + user docs; code diff vs `04ef470` = version strings only; 15 layout/delivery tests passed | `ed1a1bc` |
| Final package (source `ed1a1bc`, evidence `0ef03f4`) | PASS: builder problems none, 2 336 files; licence 9/9; install verification 11/11 (title 0.5.0rc7.post1, rollback rc6, upgrade, uninstall, 116 package tests, ZIP privacy scan 0 hits, ZIP quick start 141.537 Ohm) | `docs/release/rc7/*.json`, `SHA256SUMS.txt` |
| Pre-publication checks | remote unchanged (main `04ef470`, develop `056cdfe`), 21 tags identical, no `v0.5.0rc7.post1`; privacy/credential review of the 41 changed files: 0 hits; bundle `~/peoc_backup/rc7_pre_publication_20261219/peoc-layout-toolkit_rc7post1_pre_publication.bundle` (sha256 `3d5fb9bd...a7b3`), verified and restored (3 branches, 21 tags, fsck clean) | - |
| develop | `--no-ff` merge `f6276a2` (tree = `0ef03f4`); 24 integration tests passed; pushed fast-forward `056cdfe..f6276a2` | - |
| main | `--no-ff` merge `9a84947` (parents `04ef470` + `f6276a2`; tree = `0ef03f4`, staged diff vs develop empty); pushed `04ef470..9a84947`; develop fast-forwarded to `9a84947` and pushed | - |
| Tag | annotated `v0.5.0rc7.post1` (object `ac4acdc`) -> `9a84947`, pushed with an explicit refspec; remote 22 tags = local, all identical; `v0.5.0rc7` unchanged (`06220b8` -> `04ef470`) | - |
| GitHub pre-release | https://github.com/PEoC-VLJ/peoc-layout-toolkit/releases/tag/v0.5.0rc7.post1, published pre-release, 4 assets; re-downloaded: `sha256sum -c` OK, SHA256SUMS identical to the committed file | - |
| Old release | `v0.5.0rc7` retitled "superseded by v0.5.0rc7.post1", superseded note added to its notes; assets kept (private repository) | - |
| Website | main `c103dc3` (`--no-ff` merge of `e2230a2` over the owner's 18 Dec commits); 766 refs OK; two-row desktop nav at 1280 px usable (37 px targets, no overflow); no overflow or broken images at 375 px; Pages run 50480717257 success; live pages show rc7.post1 and ZIP `a25296a3...` | - |
| Temporary branches | `rc7-final-corrections` (never pushed), website `rc7-post1-update`, `rc7-sa013-update` deleted after merge checks; remote: main + develop only | - |

Assets (SHA-256): ZIP `peoc-layout-toolkit-0.5.0rc7.post1.zip` `a25296a30afd0b8940726b50fa65eb7a0ff2ce24cdde539d1bce758c0ee60d60`
(75 037 528 B); macro `2bb8a22661d9fe14a311c3fd8b460ed98f34f31165c005d17ddcbc7ad7dd492e` (unchanged since rc6); manifest
`f917ecf8af4f01e842091235da18a214e2cf7ca568437737d1ec473ee2f7f47f`; SHA256SUMS `3bd76664d10fd80c7239eba9f0b1f94f99b338d9d4ccff08d5d4a646563162da`.

s.5: SA-010 code is in main as authorised; GP stays experimental and default-off (manifest `sa010` inventory). GPL-3.0
PCell components (`third_party/ihp_sg13g2_pycell/`) are retained with their licence texts; the project is not described as
exclusively Apache-2.0; the licence inventory found no unresolved redistribution obligation (9/9).

Collaborators (s.9): install and update per `RELEASE_NOTES.md` s.5 (A checkout update with `git pull --ff-only origin main`,
B ZIP install with a self-chosen folder and `PEOC_REPO`, C confirm title 0.5.0rc7.post1 and the NMOS_NG1 quick start
~141.5 Ohm, D rollback to rc6, E uninstall). A checkout on `v0.5.0rc7` gets the same software; update for the corrected metadata.

Limitations: no new full regression (last 956/956 on `4b1bf2c`; the code is unchanged since); no new operating points; the
KLayout instances of verification steps 5-7 were ended by the verifier after writing their records; the v0.5.0rc7 assets
still contain the corrected private paths (visible only to repository collaborators; deleting them needs an owner decision);
NAS copy PENDING (unreachable on 2026-12-17, not polled). SA-014 not started.
