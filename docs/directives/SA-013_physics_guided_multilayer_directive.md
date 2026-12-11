# SA-013 — Physics-guided multilayer metallisation and via co-design (Scientific Assessor directive)

Recorded verbatim from the assessor directive received 2026-12-11. Starting point: develop 551a9ca (663b1de plus
authorised documentation and maintenance-only revisions: SA-012 closeout record, legacy workspace retirement).

---

Scientific Assessor directive — SA-013: Physics-guided multilayer metallisation and via co-design
1. Project status and objective
SA-012 is accepted and closed.
Expected integrated baseline:

* develop: 663b1de, or a subsequent authorised documentation-only revision.
* Scientific checkpoint: sa012-joint-codesign.
* main: 15332ca.
* Existing tags: 19.

Preserve all accepted functionality, scientific evidence and closed campaign ledgers.
SA-013 is the next major scientific development milestone.
Its objective is to determine whether simultaneous optimisation of Metal1, Metal2, Metal3, Via1 and Via2 can improve external static on-resistance and scoped electromigration behaviour under explicitly controlled physical resource constraints.
The objective is not simply to expand the dimensionality of the existing Metal3 search.
Develop a physically interpretable optimisation methodology that uses electrical sensitivities and analytical resource allocation to identify promising modifications before expensive nonlinear evaluation.
Record this directive in:
docs/directives/SA-013_physics_guided_multilayer_directive.md
Recover the existing docs/SA-013/PLAN.md and reconcile it with this directive. Preserve the original version for traceability.
Do not discard the existing planning work.
2. Inspiration from the course research
The Scientific Assessor has reviewed the course addendum:
PEoC - 10b - Modelling Hybrid Converters (addendum) - Tagged.pdf
The lecture discusses AI-supported State-Space Averaging and reverse Time- and Transfer-Constant circuit synthesis, based principally on the November 2026 draft manuscript by W. Zhu, A. Mishra, M. Zhang, P. Leroux and V. De Smedt.
The relevant methodological principles are:

* Mathematical representations should retain physical interpretability.
* Equivalent models should support independent consistency checks.
* Individual parasitic contributions should be studied before combining them.
* Analytical resource allocation can guide engineering design.
* Complex algebra may be automated, but physical and numerical verification remain mandatory.

Slides 9–13, 19–21 and 24 are particularly relevant.
The proposed sensitivity and optimisation methods below are adaptations for the PEoC Extractor. They are not claimed to be methods demonstrated by the referenced manuscript.
Do not implement converter averaging, dynamic TTC synthesis or a new capacitance extractor within SA-013.
3. Repository preparation
Verify the current clean develop baseline and live remote references.
Create a local feature branch:
sa013-multilayer-via-codesign
Record:

* Exact baseline commit.
* Pinned PDK and model identities.
* Solver and runtime versions.
* Reference geometry hashes.
* Existing test and evidence provenance.

Do not modify main.
Local implementation, test and documentation commits within the authorised scope are permitted.
4. WP1 — Physical design-space audit
Use the following accepted SA-012 reference geometries:
Reference O50:

* 50 fingers × 5 um.
* Historical SA-010 Method C incumbent B.
* Fine-mesh R_ON at 30 mA: approximately 3.2727543685 ohm.

Reference O25:

* 25 fingers × 10 um.
* CM_O25_taper.
* Fine-mesh R_ON at 30 mA: approximately 3.0189775353 ohm.

Recover exact archived geometries and records. Verify their hashes.
Within each organisation, freeze:

* Active-device geometry.
* Official PCell structures.
* Channel width and length.
* Gate and body connectivity.
* External D/S/G/B contact footprints.
* External reference planes.
* Physical envelope.
* PDK, PSP model, operating conditions and numerical settings.

Identify which Metal1 structures belong to the intrinsic PCell and which represent discretionary external routing.
Do not modify intrinsic PCell geometry during a fixed-active-device metallisation experiment.
Inventory the available design variables:

* Metal1 access widths and legal routing modifications.
* Metal2 routing widths and distribution.
* Metal3 collector profiles.
* Via1 cut placement and allocation.
* Via2 cut placement and allocation.
* Associated landing and enclosure constraints.

For each reference, produce exact per-layer and per-net resource tables, separating immutable structures from optimisable resources.
Define two distinct experimental contracts:
Contract A — fixed resources:

* Fixed per-layer/per-net metal areas.
* Fixed per-type/per-net via counts.
* Fixed external reference planes and envelope.
* Redistribution of existing resources only.

Contract B — bounded resource expansion:

* Explicitly authorised additional resources.
* Report marginal performance gain per added resource.
* Keep results separate from Contract A.

Contract A is the primary scientific comparison.
Contract B remains a proposal until its resource limits are accepted.
Never describe a resource-expanded geometry as an equal-resource improvement.
5. WP2 — Physics-based sensitivity analysis
5.1 Passive linear formulation
For a fixed passive network:
G(theta) v = I b
R_eff = b^T v / I
Under fixed terminal constraints and fixed current excitation:
dR_eff/dtheta_k = -v^T (dG/dtheta_k) v / I^2
For an individual physical resistor:
dR_eff/dr_k = (i_k/I)^2
For a logarithmic resistance scaling:
dR_eff/dln(r_k) = P_k/I^2
Implement a small, independently testable sensitivity module.
Use the actual physical network and FEM element definitions. Do not interpret arbitrary signed Schur-complement entries as individual physical resistors.
Support, where mathematically applicable:

* Metal sheet-resistance scaling.
* Element or region conductance scaling.
* Individual via resistance.
* Via-group resistance scaling.
* Layer-level sensitivity aggregation.

Report the applicable units and derivative conventions.
Do not confuse resistance-value sensitivity with a general geometric shape derivative.
5.2 Validation
Verify analytical derivatives on:

* Series resistors.
* Parallel resistors.
* An asymmetric bridge network.
* Unequally loaded parallel vias.
* A small multilayer network.
* A small FEM conducting-sheet reference.

Compare analytical sensitivities with independently calculated central finite differences over several perturbation sizes.
Target relative derivative discrepancy <= 1e-5 for suitable well-conditioned nonzero derivatives. Define absolute floors for near-zero derivatives.
Report the effect of conditioning and perturbation size.
Verify:

* Correct derivative signs.
* Energy consistency.
* Current conservation.
* Invariance with current scaling in a fixed passive linear problem.

5.3 Existing SA-012 evidence
Inspect the existing SA-012 field and operating-point records.
Reuse them where their provenance and data completeness permit sensitivity-related post-processing.
Generate:

* Layer-level loss and sensitivity indicators.
* Per-via current and loss indicators.
* Spatial sensitivity maps where supported by the archived fields.
* Candidate reinforcement and resource-removal regions.

Do not present passive sensitivity expressions as exact derivatives of the full nonlinear transistor R_ON.
When applied to the nonlinear operating-point fields without an appropriate derivative formulation, label the results as screening indicators or frozen-current heuristics.
Distinguish exact sensitivities, approximate indicators and unavailable quantities.
6. WP3 — Analytical resource allocation
6.1 Metal allocation
For a strip with prescribed current distribution:
P = Rs integral[I(x)^2/w(x)] dx
Subject to a fixed area:
A = integral[w(x)] dx
The unconstrained optimum satisfies:
w_opt(x) proportional to abs(I(x))
Generalise the existing analytical taper methodology to eligible Metal1, Metal2 and Metal3 regions.
Account for:

* Minimum and maximum legal widths.
* Manufacturing grid.
* Available routing corridors.
* Spacing.
* Fixed landing regions.
* Via enclosure.
* Immutable PCell structures.
* Per-layer/per-net area budgets.

Generate only physically admissible geometry proposals.
Do not assume the one-dimensional strip model is exact for arbitrary two-dimensional current distributions.
6.2 Via allocation
For an idealised group of N_j identical parallel vias carrying prescribed total current I_j:
P_j = R_cut,j I_j^2/N_j
Under a fixed total cut count and identical cut resistance:
N_j,opt proportional to abs(I_j)
For differing cut resistance, derive the corresponding weighted allocation under the declared resource constraint.
Develop a deterministic integer-allocation method that respects:

* Minimum required cut counts.
* Legal candidate sites.
* Fixed total cut budgets.
* Via spacing.
* Landing and enclosure constraints.
* Connectivity.
* Existing required transfer paths.

The continuous allocation formula is an initial design heuristic.
Real via currents need not share equally, and moving a via changes the electrical network. Recompute the actual per-cut currents during later electrical verification.
6.3 Geometry proposal ranking
Implement a screening mechanism that produces physically motivated legal proposals.
For each proposal, record:

* The modified physical resources.
* The sensitivity or analytical allocation rule used.
* Predicted direction and magnitude of improvement, where justified.
* Applicable assumptions.
* Geometry validity.
* Resource-budget compliance.
* Reasons for rejection.

Prevent the SA-012 problem where numerous proposals violated via enclosure constraints before electrical evaluation.
Incorporate these constraints into the feasible generation process wherever practical.
Validate the allocation methods using small analytical and synthetic examples.
Do not execute the full device optimisation campaign yet.
7. WP4 — Nonlinear adjoint feasibility investigation
Audit the actual coupled FEM–PSP implementation.
Investigate whether the nonlinear operating point can be represented as:
F(x, theta) = 0
with the matched-current objective:
J(x, theta) = R_ON
The adjoint formulation is:
F_x^T lambda = J_x
dJ/dtheta = J_theta - lambda^T F_theta
The residual formulation must include:

* Electrical network equations.
* Semiconductor coupling.
* Fixed-current constraint or mathematically equivalent differentiation of the current-root solution.
* External gate/body bias conditions.
* Appropriate voltage reference and gauge treatment.

Determine:

* Whether the accepted solver exposes the required Jacobian.
* Whether transpose solves are available.
* Whether PSP current derivatives are accessible.
* Whether the partitioned nonlinear algorithm provides enough information for an exact or equivalent adjoint formulation.
* Whether parameter derivatives can be computed without remeshing.
* The expected computational and memory costs.

Distinguish derivatives with respect to continuous electrical parameters from discontinuous GDS topology changes.
If feasible, implement a small standalone reference adjoint on an analytical nonlinear network and compare it with finite differences.
Do not change the production nonlinear solver merely to obtain an adjoint.
Do not modify or fit the official PSP model.
Do not launch a standalone PSP evaluation campaign.
If an exact nonlinear adjoint is not practical with the current architecture, report that finding and retain frozen-current physics-guided screening followed by full nonlinear verification.
A negative feasibility result is acceptable.
8. WP5 — Revised multilayer optimisation protocol
Prepare the actual experimental protocol using the verified WP1–WP4 findings.
The protocol should include individual and coupled modifications:

* Baseline.
* Metal1-only, where physically representable.
* Metal2-only.
* Metal3-only or exact historical competitive reference.
* Via1-only.
* Via2-only.
* Selected coupled modifications.
* Joint multilayer and via optimisation.

Some via modifications may require metal landing changes. Classify them as coupled modifications rather than falsely claiming a via-only experiment.
Quantify selected interaction terms:
Interaction_AB = R_AB - R_A - R_B + R_0
Use comparable geometries, identical operating conditions and matched resource contracts.
Do not assume that isolated resistance improvements can be superposed exactly.
Prioritise the most informative interactions, particularly:

* Metal1 and Via1.
* Metal2 and Via2.
* Metal3 and Via2.

The experimental protocol must compare:

* Existing deterministic search or a suitable non-sensitivity-guided control.
* Analytical allocation.
* Sensitivity-guided legal proposals.
* Selected joint modifications.

Measure whether the new methodology improves proposal quality or reduces the number of expensive electrical evaluations required.
Do not assume it is superior before testing it.
9. Electromigration objective
Treat resistance and scoped EM as distinct objectives.
Use:

* External static R_ON.
* Maximum applicable EM utilisation.
* Number and location of known violations.
* Number of unresolved required checks.
* Actual per-cut via currents.
* Relevant metal cross-section current limits.

Preserve FAIL, UNKNOWN, NOT_MODELLED and PASS within declared scope.
A candidate with unresolved required EM checks must not be presented as EM-feasible merely because its maximum known utilisation is below one.
Re-evaluate topology-specific cut-capacity bounds before proposing an EM-feasibility campaign.
Do not automatically transfer the historical O50 fixed-topology infeasibility proof to modified multilayer layouts.
Where a rigorous infeasibility proof exists, use it to avoid wasting electrical evaluations on an impossible objective.
Construct resistance versus EM Pareto rankings only for comparable operating points, resource contracts and verification scopes.
10. Operating conditions and future electrical verification
Retain the accepted SA-012 operating conditions:
Primary:

* I_D = 30 mA.
* External V_GS = 1.2 V.
* External V_BS = 0 V.
* Temperature = 27 C.
* Official PSP corner mos_tt.
* SG13G2 target metallisation value set.

Secondary:

* I_D = 3.75 mA.
* Otherwise identical operating conditions.

Retain coarse h = 0.15 um and fine h = 0.075 um as initial planning references, subject to geometry and numerical verification.
Preserve the accepted four-terminal current and power accounting.
Distinguish:

* Equipotential device reference.
* Distributed excess.
* Individual energy-equivalent layer/via/device losses.
* Predicted sensitivity-based improvement.
* Actual nonlinear resistance improvement.

Do not infer a verified low-current EM result by simply scaling a high-current nonlinear solution.
11. Authorised computational scope
WP1–WP4 may begin immediately.
Authorised:

* Source and architecture inspection.
* Existing evidence post-processing.
* Analytical calculations.
* Small synthetic network and FEM tests.
* Geometry generation and invariant checks on copies.
* Small standalone reference implementations.
* Relevant targeted software tests.

For this preparatory checkpoint:

* Maximum 50 new small synthetic passive electrical solves outside routine unit tests.
* Maximum 30 minutes cumulative dedicated scientific compute for those reference experiments.
* No new real-device FEM–PSP operating-point evaluations.
* No new standalone official PSP campaign.
* No new NG200 or NG1000 experiments.
* No GP training or ML campaign.
* No new DRC/LVS campaign beyond existing regression fixtures.
* No full repository regression.

Count failed and aborted reference attempts.
Reuse existing verified records wherever possible.
Keep actual available-memory and disk safeguards active.
Use the verified non-OneDrive working directory and prevent workstation sleep during computational work.
The previously proposed 98 operating-point evaluations, 24 DRC/LVS bundles and six-hour campaign are not yet authorised.
Reconcile those proposed budgets with the new sensitivity-guided experimental protocol.
Do not automatically increase them.
12. Future architecture
Prepare a concise architectural note explaining how SA-013 could support subsequent developments:

* Reduced passive multiport export.
* Verified distributed PSP netlist export.
* Bias-dependent small-signal models.
* Dynamic RC extraction.
* Converter-aware device optimisation.
* Intelligent engineering design assistance.

These are future extensions only.
Do not implement them within the current checkpoint.
Do not claim that a DC reduced network is a validated frequency-dependent device model.
13. Deliverables
Submit one consolidated checkpoint package containing:

1. The original, unchanged SA-013 PLAN.md.
2. The revised SA-013 implementation and experimental plan.
3. CHECKPOINT1.md.
4. Exact reference geometry and resource audit.
5. Frozen physical resource contracts.
6. Sensitivity derivations and implementation.
7. Analytical and finite-difference verification results.
8. Existing SA-012 evidence post-processing and representative sensitivity maps.
9. Analytical metal and via allocation implementation.
10. Legal proposal-generation examples.
11. Nonlinear adjoint feasibility audit and any synthetic reference implementation.
12. Revised ablation and interaction-analysis matrix.
13. Explicit proposed real-device computational budget.
14. Targeted test results and resource ledger.
15. Source-change inventory and exact local commit hashes.

Provide machine-readable evidence and reproducible scripts.
Where useful, include a small review ZIP with a SHA-256 manifest.
14. Progression and restrictions
Do not stop after merely rewriting the plan.
Complete the authorised implementation and analytical verification work before submitting the checkpoint.
Stop at the scientific review gate before launching the expensive real-device multilayer optimisation campaign.
No remote push, merge, milestone tag, release, SA-014 implementation or dynamic extraction campaign is authorised.
The objective is to develop a physically rigorous, interpretable and computationally efficient multilayer optimisation method, while preserving all accepted PEoC Extractor functionality.
