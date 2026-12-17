Scientific Assessor decision — SA-011 final closeout and SA-012 implementation authorisation
1. SA-011 closeout
Passive SA-011 is finally accepted within its demonstrated scope.
Accepted published references:

* develop: 7c17b74
* SA-011 integration merge: 3fe316a
* sa011-passive-implementation: 98bfc9e
* main: 15332ca, unchanged
* 18 preserved scientific and release tags

The Richardson, serialisation, electrical-domain documentation and GUI usability corrections are accepted on the reported evidence.
Retain the existing scientific restrictions, Row G PARTIAL PASS, deferred Rows I/J and the unresolved fine-mesh side pair.
No additional SA-011 regression, nonlinear campaign or ML work is authorised.
2. Start SA-012
Record this decision in:
docs/directives/SA-012_plan_acceptance.md
Read the original SA-012_directive.md and reconcile PLAN.md against this decision.
Create sa012-joint-device-metallisation from verified clean develop at 7c17b74, recording the full baseline revision and dependency digests.
The design-space proposal is accepted with the amendments below.
WP1, WP2 and the bounded NG50 WP3/WP4 pilot are conditionally authorised.
Do not require another administrative approval between these work packages if their stated scientific and resource gates are satisfied.
Stop and report if a material incompatibility prevents a fair comparison.
3. Primary design space
Official pinned IHP SG13G2 LV NMOS PCells and the unmodified official PSP model only.
Fixed:

* W_tot = 250 um.
* L_ch = 0.13 um, subject to official PCell and model-validity audit.
* Equal-width fingers.
* Single-row organisation.
* Existing feed topology.
* Identical external D/S/G/B contact footprints, locations and reference planes.
* Common maximum physical envelope.

Candidate organisations:

* 25 x 10 um.
* 50 x 5 um, original incumbent.
* 100 x 2.5 um.
* 125 x 2 um, conditional on legal generation and envelope fit.

Do not stretch or manually resize active GDS geometry.
Audit actual physical finger counts, PCell width conventions, model parameters, multiplicity, segmentation and diffusion sharing against pinned LVS evidence.
Reject illegal or physically incompatible organisations.
Aim for at least three admissible organisations. If fewer are possible, report the exclusions and restrict the scientific claims accordingly. If no alternative organisation is admissible, stop the joint search rather than silently expanding the envelope.
NG10-size generator and analytical debugging is authorised, including up to three coarse electrical smoke attempts.
No NG200, NG1000, channel-length variation, mixed-width fingers or multi-row expansion.
4. Comparable physical resource contract
Before electrical ranking, preregister the exact:

* Physical envelope coordinates.
* D/S/G/B contact footprints.
* Per-net Metal3 area targets.
* Manufacturing grid.
* Lower-layer routing and discretionary via-resource limits.
* Legal deterministic routing recipe.
* Device/model/profile identities.
* Mesh and segmentation settings.

Use the historical NG50 layout as the anchor.
Within each organisation:

* Uniform, analytical taper and optimised Metal3 must have equal per-net Metal3 area.
* All non-Metal3 geometry must be invariant.
* Terminal footprints and source geometry must remain unchanged.

Between organisations:

* Preserve electrical size and external reference planes.
* Enforce the common envelope and resource limits.
* Permit legal intrinsic PCell geometry and diffusion-sharing changes.
* Report actual per-net/per-layer metal areas, pitch, via counts, contact counts and access resources.
* Distinguish intrinsic device contact changes from discretionary added routing resources.

The same routing recipe alone is not proof of equal physical resources.
Separate the equal-Metal3-area comparison from any strict equal-all-metal-resource comparison.
No extra metal layer, feed, pad or unrestricted via budget may be introduced for only one organisation.
Do not silently relax the resource limits after inspecting electrical results.
5. Analytical references and generator
Complete the analytical verification of:

* Uniform and triangular collector loss.
* The restricted alpha/N_f^2 + beta*N_f^2 model.
* The fourth-root continuous optimum.
* Discrete and boundary optima.
* Width-constrained taper behaviour.

Use independent quadrature, resistor-network or equivalent analytical checks.
These are initial design heuristics, not calibrated SG13G2 predictions.
Generate all candidate layouts deterministically using official PCells.
Reproduce the exact historical NG50 geometry or retain the exact historical layout as the external incumbent.
Never substitute a projected or rounded geometry and call it the original.
Run geometry and connectivity prechecks on every proposal.
Use pinned scoped DRC/LVS for each admissible initial organisation and for final candidate geometries. Record deck identity, exclusions and exact results.
The proposed initial DRC/LVS budget is accepted: up to ten verification bundles, where each bundle consists of the applicable DRC and LVS runs. Up to eight additional finalist verification bundles are authorised.
Do not claim a final candidate is DRC/LVS-verified if those checks have not run on its actual geometry.
Archive generated GDS, manifests, canonical geometry identities and unchanged-source hashes.
6. Operating points
Primary optimisation:

* I_D = 30 mA.
* External V_GS = 1.2 V.
* External V_BS = 0 V.
* Temperature = 27 C.
* Official PSP corner mos_tt.
* SG13G2 target metallisation value set.

Secondary EM screening:

* I_D = 3.75 mA.
* Otherwise identical operating conditions.

Use full matched-current nonlinear FEM-PSP verification.
Do not rank fixed-voltage and fixed-current results together.
Record the achieved current, terminal voltages, solver residuals and numerical status.
Preserve four-terminal current conservation and power accounting, including the signed gate/body power correction.
For each organisation, evaluate its corresponding equipotential device-model reference and distributed access contribution. Do not assume that actual intrinsic resistance remains exactly invariant merely because W_tot and L_ch are fixed.
7. Search method and incumbent
Use the verified deterministic SA-010 physics-guided Method B by default, after checking compatibility with the new generated geometry.
No new Method C execution, GP training or ML campaign.
Reusing an existing historical geometry generated by Method C is permitted.
The best admissible exact historical SA-006/SA-010 geometry must be considered for the metal-only incumbent.
Historical NG50 fine-mesh references at 30 mA include:

* Method B: 3.275274328420 ohm.
* Method C: 3.272754368517 ohm.

Do not assume these values transfer automatically to the new comparison contract. Verify exact geometry, resource and terminal compatibility.
If the stronger historical incumbent is inadmissible, record the reason before selecting another baseline.
Complete the mandatory A-E ablation:
A. Original organisation, uniform collectors.
B. Original organisation, best admissible historical optimised collectors.
C. Alternative organisations, uniform collectors.
D. Alternative organisations, legal analytical tapers.
E. Selected alternative organisations, deterministic joint search.
Evaluate every admissible outer organisation with uniform and analytical seeds before allocating the inner search.
Allocate the inner-search budget fairly across selected organisations.
Retain failed, negative and non-improving outcomes.
No unrestricted search or claim of global optimality.
8. Numerical and EM verification
Use coarse h = 0.15 um for search and fine h = 0.075 um for paired finalist/incumbent verification, subject to preflight and geometry conformity.
Include an independently executed same-geometry repeat within the initialisation budget. Do not use a cache hit as repeatability evidence.
Target relative resistance reproduction within 1e-5.
Reserve fine-mesh evaluations for A, B and promising alternatives.
Compare paired resistance differences, not only individual convergence.
Claim an improvement only when it remains favourable at fine mesh and exceeds the empirical paired mesh-sensitivity indicator. This is not a certified uncertainty bound.
Perform selected finger-segmentation sensitivity checks using physically comparable segmentation resolutions across differing W_f values.
Do not change accepted numerical tolerances merely to make a candidate pass.
Recompute EM capacity and relevant cut bounds for each new topology.
The historical NG50 fixed-topology infeasibility proof is not automatically transferable.
Keep resistance-only and scoped EM-aware rankings separate.
Use actual low-current nonlinear operating points for verified EM evaluation; do not assume linear scaling of current distribution.
Preserve UNKNOWN, NOT_MODELLED, FAILED and known-violation information.
Reserve low-current fine checks for the selected EM finalists and relevant incumbents.
Any low-current ranking covers only the designs actually evaluated at that operating point.
No complete reliability, fabrication, silicon, converter-efficiency or dynamic-performance claim.
9. Hard campaign budget
Maximum new full operating-point solve attempts:

* NG10 coarse smoke: 3.
* Initialisation A-D: 10.
* Outer/inner exploratory search beyond declared initialisation: 36.
* Low-current EM verification, coarse and fine combined: 46.
* Primary-current fine-mesh finalist/reference verification: 8.
* Additional segmentation sensitivity: 4.

Hard cumulative maximum: 107 operating-point attempts.
The budget includes failed, aborted and timed-out attempts.
Cache reuse is permitted only with exact matching geometry, mesh, segmentation, profile, model, solver and operating-point identities.
Record cache hits separately.
Also record internal nonlinear iterations, fixed-current root-finding evaluations, PSP calls and complete wall time.
Resource ceilings:

* 6 hours total scientific campaign wall time.
* 30 minutes per operating-point attempt.
* 24 GB absolute memory ceiling, reduced as necessary by the actual available-RAM preflight.
* One expensive worker at a time.
* Maintain sufficient system-memory and scratch-disk reserves.

Use the verified non-OneDrive working directory.
No automatic budget escalation.
These are ceilings, not required evaluation counts.
Prioritise complete paired A-E verification over additional search proposals.
10. Conditional checkpoint progression
WP1 gate:

* Source and model semantics established.
* Candidate legality and resource contract recorded.
* Analytical checks pass.
* Operating points and budgets preregistered.

WP2 gate:

* Deterministic generated geometry.
* Actual electrical size and terminal identities verified.
* Common envelope and resource checks satisfied.
* Scoped initial DRC/LVS results accepted.
* Historical incumbent preserved.
* Runtime and memory preflight acceptable.

If both gates pass, proceed directly to the bounded NG50 pilot without another approval request.
Stop on material geometry, connectivity, LVS, reference-plane, resource, model-validity or solver inconsistencies.
WP3/WP4:

* Execute the authorised A-E pilot.
* Verify finalists at fine mesh.
* Complete segmentation, loss, current-distribution and EM assessments.
* Preserve the exact evaluated design space and all negative results.

Stop at the scientific pilot review gate.
11. Deliverables
Submit:

* CHECKPOINT1.md, including the audited design contract.
* Preregistered candidate and resource tables.
* Deterministic geometry generator and tests.
* Generated layouts and parameter manifests.
* Scoped DRC/LVS evidence.
* A-E electrical results.
* Coarse/fine and segmentation verification.
* Equipotential references and distributed-loss analysis.
* Per-layer, via and device power accounting.
* Finger-current distributions.
* Actual full footprint, occupied area, channel area and R_ON*footprint.
* Scoped EM results and revalidated feasibility bounds.
* Runtime, memory and evaluation ledger.
* Updated original A-J acceptance matrix.
* Targeted production and new-module regression results.
* CHECKPOINT2.md and CHECKPOINT3.md.
* Compact SA-012 pilot review ZIP and SHA-256 manifest.
* Exact local commit hashes and changed-file inventory.

Prepare GUI integration requirements but do not implement WP5 yet.
The revised project policy remains in effect: independent three-member hands-on testing is not a blocking development gate.
No full repository regression is required until the final milestone verification.
No remote push, merge, tag, release, SA-013 implementation or additional research campaign.
The objective is to determine whether enlarging the physical design space produces a verified engineering improvement over the strongest admissible fixed-device Metal3 baseline. A negative result is scientifically acceptable.
