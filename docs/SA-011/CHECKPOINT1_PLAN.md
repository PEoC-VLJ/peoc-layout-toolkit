# SA-011 Resistance Explorer: Checkpoint 1 plan, reconciled

Status: **RECONCILED 2026-12-07** against the original directive `docs/directives/SA-011.md`
(SHA-256 a67af7c9f2a477920a60e743195787ab814e16fb48523d7844865fa9f604c862, committed unchanged) and the assessor decision
`docs/directives/SA-011_checkpoint1_and_rc6_closeout_acceptance.md`. Where this plan and the directive differ, the
directive wins; every change is listed in §0. Results are in `CHECKPOINT1.md`.

- **Baseline:** `develop` at `a203784e6b3a8e1062ef74bbc0a18adb18a9c4a5` (SA-009-C1, accepted SA-010 as experimental,
  rc6 hardening `v0.5.0rc6`, the committed directive and decision).
- **Branch:** `sa011-resistance-explorer`, local only. No push and no merge into `develop` without separate authorisation.

## 0. Reconciliation: what changed against the draft plan (a213f2d)

| Draft plan | Reconciled | Source |
|---|---|---|
| "Directive not found" | Directive recovered and committed byte-unchanged | decision s.2 |
| R_ij = 1/(e^T G_red e) | R_ij = b^T v with G v = b, b = e_i - e_j, i.e. b^T G^+ b, by grounded sparse factorisations per connected component; R_ab = Z_aa + Z_bb - Z_ab - Z_ba for a fixed port response; OPEN for disconnected pairs | directive s.2.2; decision s.3 |
| One "terminal" class, all candidate footprints contracted | Three port semantics kept apart: FIXED_MULTIPORT, WEIGHTED_INJECTION (screening only), PAIR_EQUIPOTENTIAL (manual-probe semantics). Unused candidates are never shorted. Counterexamples required | directive s.2.2; decision s.4 |
| Contact resistance as part of the terminal | Footprint (ideal equipotential patch) separated from interface resistance (UNKNOWN unless sourced) | decision s.4 |
| Partition per layer and tile; formula S = K_II - K_IB K_BB^-1 K_BI (blocks swapped) | Slices in x or y on one common conforming discretisation; elements and vias owned exactly once; S_s = G_bb - G_bi G_ii^-1 G_ib with RHS reduction; floating parts excluded, not grounded; signed entries kept | directive s.2.1, s.4; decision s.5 |
| Global KCL target 1e-12 | Same-mesh R <= 1e-8; KCL and energy <= 1e-6; refined independent reference <= 0.5 %; 1e-10 only for well-conditioned analytical cases; residuals, conditioning and absolute floors reported | directive s.9 C/D; decision s.7 |
| FVM "O(h) bound"; tapered trapezoid and annulus as "exact" | No convergence order claimed. Exact analytical references only where the boundary conditions support them (uniform strip, P1-exact patch case, nodal networks); otherwise nested refinement | decision s.7 |
| NG10/50/200 scalability in Checkpoint 1 | Moved to Checkpoint 2, with explicit preregistered caps (CHECKPOINT1.md §6) | decision s.8 |
| Discovery from markers, labels, pads, via landings; precision/recall on project layouts | CP1: candidate schema plus deterministic rules on constructed fixtures (grid sampling, transforms, ROI, layer filter, exclusion, minimum separation, stable IDs, manual candidates retained, rejected/unsearched records). Label and pad sources and real layouts move to CP2 | directive s.3; decision s.6 |
| Real layouts (drain_bus_probes, NG1, NG10) for FEM agreement | CP2. CP1 uses constructed fixtures only | decision s.8 |
| New modules under `resistance/` and `geometry/` | Reference code in a separate package `klayout_power_switch_extractor/explorer/`; production solver modules untouched and reused read-only | decision s.8 |
| Experiment classes (a) pair, (b) tied taps, (c) N-port | Kept as port semantics (above); tied taps are a FIXED_MULTIPORT/PAIR_EQUIPOTENTIAL footprint choice and are not compared with single-pair results | directive s.2.2 |
| Quantity enum PASSIVE_LINEAR / MOS_OPERATING_POINT | Four quantities: PASSIVE_EFFECTIVE, ROUTE_RESISTANCE, SLICE_LOSS_CONTRIBUTION, MOS_STATIC_RON | directive s.2 |

## 1. Checkpoint 1 work packages

| WP | Content | Output |
|---|---|---|
| CP1-1 | Source audit: where A/B enter before meshing, electrode contraction, connectivity, reuse points | CHECKPOINT1.md §1 |
| CP1-2 | Port, contact and candidate contract; pair classes INVALID, INACCESSIBLE, OVERLAPPING, ELECTRICALLY_EQUIVALENT, DISCONNECTED, VALID_DISTINCT | `explorer/contract.py`, CHECKPOINT1.md §3 |
| CP1-3 | Analytical nodal cases: series 6 ohm, 2 ohm parallel 4 ohm = 4/3 ohm, bridge, OPEN, floating, trivial; Z formula = grounded = (test-only) pseudoinverse | `explorer/nodal.py`, `tests/test_sa011_nodal.py` |
| CP1-4 | Finite-contact and connectivity counterexamples: unused candidate shorted vs free (nodal 1.5 vs 4/3 ohm; P1 strip 0.5 vs 0.4 ohm), weighted vs equipotential (Thomson bound), reusable footprint Schur = direct manual solve | same |
| CP1-5 | Exact spatial reduction and reconstruction: ownership, interfaces, local condensation, RHS reduction, floating parts, cross-interface vias, patches spanning slices, signed entries, route vs effective vs excitation-dependent slice loss, current-return case | `explorer/partition.py`, `tests/test_sa011_partition.py` |
| CP1-6 | Discovery on constructed fixtures: transforms, grid sampling, ROI vs crop, exclusions, separation, stable IDs, profile capability (SG13G2, GF180) | `explorer/discovery.py`, `tests/test_sa011_discovery.py` |
| CP1-7 | Evidence (residuals, conditioning, refinement, small equal-semantics cost comparison) and CP2 preregistration | `tools/sa011/checkpoint1_evidence.py`, `docs/SA-011/checkpoint1/evidence.json`, CHECKPOINT1.md §5, §6 |

Not in Checkpoint 1: PSP solves, optimisation, ML, device-wide campaigns, GUI integration, changes to production
solvers, profiles or model cards. Targeted tests only; no full regression and no tag.
