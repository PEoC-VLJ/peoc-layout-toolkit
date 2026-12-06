# SA-011 Resistance Explorer: Checkpoint 1 implementation plan (for Scientific Assessor review)

Status: **PLAN ONLY. No SA-011 code has been written and no electrical campaign has run.**

- **Baseline:** integrated `develop` after the rc6 merge, `1f32f73`. It contains:
  - SA-009-C1 and the accepted SA-010 pilot code (experimental, not used here);
  - the rc6 hardening (`v0.5.0rc6`).
- **Proposed branch:** `sa011-resistance-explorer`, from that commit. It returns to `develop` with `--no-ff` after review.

## 0. Directive recovery and compatibility

**The SA-011 directive text was not found.** Locations searched:
- every local and remote branch: no file named or titled SA-011;
- the OneDrive archive, `docs/directives/`;
- the session transcripts on this machine.

What exists about SA-011:
1. The SA-010 pilot assessment, *Roadmap decision* (`docs/directives/SA-010_pilot_assessment.md`, on `develop`):
   - SA-011 Checkpoint 1 means planning and audit plus small analytical references, not an expensive campaign.
   - It runs on a separate branch from an accepted baseline.
   - Priority: passive finite-contact resistance exploration and physically admissible terminal configurations.
   - A single terminal pair and multiple taps with equal external reference planes and access resources are
     different experiments.
   - Feasibility and EM constraints must be revalidated for any changed topology.
   - SA-010 methods may be reused only after scoped verification.
2. The SA-012 directive (§1, §8):
   - SA-011 "investigates terminal placement" and may later supply confirmed terminal candidates.
   - No improvement may be claimed from moving contacts inward.
   - SA-010 and SA-011 stay independently usable.
3. The rc6 closeout decision §4 (`docs/directives/rc6_closeout_and_SA-011_readiness.md`) lists the eight Checkpoint 1
   topics this plan is organised by.

**Action requested:** please attach the original SA-011 directive as `docs/directives/SA-011.md`. This plan is then
reconciled against it before implementation. A conflict is resolved in favour of the directive and reported.

**Compatibility with integrated `develop`.** SA-011 needs only existing, accepted components:

| Need | Existing component (accepted milestone) | Status for SA-011 |
|---|---|---|
| P1 FEM operator per sheet, sparse direct solve, KCL/conservation check | `resistance/sparse_fem.py` (SA-002) | reuse unchanged |
| Exact static condensation onto ports with a verification routine | `resistance/sparse_reduction.py` (SA-005, `reduce_sparse`, `verify_sparse`) | reuse; Schur blocks are built on it |
| Real-layout network: per-layer meshes, vias as lumped cuts, electrodes / electrode groups as ideal equipotentials | `resistance/physical_network.py` (SA-004/005) | reuse; explicit electrode semantics already recorded |
| Marker binding, conductor islands, bridge connectivity | `resistance/probe_extraction.py` (SA-002) | reuse for discovery candidates |
| Independent reference without FEM triangles | `resistance/reference_fvm.py` (SA-007) | reuse as one independent check |
| PSD certificate of the assembled operator | `resistance/fem_certificate.py` | reuse |
| Profile/capability gates (SG13G2 full, GF180/user passive only) | `profiles/` (SA-009) | respected: SA-011 is passive and per-profile gated |
| Nonlinear MOS (PSP) operating point, partitioned Newton | `mos_pex.py`, `partitioned_newton.py` (SA-003/005) | **not** used for the passive map; separate, labelled path only (§8) |
| SA-010 optimisation methods | `optimisation/sa010_methods.py` | not used in Checkpoint 1 |

No conflict was found: SA-011 adds new modules and uses the accepted operators read-only. The rc6 UI changes do not touch
these modules. GUI integration is **not** part of Checkpoint 1.

## 1. Physical terminal and connectivity semantics

Definitions are written down in a new `resistance/explorer_terms.py` before any solver code:
- **Terminal.** A named external electrode on one GDS layer:
  - a footprint polygon set (marker or discovered pad), plus
  - its **reference-plane type**: ideal equipotential patch, or a point/line contact with a declared finite contact
    model.
  - An ideal patch is an *assumption*, recorded per terminal (as `ElectrodeGroup` does today). It is never an inference
    that the islands beneath it are connected.
- **Net.** The set of conductor islands joined by drawn geometry and declared via bridges, as `_connectivity` and
  `build_network` compute it. Every terminal must bind to exactly one net component. Otherwise the result is
  OPEN, SHORT or AMBIGUOUS, never a number.
- **Experiment classes, kept apart in the result schema:**
  - (a) one terminal pair;
  - (b) multiple taps tied to one external node, with equal external reference planes and equal access resources;
  - (c) multi-terminal N-port.
  - Results from different classes are never compared as if they were the same quantity.
- **Finite contacts.** A terminal with a finite contact model carries its contact resistance from the profile, or
  UNKNOWN. With UNKNOWN, the result is reported as *metal-only, contact NOT_MODELLED*. No value is invented (integrity
  rule).

## 2. Automatic terminal discovery

`geometry/terminal_discovery.py` proposes candidates. It never auto-confirms them.
- **Sources:**
  - existing markers (9000–9003);
  - text labels on pin/label layers of the profile;
  - top-metal pad-like polygons (profile pad layers, minimum area);
  - via-stack landings to the top metal.
- **Each candidate records:**
  - its source, layer and polygon;
  - the bound net component;
  - the overlap with other candidates;
  - a confidence class (EXPLICIT marker / LABELLED / GEOMETRIC).
- **Ambiguities are refused**, each with a reason: several nets under one footprint; a candidate on a layer without a
  profile sheet resistance; a candidate inside excluded areas.
- **Checks:**
  - unit tests on constructed layouts with known terminals, including adversarial overlaps;
  - a read-only run on `Examples/sa003_nmos`, `sa005_benchmarks` and `sa006_results` (layouts generated by this
    project), reporting precision and recall against the documented terminals.
  - No electrical solve is needed for discovery.

## 3. Passive effective-resistance mapping

For a confirmed terminal set:
- the two-terminal effective resistance R_ij = 1 / (e^T G_red e) between every pair;
- the full reduced conductance matrix G_red (N×N, symmetric, zero row sums).
- A **resistance map** is R from one reference terminal to each candidate tap location on a declared grid of admissible
  tap positions.

Every value comes from a full voltage solve of the reduced system, never from shortest-path (integrity rule). Each map
point carries:
- mesh size h and the profile identity;
- the conservation residual;
- a mesh-convergence flag (§6).

## 4. Local conductance matrices and exact Schur-complement reduction

- **Partition.** The domain is split into subdomains: per layer and per tile, along cut lines. Interfaces are the
  shared mesh nodes on the cut lines plus the via nodes.
- **Local reduction.** Each subdomain's operator K_s is reduced exactly onto its interface and terminal nodes:
  S_s = K_II − K_IB K_BB⁻¹ K_BI, with a sparse Cholesky factorisation of K_BB. This reuses `factorize_spd` and the
  condensation logic of `sparse_reduction.py`.
- **Global assembly.** The global interface system Σ_s S_s is assembled and solved, or reduced further onto the
  terminals only.
- **Exactness, as a property and a test:**
  - G_red from the tiled path must equal the one from the monolithic `reduce_sparse` path to round-off, with
    ‖ΔG‖ / ‖G‖ ≤ 1e-10 on every test case.
  - Floating-point differences are reported as measured values, not as a threshold pass alone.
- **Reuse benefit.** A change of terminal placement inside one tile needs only that tile's S_s recomputed. This is the
  scalability argument of §7, and it must be measured, not assumed.

## 5. Interface continuity and current conservation

On every solve:
- **Continuity.** Interface potentials from the tiled solve equal the monolithic potentials at shared nodes
  (max |Δφ| reported).
- **Flux balance.** The current leaving each subdomain through its interface equals the current entering the
  neighbour (per-interface KCL residual).
- **Global KCL.** The sum of terminal currents is 0 (relative residual ≤ 1e-12), as `conservation()` checks today.
- **Energy identity.** The dissipated power Σ_e I_eᵀ R_e I_e equals Vᵀ G_red V. The relative residual is reported.

A violation fails the case. Nothing is reported as PASS when a check could not run (UNKNOWN).

## 6. Independent verification against the existing global FEM solution

Three independent checks, all on small cases (Checkpoint 1 budget; no campaign):
1. **Analytical references.** Rectangle (R = R_s·L/W), trapezoid, annulus (R = R_s·ln(b/a)/2π) and two-port symmetric
   strips. The tiled Schur path must match them within the discretisation error. The measured error is quoted.
2. **Monolithic global FEM.** On the same mesh, the tiled R_ij and G_red are compared with `physical_network` +
   `sparse_fem` (expected: round-off equality, §4). This is done on:
   - `drain_bus_probes` (private-repository fixture, not redistributed);
   - `NMOS_NG1` passive metal only;
   - `PS_NG10` Metal3 headers.
3. **Independent discretisation.** `reference_fvm` (no triangles) on the analytical shapes and one real layout. The
   case is refined until the FVM/FEM difference is below the documented O(h) bound, or reported as unresolved.

**Restriction.** Converged total R does not prove converged local fields. Local current-density peaks at terminal edges
are reported raw, and singular corners are flagged.

## 7. Computational scalability

Measured on the existing family PS_NG10 / NG50 / NG200, passive metal only, at the accepted mesh sizes:
- nodes, interface nodes, nnz of the local factors, nnz(S);
- wall time and peak memory of:
  - (i) the monolithic solve;
  - (ii) the tiled reduction;
  - (iii) a single-tile update after a terminal move.
- The same environment provenance as the regression is recorded.

NG1000 is included only if memory permits (it was a coarse-mesh transfer in SA-005). Interface fill-in is reported
explicitly: a dense S on long cut lines may cost more than the monolithic solve. This must be measured, and tiling
chosen only where it wins. No performance claim is made without the measured table.

## 8. Passive linear resistance versus nonlinear MOSFET operating-point resistance

- The explorer computes **passive linear** quantities only:
  - G_red, R_ij and maps are independent of excitation (linear superposition).
  - They may be scaled with current.
- **MOSFET R_DS(on)** is a nonlinear operating-point quantity, V_DS/I_D at a declared bias, from the PSP-coupled solve:
  - It is never rescaled linearly, never mixed into a passive map, and never derived from a passive R.
  - If a later checkpoint couples explorer terminals to the MOS path, it uses the existing coupled/partitioned
    solvers at an explicit bias, and the result is labelled as an operating-point value with its bias and model card.
- The result schema enforces this:
  - `quantity = PASSIVE_LINEAR | MOS_OPERATING_POINT`;
  - a mixing or rescaling attempt raises an error, which a unit test checks.

## 9. Checkpoint 1 deliverables and acceptance tests

| ID | Test | Pass criterion (measured value reported) |
|---|---|---|
| T1 | Terminal semantics and schema | OPEN / SHORT / AMBIGUOUS refused with a reason; experiment classes (a) (b) (c) not comparable |
| T2 | Discovery on generated layouts | precision and recall vs the documented terminals; no auto-confirmation |
| T3 | Schur exactness | tiled vs monolithic ‖ΔG‖/‖G‖ ≤ 1e-10 (value quoted), all cases |
| T4 | Continuity / KCL / energy | max \|Δφ\|, per-interface KCL, global KCL ≤ 1e-12, energy residual |
| T5 | Analytical references | error vs closed form, with mesh refinement |
| T6 | Global FEM and FVM agreement | real layouts, as in §6 |
| T7 | Scalability table | NG10/50/200 measured; tiling recommendation from data |
| T8 | Passive vs MOS separation | the schema refuses mixing or rescaling; unit tests |

Also delivered: targeted tests for new modules only; `docs/SA-011/CHECKPOINT1_REPORT.md` with PASS / PARTIAL PASS /
FAIL / NOT RUN per test, measured value and evidence path. Raw data go beside the report (gzipped if large).

**Not in Checkpoint 1:**
- terminal-placement optimisation or search, or any optimisation campaign;
- GUI integration;
- MOS coupling of the explorer;
- changes to accepted solvers, profiles or model cards.

**Budget:**
- small analytical cases;
- three real passive layouts for the agreement test (§6);
- NG10/50/200 for the scalability table;
- no PSP solves.

The full regression runs only before the milestone tag.

## 10. Risks

- Interface fill-in may remove the tiling benefit (§7: measured, then decided).
- Discovery is heuristic: GEOMETRIC candidates may be wrong, which is why confirmation is mandatory.
- Ideal-patch terminals hide contact resistance. Finite contacts need profile data, which are often UNKNOWN for
  SG13G2 contacts, so the result is metal-only and labelled as such.
- The original SA-011 directive may define different priorities. This plan is reconciled when it is supplied (§0).
