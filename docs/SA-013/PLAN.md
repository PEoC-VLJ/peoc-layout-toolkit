# SA-013 plan (proposal for assessor review): multilayer metallisation and via co-design

Status: **PROPOSAL, not started.** Prepared under docs/directives/SA-012_final_scientific_acceptance.md s.8. No SA-013 code,
geometry generation or evaluation has been run. The design space, the per-layer budgets and the computational budget below
need acceptance before any campaign.

## 1. Starting point: what the accepted SA-012 records say
Fine mesh (h = 0.075 µm), 30 mA, official PSP103 (mos_tt, 27 °C, V_GS 1.2 V). Energy-equivalent resistances P / I_D² (Ω);
records: docs/SA-012/pilot/fine.json, docs/SA-012/corrective/fine.json, low.json, docs/SA-012/em_counts.json.

| Design | R_DS(on) | R_ideal | R_excess | devices (P_devices) | Metal3 | Metal2 | Metal1 | vias (P_vias) |
|---|---|---|---|---|---|---|---|---|
| A (O50 uniform) | 3.3438 | 2.6800 | 0.6638 | 2.7220 | 0.3121 | 0.0322 | 0.0085 | 0.2690 |
| B (O50 historical Method C) | 3.2728 | 2.6800 | 0.5928 | 2.7174 | 0.2544 | 0.0278 | 0.0085 | 0.2647 |
| CM_O25_uniform | 3.0801 | 2.5526 | 0.5275 | 2.5874 | 0.2474 | 0.0341 | 0.0237 | 0.1874 |
| CM_O25_taper | 3.0190 | 2.5526 | 0.4664 | 2.5828 | 0.2027 | 0.0285 | 0.0237 | 0.1813 |
| CM_O25V2CAP_uniform | 3.1739 | 2.5526 | 0.6213 | 2.5931 | 0.2788 | 0.0278 | 0.0237 | 0.2506 |
| CM_O25V2CAP_taper | 3.1061 | 2.5526 | 0.5535 | 2.5880 | 0.2269 | 0.0239 | 0.0237 | 0.2437 |

Scoped-EM maximum utilisation by layer (fine mesh):

| Design | 3.75 mA: Metal1 / Metal2 / Metal3 / Via1 / Via2 | 30 mA status (Metal1 / Metal3 max) |
|---|---|---|
| A | 0.240 / 0.200 / 0.256 / 0.078 / 0.107 | EM_FAIL (1.92 / 2.05) |
| B | 0.240 / 0.182 / 0.196 / 0.078 / 0.096 | EM_FAIL (1.92 / 1.56) |
| CM_O25_taper | 0.432 / 0.118 / 0.250 / 0.071 / 0.071 | EM_FAIL (3.46 / 2.00) |
| CM_O25V2CAP_taper | 0.432 / 0.107 / 0.225 / 0.070 / 0.110 | EM_UNKNOWN with 28 FAIL + 5 UNKNOWN required Metal3, 720 FAIL other-layer (3.46 / 1.80) |

Conclusions that shape SA-013:
1. After the device reference (R_ideal), the **largest access losses are Metal3 (0.20–0.31 Ω) and the vias (P_vias,
   0.18–0.27 Ω)**. Metal2 (0.024–0.034 Ω) and Metal1 (0.009–0.024 Ω) are small in loss.
2. **Metal1 is the EM bottleneck** of the O25 organisation (0.43 at 3.75 mA vs 0.24 for O50; 3.46 at 30 mA). It barely
   matters for R but limits current.
3. Halving Via2 (V2CAP) costs about +0.06 Ω in vias at equal Metal3 and turns EM into UNKNOWN: **via allocation and
   landing are first-order**, and they were frozen per organisation in SA-012.
4. Metal3-only shape search is close to exhausted at a fixed device (SA-006, SA-010, SA-012 E/D): the remaining freedom is
   in the lower layers and vias, which SA-012 held fixed and disclosed as unequal.

## 2. Objective and non-objectives
**Objective.** Quantify how far the access resistance R_excess and the scoped-EM limits of a fixed active device can be
reduced by co-designing Metal1 access, Metal2 routing, Via1/Via2 allocation and the Metal3 collector **under explicit
per-layer and per-net resource budgets**, with matched-current nonlinear verification.

**Not objectives.** No change of the active device within a comparison; no Metal4/Metal5/TopVia (they need a new pad and
feed contract; can be proposed later); no ML (SA-010 found no measured need at this scale); no repeat of the Metal3-only
search; no silicon, reliability, efficiency or dynamic claim; no change of PSP cards, contact resistance or the profile.

## 3. Comparisons: fixed device, two organisations
- **Fixed active-device geometry within each comparison**: the official PCell instances, finger organisation, footprint,
  envelope, pads and feed stay byte-identical inside one comparison (checked by a device-layer snapshot: Activ, GatPoly,
  Cont, the PCell Metal1 straps).
- **Two reference studies**, each compared only with itself: **O50** (anchor PS_NG50; A and B are its incumbents) and
  **O25** (SA-012 CM_O25_taper and CM_O25V2CAP_taper as incumbents). O50-vs-O25 statements are only made at matched
  per-layer budgets and are reported with the R_ideal split (the SA-012 lesson: about half of the O25 gain was R_ideal).
- **Incumbents are re-used from accepted records** (identities 73756e23); the SA-013 evaluator fingerprint will differ and
  is reported; any incumbent re-run under the new code is a separate, labelled repeat.

## 4. Design space (deterministic, physically constrained)
Per net (S, D), per unit cell, in DRC-legal discrete steps on the 5 nm grid:

| Variable | Range (proposal) | Constraint source |
|---|---|---|
| Metal1 strap extension / widening beyond the PCell straps (access to Cont) | 0 … +0.3 µm per side, only where Metal1–Metal1 spacing allows | SG13G2 M1.a/b/… (pinned DRC deck) |
| Metal2 bus width per row and bus taper toward the header | 0.6 … 2.0 µm, monotone | M2 width/spacing, row pitch |
| Via1 count per finger-strap landing (rows × columns) | 1 … max legal by enclosure | V1 size/spacing, M1/M2 enclosure (V1.c/c1) |
| Via2 rows under own-net comb stripes | 0 … max legal (SA-012: 300 / 600) | V2 rules, Vn.c / Vn.c1 landing (SA-012 floor) |
| Metal3 collector | uniform or the SA-012 legal taper, re-solved for the new lower layers | SA-012 exact-area method |

Topology-specific **feasibility bounds** are computed before any solve: for each topology, the minimum and maximum
achievable per-layer areas and cut counts within the envelope (pure geometry, exact DBU²), so that a budget is known to be
feasible or reported as NOT_REPRESENTABLE (the SA-012 equal-all-metal case).

## 5. Budgets and fairness contract
- **Per-layer and per-net budgets**, stated before generation: Metal1, Metal2 and Metal3 area per net (exact DBU²), Via1 and
  Via2 cut counts per net, Cont fixed (device). Three budget levels per organisation: (i) **equal to the anchor**
  (strict), (ii) anchor + 10 % on Metal2 and Via1/Via2 only, (iii) the SA-012 O25 resources (to reproduce SA-012 as a
  consistency check).
- Comparisons are only **within one budget level**; every result row carries its measured resource vector and the deltas
  against the budget (no silent reallocation; the SA-012 E1 lesson).

## 6. Objectives and verification
- **Primary:** R_DS(on) at 30 mA matched current (nonlinear, never rescaled), with R_ideal / R_excess and the
  energy-equivalent per-layer split.
- **Scoped EM:** 3.75 mA status and maximum utilisation per layer (Metal1 first), with known violations and unresolved
  checks always reported together; EM_UNKNOWN never ranked.
- **Selection rule (preregistered):** lexicographic: legal (DRC/LVS on exact bytes) → EM_PASS_IN_DECLARED_SCOPE at 3.75 mA
  → R_DS(on) at 30 mA with the paired mesh rule (|ΔF| > |Δmesh(X) − Δmesh(Y)|). A Pareto table (R vs Metal1 EM utilisation)
  is reported, not collapsed.
- **Numerics:** coarse h 0.15 µm for screening, fine h 0.075 µm for finalists; segmentation bracket (contact rows, 2.5 µm,
  1.0 µm) for the final pair only, reported as a bracket, not a bound.

## 7. Search procedure (deterministic)
1. Feasibility bounds per topology and budget level (geometry only).
2. Coordinate-wise analytic initialisation: Via1/Via2 allocation by the current-weighted separable model of SA-012
   (finger-current statistics from the incumbent fields), Metal2 taper by the KKT header model, Metal3 by the SA-012 taper.
3. A bounded **deterministic local search** (fixed neighbour order, one variable class at a time, fixed seed-free tie
   breaking) on the coarse mesh, accepting only DRC-legal, budget-feasible moves.
4. Finalists (≤ 3 per organisation and budget level) to fine mesh, EM at 3.75 mA, DRC/LVS bundles.

## 8. Computational budget (proposal; based on measured SA-012 costs)
Measured SA-012 per operating point (one worker, this machine): coarse 30 mA 88–97 s; fine 30 mA 210–242 s; fine 3.75 mA
146–189 s; segmentation (coarse) 56–63 s; DRC/LVS bundle 18–28 s; peak RSS 0.23 GB.

| Category | Cap (operating points) | Estimated wall time |
|---|---|---|
| Feasibility bounds (geometry) | no solve | < 0.5 h |
| Coarse screening, 2 organisations × 2 budget levels (strict, +10 %) | 4 × 15 = 60 | 1.6 h |
| Fine 30 mA finalists + incumbent repeats | 4 × 3 + 4 = 16 | 1.1 h |
| Fine 3.75 mA EM | 16 | 0.8 h |
| Segmentation bracket (final pair per organisation) | 2 × 2 = 4 | 0.1 h |
| Budget level (iii) consistency check (SA-012 reproduction) | 2 | 0.1 h |
| **Total** | **98** | **about 4.2 h** (cap 6 h wall, 30 min per point) |
| DRC/LVS bundles | 24 | 0.2 h |

Ledger: a new SA-013 ledger (separate from both SA-012 ledgers), charged before each point, closed at the caps; memory
reserve 2 GB and disk reserve 3 GB as in SA-012; iteration counts reported where exposed, otherwise NOT_RECORDED.

## 9. Work packages and gates
| WP | Content | Gate |
|---|---|---|
| WP1 | Contract: per-layer/per-net budgets, device-layer snapshot, feasibility bounds; analytic tests | **Assessor acceptance of design space and budget (this plan)** |
| WP2 | Multilayer generator (Metal1 access, Metal2 taper, Via1/Via2 allocation, Metal3) with exact-area and DRC/LVS on exact bytes; byte-reproduction of the SA-012 CM designs at budget level (iii) | checkpoint report, no electrical evaluation |
| WP3 | Coarse screening and deterministic search (ledger-charged) | checkpoint report |
| WP4 | Fine verification, EM, segmentation bracket, ablation per variable class | review gate |
| WP5 | Co-design tab extension: per-layer budget table and resource deltas (operational mode); no new device family | with WP4 |

## 10. Acceptance tests (A–J style, proposal)
A analytic models (separable header, via allocation) against closed-form cases; B device-layer identity (byte-identical
device layers within a comparison); C generator determinism and DRC/LVS on exact bytes; D budget fairness (exact
per-layer, per-net, reported deltas zero at level (i)); E electrical reuse identities and matched-current setpoint; F
ablation per variable class (Metal1 / Metal2 / Via1 / Via2 / Metal3) vs incumbents; G numerical robustness (paired mesh
rule, segmentation bracket, EM UNKNOWN preserved); H performance within the ledger; I GUI (operational mode, stubbed and
one ledger-charged electrical point); J full regression clean, PSP runtime AVAILABLE.

## 11. Risks and known limits
- Metal1 changes interact with the PCell straps; only additions outside the PCell cell are proposed (PCell code untouched).
- Equal-all-metal may be NOT_REPRESENTABLE for some topologies; reported, never forced.
- Contact resistance stays NOT_MODELLED; via resistance per cut from the profile only (non-standard cuts unsupported).
- Segmentation convergence is not demonstrated (SA-012); results stay bracketed.
- One machine, one corner and temperature.

## 12. Decisions requested from the assessor
1. Accept the design space of s.4 (or restrict it, e.g. no Metal1 additions).
2. Accept the budget levels of s.5 (in particular whether level (ii) +10 % is wanted).
3. Accept the computational budget and ledger caps of s.8 (98 operating points, 24 bundles, 6 h).
4. Confirm that Metal4/Metal5/TopVia stay out of scope for SA-013.
