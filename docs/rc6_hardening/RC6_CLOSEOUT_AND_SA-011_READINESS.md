# rc6 release closeout and SA-011 readiness (for Scientific Assessor review)

Decision implemented: `docs/directives/rc6_closeout_and_SA-011_readiness.md`. Date: 2026-12-06.

rc6 is an **academic release candidate**. It is not production-qualified software and is not silicon-validated.
**Independent manual group acceptance was not performed.** The assessor removed it as a blocking gate; that is a
policy change, not a claim that manual acceptance took place.

## 1. Release commit and tag

| Item | Value |
|---|---|
| Tag | `v0.5.0rc6`: annotated tag object `7d804da8`, pointing at the `main` merge commit `15332cac52c876432aadc07adf5271917b3d2dc8` |
| Tag name check | unused locally and on the remote before creation. The 16 existing tags are unchanged; 17 tags now. |
| `main` | `15332ca` = `--no-ff` merge of `rc6-config-hardening` (`ab977af`) into `c749d8b`. Its tree is identical to the rc6 tree, and the academic README is kept with factual rc6 updates only. |
| `rc6-config-hardening` | `ab977af`, pushed fast-forward from `b4c7d28`. Retirement deferred. |
| Full regression | tested commit `a705418`: 698 passed and 8 subtests, with 0 failures, errors or skips; PSP AVAILABLE (`RELEASE_VERIFICATION.md`). |
| Changes after the tested commit | metadata, documentation, tools and evidence only. `0.5.0rc5` → `0.5.0rc6` in `__init__.py`, `pyproject.toml`, `peoc_toolkit_core.py`, two `.lym`/`grain.xml` version fields and `CITATION.cff`. No functional change, so the full regression was not repeated; the version tests (`test_reproducible_delivery`, `test_source_layout`) passed 15/15. |

Release documentation:
- `docs/SA-008/RELEASE_NOTES.md` (0.5.0rc6 section)
- `docs/CHANGELOG.md`
- `docs/DELIVERY.md`
- `README.md` (version, validation line, limitations, SA-009 inclusion)

All scientific restrictions are kept.

## 2. Distribution packages

The packages were built by `tools/rc6/build_release_rc6.py` from `016c6c3` (tree `c99cdb9`). The tagged tree differs
from it only by the three evidence files of the package itself (`docs/rc6_hardening/release/`).

| File | Bytes | SHA-256 |
|---|---|---|
| `peoc-layout-toolkit-0.5.0rc6.zip` (1815 files, root folder `peoc-layout-toolkit-0.5.0rc6/`) | 68 577 192 | `da087889eaec914951f952c9a2e340b8ab8d8e0fb81654661023a25a6c093481` |
| `PEoC_Probe_Resistance.lym` (KLayout entry macro) | 4 105 | `2bb8a22661d9fe14a311c3fd8b460ed98f34f31165c005d17ddcbc7ad7dd492e` |
| `release-manifest.json` (commit, tree, exclusions, SHA-256 of every packaged file) | 306 452 | `cb8c981a0d906b1284f8ec4f1ea035184fa3a899c76e00865ef7b79f144c5612` |
| `SHA256SUMS.txt` | | covers the three files above |

- **Byte integrity.** Every packaged file was re-hashed as a git blob and matched its committed blob, and the ZIP CRC
  test passed. The ZIP is deterministic: fixed timestamps and sorted entries.
- **SA-010 exclusion.** There is no SA-010 path or reference in packaged code, tests, tools, examples or runtime.
  The only SA-010-named file is the documentation record of its exclusion (`scope_sa010.json`).
- **Legacy GDS.**
  - Redistribution rights of `Examples/1.gds` and `Examples/inverter.gds` remain **UNCONFIRMED**: no source repository
    or licence was recorded (`third_party/THIRD_PARTY_NOTICES.md`).
  - Both are **excluded** from the package, together with the three layouts derived from `1.gds`:
    `constructed_dev5/constructed_five_source_vias.gds`, `sa002_demo/drain_bus_probes.gds` and
    `library/demo/drain_bus_probes_metal2_plus_0p1um.gds`.
  - All five stay in the private repository, and no history was changed.
  - Consequence: the passive demonstration layout is not in the package. Package users run it from a repository
    checkout.
- **Not produced:** the legacy ZIP (`tools/packaging/build_dist.py`). It installs the dev6 toolkit, not this extractor,
  and it embeds the excluded layouts.

## 3. Installation and rollback verification

Ran `tools/rc6/verify_release_install_rc6.py` in new temporary folders: an extracted package and a new empty
`KLAYOUT_HOME` per launch. Evidence: `docs/rc6_hardening/release/install_verification.json`.

| Step | Result | Verdict |
|---|---|---|
| Checksums | all 3 match | PASS |
| Contents | 1815 entries = manifest; content hashes match; 5 excluded files absent; required plug-in, licence and notice files present | PASS |
| Clean CPython import (`-I`) | reports `0.5.0rc6`, imported from the package folder | PASS |
| Fresh KLayout 0.30.12 install (macro from the package, `PEOC_REPO` = extracted package) | Tools entry present; dialog title "Power-transistor resistance extractor 0.5.0rc6"; package loaded from `PEOC_REPO` | PASS |
| Rollback (`PEOC_REPO` → `git archive v0.5.0rc5`) | title reports 0.5.0rc5 | PASS |
| Reinstall rc6 | title reports 0.5.0rc6 | PASS |
| Uninstall (macro removed) | no Tools entry | PASS |
| Tests inside the extracted package (rc6 settings, GUI state, optimisation stop, source layout) | 73 passed | PASS |

- The real KLayout home was unchanged (tree hash before = after).
- The test KLayout instances did not exit within 30 s after writing their record, so the runner ended them. They were
  its own instances. No KLayout process or temporary folder was left.

## 4. Integration

**`main`:**
- Merged with `--no-ff` (`15332ca`).
- Its tree is identical to the verified rc6 tree, so no further test was needed.
- SA-010 is not in `main`: none of the 16 SA-010 commits and not the `develop` tip.
- `develop` was **not** merged into `main`.

**`develop`:**
- Merged with `--no-ff` (`1f32f73`), with no conflicts.
- The only path changed on both sides was `docs/directives/SA-009_final_acceptance.md`, identical on both.
- Every `develop`-only path is byte-unchanged by the merge. That includes all SA-010 code
  (`optimisation/sa010_methods.py`, `gp_service.py`, `physics_reference.py`, `tools/sa010/`) and the `docs/SA-010`
  evidence.
- Every rc6 path equals the rc6 branch.
- SA-010 code is not imported by the UI. The rc6 UI changes do not touch the optimisation workflow.

**Interaction tests on `develop`** (`docs/rc6_hardening/integration/develop_targeted_junit.xml`):
- Result: **142 passed**, with 0 failures, errors or skips (224 s).
- Coverage:
  - rc6 GUI state, optimisation stop and settings validation;
  - SA-008 GUI logic and MOS GUI states;
  - SA-010 methods and reference problems;
  - SA-006 analytic, geometry and search;
  - source layout and version consistency.
- No conflict touched scientific code or optimisation behaviour.

**GitHub release.** A **draft** pre-release `v0.5.0rc6` was prepared in the private repository with the four verified
files. The repository stays private; nothing was published publicly.

## 5. Remaining limitations

- No independent manual GUI acceptance. GUI behaviour is verified by scripted (not mouse-driven) sessions, G1–G12,
  G6 and G12.
- Not silicon-validated; not production-qualified. MOSFET values are PSP simulation results. The PSP reference plane
  is unresolved, and Metal1 contact segmentation is NOT DEMONSTRATED.
- GF180 and user profiles: passive R/K/J only. EM, 2.5D, MOSFET and optimisation are NOT_AVAILABLE, and user profiles
  are unverified.
- Redistribution rights of `1.gds` and `inverter.gds` are unconfirmed. They and the derived layouts are excluded from
  packages, and the repository must stay private.
- G12 grace period: a run inside a solve is ended by force after 5 s (verified with a stub only). G6 was verified with
  controlled data and a stub worker.
- Deferred: the analysis-view label suffix. Cross-monitor DPI resizing is not established.
- The committed `docs/rc6_hardening/release/SHA256SUMS.txt` has CRLF line endings, so `sha256sum -c` needs them
  stripped. The release asset is LF, and the builder now writes LF.
- `rc6-config-hardening` retirement is deferred. The stale KLayout installation and the OneDrive archive are kept.

## 6. SA-011 readiness

The Checkpoint 1 implementation plan is in `docs/SA-011/CHECKPOINT1_PLAN.md`. No SA-011 code was written and no
electrical campaign ran.

**The original SA-011 directive text was not found** in any branch, the OneDrive archive's directives or the local
session records. The plan is built from:
- the SA-010 pilot assessment's roadmap decision;
- the SA-012 directive's references to SA-011;
- the eight Checkpoint 1 topics of this decision.

It must be reconciled with the original directive once that is supplied as `docs/directives/SA-011.md`.

Compatibility with `develop` (`1f32f73`): SA-011 builds read-only on these accepted operators, with no conflict found:
- `sparse_fem`, `sparse_reduction` (exact condensation + verification);
- `physical_network` (electrodes and electrode groups);
- `probe_extraction` (islands, bridges);
- `reference_fvm` (independent reference);
- `fem_certificate`;
- the SA-009 capability gates.
