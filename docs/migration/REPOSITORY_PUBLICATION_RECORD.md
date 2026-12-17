# Repository publication and branch retirement: final record

Date: 2026-12-06. Decision: `docs/directives/REPOSITORY_publication_and_retirement_decision.md` (recorded in 641b1d8).
Status: **accepted by the Scientific Assessor; repository consolidation formally closed.** The assessor independently imported
the post-integration bundle, verified its SHA-256, ran Git integrity checks, confirmed the retired tips are reachable from
develop, compared the 14 original tags with the SA-009-C1 bundle and checked rc6 independence from the 15 SA-010 commits.
Evidence: `docs/migration/evidence/publication/` (command outputs `01`–`16`, scripts `verify_remote.py`, `retire.sh`).
Integration details: `REPOSITORY_INTEGRATION_REPORT.md`.

## Branches (remote = `origin`, private org repo `PEoC-VLJ/peoc-layout-toolkit`, default branch `main`)

| Branch | Tip at publication | Action |
|---|---|---|
| main | `c749d8bbc287601261e72816aa5c89418b433300` | unchanged |
| develop | `641b1d8bf12fc6340327c9c7a53a0074cfa735b5` | new remote branch, upstream tracking (`git push --no-follow-tags -u origin refs/heads/develop:refs/heads/develop`) |
| rc6-config-hardening | `0b4017fafc8d2f037f290371ba9437513676ba2c` | fast-forward from `5752b26118ebc566aaac36473003bcf27b79e378` |

This record and the assessor's STATUS.md are committed on top of 641b1d8 (one documentation-only commit, fast-forward push).

## Checkpoint tags (annotated, scientific checkpoints, not releases)

| Tag | Tag object | Target |
|---|---|---|
| `sa009-c1` | `1cf6efc21e321b76bbb50d0ee44461c992df06f5` | `6959fc6376f6eaf4c96e451f914bf19609c022b3` |
| `sa010-pilot-closeout` | `a93cf3bc746d4e52dbd183d02542e416a5371603` | `f9442577ace32d0ff091be89fea6aa4eee7ef920` |

Collision check before creation: both names absent locally and remotely. Each pushed by explicit refspec. Remote and local
tag objects identical. The 14 original tags are unchanged (object id and peeled target, local and remote): 16 tags in total.

## Branch retirements (one at a time, lease-guarded)

Before each deletion, live checks: tip = expected, ancestor of published develop 641b1d8, not the default branch, not
protected, no open PR. Command: `git push --no-follow-tags --force-with-lease=refs/heads/<B>:<tip> origin :refs/heads/<B>`.

| Remote branch | Exact tip deleted | Result |
|---|---|---|
| sa008-release | `d30580c1531a37f098a5d42d4f7ca4f49144a63e` | deleted, absent afterwards |
| sa009-multiprofile | `f3164ede47f2547935ed62b5e4d53d63a2e2b39b` | deleted, absent afterwards |
| sa009-corrections | `6959fc6376f6eaf4c96e451f914bf19609c022b3` | deleted, absent afterwards (tip tagged `sa009-c1`) |
| sa010-physics-ml-optimisation | `ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5` | deleted, absent afterwards |
| local sa010-physics-ml-optimisation | `ac100a0` | `git branch -d` (merged into develop) |

Remote layout afterwards: exactly main, develop, rc6-config-hardening. No stale remote-tracking refs remained.
Platform checks (`02`): repository private, no forks, no pull requests ever, no protected branch; rulesets not readable on
the current plan (HTTP 403). All commits on the retired branches have one author. The repository has two read-only
collaborators; the user confirmed in chat that neither relies on the retired branches.

## Backups

| Bundle (`C:\Users\jduro\peoc_backup\`) | Size (bytes) | SHA-256 |
|---|---|---|
| `peoc_repo_2026-12-06_641b1d8_postintegration.bundle` (26 refs, verified, all local branches and tags) | 78,295,171 | `407006151ba781c6f9d93898094768462eb7456dcec95d7fe7f3071fb91d698e` |
| `peoc_repo_2026-12-06_ac100a0_preconsolidation.bundle` (retained, unchanged) | 78,561,996 | `fb8515044410fd6207dac4094bea6e1230c1b09aa38e83deeb41ea4f326ecec4` |

Earlier bundles of 2026-12-02/03/05 retained unchanged.

## Privacy review

Publication payloads (develop `ac100a0..641b1d8`, rc6 `5752b26..0b4017f`): no credentials, keys, tokens or credential URLs
(`04_privacy_*.json`). In the committed copies of this evidence, the two collaborator logins and the author e-mail address
are redacted (`02`, `04`); the unredacted originals stay outside the repository in `C:\Users\jduro\peoc_work\publication\ev`.
Local absolute paths remain, as in all historical evidence.

## Not done (not authorised)

No merge into main, release, protection change, rebase, squash, force update, tag movement, new regression or simulation.
Manual KLayout GUI acceptance remains open. OneDrive archive and stale KLayout installation untouched.
