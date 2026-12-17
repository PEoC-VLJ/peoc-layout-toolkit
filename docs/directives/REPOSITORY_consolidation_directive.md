# Scientific Assessor decision — Repository consolidation

**Date:** 2026-12-06  
**Project:** PEoC Layout Toolkit  
**Status:** Authorised local integration; publication and retirement gates remain closed.

## 1. Decisions and precedence

The technical workspace migration and SA-010 scientific closeout are accepted. SA-010 is a bounded nominal, one-seed scientific pilot, not production or full reliability acceptance. The Metal3-only campaign is closed. Method C remains experimental and must not become the production default. No new optimisation, headroom or replication campaign is authorised.

The assessor accepts the reported migration results: 564 initial regression passes (plus 8 subtests), S3 89 passed / zero failed / zero skipped / zero errors, S1 relative resistance deviation 6.2e-12, S2 deviation 3.7e-7 against tolerance 1e-5, S4 scripted GUI verification and S5 GP portability. Manual GUI acceptance is still open. The reported S3 runtime increase is recorded, not explained or accepted as a causal finding. The assessor reviewed MIGRATION_REPORT.md and .gitattributes; the raw S3 logs and live Windows repository have not been independently inspected by the assessor.

The latest SE preflight reports the correct session root, inherited variables, clean working tree and expected HEAD. The old process-environment issue is resolved for this session. No Windows restart or repeat migration campaign is required.

This directive supersedes conflicting operational restrictions and obsolete integration steps in CLAUDE.md, STATUS.md, MIGRATION_REPORT.md §C4/B9, and earlier migration directives, **only for the explicitly authorised actions below**. Earlier physical modelling, scientific acceptance and evidence-preservation constraints remain binding. User approval prompts in the execution environment must still be respected.

## 2. Scope and target architecture

- Permanent `main`: reviewed academic publication and release branch. Keep current tip unchanged during this task.
- Permanent `develop`: integrated SA-009-C1 and accepted experimental SA-010, with academic main history and byte-integrity protection.
- Temporary existing `rc6-config-hardening`: independent rc6 preparation based on SA-009-C1, academic main history and byte-integrity protection; no SA-010 experimental implementation.

Do **not** create `release/0.5`. Reuse `rc6-config-hardening`. Do not merge rc6 into develop yet; integrate it only after its separate acceptance. SA-011/SA-012 implementation and new rc6 GUI changes are outside this task.

## 3. Preflight, decision record, backup and existing push

Work only in `C:\GitHub\peoc-layout-toolkit`. Computational scratch and temporary integration trials may use `C:\Users\jduro\peoc_work` outside the source tree. No active development in OneDrive.

Expected starting state before recording this directive:

- Branch `sa010-physics-ml-optimisation`, HEAD `ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5`.
- `PEOC_REPO=C:\GitHub\peoc-layout-toolkit`; `PEOC_SA010_WORK=C:\Users\jduro\peoc_work\sa010`.
- `core.autocrlf=false` locally.
- Clean index and working tree, except the newly supplied `docs/directives/REPOSITORY_consolidation_directive.md` if not yet tracked. Treat that explicitly identified file as expected, verify its contents, and temporarily preserve it outside the checkout if required for clean branch switches. Do not lose it or include it in the already authorised three-commit push. No stash of unrelated work.
- Origin is the private organisation repository `https://github.com/PEoC-VLJ/peoc-layout-toolkit.git` (verify equivalent configured URL).

Fetch remote refs and tags without forcing or pruning; record actual local/remote tips and compare to the following reported expected baseline (not a substitute for live verification):

| Remote branch | Expected tip |
|---|---|
| main | c749d8bbc287601261e72816aa5c89418b433300 |
| sa008-release | d30580c1531a37f098a5d42d4f7ca4f49144a63e |
| sa009-multiprofile | f3164ede47f2547935ed62b5e4d53d63a2e2b39b |
| sa009-corrections | 6959fc6376f6eaf4c96e451f914bf19609c022b3 |
| rc6-config-hardening | 5752b26118ebc566aaac36473003bcf27b79e378 |
| sa010-physics-ml-optimisation | 76593fa8a4ee8e465bb005c4b1b63cbefb48facd, or ac100a0 if the previously authorised push already occurred |

Stop on unexpected divergence, changed tag objects, unexpected branches requiring reconciliation, dirty files unrelated to this directive, or wrong environment. Do not force any fetch, push or checkout.

Inspect whether the previously committed migration decisions actually exist at HEAD: use `git ls-tree`/`git show` and inspect `ac100a0`. The new preflight description of missing acceptance files is not entirely consistent with MIGRATION_REPORT.md §C5. Distinguish prior migration authorisation documents from this final acceptance/consolidation decision. Do not recreate, overwrite or silently remove earlier decisions.

Create a dated Git bundle under `C:\Users\jduro\peoc_backup` covering all existing refs before integration; verify the bundle, record SHA-256, full ref inventory and free disk space. Preserve earlier bundles and raw archive. Observe existing computational disk guards.

**Remote write exception:** after checking the actual three local commits (`b36e0df`, `f944257`, `ac100a0`) and all newly introduced material for credentials/private information, the user/assessor authorises only a normal fast-forward push of the existing SA-010 tip `ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5` to `origin/sa010-physics-ml-optimisation`. Use an explicit source and destination ref, no tags, no force, no other branches. If already published and exact, verify rather than repeat. Verify the remote tip after push. Do not push this new directive or any new integration commits yet. If privacy review fails, stop and report rather than rewriting the accepted history.

## 4. Trial integration and actual local integration

First reproduce the following exact integration with the final commits in an isolated temporary clone (no changes to the operational refs). Ensure byte-preserving checkout (`core.autocrlf=false`), sufficient free disk space, no accidental publication and explicit environment isolation. Do not copy the full validation archive or repeat heavy simulations in the trial. Report conflicts before resolving anything that changes scientific content or evidence. If clean, perform the same local integration in the operational clone.

### 4.1 Establish pre-SA-010 develop baseline

1. Create `develop` from the verified `origin/sa009-corrections` tip 6959fc6.
2. Merge the verified `origin/main` using `--no-ff`. Preserve README.md byte-for-byte from current main. Do not change main itself.
3. Cherry-pick `b36e0df` using `-x`. This deliberate duplicate equivalent patch is accepted, so rc6 receives protection without SA-010 ancestry. Preserve the existing original commit unchanged. No global renormalisation.
4. Record the full resulting commit hash as the **pre-SA-010 integration baseline**. Verify that only intended changes exist versus 6959fc6, that .gitattributes equals the accepted file, that the historical evidence hashes are unchanged, and that academic README matches main.

### 4.2 Prepare the independent rc6 branch

Create a local tracking branch for the existing verified `origin/rc6-config-hardening` if necessary (do not create a second release branch). Merge the pre-SA-010 baseline into it with `--no-ff`. Record the resulting hash. Verify ancestry of 6959fc6, 5752b26, academic main and the new protection cherry-pick. Verify that **no SA-010-specific implementation commit** is an ancestor (including the first SA-010 implementation commit identified from the actual graph, not merely 76593fa or ac100a0). Compare the tree to the expected union of SA-009-C1, rc6 hardening, README and byte-integrity patch. No experimental SA-010 modules or files beyond those already present on the pre-SA-010 base or intentionally cherry-picked protection evidence. Record any exceptions explicitly.

Run targeted rc6 settings/configuration tests, root-file layout checks and PSP provenance verification. Do not add GUI changes or claim release acceptance. Never merge final SA-010-containing develop into rc6.

### 4.3 Integrate accepted SA-010 into develop

Return to develop and merge the complete SA-010 tip ac100a0 with `--no-ff`. Do not cherry-pick migration documentation separately. Both equivalent protection commits may now be reachable; preserve them, and verify final protected file bytes. Preserve original pilot ZIP, records and historical tags. Verify academic README still matches main. Do not merge rc6 changes into develop at this stage.

### 4.4 Record current decision and update agent instructions

On develop, stage this directive at `docs/directives/REPOSITORY_consolidation_directive.md` and record it in a separate local documentation commit with the relevant updates to CLAUDE.md and docs/ai/STATUS.md. Explicit staging only. If the file was saved in a temporary location during integration, restore it exactly. Update any directives index as needed without rewriting earlier decisions.

Update obsolete CLAUDE.md wording about no remote existing: identify the organisation remote, active clone, main/develop roles, independent rc6 line, and explicit approval gates for pushes, deletions, tags and releases. Permit the root `.gitattributes` file consistently with the accepted source-layout test. Do not replace the old no-push instruction with unrestricted push permission. Reconcile local ignored `.claude` instructions only where necessary, record reversible changes and do not stage private configuration. No credentials in project instructions.

STATUS.md must record migration acceptance, correct current process environment, SA-010 bounded closeout acceptance, method C experimental status, integration status, open manual GUI/rc6 and provenance gates, and SA-011/SA-012 on hold until separate authorisation. Clearly distinguish accomplished from merely proposed actions. The earlier conditional SA-011 checkpoint authorisation is paused during consolidation.

Record historical/current inconsistencies in the integration report or a clearly labelled addendum. Do not edit raw evidence or rewrite historical acceptance records. The equivalent operational instruction correction may be carried separately to rc6 in the future; it is not permission to bring SA-010 docs or code to rc6.

## 5. Verification gates

Use ancestry and byte/hash checks plus targeted tests for intermediate baselines. Reuse accepted fresh-checkout evidence for unchanged protection rules and confirm the actual integrated tree behaves with `core.autocrlf=true` in a temporary checkout. Compare tracked bytes to the corresponding Git blobs, accounting for explicitly intentional changes. No global renormalisation of the operational index. Preserve vendored PDK and model resources. Where merge attributes prohibit textual merges, never choose a side without a justified exact-byte comparison.

Run **one complete regression** on final develop after integration (tests/ and Testing/, including existing SA-010 tests and the nine S3 files where collected). Use the established invocation and isolated temporary KLayout homes for installer tests. Verify PSP runtime and interpreter/model provenance. Execute S1/S2 reproduction once using the historical configurations in MIGRATION_REPORT.md and the accepted relative tolerance 1e-5. Do not run scripts that overwrite historical evidence. Do not duplicate S3 or SA-010 tests already collected by the full suite. Separate genuinely required targeted tests only if not covered. Record full counts including skips/subtests, failure details, wall time, dependency paths/hashes, and scope. No additional electrical optimisation evaluations. Any failure or skipped required electrical test is a review blocker; do not make unapproved physics/source fixes to obtain a pass.

After tests, verify working tree and pilot bytes. If final documentation/report commits are made after the regression, confirm their diff is documentation/evidence only. Leave develop checked out, clean, with exact tested commit recorded.

## 6. Future publication, tags and branch retirement — not authorised now

Verify original tag ref object IDs and peeled targets unchanged (all 14). Preserve reachability of original historical commits from develop/main/rc6 as appropriate. Show `merge-base --is-ancestor` success for exact tips of sa008-release, sa009-multiprofile, sa009-corrections and SA-010 against develop. Verify rc6 tip separately remains independent and retained. Check both local and remote refs again before any eventual retirement.

Propose two annotated scientific checkpoint tags, `sa009-c1` at 6959fc6 and `sa010-pilot-closeout` at f944257 (scientific closeout commit; migration tip ac100a0 remains reachable through develop). These names and target choices are approved in principle, subject to collision check and final separate creation approval. They are scientific checkpoints, not production releases; no `sa010-implementation` tag implying full production completion. Do not create, move or push any tags now.

After separate assessor review, planned publication order: push develop and the prepared rc6 branch (normal non-forced pushes), verify their exact remote tips and ancestry of all retired branches, create/publish approved checkpoint tags, then explicitly authorise each deletion. Proposed retirements: sa008-release, sa009-multiprofile, sa009-corrections, sa010-physics-ml-optimisation. Keep main, develop and rc6-config-hardening. No local or remote branch deletions now. No release or merge to main now. Future reviewed rc6 integration into both main and develop requires separate decision; main must not receive experimental SA-010 merely via develop.

## 7. Remaining independent gates

- Manual KLayout GUI acceptance by project team, per MIGRATION_REPORT.md §B3. Scripted GUI acceptance is not equivalent.
- Reversible retirement of stale KLayout installation only after manual acceptance. Preserve OneDrive historical raw records and unreadable scratch-file exception; no deletion or full archive copying.
- rc6 GUI changes, full release regression and hands-on group acceptance.
- Resolve provenance/redistribution rights for legacy 1.gds and inverter.gds before any public redistribution involving them. Keep repository private; no public publication or packaging changes in this task.
- SA-011 and SA-012 require subsequent explicit start authorisation.

## 8. Deliverables and stopping point

Submit `docs/migration/REPOSITORY_INTEGRATION_REPORT.md` with supporting small evidence files (no credentials, no unnecessary raw logs or large artefacts). Include full before/after graph, actual fetched/published refs, backup path and SHA-256, all merge/cherry-pick/documentation commit IDs, exact tested tree, README and historical byte preservation, rc6 exclusion proof, full/targeted regression results, runtime provenance, tag identities and branch-retirement proof, remaining limitations and exact proposed remote actions. Commit the directive and authorised integration documentation/evidence locally with explicit staging; no unrelated edits. Report final local/remote branch tips and clean status. Preserve original pilot evidence.

**Stop for Scientific Assessor review after verified local integration.** Only the existing SA-010 fast-forward push in §3 is authorised remotely. No push of integrated branches, force push, rebase, squash, deletion, new tag, release, SA-011/SA-012 work or additional optimisation campaign. If an unexpected conflict, divergence, scope violation or test regression appears, stop at a safe state and report the evidence.
