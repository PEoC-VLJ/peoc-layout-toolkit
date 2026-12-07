# Scientific Assessor decision — SA-012 pilot assessment, fairness correction and conditional WP5 authorisation (recorded verbatim, 2026-12-07)

## 1. Pilot assessment
The reported electrical results are accepted within the evaluated geometry and model scope.
The bounded pilot demonstrates that O25 with the analytical Metal3 taper has lower external static on-resistance than the historical O50 incumbent under the evaluated resource allocation.
Accepted reported fine-mesh values at 30 mA:

* A, O50 uniform: 3.343801 ohm.
* B, historical Method C geometry: 3.272754 ohm.
* C, O25 uniform: 3.065791 ohm.
* D, O25 analytical taper: 3.011717 ohm.
* E, O25 Method B best new result: 3.012072 ohm.
* O25V2CAP uniform: 3.159215 ohm.

Preserve all original records, layouts, failed proposals, search outcomes and historical evidence.
The assessor directly inspected CHECKPOINT3.md and review_manifest.json and independently verified that the submitted CHECKPOINT3.md SHA-256 matches its manifest entry.
The complete review archive and its other members were not supplied for independent verification.
Record this decision in:
docs/directives/SA-012_pilot_assessment.md

## 2. Primary fairness issue
The original directive requires matching Metal3 area per net across the primary comparison.
The pilot instead preserves total Metal3 area while reallocating approximately 34.25 square micrometres from drain to source:

* O50 S/D: approximately 328.30 / 328.30 square micrometres.
* O25 S/D: approximately 362.55 / 294.05 square micrometres.

Consequently, the reported 7.98 percent reduction is accepted as an observed co-design result under the evaluated total-area allocation, not as a verified improvement under the original per-net matched-resource contract.
Retain the original experiment as a separately labelled total-Metal3-area co-design study.
Acceptance row D remains unsatisfied for the primary contract. Row F is PARTIAL PASS until the corrected comparison is completed.
The additional Metal2 area, Via1, Via2 and contact resources must remain disclosed.
O25V2CAP matches Via2 count only. It is not a strict equal-all-resource design.

## 3. Focused geometry correction
Recover the exact integer-grid per-net Metal3 area targets from the historical O50 anchor, rather than using the rounded report values.
Before any new electrical evaluation, preregister a corrected design contract and verify its physical representability.
Attempt to generate:

* O25 with matched per-net Metal3 area and uniform collectors.
* O25 with matched per-net Metal3 area and legal analytical taper.
* O25V2CAP with matched per-net Metal3 area and uniform collectors.
* O25V2CAP with matched per-net Metal3 area and legal analytical taper.

Retain the exact A and B incumbent geometries.
Independent source/drain collector profiles are authorised where necessary to satisfy the area targets.
Use the actual pinned manufacturing grid and canonical polygon areas.
Preserve:

* W_tot = 250 um.
* L_ch = 0.13 um.
* Official PCells and model cards.
* External D/S/G/B footprints and reference planes.
* Original envelope.
* Existing feed topology.
* Previously frozen lower-layer resources for each organisation.
* Via enclosure, spacing and connectivity constraints.

Within each organisation and resource variant, all non-Metal3 geometry must remain invariant between uniform and taper.
Do not add discretionary vias, routing layers, access resources or envelope area to make matching possible.
Integrate the via-landing enclosure requirements into the feasible geometry construction or its pre-generation constraints.
Do not launch a new Method B search.
Run pinned scoped DRC/LVS on the actual corrected geometries before electrical ranking.
If exact per-net matching is not physically representable, record the failed feasibility conditions and stop the corrective campaign. Do not silently relax the area targets.

## 4. Corrected electrical comparison
Use the existing matched-current conditions:

* I_D = 30 mA and 3.75 mA.
* External V_GS = 1.2 V.
* External V_BS = 0 V.
* Temperature = 27 C.
* mos_tt.
* SG13G2 target value set.

Use coarse h = 0.15 um and fine h = 0.075 um.
Evaluate the corrected uniform and taper configurations against the strongest exact historical incumbent B and uniform reference A.
Reuse historical results only where the complete numerical, physical and operating-point identities match.
Report the paired mesh-sensitivity indicator and a selected segmentation-sensitivity bracket.
Do not claim a certified numerical uncertainty bound.
The corrected comparison need not demonstrate a positive gain. A valid negative result is acceptable.
Retain both the original and corrected comparison families.

## 5. Compact-model representation audit
The equipotential device reference is invariant across the tested segmentation settings.
However, the O25/O50 reference difference reflects the official PSP geometry dependence under the established per-finger representation, including width, diffusion area and diffusion perimeter.
Do not attribute the full difference to width alone.
Audit the official wrapper's width, ng/nf and multiplicity semantics.
If supported by the pinned model and documented validity range, compare the established per-finger equipotential representation with the corresponding legal aggregate multifinger representation.
Use the actual LVS geometry parameters and matched external bias/current.
Up to four standalone PSP matched-current reference configurations are authorised.
This audit must not modify, fit or replace the official model.
If the aggregate representation is unsupported, report NOT_AVAILABLE.
If a material inconsistency with the official model convention is found, stop and report before promoting the affected geometry comparison as verified.
Keep model-representation sensitivity separate from FEM mesh and segmentation sensitivity.

## 6. Reporting corrections
Update the report to distinguish:

* C versus A: approximately 46 percent of the difference from the equipotential reference.
* D versus B: approximately 48.8 percent from the equipotential reference.

R_excess is the external resistance minus the equipotential device reference. It is not purely a sum of physical metal/via resistances.
Use the existing energy-equivalent power decomposition for individual metal, via and device contributions.
The contact-row segmentation gives the highest R among the tested settings. It is not a demonstrated conservative upper bound.
Do not describe all high-current designs as EM_FAIL when O25V2CAP is EM_UNKNOWN. Preserve actual known violations and unresolved checks.
Report the eight distinct fine-mesh designs separately from the independent repeat.
The 13 successful search evaluations and seven invariant-rejected proposals are accepted. Preserve the negative search result and do not spend the remaining historical search allocation.

## 7. Resource limits for corrective work
Close the original pilot ledger at 74 charged attempts out of 107, including 60 executed solves and 14 charged rejected operating-point attempts.
Do not rewrite that ledger.
New cumulative FEM-PSP attempt limits:

* Corrected coarse primary-current designs: 4.
* Corrected fine primary-current designs: 4.
* Low-current fine verification: 4.
* Additional selected segmentation checks: 2.
* Native GUI electrical verification: 2.

Total new FEM-PSP attempt cap: 16.
Up to four separate standalone PSP reference configurations and six DRC/LVS verification bundles are authorised.
Keep a separate corrective ledger, including failed and aborted attempts.
Additional scientific campaign wall-time ceiling: 2 hours.
Per operating-point timeout: 30 minutes.
One expensive worker at a time.
Enforce the available-memory and scratch-disk safeguards before launching each worker and monitor them during execution.
Maintain at least the existing 2 GB available-memory reserve and 3 GB free-disk reserve, with additional preflight headroom appropriate to the estimated worker requirements.
Use the verified non-OneDrive work directory.
Record actual runtime and peak memory. Record internal iteration/PSP-call counts where the accepted interfaces expose them; otherwise keep NOT_RECORDED.
No automatic escalation, no new ML, no new F/S campaign, no NG200 or NG1000.

## 8. Conditional WP5 implementation
If the corrected physical comparison is valid and its numerical checks pass, proceed directly to WP5 without requesting another planning approval.
A negative co-design improvement result does not prevent implementation of a scientifically correct comparison tool.
If no alternative organisation is representable under the primary contract, stop at that scientific gate and report the infeasibility.
Retain the existing Manual probes, fixed-device Metal3 optimiser and passive Resistance Explorer.
Add a clearly separate Device + Metal3 co-design workflow.
Limit the first implementation to the supported and verified SG13G2 LV NMOS generator family. Do not present arbitrary imported layouts as safely regenerable PCell families.
Provide:

* Target total channel width.
* Fixed channel length.
* Allowed legal finger counts and widths.
* Common envelope and external reference planes.
* Per-net Metal3 budgets and lower-layer resource limits.
* Candidate legality, exclusion reasons and physical resource tables.
* Uniform and analytical taper generation.
* Matched-current evaluation.
* Separate resistance and scoped EM rankings.
* Numerical and validation status.
* Baseline and candidate geometry preview.
* Existing field viewer integration.
* Non-destructive selected-candidate GDS export with a manifest.

If the original total-area study is displayed, label it separately from the primary per-net matched comparison. Do not mix the rankings.
Do not expose unsupported channel-length sweeps, arbitrary device types, unverified optimisation geometry or ML as default functionality.
Reuse the external worker architecture and all rc6/SA-011 lifecycle and freshness safeguards.
Validate exact geometry and profile identities at completion, reuse, Draw and Export.
Use the existing accepted pilot payloads for repeated presentation and lifecycle tests. Any new electrical GUI evaluation counts against the two-attempt allowance.
Keep source layouts unchanged.

## 9. Regression and final verification
The original 106/107 targeted test result and the subsequent 5/5 rerun are retained.
The original test failure remains UNEXPLAINED.
Before the final full regression, improve diagnostic capture for the failing test and relevant evaluator error paths, without changing electrical acceptance criteria.
Do not replace an unexplained failure with a successful rerun in the historical record.
After completion of the corrected comparison and WP5:

* Run targeted generator, resource, co-design and GUI tests.
* Run a native scripted KLayout acceptance session.
* Verify cancellation, stale-result refusal, safe export and preservation of existing workflows.
* Run one complete final regression of tests/ and Testing/ on the recorded final implementation revision.
* Verify the official PSP runtime.
* Preserve full JUnit and diagnostic evidence.

If the full regression contains an unexplained failure, retain row J as incomplete and report the failure before integration.
Independent three-member manual acceptance is not a blocking gate under the revised project policy.

## 10. Deliverables
Submit:

* Original pilot evidence preserved unchanged.
* Corrected resource contract and geometry-feasibility records.
* Exact corrected GDS and scoped DRC/LVS evidence.
* Matched per-net Metal3 A–E comparison results, with the historical search outcome identified separately.
* Separate original total-area and corrected per-net comparison tables.
* Compact-model representation audit.
* Updated numerical, loss, segmentation and EM assessment.
* Corrective resource ledger.
* WP5 implementation and actual GUI screenshots.
* User guide with a verified practical example.
* Updated A–J acceptance matrix.
* Complete final regression and PSP verification.
* Consolidated REPORT.md and explicit errata.
* Exact local commit hashes and changed-file inventory.
* Actual SA-012 review ZIP, including its manifest and the raw phase records needed to reproduce the reported numerical comparisons.

Continue locally on sa012-joint-device-metallisation.
No remote push, merge, tag, release, SA-013 implementation or additional research campaign is authorised at this stage.
Stop at the final SA-012 scientific review gate.
The objective is a correct and usable co-design workflow with a physically comparable reference experiment, not the preservation of a predetermined 7.98 percent improvement.
