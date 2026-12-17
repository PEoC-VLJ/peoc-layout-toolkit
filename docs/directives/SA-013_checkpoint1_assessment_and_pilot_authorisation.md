# SA-013 Checkpoint 1 assessment and bounded multilayer pilot authorisation (Scientific Assessor decision)

Recorded verbatim from the assessor decision received 2026-12-11. Applies to branch `sa013-multilayer-via-codesign`,
accepted local tip 5451b6e.

---

Scientific Assessor decision — SA-013 Checkpoint 1 assessment and bounded multilayer pilot authorisation
1. Checkpoint 1 acceptance
Checkpoint 1 is provisionally accepted on the reported evidence.
Accepted local branch tip: 5451b6e.
Accepted findings within their demonstrated scope:

* Passive sensitivity formulation and synthetic finite-difference verification.
* Production passive FEM adapter verification.
* Analytical metal-width and integer via-allocation methods.
* Deterministic reference geometry reconstruction.
* Constraint-aware geometry proposal generation.
* Synthetic nonlinear adjoint feasibility.
* 85 targeted SA-013 tests and 60 SA-012 regression tests passed.

The archived-field post-processing deliverable remains PARTIAL PASS because the historical records do not contain complete element fields and per-cut currents.
The assessor has not independently inspected CHECKPOINT1.md, PLAN_revised.md, the new implementation or the complete numerical evidence package. This decision establishes explicit conditions for proceeding without another planning approval.
Record this decision in:
docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md
Continue on sa013-multilayer-via-codesign.
2. Mandatory reference consistency gate
Resolve a contradiction in the reported WP1 audit before launching electrical evaluations.
The progress record states that CM_O25_taper retains a +/-34.25 um² per-net Metal3 area shift.
The accepted SA-012 REPORT.md explicitly states that corrected CM_O25_taper has exact source and drain Metal3 areas of 328,295,000 DBU² per net, matching the O50 anchor with zero DBU² error.
The +/-34.25 um² shift belongs to the original, uncorrected O25 pilot.
Verify:

* Exact archived GDS identities.
* Actual canonical per-net Metal3 polygon areas.
* Reference manifests and cache identities.
* Pad footprints and external reference planes.
* Frozen active-device structures.
* Actual lower-layer resources.

If this is a reporting error, correct it with explicit traceability.
If an incorrect geometry or incorrect net-area measurement has been used, correct the affected audit and proposal records and repeat the relevant inexpensive geometry checks before proceeding.
Do not silently substitute another reference.
The accepted primary references are:
O50 historical incumbent B:

* 50 x 5 um.
* Fine-mesh R_ON = approximately 3.272754368517457 ohm.

Corrected CM_O25_taper:

* 25 x 10 um.
* Fine-mesh R_ON = approximately 3.018977535330422 ohm.

Each organisation has its own frozen active geometry and resource baseline.
3. Synthetic evaluation accounting
The reported 1,523 linear and 58 small nonlinear solves inside the routine mathematical unit tests are accepted as distinct from the 50 dedicated synthetic reference-solve allowance.
Preserve both counts and the two recorded failed attempts.
Do not rewrite the ledger.
For future work, a real experimental campaign must be charged to its scientific budget regardless of whether the driver is named a test or a research script.
4. Clarify the analytical findings
The reported via-site saturation is accepted within the audited geometry family and routing recipe.
Do not generalise it to every possible fixed-resource layout.
Where a via modification necessarily changes Metal1, Metal2 or Metal3 landing geometry, classify it as a coupled modification.
Clarify the reported 12.7 mOhm and 21.3 mOhm bounds.
State:

* The exact mathematical quantity being bounded.
* Fixed-current and fixed-group assumptions.
* Whether group currents, via counts and resistances are invariant.
* Whether the result concerns via dissipation alone or external R_ON.

Do not present a fixed-group current-sharing bound as a rigorous upper bound on the improvement of the full nonlinear transistor.
The 1-D Metal2 model captures only approximately 32% of O50 and 19-20% of O25 Metal2 losses.
Its predictions are low-confidence screening estimates.
Do not conclude that actual fixed-resource improvement is negligible solely because this approximate model predicts negligible improvement.
5. Contract A — Fixed-resource experiments
Preserve the accepted Contract A:

* Fixed active-device geometry.
* Fixed per-layer/per-net metal areas.
* Fixed per-type/per-net via counts.
* Fixed envelope.
* Fixed external D/S/G/B footprints and reference planes.
* Fixed model, profile and operating conditions.

Select at least one representative legal coupled Metal2/via allocation proposal for each reference organisation.
Evaluate these proposals using the full nonlinear FEM-PSP solver unless a material geometry or resource violation prevents evaluation.
The analytical A6-type proposal is a natural candidate, subject to the exact final proposal inventory.
Do not terminate both Contract A arms merely because one baseline repeat shows a difference larger than the predicted 0.03-0.09 mOhm improvement.
Distinguish:

* Same-mesh numerical repeatability.
* Regenerated-layout discretisation sensitivity.
* Paired coarse/fine candidate-baseline differences.

A baseline repeat alone does not establish a bound on the actual benefit of a different geometry.
If the representative evaluations show no convincing improvement, stop further Contract A search and report the negative result.
Do not attempt an unrestricted search to obtain a positive result.
6. Contract B — Limited resource expansion
The following bounded expansions are authorised.
B-M1:

* Widen the eligible external Metal1 straps to the reported 0.30 um configuration.
* Preserve intrinsic PCell structures.
* Use the exact geometry and resource increment of the audited proposal.
* Reported additional Metal1 area: approximately 13.75 um² for O50 and 15.0 um² for O25.

B-M2V2:

* Extend the Metal2 bus by the reported 1 um per-net configuration.
* Use the exact audited geometry and resource increment.
* Reported additional Metal2 area: approximately 61.9 um².
* Reported additional Via2 cuts: 120 for O50 and 108 for O25.

Recover exact per-net and per-type resource limits from the candidate manifests before evaluation. The rounded report values are not a replacement for integer-grid resource accounting.
No cross-net resource transfer is authorised.
A combined B-M1 plus B-M2V2 configuration is authorised within the sum of these two frozen expansion limits, if geometrically admissible and if the evaluation budget allows.
No larger expansion, new metal layer, new feed, new pad, active-device modification or envelope increase is authorised.
Keep Contract B results separate from Contract A.
Report actual additional metal areas, via counts and marginal electrical improvements per resource.
Do not represent expanded-resource improvements as equal-resource optimisation.
7. Experimental comparison and interaction analysis
Prioritise the following candidate types for both O50 and O25:

* Exact baseline.
* Best representative Contract A proposal.
* B-M1.
* B-M2V2.
* Combined B-M1 plus B-M2V2, if admissible.
* A matched non-sensitivity-guided control where a physically comparable construction is available.

Use the remaining coarse budget for the most informative legal ablation or control configurations.
The exact allocation may follow PLAN_revised.md where consistent with this decision.
For the combined expansion, measure:
Interaction = R_combined - R_M1 - R_M2V2 + R_reference
All four terms must use identical operating conditions and compatible numerical settings.
Do not infer independent Metal2 and Via2 contributions if their geometry changes are inseparable.
Report unavailable ablation cases as NOT_REPRESENTABLE rather than manufacturing artificial controls.
Keep the comparison of analytical allocation, sensitivity-guided proposals and non-sensitivity-guided controls explicit.
If comparable controls cannot be generated, restrict the conclusion to proposal performance. Do not claim a general optimisation-efficiency advantage.
8. Geometry verification
Continue using the construction-level rule checker for inexpensive screening.
Its LEGAL status must be distinguished from actual pinned DRC/LVS verification.
Check every proposal for:

* Exact resource-contract compliance.
* Immutable active-device structures.
* Net connectivity.
* Spacing and manufacturing grid.
* Via landing and enclosure.
* External contact preservation.

Coarse experimental candidates may be evaluated provisionally after successful construction checks.
No candidate may be promoted as a verified engineering improvement or final selectable design until its exact geometry passes the applicable pinned scoped DRC/LVS checks.
Up to six new DRC/LVS bundles are authorised.
Reuse historical verification only for exact unchanged geometry with compatible deck identity and scope.
If a selected candidate fails DRC or LVS, exclude it from the verified ranking and preserve the failure record.
9. Operating conditions and numerical verification
Primary:

* Drain current = 30 mA.
* External V_GS = 1.2 V.
* External V_BS = 0 V.
* Temperature = 27 C.
* Official PSP corner mos_tt.
* SG13G2 target metallisation value set.

Secondary:

* Drain current = 3.75 mA.
* Otherwise identical operating conditions.

Use the established matched-current nonlinear FEM-PSP solver.
Coarse mesh: h = 0.15 um.
Fine mesh: h = 0.075 um.
Preserve the accepted finger-segmentation convention and perform selected segmentation-sensitivity comparisons.
Include independent baseline repeatability checks. Cache hits do not constitute independent repeats.
Target relative same-configuration resistance reproduction within 1e-5.
Use paired candidate-baseline mesh sensitivity to assess observed improvements.
Do not claim certified uncertainty bounds.
Preserve four-terminal current conservation and energy accounting.
10. Electromigration assessment
Treat R_ON reduction and EM improvement as separate objectives.
For each selected fine-mesh design, preserve:

* Actual EM status.
* Maximum known utilisation.
* Known failed checks.
* Unresolved required checks.
* Per-layer and per-cut information.
* Locations and types of bottlenecks.

Re-evaluate topology-specific cut-capacity proofs where applicable.
An unsupported proof does not establish feasibility.
A maximum known utilisation below one does not establish EM feasibility when required checks remain unresolved.
Use actual nonlinear low-current operating points for EM verification.
Construct separate Pareto rankings for each resource contract and compatible operating point.
Do not claim full reliability, silicon or production qualification.
11. Real-device adjoint verification
Authorise one bounded real-device adjoint experiment.
Prefer corrected O25 at 30 mA and a continuous Metal1 sheet-resistance scaling parameter.
Keep the physical geometry, common FEM mesh, terminal constraints and official PSP model unchanged.
Use one converged reference operating point and two independently re-solved perturbed points for central finite differences.
An already available reference may be reused if it contains the exact required converged state and compatible numerical provenance.
The adjoint residual must include the matched-current condition and external gate/body bias constraints, or a mathematically equivalent differentiation of the current-root solution.
Verify:

* Primal residual and current convergence.
* Adjoint residual.
* Derivative signs.
* Absolute and relative derivative agreement.
* Perturbation size relative to numerical resolution.
* Runtime and memory.
* Frozen-current indicator versus adjoint versus finite difference.

Initial engineering target: relative derivative discrepancy <= 1% for a sufficiently nonzero, well-resolved derivative.
Define an absolute floor and report limitations.
A single central finite-difference comparison is a local verification, not a full perturbation-convergence study.
If the Jacobian uses numerical PSP derivative stamps, describe the result as a numerically approximated nonlinear adjoint.
Do not change the official model or production solver acceptance criteria.
Do not generalise a derivative with respect to electrical resistance scaling into a validated geometric shape derivative.
Stop this optional experiment if the required converged-state or Jacobian data cannot be recovered safely within the budget.
A negative result does not block the multilayer pilot.
12. Preserve complete scientific field data
The SA-012 archives lack the information required for full two-dimensional sensitivity reconstruction.
For the new campaign, retain sufficient data from selected reference and finalist solves to reproduce:

* Node potentials.
* FEM mesh and element-to-layer mapping.
* Element current density and dissipated power.
* Per-cut Via1/Via2 currents and losses.
* Physical conductor and terminal identities.
* Finger operating points.
* Parameter sensitivities where available.
* Jacobian and adjoint provenance where relevant.

Use compact, versioned machine-readable records with SHA-256 manifests.
If storing full solver state is impractical, document exactly what is retained and which analyses remain unreproducible.
Do not repeat a solve solely because its field data was not saved correctly without charging the evaluation budget.
13. Authorised computational budget
Main pilot:

* Baseline reproduction and independent repeats: 4.
* Coarse Contract A/B candidates and controls: 12.
* Fine-mesh references and finalists: 8.
* Low-current EM verification: 8.
* Selected segmentation sensitivity: 4.
* Campaign contingency: 1.

Main pilot maximum: 37 new operating-point attempts.
Real-device adjoint experiment: up to 3 additional attempts.
One additional diagnostic attempt is reserved for a specific documented numerical or experimental issue.
Hard cumulative maximum: 41 attempts.
Up to six pinned DRC/LVS bundles.
Additional campaign wall-time ceiling: 2.5 hours.
Maximum per operating-point attempt: 30 minutes.
One expensive worker at a time.
Count all failed, cancelled and timed-out evaluations.
Keep the existing available-memory and free-disk safeguards active, with appropriate preflight headroom.
Maintain at least the established 2 GB available-memory reserve and 3 GB free-disk reserve, subject to stricter requirements from worker estimates.
Use the verified non-OneDrive work directory.
Prevent workstation sleep during computational work.
No automatic escalation.
These limits are ceilings, not required evaluation counts.
Prioritise complete paired verification over additional candidate generation.
14. Deliverables
Submit one consolidated SA-013 pilot review package containing:

* Original PLAN.md and PLAN_revised.md.
* CHECKPOINT1.md and the new CHECKPOINT2.md.
* Corrected reference-identity and resource audit.
* Frozen Contract A and Contract B manifests.
* Exact evaluated GDS layouts.
* Complete positive, negative, rejected and failed evaluation records.
* Coarse/fine and segmentation results.
* Resistance and EM rankings separated by resource contract.
* Individual and coupled modification comparisons.
* Interaction terms.
* Predicted versus actual resistance changes.
* Matched-control results where representable.
* Actual two-dimensional field and sensitivity maps.
* Per-layer and per-via loss accounting.
* Real-device adjoint assessment.
* Scoped DRC/LVS evidence.
* Resource ledger and actual runtime/memory records.
* Targeted regression results.
* Source-change inventory and exact local commit hashes.

Provide the actual SA-013 review ZIP with a verified SHA-256 manifest, not only its path on the local workstation.
Prepare the subsequent KLayout integration requirements based on the verified scientific results.
15. Progression and restrictions
Once the reference consistency gate passes, proceed directly with the authorised pilot.
No additional planning approval is required.
Do not implement the final GUI before the scientific pilot review.
No new GP training, ML campaign, NG200/NG1000 study, dynamic modelling, capacitance extraction, TTC implementation or SA-014 implementation.
No full repository regression at this checkpoint.
No remote push, merge, milestone tag or release.
Stop at the scientific pilot review gate.
The objective is to determine whether sensitivity-guided multilayer and via co-design provides verified engineering value, both under fixed resources and under explicitly limited resource expansion.
A negative optimisation result remains scientifically acceptable. Do not manufacture an improvement by relaxing the experimental contract.
