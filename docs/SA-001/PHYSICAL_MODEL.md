# SA-001 — Physical model specification (as implemented at baseline)

Baseline: commit `8ecc551`, tag `v0.4.0.dev6-baseline`. This file describes what
the code *does*, read from the source. It does not propose changes. File
references are to the baseline tree.

## 1. Scope of the model

Two coupled sub-models exist:

| Sub-model | What it solves | Main code |
|---|---|---|
| Passive interconnect (PEX) | Stationary current flow in drawn metal layers joined by via cuts | `klayout_power_switch_extractor/resistance/physical_network.py`, `geometry/mesh.py`, `geometry/conforming.py` |
| Multifinger MOS–PEX | The PEX network above, coupled at finger terminals to official IHP PSP 103 instances, solved together in ngspice | `resistance/multifinger_backend.py`, `multifinger_pilot.py`, `ngspice_backend.py`, `spice_operator.py`, `fem_certificate.py` |

Not modelled: semiconductor transport outside PSP (no diffusion/silicide sheet, no
contact resistance), magnetic/inductive effects, AC/transient, self-heating in the
coupled solve. `resistance/em_analyzer.py` and `resistance/electro_thermal.py`
exist but are *not* part of the validated path (see §8).

## 2. Governing equations

Each metal polygon is a 2D conducting sheet with uniform sheet resistance
R_s [Ω/□]. Thickness is not resolved; the stationary current-continuity problem is

```
∇ · ( (1/R_s) ∇φ ) = 0          in each metal domain Ω_k  (φ in V, x,y in µm)
K = −(1/R_s) ∇φ                   sheet current density [A/µm]
```

R_s is constant per layer, so the equation reduces to Laplace's equation per
domain. Domains on different layers interact only through via cuts (§4).
Temperature does not enter the passive model: R_s is taken at its profile value
(no TCR applied, even when PSP temperature is changed).

## 3. Discretisation

* **Geometry.** Polygons are read with KLayout, merged per layer (holes kept),
  converted to µm (`geometry/physical_layout.py`). Cut layers are *not* merged:
  every cut polygon stays one via. Boolean feature grid 1e-5 µm
  (`geometry/contact_footprints.py: QUANTUM_UM`).
* **Mesh.** Conforming Delaunay triangulation (`geometry/conforming.py`):
  boundary sampled at the target edge length h, interior Cartesian seeds at
  spacing h, plus local seeds at spacing min(h/4, w/4, height/4) inside every
  electrode and via landing footprint. Footprint outlines are recovered as mesh
  edges by bisection (max 32 passes). The mesh is refused if the summed triangle
  area differs from the polygon area (rel. tol. 1e-9) or any contour edge is lost.
  Hard limit: 200 000 candidate points per polygon.
* **Element.** Linear (P1) Lagrange triangles. The stiffness matrix is assembled as
  an edge graph with the cotangent formula (`geometry/mesh.py`, lines 250–262):

```
g_ij = (1 / (2 R_s)) · Σ_{triangles T ∋ (i,j)} cot θ_T^{ij}      [S]
```

  θ is the angle opposite edge (i,j). Negative g_ij (obtuse triangles) are kept,
  not clipped; the assembled operator is still the exact P1 stiffness matrix.

## 4. Via representation

For each cut polygon of a declared bridge (cut, lower layer, upper layer):

* the nodes of the lower-layer mesh inside the cut outline are merged into one
  node (ideal equipotential landing patch); same on the upper layer;
* one lumped conductance 1/R_cut joins the two merged nodes, R_cut [Ω per cut]
  from the technology profile;
* a cut whose outline does not overlap metal on both layers raises an error
  (missing landing), distinct from "mesh too coarse to resolve the landing".

There is no current spreading inside a landing patch, no via-array crowding and
no vertical resistance of the metal itself.

## 5. Terminals and boundary conditions

* **Electrodes** (`Electrode`, `ElectrodeGroup`): user-given polygons on one
  layer. All mesh nodes inside are merged into one node → ideal equipotential
  Dirichlet boundary. Several patches in a group are tied together as an
  *external* ideal connection; this is recorded, not inferred from GDS.
* **Passive solve:** φ = 0 V on S, φ = V (default 1 V) on D; homogeneous Neumann
  (no current) on all other boundaries. Floating islands not reachable from S are
  excluded. S and D in one node → `SHORT`; D unreachable → `OPEN`.
* **Linear solver:** Jacobi-preconditioned conjugate gradient written in pure
  Python on dictionaries (`resistance/solvers.py`), rtol 1e-11, max 8000
  iterations.
* **Outputs:** R = V / I_D. Accepted only if max nodal KCL residual / I_D ≤ 1e-6
  and |Σ g Δφ² − V·I| / (V·I) ≤ 1e-6.

**Effective resistance, not a path.** R is the two-terminal effective resistance
of the whole network. No shortest-path or single-path quantity is computed
anywhere in the baseline.

## 6. MOS–PEX coupling (multifinger)

* **Devices** come from the official IHP LVS deck run in KLayout (commit
  `5e6d592`), with device combination disabled: each finger stays one
  `sg13_lv_nmos` instance with its own W, L, AS, AD, PS, PD.
* **Terminal access.** D/S terminals connect to the union of Metal1 mesh nodes
  over the Contact (6/0) cuts on that finger's diffusion band
  (`terminal_access_policy = ideal_equipotential_contact_union`). Contact and
  diffusion resistance are **zero** by construction (see the PSP boundary audit).
* **Gate and Body** in `Examples/1.gds` have no physical routing; they are driven
  by ideal voltage sources on the LVS nets and labelled as such in each config.
* **Export to SPICE.** Positive g_ij become resistors. Because negative cotangent
  weights cannot be resistors, the operator is exported as a positive resistor
  backbone plus a reciprocal algebraic current correction (B-sources), with a
  constructive passivity certificate (`fem_certificate.py`). No coefficient is
  clipped.
* **Solve.** ngspice-47 with PSP 103 compiled to OSDI (OpenVAF), `.op`,
  reltol 1e-8, abstol 1e-15, vntol 1e-10. Corner `mos_tt`, 27 °C in the archived
  runs.
* **Reported quantities** are secant: R = V_DS,ext / I_D,ext and per finger
  V_DS/I_D. They are not incremental resistance and not a datasheet R_DS(on).

## 7. Units

| Quantity | Unit in code |
|---|---|
| Coordinates, mesh size | µm |
| Sheet resistance | Ω/□ |
| Via / contact resistance | Ω per cut |
| Potential, current, power | V, A, W |
| Sheet current density K | A/µm |
| Volume current density | not computed in the validated path (needs thickness) |

## 8. Parts present but not part of the validated model

| Module | What it claims | Status |
|---|---|---|
| `resistance/em_analyzer.py` | Per-triangle current density and EM risk tiers | Uses profile EM limits that do not match the spec (see PDK table); not covered by reproduction |
| `resistance/electro_thermal.py` | Self-heating with R_s(T) | Thermal parameters not sourced; not covered |
| `resistance/pipeline.py`, `core/physics.py`, `src/peoc_toolkit_*` | Older "educational" R_on estimate | Calibrated to the S542_1 measurement (channel_sheet_rho 4786.15 Ω/□); circular, not predictive |
| `src/peoc_toolkit_resistance.py` | Raster single-sheet solver | Independent older solver; not used by the PEX path |

## 9. Known approximations to carry into acceptance criteria

1. Ideal equipotential electrodes and via landings (no spreading inside them).
2. Contact and diffusion/silicide access resistance omitted.
3. Metal thickness not resolved; R_s constant, no line-width bias (DW) and no TCR.
4. Gate/Body ideal in the archived example.
5. Mesh error estimated only by successive refinement; no a-posteriori estimator.
