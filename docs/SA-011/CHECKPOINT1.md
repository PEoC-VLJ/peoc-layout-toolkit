# SA-011 Checkpoint 1: architecture, port contract, numerical findings and Checkpoint 2 preregistration

Date 2026-12-07. Branch `sa011-resistance-explorer` (local), baseline `develop`
`a203784e6b3a8e1062ef74bbc0a18adb18a9c4a5`. Directive `docs/directives/SA-011.md` (SHA-256 a67af7c9…c862, unchanged) and
decision `docs/directives/SA-011_checkpoint1_and_rc6_closeout_acceptance.md`. Plan: `CHECKPOINT1_PLAN.md` (reconciled).
Evidence: `docs/SA-011/checkpoint1/evidence.json` (from `tools/sa011/checkpoint1_evidence.py`), targeted tests
`tests/test_sa011_{nodal,partition,discovery}.py`. **Review gate: work stops here.**

All Checkpoint 1 geometry and values are CONSTRUCTED synthetic fixtures (`explorer/fixtures.py`). They are not
technology parameters, and nothing here is a statement about silicon, PSP or a real device.

## 1. Source audit (production code, read-only)

| Finding | Where | Consequence for SA-011 |
|---|---|---|
| Excitation is coupled to assembly: `build_network(snapshot, electrical, source, drain, mesh_size_um, extra_electrodes=…)` takes the A/B electrodes before meshing | `resistance/physical_network.py:145` | Geometry assembly must be separated from excitation. A reusable object is keyed by geometry, profile digest, value set, mesh settings and the **complete candidate footprint set**, not by one pair |
| Electrode footprints seed local mesh refinement (`refinements`, `refine_groups`) | `physical_network.py:180-208` | The production mesh depends on the A/B choice. "Manual equivalence" in CP2 therefore has two parts: (i) exact equality on one common mesh that conforms to every candidate footprint, and (ii) a mesh-difference comparison against the production per-pair mesh, reported separately |
| Electrodes and `extra_electrodes` are contracted by union-find into single nodes | `physical_network.py:273-274` | Contracting **all** candidates at once is the "all shorted" multiport; it changes the problem (§4 counterexamples). Contraction is valid only for the two footprints of the current pair |
| Via landings are contracted into ideal patches per cut, then one lumped resistor per cut | `physical_network.py:288` | Landing patches are ideal equipotential constraints that may straddle a slice boundary. CP2 must own each contraction group once (as a retained constraint), exactly as CP1 owns vias and footprint patches |
| Manual extraction binds markers before meshing (`_bind`, layer ambiguity, MARKER_COLLISION), restricts the domain to A's component (`_connectivity`), runs the SA-008 footprint conformity check, solves `solve_dirichlet` with A = 1 V, B = 0 V, R = 1/I_A | `resistance/probe_extraction.py:169, 150, 245-328, 395` | The PAIR_EQUIPOTENTIAL semantics in the explorer reproduce exactly this boundary-value problem on a given operator |
| `solve_dirichlet` accepts node lists per terminal (equipotential without contraction), detects OPEN, SHORT, floating components | `resistance/sparse_fem.py:234` | Reused unchanged as the direct reference and for reduced-system pair solves |
| `factorize_spd` (SuperLU, verified residual), `element_matrices` (P1 G_e = A_e/R_s B^T B) | `sparse_fem.py:189, 46` | Reused unchanged |
| `reduce_sparse` / `verify_sparse` exact multilevel condensation | `resistance/sparse_reduction.py` | Not needed in CP1 (local condensation uses a sparse LU of G_ii directly); candidate for CP2 local blocks |
| Profiles: `Registry().entries()`, `make_stack`, `TechnologyStack.conductor_by_gds`, `capability_report` | `profiles/registry.py`, `profiles/canonical.py`, `profiles/technology.py` | Layer validation of candidates against SG13G2, GF180 and imported stacks; no new capability claimed |

No production module was changed (§7).

## 2. Architecture of the reference package `klayout_power_switch_extractor/explorer/`

| Module | Content |
|---|---|
| `contract.py` | Quantities, port semantics, contact model, candidate schema with `stable_id`, pair classes and statuses, `QuantityResult` guards, `comparable`, `rank` |
| `nodal.py` | `GroundedOperator` (one grounded sparse factorisation per component), effective resistance, port response Z, weighted injection, `pair_equipotential_direct`, `FootprintSchur` (exact reusable pair-equipotential), `contract_footprints` (all-shorted, for the counterexample only), `route_resistance` |
| `partition.py` | Common conforming P1 discretisation with lumped vias, slice ownership, `SpatialReduction` (local condensation, RHS reduction, global scatter-add, reconstruction, slice losses), checks against the monolithic system, independent dense Schur (small cases) |
| `discovery.py` | KLayout-style transforms, grid sampling with ROI, exclusion, separation, layer/profile filter, rejection records, footprint-to-node mapping, pair classification |
| `fixtures.py` | Constructed strip, two-layer strip with via columns, L-bend with hole (optional floating island), annulus (optional crop), U-shape |

## 3. Port, contact and candidate contract

### 3.1 Mathematics
G is the symmetric positive semidefinite nodal operator (P1 sheets + lumped vias). Its null space is spanned by the
component indicators. For nodes i, j of one component, b = e_i - e_j, G v = b, **R_ij = b^T v = b^T G^+ b**, computed by
grounding one reference node per component (sparse LU of the grounded block, no pseudoinverse). For i, j in different
components the result is **OPEN** (no value). With a fixed port set and grounded response Z (unit injection at q,
extraction at the reference), **R_ab = Z_aa + Z_bb - Z_ab - Z_ba**; inactive ports carry **zero net external current**.
This holds for that fixed operator and port set only.

### 3.2 Three port semantics (never mixed in one ranking; `comparable` refuses)
| Semantics | Boundary conditions | Use |
|---|---|---|
| FIXED_MULTIPORT | fixed node ports of one fixed operator; inactive ports open (zero net current) | exact for that multiport only |
| WEIGHTED_INJECTION | normalised weights w_a, w_b on footprint nodes, R = (w_a - w_b)^T G^+ (w_a - w_b), measured voltage w^T v (energy conjugate) | fast screening only; labelled; R_w >= R_equipotential (Thomson) |
| PAIR_EQUIPOTENTIAL | only the selected A and B footprints are ideal patches (A = 1 V, B = 0 V); every other candidate footprint stays free nodes with zero injection | the manual-probe semantics; mandatory for the final ranking |

Exact reuse for PAIR_EQUIPOTENTIAL (`FootprintSchur`): one grounded factorisation per component, one solve per
candidate footprint **node** (Σ|F_c| RHS), then per pair the bordered system [[Z_FF, 1], [1^T, 0]] [i_F; c] = [t; 0] of
size |F_a| + |F_b| + 1, I_A = Σ_A i_F. Unused candidates are not shorted.

### 3.3 Contacts and candidates
Footprint ≠ interface resistance: the footprint is an IDEAL_EQUIPOTENTIAL_PATCH; `interface_resistance_ohm` is UNKNOWN
unless a value with a source is given. Candidate fields: layer (canonical integers), footprint (top-cell µm, positive
area), origin (MANUAL, LABEL, PAD, ACCESS_MASK, GRID, USER), cell, source revision, transform, access set (A/B),
electrical component, logical net (only when established by label/LVS), semiconductor role (always None in CP1),
contact model, accessibility, verification state. `stable_id` hashes cell, revision, layer, footprint and contact
convention (origin excluded, so manual and generated duplicates coincide and the manual record is kept). Pair classes
are assigned in the order INVALID, INACCESSIBLE, OVERLAPPING (touching included), ELECTRICALLY_EQUIVALENT,
DISCONNECTED, VALID_DISTINCT, with statuses REFUSED_INVALID, REFUSED_INACCESSIBLE, REFUSED_OVERLAP, TRIVIAL_ZERO, OPEN,
OK. Only OK carries a finite resistance; TRIVIAL_ZERO carries 0. Components are electrical, not logical nets, and carry
no semiconductor role. A ROI restricts positions; the electrical domain is not cropped. `QuantityResult.scaled_fields`
refuses MOS_STATIC_RON (nonlinear); passive results scale V and I linearly and P quadratically.

### 3.4 Spatial reduction contract
One assembled discretisation; each triangle (by centroid) and each via (by location) is owned by exactly one slice.
Interface nodes are nodes touched by more than one slice; they keep one global ID (continuity built in). Retained nodes
= interface nodes plus every footprint and constraint node (patches may span slices; their constraint is applied once,
globally). Local exact condensation S_s = G_bb - G_bi G_ii^-1 G_ib with a sparse LU of G_ii, RHS reduction
f_b - G_bi G_ii^-1 f_i, reconstruction v_i = G_ii^-1 (f_i - G_ib v_b). Interior sub-components without a retained node
are floating: excluded and reported; an injection into them is refused. K = Σ_s S_s keeps signed entries; reduced
entries are not resistor edges. Slice loss contribution P_s/I² is computed from the reconstructed field for one
excitation; Σ_s P_s/I² = R; a scalar sum of slice values is valid only for a strictly series chain.

## 4. Numerical findings

Targets (decision s.7): same-mesh R ≤ 1e-8, KCL and energy ≤ 1e-6, refined independent reference ≤ 0.5 %,
1e-10 for well-conditioned analytical cases. Machine epsilon 2.2e-16. Absolute KCL floor reported per case
(eps·max|G|·1 V). No convergence order is claimed.

| ID | Case | Measured | Verdict | Evidence |
|---|---|---|---|---|
| N1 | Series 2 + 4 ohm | 6 ohm, error ≤ 1e-12 | PASS | `test_series_six_ohm` |
| N2 | 2 ohm ∥ (1 + 3) ohm | R = 1.3333333333333335 ohm (exact 4/3); route along the 2 ohm edge = 2 ohm; branch loss contributions 8/9 + 4/9 = 4/3 for this excitation | PASS | `evidence.json` nodal.parallel_2_and_4_ohm |
| N3 | Bridge vs test-only dense pinv | agreement ≤ 1e-12 | PASS | `test_bridge_matches_independent_pinv` |
| N4 | OPEN, isolated node, floating island, trivial i = i, net-injection refusal | OPEN without value; floating island does not change R = 2 ohm; TRIVIAL_ZERO; ContractError | PASS | `test_open_and_trivial_and_floating` |
| N5 | Z formula = grounded = pinv, random 30-node network, 6 ports, 1 factorisation | ≤ 1e-10 relative, all 30 ordered pairs | PASS | `test_z_formula_…` |
| N6 | Excitation invariance (1 mA, 1 A, 37 A); MOS rescaling refused | ≤ 1e-12 | PASS | `test_excitation_invariance_…` |
| C1 | Unused finite electrode, nodal (A–n1 1, A–n2 2, n1–B 2, n2–B 1 ohm, unused C = {n1, n2}) | pair-equipotential 1.4999999999999998 ohm (exact 1.5); all candidates shorted 1.3333333333333333 ohm (exact 4/3) | PASS (counterexample shown) | nodal.unused_electrode_nodal |
| C2 | Unused full-width patch on a P1 strip (10 × 2 µm, R_s 0.1, patch 4 ≤ x ≤ 6) | manual 0.5000000000000029 ohm (exact 0.5); shorted 0.399999999999995 ohm (exact R_s(L-p)/W = 0.4); FootprintSchur = manual ≤ 1e-12 | PASS | nodal.unused_electrode_fem_strip |
| C3 | Weighted injection vs equipotential, 4 pairs on the L-bend | R_w ≥ R_eq in all pairs (Thomson); measured weighted voltage = quadratic form ≤ 1e-12; FootprintSchur = direct ≤ 1e-10 | PASS | `test_footprint_schur_equals_direct_and_thomson_bound` |
| R1 | Strip, 1/2/4/8 x-slices (8 slices with jagged, off-grid slice edges) | R discrepancy ≤ 2.1e-14; KCL ≤ 7.1e-15; energy ≤ 1.7e-14; vs exact 0.5 ohm ≤ 1.7e-14; strict-series slice values 0.5/n each | PASS (1e-10 target) | evidence reduction[strip…] |
| R2 | Two layers + 10 via cuts, 1/2/3/10 slices (slice edges on via columns at n = 10) | vias owned 10/10; R discrepancy ≤ 2.1e-14; ‖K - dense Schur‖/‖S‖ ≤ 1.3e-16; energy ≤ 3.5e-14 | PASS | reduction[two_layer…] |
| R3 | L-bend with hole, patch spanning the x = 5 slice edge, x 2/4 and y 3 slices | R discrepancy ≤ 5.1e-14; KCL ≤ 5.6e-15 | PASS | reduction[L_hole…] |
| R4 | Floating island in one slice | 25 floating nodes excluded; R equals the no-island layout ≤ 1e-10; injection into island refused | PASS | `test_floating_island_…` |
| R5 | Signed entries (sheared mesh, obtuse triangles) | 160 positive off-diagonals in G; 134 kept in K (4 slices); K = dense Schur ≤ 1e-12 | PASS | `test_signed_entries_…` |
| R6 | RHS reduction, interior source/sink in different slices | reconstructed potentials vs monolithic ≤ 1e-12 relative; field energy = f^T v ≤ 1e-10 | PASS | `test_rhs_reduction_…` |
| R7 | Excitation-dependent slice loss (L-bend, pairs A–B vs A–C, 3 slices) | Σ P_s/I² = R for both (≤ 1e-10); the same slice differs by > 1e-3 ohm between excitations | PASS | `test_route_effective_and_excitation_dependent_slice_loss` |
| R8 | Current return (U-shape, A and B at the open ends, 4 slices) | net current through the last cut 0 (≤ 1e-9·I) while each arm carries I; last slice loss 0.4011 ohm·I² of R = 1.6011 ohm | PASS | `test_current_return_…`, reduction[U_current_return] |
| R9 | Refined independent reference (L-bend with hole, edge electrodes, no analytical value), nested h = 0.25/0.125/0.0625/0.03125 µm | R = 0.474580 / 0.477127 / 0.478230 / 0.478682 ohm, monotone increasing (P1 energy bound); vs h = 0.03125: 0.86 % / 0.32 % / 0.095 % | PARTIAL PASS: h ≤ 0.125 meets 0.5 %; h = 0.25 FAILS (0.86 %). Reentrant corners; no order claimed | refinement |
| D1 | Transforms, stable IDs, manual retained, duplicates, exclusion, minimum separation, ROI records, unsearched area | all rules exercised; every evaluated position is a candidate or a reasoned rejection | PASS | `test_sa011_discovery.py` |
| D2 | ROI restricts positions, not the domain (annulus, ROI = left bar) | R(full annulus) < 0.99 · R(domain cropped to x ≤ 4) | PASS | `test_roi_restricts_…` |
| D3 | Pair classes and profile capability (SG13G2 target, GF180 nominal) | all six classes; conductor layers accepted; 999/0 INVALID; generated candidates on a non-conductor layer rejected | PASS | `test_pair_classes_…`, `test_profile_capability_contract` |
| G0 | Equal-semantics cost comparison, 12 candidates, 66 pairs, L-bend h = 0.125 (1356 nodes), single small run | repeated manual: 66 factorisations, 0.30 s; FootprintSchur: 1 factorisation, 300 RHS (= Σ footprint nodes, not 12), 66 bordered systems (max cond 2.5e3), 0.12 s, ≤ 1.4e-13 vs manual; spatial reduction (4 slices): 4 local + 66 reduced factorisations, 350 retained nodes, nnz(K) 55 408, 0.40 s, ≤ 2.9e-13 vs manual | indicative only, NOT a benchmark | cost |

Conditioning: 2-norm condition of the grounded terminal-component block 2.4e3 (strip) to 2.0e4 (U-shape); all cases
are well conditioned. Bordered-system condition ≤ 2.5e3.

Acceptance-matrix mapping (directive s.9): B PASS (N1–N6); C PASS on constructed fixtures (R1–R8); D PARTIAL PASS
(C1–C3, R9 on constructed fixtures; multilayer via chain and parallel asymmetric cut array in the production network,
per-cut currents and contact-size sensitivity: NOT RUN, CP2); E PARTIAL PASS (D3; unknown-thickness, GF180/imported
real fixtures: NOT RUN); F PARTIAL PASS (stable IDs, records; exhaustive truth set with ties: NOT RUN); G NOT RUN at
scale (G0 indicative only); A, H, I, J, K NOT RUN (outside CP1).

## 5. Findings that shape Checkpoint 2

1. The reusable exact pair-equipotential cost scales with **footprint nodes**, not candidates. The CP1 code caches
   full solution columns (memory N·Σ|F|·8 B); CP2 must store only Z_FF (Σ|F|)²·8 B. Example: N = 1e6, 64 footprints of
   50 nodes: full columns 25.6 GB (refused), Z_FF 82 MB.
2. Slicing does not pay off on small fixtures: the dense interface blocks (nnz(K) 55 408 for 350 retained nodes) and
   per-pair reduced factorisations cost more than one monolithic factorisation with footprint columns. CP2 must
   measure, not assume, and keep the monolithic fallback.
3. The production mesh depends on A/B. Manual equivalence is exact only on a common mesh conforming to all candidate
   footprints; differences against the per-pair production mesh are a discretisation effect and are reported apart.
4. Via-landing contraction groups straddling slice edges must be treated as owned constraints (CP1 covers footprint
   patches spanning slices; landing groups are the same mechanism but not yet exercised on production networks).

## 6. Checkpoint 2 protocol and budgets (preregistration)

Scope: passive linear DC only; no PSP, optimisation, ML or GUI. Fixtures: CP1 constructed fixtures, new derived
fixtures (never overwriting originals; GDS hash before/after), and project-generated layouts: `drain_bus_probes`
(private), NMOS_NG1 passive metal, PS_NG10 Metal3 headers; one NG50 map only if its preflight is within the caps.
No NG200/NG1000 without approval.

**Methods compared at equal semantics (PAIR_EQUIPOTENTIAL, identical candidate footprints, one common mesh):**
M = repeated direct pair solves (`solve_dirichlet`, one factorisation per pair); F = monolithic grounded factorisation
+ footprint Schur; S = spatial reduction (1/2/4/8 slices, x and y) with pair solves on K. Plus the production manual
path (`extract_probe_resistance`, own A/B-dependent mesh) on a subset, reported separately as a mesh-difference check.

**Cost model (estimated before launch, recorded with measured values):** assemblies = 1 per (fixture, mesh level);
M: P factorisations of size N; F: 1 factorisation per component + Σ|F_c| RHS + P bordered systems of size
|F_a| + |F_b| + 1, memory (Σ|F|)²·8 B; S: Σ_s local LU + dense Σ_s |b_s|²·8 B + P reduced solves. Weighted-injection
screening, if run, is labelled and never ranked with PAIR_EQUIPOTENTIAL.

| Cap | Value |
|---|---|
| Exhaustive pilot | 8–16 candidates per fixture (≤ 120 pairs), all three methods |
| Map | ≤ 64 candidates; ≤ 63 pairs from one reference port plus the exhaustive 16-subset; role-restricted |A|·|B| ≤ 256 |
| Footprint nodes Σ|F| | ≤ 5 000 per run (Z_FF ≤ 200 MB) |
| Assemblies | ≤ 1 per fixture and mesh level; ≤ 3 mesh levels (h, h/2, h/4, each ≤ 2·10^6 nodes) |
| Factorisations | F: 1 per component per assembly; M: ≤ 120 per fixture; S: slices + ≤ 120 reduced per configuration |
| RHS solves | ≤ Σ|F| + 2·pairs per assembly |
| Production manual comparison | ≤ 8 pairs per fixture |
| Independent references | ≤ 3 refined monolithic references and ≤ 3 `reference_fvm` cases |
| Memory | ≤ 8 GiB additional RSS; abort before launch if the preflight estimate exceeds 6 GiB |
| Time | ≤ 30 min per fixture run, ≤ 4 h total CP2 compute; long runs in background with resource logs |

**Preregistered CP2 tests and thresholds** (frozen now): P1 F and S equal M on the common mesh, R ≤ 1e-8, KCL and
energy ≤ 1e-6, with absolute floors; P2 slice-count invariance 1/2/4/8 x and y on the same mesh ≤ 1e-8; P3 production
manual vs common-mesh value reported with its mesh difference, no threshold claimed as solver error; P4 refined
reference ≤ 0.5 % for declared cases at fixed finite contact geometry, else UNRESOLVED; P5 reciprocity, nonnegativity,
OPEN/invalid/unsearched counts, near-tie reporting where uncertainty overlaps; P6 via-landing groups across slice edges
owned once, per-cut currents and slice-loss sums; P7 cost table (assemblies, factorisations, RHS, nnz, interface sizes,
time, peak RSS) with no speed-up claim beyond the measured table; P8 unlabelled-layout discovery on SG13G2 and GF180
fixtures with candidate records.

## 7. Changed-file inventory (against a203784)

New: `klayout_power_switch_extractor/explorer/{__init__,contract,nodal,partition,discovery,fixtures}.py`,
`tests/test_sa011_{nodal,partition,discovery}.py`, `tools/sa011/checkpoint1_evidence.py`,
`docs/SA-011/CHECKPOINT1.md`, `docs/SA-011/checkpoint1/evidence.json`. Modified: `docs/SA-011/CHECKPOINT1_PLAN.md`
(reconciled). Unchanged: every production solver, profile, model card, GDS, `IHP-Open-PDK-main/`, `third_party/`.

Test run: 32 targeted SA-011 tests passed (`C:\Python313\python.exe -m pytest tests/test_sa011_*.py -q -p no:cacheprovider`,
KLAYOUT_HOME empty; JUnit `docs/SA-011/checkpoint1/targeted_junit.xml`). No full regression (not authorised in CP1).

## 8. Remaining risks

- Common-mesh vs per-pair production mesh: manual equivalence holds exactly only on the common mesh (§5.3).
- Interface fill-in: dense S_s on long cut lines may make slicing slower than the monolithic path (already seen at
  small scale, §4 G0).
- Footprint node counts dominate the reusable cost; large pads may exceed the Σ|F| cap and need patch-level
  condensation (exact, one bordered row per patch), to be justified in CP2.
- Reentrant corners and contact edges are singular: total R converges (R9) while local fields do not; raw peaks must be
  reported and flagged.
- Discovery containment is exact only for rectilinear footprints and polygons (CP1 fixtures); real layouts need
  region-boolean containment (KLayout `Region`) in CP2.
- Contact interface resistance stays UNKNOWN for SG13G2 contacts; results are metal-only with ideal patches.
- Geometry heuristics (grid, access masks) are not verified pad recognition; label/pad sources are CP2.
