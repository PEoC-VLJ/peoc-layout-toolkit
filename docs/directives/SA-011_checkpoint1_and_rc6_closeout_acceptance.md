# Scientific Assessor decision — rc6 closeout acceptance and SA-011 Checkpoint 1 (received 2026-12-07, recorded verbatim)

Scientific Assessor decision — rc6 closeout acceptance and SA-011 Checkpoint 1
1. rc6 closeout
The rc6 release closeout and integration are accepted on the reported evidence.
Accepted references:

* main: 15332ca
* develop: a213f2d
* rc6-config-hardening: ab977af
* release tag: v0.5.0rc6

The release remains an academic release candidate, not production-qualified or silicon-validated. Independent manual group acceptance was not performed and is no longer a blocking gate.
The owner may publish the existing private draft pre-release. Distribute the verified custom package, not GitHub's automatically generated source archives, which may contain the excluded legacy GDS files.
Retirement of rc6-config-hardening is authorised after verifying:

* Exact current local and remote tips.
* ab977af is an ancestor of both published main and develop.
* The release tag is correct and all 17 tags are preserved.
* No open PR, collaborator dependency or other retirement blocker exists.
* A recoverable backup includes the release and integrated development history.

Use a guarded remote deletion and git branch -d locally. No force deletion or history rewriting.
Do not repeat release regressions.
Correct the STATUS.md wording: the release is tagged and prepared as a private draft until the owner actually publishes it. Do not describe a draft as already published.
2. Original SA-011 directive recovered
The original Scientific Assessor directive is now supplied as:
docs/directives/SA-011.md
Original SHA-256:
a67af7c9f2a477920a60e743195787ab814e16fb48523d7844865fa9f604c862
Preserve the original document unchanged.
Read it completely and reconcile CHECKPOINT1_PLAN.md against it. The original directive governs scientific scope, subject to the explicit amendments in this decision.
Do not wait for another plan approval. Implement the authorised Checkpoint 1 work directly after reconciliation.
Create sa011-resistance-explorer from the latest verified, clean, integrated develop revision, expected a213f2d or a subsequent authorised documentation-only revision. Record the full baseline hash.
3. Mandatory mathematical correction
Replace the incorrect general formula R_ij = 1/(e^T G_red e).
For a fixed passive connected operator and unit nodal injections:
b = e_i - e_j
G v = b
R_ij = b^T v = b^T G^+ b
Use grounded sparse factorisations or an equivalent valid gauge treatment, not an explicitly constructed dense pseudoinverse.
For a fixed, compatible port response matrix Z:
R_ij = Z_ii + Z_jj - Z_ij - Z_ji
State the inactive-port boundary conditions.
Do not return a finite pseudoinverse-derived resistance for disconnected components.
Include the analytical two-branch parallel network with 2 and 4 ohm branches. The correct effective resistance is 4/3 ohm.
4. Port and finite-contact contract
Distinguish:

* Fixed physical multiport networks.
* Weighted current injection and energy-conjugate voltage measurement.
* Pair-specific finite equipotential electrodes matching manual probe semantics.

An unused ideal equipotential candidate can alter the physical problem even when it carries zero net external current.
Do not short all potential candidate footprints simultaneously and present the resulting all-pairs matrix as manual-probe-equivalent resistance.
Preserve the relevant DOFs and apply pair-specific terminal constraints when required. Reuse an assembly, factorisation or reduced operator only when its mathematical validity is established.
Provide an analytical counterexample demonstrating the effect of an unused finite electrode.
The final ranking must reproduce accepted manual probe semantics or an explicitly verified equivalent.
Finite contact footprint and contact interface resistance are separate concepts. An ideal finite patch does not imply a known physical contact resistance.
Distinguish overlapping, electrically equivalent, disconnected, inaccessible, invalid and valid distinct terminal pairs.
5. Spatial reduction contract
Use a common conforming FEM discretisation.
Assign each element, lumped via cut and constraint exactly once. Preserve global interface identifiers, voltage continuity and current conservation.
Handle disconnected and floating components without artificial leakage or grounding.
Use exact local condensation and appropriate RHS reduction when eliminated interior nodes carry independent injection.
Preserve signed reduced entries. Do not interpret arbitrary FEM or Schur entries as individual physical resistor edges.
Reconstruct local fields and losses.
Demonstrate the difference between:

* Effective resistance.
* Individual route resistance.
* Excitation-dependent slice loss contributions.

Do not assume scalar slice resistances can be added except in a strictly series configuration.
6. Discovery and scope contract
Implement the Checkpoint 1 candidate schema and small synthetic discovery references.
The eventual discovery workflow must support:

* Unlabelled and unrecognised layouts.
* Explicit cell, hierarchy and transform handling.
* Finite physical contact footprints.
* Admissible A/B access sets.
* Systematic geometric sampling.
* Layer filters, minimum separation and exclusion masks.
* Stable candidate identities.
* Manual candidates retained as valid references.

A search ROI restricts candidate positions, not necessarily the physical electrical domain.
Distinguish electrical connected components from logical nets and semiconductor terminal roles.
No automatic inference of MOS connectivity from passive metal overlap.
Preserve SG13G2, GF180 and imported passive-profile capability contracts.
7. Numerical validation corrections
Resistance is invariant with excitation in a fixed linear passive model. Voltages and currents scale linearly; dissipated power scales quadratically.
Separate exact same-discretisation equivalence from mesh-convergence accuracy.
Use the original directive's initial acceptance targets:

* Same-mesh R discrepancy <= 1e-8 for well-conditioned cases.
* Normalised KCL and energy residual <= 1e-6 or tighter established criteria.
* Refined independent-reference discrepancy <= 0.5% for the declared reference cases.

The plan's stricter 1e-10 reduced-matrix target may be retained for suitable well-conditioned analytical cases. Report actual residuals and conditioning, and define absolute floors.
Do not assert a certified O(h) FVM/FEM error bound without proof.
Use exact analytical references only where the boundary conditions support them. A one-dimensional tapered-strip approximation is not automatically an exact 2D continuum solution.
8. Checkpoint 1 authorised work
Complete:

* Source and architecture audit.
* Port/contact contract and candidate schema.
* Reproducible small analytical network cases.
* Synthetic finite-contact and connectivity counterexamples.
* Reference reduction and reconstruction tests.
* Discovery semantics on small constructed fixtures.
* Test and resource preregistration for Checkpoint 2.

Small reference implementations and tests are authorised. Preserve existing production solver modules.
Do not execute the NG10/NG50/NG200 scalability campaign yet. Move those experiments and full real-layout passive mapping to Checkpoint 2.
Propose explicit Checkpoint 2 limits for:

* Candidate counts and pair counts.
* Expensive assemblies.
* Factorisations and RHS solves.
* Memory and wall time.
* Mesh refinement.
* Independent reference evaluations.

Use the original directive's proposed 8–16 finite-port exhaustive pilot, one map of up to 64 candidates and initial additional worker RSS limit of 8 GiB as planning references, not permission for an unbounded run.
Account for contact-specific constraints in the cost estimate.
Compare repeated manual extraction, reusable monolithic factorisation and spatially reduced approaches at equivalent contact semantics.
Do not run PSP solves, optimisation campaigns, ML training or large device-wide campaigns.
No GUI integration is authorised in this checkpoint.
9. Deliverables
Submit:

* Original SA-011 directive committed unchanged.
* Reconciled CHECKPOINT1_PLAN.md.
* CHECKPOINT1.md with architecture and numerical findings.
* Port and candidate contract.
* Reproducible analytical and synthetic test results.
* Source audit and changed-file inventory.
* Explicit Checkpoint 2 experimental protocol and budgets.
* Remaining architectural risks.
* Exact local commit hashes and clean working-tree status.

Use targeted tests only.
No repeated full regression, no new release tag, no SA-012 implementation, no scientific source changes on main, no merge of SA-011 into develop and no SA-011 remote push without separate authorisation.
Checkpoint 1 is authorised immediately. Stop only at its scientific review gate.
Keep the work focused on obtaining a correct and reusable electrical representation of the whole device, not on premature optimisation of the implementation.
