# Scientific Assessor decision — SA-012 scientific acceptance and final software closeout

Recorded verbatim from the assessor decision received 2026-12-07 (after review of SA-012_final_review.zip,
sha256 3e5eed7b79ce32346de58feb9af5258e557626c1d831d5384b0aaac89ae48be7).

## 1. Scientific acceptance
The corrected per-net Metal3 comparison is accepted.
The assessor independently inspected SA-012_final_review.zip and verified:

* ZIP SHA-256: 3e5eed7b79ce32346de58feb9af5258e557626c1d831d5384b0aaac89ae48be7.
* All 154 manifest entries, with zero hash mismatches.
* Equality of the embedded and separately supplied manifests.
* Successful parsing of all 63 JSON and 8 XML files.
* Corrective coarse/fine numerical comparisons.
* Exact correspondence between the four corrected GDS hashes and their DRC/LVS records.
* Compact-model representation audit.
* Full regression JUnit and all five isolated delivery reruns.
* New co-design source modules and representative GUI screenshots.

The best corrected design, CM_O25_taper, achieves 3.018977535330422 ohm versus 3.272754368517457 ohm for the strongest historical incumbent B.
The accepted improvement is 7.7542 percent under exact per-net Metal3 matching and the declared bounded, but unequal, lower-layer resources.
Strict equal-all-metal comparison remains unsupported.
The compact-model representation audit is accepted at the tested operating point. Preserve its limitations and do not claim silicon validation.
No further SA-012 optimisation, FEM-PSP research campaign, standalone PSP reference campaign or new geometry study is authorised.
Record this decision in:
docs/directives/SA-012_final_scientific_acceptance.md

## 2. Preserve the scientific record
The original pilot ledger remains closed at 74/107.
The corrective ledger remains closed at 16/16, including the cancelled GUI point.
Do not reset, extend, overwrite or silently reinterpret either ledger.
Preserve all original and corrected layouts, raw records, manifests, negative search results, segmentation limitations and EM statuses.
The high-current O25V2CAP results contain known violations despite their overall EM_UNKNOWN status.
Specifically, each corrected V2CAP geometry has 28 failed required Metal3 sections, five unknown required Metal3 sections and 720 failed other-layer checks at 30 mA.
Preserve this distinction in reporting and user-facing results.
No new solve is required to obtain this information.

## 3. Mandatory WP5 software corrections
### F1 — Separate campaign accounting from normal software operation
CodesignPanel currently defaults to self.ledger = True and the evaluation worker charges CorrectiveLedger.
That scientific ledger is exhausted, so normal evaluations would be refused.
Separate:

* Explicit scientific verification mode, which obeys the historical campaign ledger.
* Normal operational mode, which uses independent job records and appropriate resource safeguards.

Do not reopen the historical campaign.
Normal user evaluations must retain preflight checks, runtime limits, memory and disk safeguards, cancellation and ownership-specific process cleanup.
Use stubbed evaluators to demonstrate that ordinary operation is not refused merely because the historical campaign budget is exhausted.
No additional standalone electrical GUI evaluation is authorised for this closeout.

### F2 — Enforce the verified family at the backend boundary
The current GUI permits unsupported W_tot values. The legality table marks them EXCLUDED, but prepare() still iterates the predefined O25/O25V2CAP organisations.
Make the fixed W_tot = 250 um and L = 0.13 um scope unambiguous in the GUI.
Reject unsupported width, length, organisation, profile and value-set requests in the worker/backend before generation or evaluation.
Do not silently substitute the verified family for a different requested configuration.
Either bind the co-design workflow explicitly to the canonical SG13G2 target profile, with visible scope, or refuse incompatible active profile selections.
Test both supported and unsupported inputs without electrical solves.

### F3 — In-memory candidate freshness
The existing file-hash checks are necessary but insufficient for unsaved KLayout geometry edits.
The current verify_field() checks candidate cell-view filename identity, but this alone does not establish that the displayed geometry is unchanged.
Reuse established source/analysis-view snapshot safeguards.
Verify the actual candidate cell and geometry before field drawing and field export. Refuse stale or incompatible in-memory edits.
A fresh view containing the original verified GDS must remain usable.
Keep exported GDS bytes and their manifests consistent with the evaluated geometry.
Use existing accepted field payloads, copied layouts and controlled test data.

### F4 — Presentation and provenance
Keep archived results distinguishable from new session results.
Show the actual operating point and mesh basis in both resistance and EM results. Do not silently combine different mesh levels in a comparative EM ranking.
Retain known EM violations together with unresolved checks.
Only geometries with successful generation/invariants and exact applicable verification records may be described as VERIFIED.
Preserve full geometry hashes, source identity, profile and solver provenance.
The evaluator diagnostics patch changed the code fingerprint after the scientific campaign. Keep that distinction explicit; do not rewrite historical cache identities.
Correct inaccurate memory-monitor output and verify the actual operational resource safeguards.
Do not expand the supported device family.

## 4. Regression failure investigation
The full regression failure is confirmed by the submitted JUnit XML:
tests/test_reproducible_delivery.py::test_deterministic_build_complete_manifest_and_no_legacy_sources
FileNotFoundError occurred at the distribution ZIP write in tools/packaging/build_dist.py.
The five isolated reruns each passed all nine tests.
The cause remains UNEXPLAINED. Do not claim that antivirus or filesystem interference has been established.
Inspect the temporary-directory and output-file lifecycle. Add focused diagnostics where appropriate, including existence checks and relevant paths when a failure occurs.
Use an isolated, unique pytest temporary directory outside OneDrive and prevent concurrent test processes from sharing or cleaning it.
A narrowly scoped packaging/test-harness correction is authorised if justified by evidence.
Do not suppress the exception, silently skip the test or introduce unconditional retries merely to manufacture a passing result.
Preserve the original failed JUnit and rerun records.

## 5. Final verification
Complete the focused software corrections first.
Run targeted tests covering F1-F4 and the delivery failure.
Perform a short native KLayout verification using existing payloads and stubbed jobs. Confirm actual control behaviour, unsupported configuration refusal, in-memory geometry freshness and ordinary job lifecycle.
No additional standalone FEM-PSP evaluation is authorised.
Then run one complete final regression of tests/ and Testing/ on the recorded final implementation commit.
The established regression tests are authorised, but must not launch additional research campaigns.
Verify official PSP runtime availability.
Record the complete test collection, warnings, failures, errors, skips and runtime.
A clean full regression after the focused corrections is sufficient for final software acceptance. The historical unexplained failure must remain documented, even if it does not recur.
If another unexplained failure occurs, stop and report rather than entering an unrestricted rerun loop.

## 6. Evidence closeout
Update REPORT.md, ERRATA.md, USER_GUIDE.md, STATUS.md and the final A-J acceptance matrix.
The changed-file inventory must cover the actual final implementation and subsequent evidence/documentation commits.
Archive the complete scientific review package, including the raw records currently under ignored validation paths, with a verified SHA-256 manifest.
Ensure that the archive has a recoverable, durable location. Preserve the original submitted package and its hash.
Perform a privacy and credential review before publication.

## 7. Conditional integration
If the focused checks and final full regression pass:

* Accept SA-012 within its verified scientific and software scope.
* Verify current local and live remote references.
* Create and verify a recoverable pre-integration Git bundle.
* Merge sa012-joint-device-metallisation into develop using --no-ff.
* Preserve SA-010, SA-011, rc6 and historical scientific evidence.
* Verify the integration tree and applicable interaction tests.
* Create the annotated scientific checkpoint tag sa012-joint-codesign on the accepted SA-012 closeout commit, after collision checks.
* Publish develop and that explicit tag.
* Verify all 18 existing tags remain unchanged.
* Verify the complete SA-012 branch history is reachable from published develop.
* Retire the local feature branch using git branch -d only after verification.

These operations are conditionally authorised without another intermediate approval.
No merge into main, no release tag, no GitHub Release and no public source publication.
The accepted rc6 release remains unchanged.

## 8. Prepare SA-013
Following successful integration, prepare a focused SA-013 scientific plan using the accepted SA-012 layouts and loss breakdowns.
The next milestone concerns multilayer metallisation and via co-design, including:

* Fixed active-device geometry within each comparison.
* Explicit per-layer and per-net resource budgets.
* Metal1 access losses and EM bottlenecks.
* Metal2 routing.
* Metal3 collector geometry.
* Via1/Via2 allocation, landing and enclosure constraints.
* Matched-current nonlinear verification.
* Resistance and scoped EM objectives.
* Topology-specific feasibility bounds.
* Deterministic, physically constrained search.
* Comparable O50 and O25 reference studies.

The aim is to expand the physical design space, not to repeat the previous Metal3-only search or introduce ML without a measured need.
Do not execute the SA-013 optimisation campaign before its design space and computational budget are accepted.
Submit the completed SA-012 closeout, integration evidence and SA-013 plan together.
Avoid another administrative checkpoint between these tasks.
