# Repository consolidation: integration report

Date: 2026-12-06. Directive: `docs/directives/REPOSITORY_consolidation_directive.md` (Scientific Assessor, 2026-12-06).
Clone: `C:\GitHub\peoc-layout-toolkit`. Evidence: `docs/migration/evidence/consolidation/` (scripts and small records only).
**Status: local integration done and verified. Waiting for Scientific Assessor review.** The only remote write was the
authorised fast-forward of `sa010-physics-ml-optimisation`. No other push, no tag, no branch deletion, no merge into `main`.

## 1. Summary

| Gate | Verdict | Measured | Evidence |
|---|---|---|---|
| §3 Preflight (env, HEAD, clean tree, origin) | **PASS** | `ac100a0dfe00…` on `sa010-physics-ml-optimisation`; `PEOC_REPO` = clone, `PEOC_SA010_WORK` = `C:\Users\jduro\peoc_work\sa010`; local `core.autocrlf=false`; only untracked file = the new directive (SHA-256 `a69c2be9…486974e`); origin = `https://github.com/PEoC-VLJ/peoc-layout-toolkit.git` | `01_preflight_before_fetch.txt` |
| §3 Fetch (no force, no prune) and baseline comparison | **PASS** | all 6 remote branch tips equal the expected baseline (SA-010 = 76593fa before the push); fetch changed no ref; the 14 remote tags equal the local tag objects | `02_fetch_output.txt`, `03_refs_after_fetch.txt` |
| §3 Earlier decisions at HEAD | **CHECKED** | see §2 | `04_commit_inspection.txt` |
| §3 Backup bundle | **PASS** | `C:\Users\jduro\peoc_backup\peoc_repo_2026-12-06_ac100a0_preconsolidation.bundle`, 78,561,996 bytes, SHA-256 `fb8515044410fd6207dac4094bea6e1230c1b09aa38e83deeb41ea4f326ecec4`, `git bundle verify` okay, 24 refs (2 local branches, 7 remote-tracking, 14 tags, HEAD), complete history. Free space on C: 22 GB. The 5 earlier bundles were left untouched | `05_backup_bundle.txt` |
| §3 Privacy scan of the three commits | **PASS** | 51 introduced files incl. every member of the 3 archives (2 tar.gz, 1 zip): 0 hits for private keys, tokens, cloud keys, bearer headers, password assignments or credential URLs. E-mail addresses only in commit metadata (the author identity, already on the remote in earlier commits, and the co-author trailer). Local absolute paths (383 `C:\Users\jduro`, 194 OneDrive) as in all historical evidence | `06_privacy_scan.json`, `privacy_scan.py` |
| §3 SA-010 fast-forward push | **DONE, verified** | `git push --no-follow-tags origin ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5:refs/heads/sa010-physics-ml-optimisation` → `76593fa..ac100a0`; `ls-remote` afterwards: SA-010 = ac100a0, every other branch and all tags unchanged | `07_sa010_push.txt` |
| §4 Trial integration (temporary clone, push URL disabled) | **PASS** | three steps clean, no conflict; 56/56 gates pass; tracked bytes = blobs | `08_trial_integration.txt`, `09_trial_verify.json` |
| §4.1–4.3 Operational integration | **PASS** | same script; no conflict; trees identical to the trial (§3); 56/56 gates pass | `10_operational_integration.txt`, `11_operational_verify.json` |
| §4.2 rc6 targeted tests + PSP | **PASS** | 108 passed, 0 failed, 0 skipped (36.1 s) on 0b4017f; `verify_psp_runtime.py` status AVAILABLE, no problems | `12_rc6_targeted_tests.txt` |
| §5 `core.autocrlf=true` checkout | **PASS** | develop 1,858/1,858 and rc6 1,773/1,773 tracked files byte-identical to their blobs; `git status` clean; `git add --renormalize .` staged 0 files (temporary clones only, deleted afterwards) | `14_autocrlf_true_check.txt`, `autocrlf_check.sh` |
| §5 S1/S2 reproduction (once) | **PASS** | S1 R = 8.171074335595675 Ω, rel. **6.24e-12**; S2 R_DS(on) = 181.6473448113323 Ω, rel. **3.68e-7** (tol. 1e-5); GDS SHA-256 before = after = historical | `smoke/s1_passive.json`, `smoke/s2_mosfet.json` |
| §5 Full regression on final develop | **PASS** | **654 passed + 8 subtests passed (662 JUnit cases), 0 failed, 0 errors, 0 skipped**, 8 warnings (FutureWarning of the legacy educational pipeline, as before); 3,182.5 s pytest (53.0 min), on `ece818c` | `full_suite_provenance.json`, `full_suite_pytest.txt`, `full_suite_junit.xml` |
| §6 Tags | **PASS** | all 14 tag object ids and peeled targets unchanged; all reachable from develop | `11_operational_verify.json` |

## 2. Earlier decisions and inconsistencies (addendum)

* `ac100a0` holds the two earlier migration decisions verbatim: `MIGRATION_final_verification_decision.md` (provisional
  acceptance of Part A, authorisation of Part B) and `MIGRATION_acceptance_and_SA-010_closeout_decision.md` (migration
  acceptance for S1/S2/S4/S5, authorisation of S3, `.gitattributes` and the SA-010 closeout). `SA-010_pilot_assessment.md`
  is in `f944257`. My preflight sentence "no file recording the assessor's acceptance" was therefore too broad. Correct
  statement: the migration acceptance was recorded. The final acceptance of S3, `.gitattributes` and the SA-010 closeout,
  and the consolidation decision, were not recorded before the directive of 2026-12-06. That directive is now committed
  (`ece818c`). No earlier decision was changed, overwritten or removed.
* MIGRATION_REPORT §C4/§B9 proposed `release/0.5`, a direct byte-integrity commit on develop, and develop = SA-009-C1 + main
  only. The directive supersedes this: rc6 is reused, `b36e0df` is cherry-picked with `-x` (equivalent duplicate patch,
  patch-id `b170ce52…` identical), and SA-010 is merged. MIGRATION_REPORT.md itself is not edited.
* `docs/ai/STATUS.md` at ac100a0 told the reader to restart the app (stale OneDrive `PEOC_REPO`) and to wait for review of
  the closeout. Both are resolved and replaced in `ece818c`.
* The local agent instructions (`.claude/CLAUDE.md`, git-ignored) said "No remote exists: do not push", listed only three
  root files although `tests/test_source_layout.py` allows seven, and told milestone work to tag on its own. See §6.
* **The assessor's SA-009 final acceptance record (`docs/directives/SA-009_final_acceptance.md`) is on the SA-010 branch only**
  (commit ffc2568, the first SA-010 commit). rc6 therefore does not carry it, and must not take it through SA-010 ancestry.
  If rc6 needs it, a separate documentation-only change is required (not made).
* The S3 runtime increase (MIGRATION_REPORT §C1) is recorded, not explained. Timing in this report is not compared causally.

## 3. Commits created (all local)

| Step | Commit | Branch | Content |
|---|---|---|---|
| 4.1.1 | — | `develop` created at `6959fc6376f6eaf4c96e451f914bf19609c022b3` (`--no-track`) | — |
| 4.1.2 | `eac936364cb319709c64b26a26b0464b4a082515` | develop | `--no-ff` merge of main `c749d8b` (README.md only) |
| 4.1.3 | `d240202eef64d85968cfa8d299c8793656afc1a6` | develop | `cherry-pick -x b36e0df` (message ends `(cherry picked from commit b36e0dfd2e0c…)`). **Pre-SA-010 integration baseline** |
| 4.2 | `0b4017fafc8d2f037f290371ba9437513676ba2c` | rc6-config-hardening (tracking origin, was 5752b26) | `--no-ff` merge of d240202 |
| 4.3 | `4f5a0a41e8bed72fe775845f61b8949d2fa0efff` | develop | `--no-ff` merge of SA-010 tip ac100a0 |
| 4.4 | `ece818c8e8598204c486142c64d593f60b3ff116` | develop | directive (byte-identical to the supplied file) + STATUS.md. **Tested commit** |
| 8 | this report commit | develop | report + `docs/migration/evidence/consolidation/` (documentation/evidence only) |

Trial-clone commits had other ids (timestamps) but identical trees: pre-SA-010 `a8654a49…`, rc6 `df261609…`, develop
`3375ea86…` (tree ids). The trial clone was deleted after the comparison.

## 4. Byte, ancestry and exclusion proofs (`verify_integration.py`, 56 gates, all PASS)

* **Pre-SA-010 baseline d240202 vs 6959fc6:** exactly 5 paths changed: README.md, `.gitattributes`,
  `tests/test_source_layout.py`, `docs/migration/evidence/gitattributes_verify.{sh,txt}`. The 4 protection files equal the
  blobs of b36e0df. The other 1,763 blobs of 6959fc6 (all historical evidence included) are unchanged.
* **README.md** on d240202, rc6 0b4017f and develop equals main's blob (main tip c749d8b unchanged).
* **rc6 exclusion.** The SA-010 branch adds 15 commits on top of 6959fc6. The first is `ffc2568` ("SA-010: record SA-009
  final acceptance and the SA-010 directive"), the first implementation commit is `20a33d9`. **None of the 15 is an ancestor
  of 0b4017f**; ac100a0 is not an ancestor. Ancestors verified: 6959fc6, 5752b26, c749d8b, d240202. rc6 tree = rc6
  hardening tree (8 own paths, disjoint from the baseline paths) + README + protection patch, exactly. New paths on rc6:
  only `.gitattributes` and `gitattributes_verify.{sh,txt}` (intended protection evidence). No `docs/SA-010/`,
  `tools/sa010/`, `tests/test_sa010*`, `optimisation/sa010_methods.py`, `gp_service.py` or `physics_reference.py`.
  Exceptions: none.
* **develop 4f5a0a4:** tree = ac100a0 tree except README.md (main's). All 34 `docs/SA-010/` blobs (pilot report, records,
  both review ZIPs, closeout archives) equal ac100a0. Protection files equal b36e0df. The 8 rc6 paths are unchanged from
  6959fc6 (rc6 not merged). Both equivalent protection commits (b36e0df, d240202) are reachable.
* **Retirement proof (`merge-base --is-ancestor`, exact tips):** sa008-release d30580c, sa009-multiprofile f3164ed,
  sa009-corrections 6959fc6, sa010-physics-ml-optimisation ac100a0 → all ancestors of develop. rc6 (5752b26 and 0b4017f)
  is **not** an ancestor of develop: it remains independent and must be kept.
* **Working tree** of develop: 1,858 tracked files hashed with `git hash-object` semantics, all equal to HEAD blobs.

## 5. Regression and provenance

Command (established invocation, `full_suite_run.py`): `C:\Python313\python.exe -m pytest tests Testing -q -rfEs -p no:cacheprovider
--durations=30 --junitxml=…` from the clone, child environment `PEOC_REPO` = clone, `PEOC_SA010_WORK` =
`C:\Users\jduro\peoc_work\sa010`, `KLAYOUT_HOME` = new empty folder (still empty afterwards), PYTHONHOME/PYTHONPATH removed,
`PYTHONDONTWRITEBYTECODE=1`. Real `~/KLayout`: 411 files hashed before and after, **unchanged**. HEAD before = after =
`ece818c8e8598204c486142c64d593f60b3ff116` (develop), `git status` empty before and after.

| Scope | Result |
|---|---|
| Complete suite `tests/` + `Testing/` | **654 passed + 8 subtests, 0 failed, 0 errors, 0 skipped** (662 JUnit cases); wall 3,184.6 s |
| of which SA-010 (`test_sa010_methods` 7, `test_sa010_reference_problems` 16) | 23 passed (= the closeout count) |
| of which the nine S3 electrical files | 89 passed (9/8/2/9/4/14/28/8/7, same distribution as MIGRATION_REPORT §C1) |
| Difference to the last full run (SA-009-C1: 631 + 8 subtests) | +23 = exactly the SA-010 tests; nothing else added or lost |
| S1/S2 (once, `smoke_s1_s2.py --out` outside the tree; historical evidence not touched) | PASS 6.24e-12 / PASS 3.68e-7 |
| rc6 targeted (on 0b4017f, before develop's regression) | 108 passed; PSP AVAILABLE |

Runtime is 53.0 min vs 24.1 min for SA-009-C1. Largest items: `test_windows_delivery` install/upgrade/rollback 516 s,
the two deliberate 300 s timeout tests, `test_cache_aware_release` (two tests 233 s and 220 s). The cause was not
investigated; as for S3, this is recorded, not explained, and timing is not an acceptance criterion.

Provenance: Python 3.13.2 (`C:\Python313\python.exe`), numpy 2.4.6, scipy 1.18.1; package
`C:\GitHub\peoc-layout-toolkit\klayout_power_switch_extractor`; klayout module `%APPDATA%\Python\Python313\site-packages\klayout`;
ngspice-47 `validation\dev4\tools\ngspice47\Spice64\bin\ngspice_con.exe` `22d5cae2bd32…8233ab`; PSP103 OSDI
`validation\dev4\compile\psp103.osdi` `3d00d8fa058e…46bf14` (openvaf 23.5.0, source `9bab5086…95cd50`); OSDI manifest
`a47e0f955495…97c5`; PDK commit 5e6d592; PSP 103.6 model cards with library hashes as in `full_suite_provenance.json`;
`klayout_app.exe` `d3e8d8caf863…60a3` (= SA-003 LVS evidence). All identical to the accepted migration record.

After the regression all 56 integration gates were run again (`16_post_regression_verify.json`): all PASS, working
tree of develop byte-identical to `ece818c` (pilot evidence included), status clean.

## 6. Instruction updates

* Committed (`ece818c`): `docs/ai/STATUS.md` (40 lines): acceptances, process environment, method C experimental,
  integration done vs proposed, open gates, SA-011/SA-012 on hold (earlier SA-011 Checkpoint 1 permission paused).
* Local, git-ignored (not staged): `.claude/CLAUDE.md` (organisation remote and active clone; roles of main, develop and the
  independent rc6 line; merges only, no rebase/squash/force, tags never moved; explicit per-action approval for push, tag,
  deletion, release and merge into main; root file list aligned with `tests/test_source_layout.py` incl. `.gitattributes`;
  full-suite command; tags only proposed by milestones) and `.claude/skills/sa-milestone/SKILL.md` step 9 (no self-tagging).
  Reversible: originals in `C:\Users\jduro\peoc_work\consolidation\claude_local_backup\` (SHA-256 `673fbf7b…` and
  `1b48e30b…`); the diff is `13_claude_md_local.diff`. No credentials. No push permission was granted in the instructions.
* The directive index (`docs/directives/README.md`) is a naming rule without a list, so it needed no change.

## 7. Final refs

| Ref | Local | Remote (`origin`, after `ls-remote`) |
|---|---|---|
| main | c749d8bbc287601261e72816aa5c89418b433300 (unchanged) | c749d8bbc287601261e72816aa5c89418b433300 |
| develop (checked out) | report commit on top of ece818c8e8598204c486142c64d593f60b3ff116 (tested) | — (not pushed) |
| rc6-config-hardening | 0b4017fafc8d2f037f290371ba9437513676ba2c | 5752b26118ebc566aaac36473003bcf27b79e378 |
| sa010-physics-ml-optimisation | ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5 | ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5 (pushed) |
| sa008-release / sa009-multiprofile / sa009-corrections | — | d30580c… / f3164ed… / 6959fc6… (unchanged) |
| 14 tags | unchanged | unchanged, not pushed again |

The report commit changes only `docs/migration/REPOSITORY_INTEGRATION_REPORT.md` and `docs/migration/evidence/consolidation/`
(documentation/evidence). Throwaway work folder: `C:\Users\jduro\peoc_work\consolidation` (trial clone and autocrlf
clones already deleted; isolated KLayout home and draft files may be deleted).

## 8. Proposed remote actions (NOT performed; each needs separate approval, in this order)

1. `git push --no-follow-tags origin refs/heads/develop:refs/heads/develop` (new remote branch).
2. `git push --no-follow-tags origin refs/heads/rc6-config-hardening:refs/heads/rc6-config-hardening` (fast-forward 5752b26 → 0b4017f).
3. Verify remote tips; re-run the ancestry checks of §4 against the remote refs.
4. Annotated tags after a collision check (both names are free today): `git tag -a sa009-c1 6959fc6376f6eaf4c96e451f914bf19609c022b3`
   and `git tag -a sa010-pilot-closeout f9442577ace32d0ff091be89fea6aa4eee7ef920` (scientific checkpoints, not releases); push
   each by explicit refspec.
5. Delete, one authorisation each, after re-checking local and remote refs: remote `sa008-release`, `sa009-multiprofile`,
   `sa009-corrections`, `sa010-physics-ml-optimisation`; local `sa010-physics-ml-optimisation`. Keep main, develop, rc6.

## 9. Limitations

* The regression ran in this workstation's environment only; no independent machine. Manual KLayout GUI acceptance is still
  open (MIGRATION_REPORT §B3); scripted checks are not equivalent.
* Remote state was read with `git fetch`/`ls-remote`; GitHub branch protection settings were not inspected or changed.
* rc6 got targeted tests only (settings/profile/source-layout + PSP), not a full release regression or group acceptance.
* The `-x` cherry-pick creates a second commit with the same patch as b36e0df on develop (accepted by the directive).
