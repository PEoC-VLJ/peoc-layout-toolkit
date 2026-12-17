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
