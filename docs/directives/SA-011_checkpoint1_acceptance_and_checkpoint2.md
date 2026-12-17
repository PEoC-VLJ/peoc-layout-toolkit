Scientific Assessor decision — SA-011 Checkpoint 1 acceptance and Checkpoint 2 authorisation
1. Acceptance
Checkpoint 1 is accepted within its constructed synthetic-reference scope.
Accepted local references:

* Baseline: a203784e6b3a8e1062ef74bbc0a18adb18a9c4a5
* Reference implementation: c0c8df0
* Checkpoint 1 report: 3a8efd4

Accepted findings:

* Correct grounded effective-resistance formulation.
* Fixed multiport, weighted injection and pair-specific equipotential semantics are distinguished.
* Unused equipotential electrodes can change resistance.
* FootprintSchur reproduces the direct pair solution on a common discretisation.
* Spatial reduction and reconstruction are exact within the reported numerical tolerances.
* Signed entries, floating components and interior injections are handled in the synthetic tests.
* 32 targeted tests and 8 existing packaging/layout tests passed.

The L-bend coarse-mesh failure remains documented. The finer FEM reference is a refinement reference, not an independent FVM validation.
The small runtime comparison is indicative only. No general scalability or performance advantage has been established.
All original SA-011 acceptance rows not yet exercised remain open. Checkpoint 1 acceptance is not milestone acceptance.
Record this decision in docs/directives/SA-011_checkpoint1_acceptance_and_checkpoint2.md.
Continue directly on sa011-resistance-explorer. No additional planning approval is required.
2. Objective
Implement and verify a reusable passive Resistance Explorer on actual layout geometry.
The deliverable must identify, evaluate and rank physically admissible finite terminal configurations without requiring existing manual probe markers.
Preserve manual probe extraction as the reference workflow.
No GUI integration, PSP coupling, ML training or optimisation campaign is authorised in Checkpoint 2.
3. Geometry and assembly
Separate the reusable physical electrical operator from pair-specific excitation.
Prefer additive explorer modules and narrowly scoped adapters. Preserve existing production extraction APIs and behaviour.
Use a common conforming FEM discretisation that accommodates the complete declared candidate-footprint set.
Preserve permanent physical constraints, including via-landing equipotential patches.
Do not contract all candidate electrodes before pair selection.
If minimal changes to existing assembly modules are unavoidable, document the reason, preserve existing API compatibility and run their relevant production regressions.
Key reusable operators by source geometry, cell/hierarchy identity, profile digest, electrical value set, mesh parameters, candidate footprints and applicable physical constraints.
Fail closed on stale or incompatible cache reuse.
Never crop the electrical domain merely because the search ROI restricts candidate positions.
4. Implement three comparable computational methods
M — Repeated direct pair extraction on a common mesh.
F — Reusable monolithic factorisation with exact pair-specific finite-electrode constraints.
S — Exact spatial reduction and reconstruction on the same common mesh.
Compare all methods at identical physical contact semantics.
Do not force spatial reduction to be the default. Select the recommended method using measured accuracy, time and memory.
The production manual extraction path uses an A/B-dependent mesh. Compare it separately, distinguishing discretisation differences from solver discrepancies.
A changed production mesh does not automatically explain every disagreement. Investigate boundary conditions, via treatment, contact conformity and connectivity before attributing discrepancies to mesh refinement.
5. Memory-efficient reusable method
Replace the full solution-column cache with streamed contact-response storage.
Deduplicate contact-node IDs.
Retain only the required contact-response block and necessary metadata.
Do not construct a dense global inverse or pseudoinverse.
Use bounded RHS batches and account for temporary allocation, sparse factorisation fill-in, contact-response storage and per-pair bordered-system costs.
Reconstruct the full potential and current field only for selected verified results.
Preserve exact pair-specific contact semantics. Patch-level condensation is not permitted as an unverified approximation.
Use the direct method as a verified fallback if reuse is numerically unstable or exceeds the resource budget.
Report actual residuals and conditioning.
6. Discovery on real layouts
Support:

* Explicit cell and hierarchy selection.
* Correct instance transforms.
* Finite footprints and stable candidate identities.
* Manual candidates, markers, labels and geometric candidates.
* Systematic sampling without pre-existing labels.
* Layer and access-set filters.
* Minimum separation and exclusion masks.
* Exact polygon containment, including holes and non-Manhattan polygons.
* Reasoned records for rejected and unsearched positions.

Exercise project-generated unlabelled fixtures for SG13G2, GF180 and an imported passive profile.
Do not infer semiconductor roles or logical net identities from passive connectivity alone.
Keep physically inaccessible or electrically ambiguous candidates out of the verified ranking.
Retain the distinction between ideal finite electrode footprint and physical contact-interface resistance.
Unknown contact-interface resistance remains NOT_MODELLED.
7. Verification protocol
Implement the preregistered P1–P8 tests, with the following requirements.
P1 — Equal-semantics, same-mesh comparison of M, F and S:
relative R discrepancy <= 1e-8 for well-conditioned cases.
P2 — Spatial partition invariance:
exercise slice counts 1, 2, 4 and 8 in both orientations on representative cases. Verify exact element, via and constraint ownership.
P3 — Production manual comparison:
report actual differences against the A/B-specific production mesh. Separate verified discretisation effects from unresolved discrepancies.
P4 — Independent reference and refinement:
use declared analytical references, refined FEM and independent FVM cases where compatible physical models are available. Target refined independent-reference agreement <= 0.5%. Report unresolved cases honestly.
P5 — Ranking integrity:
verify reciprocity, nonnegativity, disconnected and invalid pairs, candidate coverage, exhaustive truth sets and near-ties. Do not mix different port semantics in one ranking.
P6 — Field reconstruction:
verify interface KCL, global KCL, energy, per-cut via currents and local loss contributions. Exercise via-landing groups that span slice boundaries.
P7 — Performance:
measure assembly, factorisation, RHS, pair-query and reconstruction costs separately. Record peak RSS, matrix sizes, fill-in, cache hits, and cold versus warm execution where relevant.
P8 — Technology-independent discovery:
verify SG13G2, GF180 and imported passive-profile fixtures, including unlabelled geometry and invalid or unsupported conductor layers.
Normalised KCL and energy residuals must be <= 1e-6 or meet tighter existing criteria. Define normalisation and absolute floors.
Retain existing local-field singularity warnings.
Clarification: the sum of slice loss contributions P_s/I^2 equals total passive effective resistance for the same global excitation, including parallel and return paths. Independently computed scalar slice resistances are not additive except under strictly series conditions.
8. Real-layout scope
Use:

* Existing CP1 reference fixtures.
* New small project-generated geometry for discovery and via validation.
* drain_bus_probes (private repository only).
* NMOS_NG1, passive metallisation only.
* PS_NG10, passive metallisation.

One PS_NG50 resistance map is conditionally authorised after successful smaller-layout checks and resource preflight.
No NG200 or NG1000 evaluation is authorised.
Use layout copies where modifications are required. Preserve original GDS hashes.
9. Resource limits
Hard cumulative limits for this checkpoint:

* 8–16 candidates in each exhaustive pilot.
* Maximum 120 unordered pairs per exhaustive fixture/mesh.
* One map of up to 64 candidates, with up to 63 reference-to-candidate queries.
* Role-restricted A/B queries limited to 256 and counted within the relevant computational budgets.
* 5,000 unique contact nodes per run.
* 2 million global mesh nodes per assembly.
* 24 common-mesh assemblies total.
* 600 repeated direct pair factorisations total.
* Up to eight spatial partition configurations per selected mesh.
* 1,000 reduced pair factorisations total.
* 25,000 reusable contact-response RHS solves total.
* 8 production manual comparisons per fixture and 40 total.
* 3 refined monolithic reference cases.
* 3 independent FVM cases.
* Maximum three mesh levels per selected fixture.
* 6 GiB preflight additional memory estimate.
* 8 GiB hard additional worker RSS limit.
* 30 minutes per fixture run.
* 4 hours total CP2 scientific compute.

Count failed and aborted attempts against the resource ledger. Count refinement assemblies, retries, RHS columns and local factorisations explicitly. Include all methods in the total time budget.
Synthetic unit tests are permitted within the planned verification scope; they must not launch unintended real-layout campaigns.
Prioritise small real-layout agreement, via validation, discovery and the exhaustive pilot before the optional NG50 map.
Reduce the test subset when necessary. Do not silently exceed the budget.
A resource-limit stop is a valid result, not a reason to run an unapproved alternative campaign.
10. Deliverables
Submit:

* docs/SA-011/CHECKPOINT2.md.
* Verified reusable passive explorer implementation.
* Machine-readable candidate and pair records.
* Resistance matrices and reference-to-candidate maps.
* Ranked finite-contact configurations, including near-ties.
* Representative potential, sheet-current-density and loss-contribution data.
* M/F/S accuracy and computational-cost comparison.
* Independent-reference and mesh-refinement results.
* Per-cut via verification.
* Resource ledger, provenance and reproducible scripts.
* Targeted test and existing solver regression results.
* Updated original SA-011 acceptance matrix.
* Explicit limitations and recommended computational backend.
* Changed-file inventory and exact local commit hashes.

Provide at least one real-layout example demonstrating a complete workflow from candidate generation to verified resistance ranking and field reconstruction.
Prepare the subsequent GUI integration requirements from the implemented backend, but do not implement GUI changes yet.
Local implementation, test and documentation commits are authorised.
Do not repeat the full repository regression at this checkpoint.
No remote push, merge into develop, milestone tag, release, SA-012 implementation, nonlinear MOSFET campaign or ML training.
Stop at the Checkpoint 2 scientific review gate.
The goal is a useful, physically correct device-wide Resistance Explorer, not a predetermined demonstration that spatial slicing is faster.
