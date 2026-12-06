# SA-009 §8: feasibility of the next candidates (assessment only, nothing implemented)

Ranked by scientific value against effort and risk to the accepted core. Each estimate is based on what this project
already contains (SA-001–SA-009) and on what would have to be added.

| Rank | Candidate | Scientific value | Effort | Risk to the core | Verdict |
|---|---|---|---|---|---|
| 1 | (ii) Generalised passive routing optimisation on user-selected shapes, parameterised | high (directly extends SA-006 to any layout and profile) | medium | low, if built as a new design-space family behind the capability gate | recommended next |
| 2 | (iv) Electrostatic capacitance extraction | high (a new physical quantity) | high | low if separate (a new solver); high if mixed into the DC solver | feasible as a separate milestone |
| 3 | (i) GF180 nonlinear MOSFET coupling | medium-high | high | medium (LVS flow, model runtime, licensing) | only with its own official model and flow |
| 4 | (iii) Multi-layer / thick-metal optimisation with explicit constraints | medium | high | medium (search cost grows with dimensions) | after (ii) |

## (ii) Generalised passive routing optimisation (recommended)

- **Available.** The SA-006 search, provenance, candidate cache and capacity proofs. The passive extractor works for any
  verified or user profile (SA-009 tests C and D).
- **Needed.** A design space that the user defines explicitly:
  - selected shapes on one conductor;
  - bounded width or length parameters per shape, a fixed area or another budget;
  - frozen terminals and vias.

  Also needed: geometric validity checks (minimum width and spacing taken from the profile, or explicitly
  user-supplied), and per-candidate re-extraction with the existing passive path.
- **Distinguish** a parameterised design space (feasible, reproducible, verifiable) from unconstrained shape generation
  (topology changes, DRC-free geometry synthesis), which is not proposed.
- **Validation.** A reference family with a known optimum (e.g. width taper under a fixed area, where the analytical
  1-D optimum exists); comparison with an exhaustive search on a small grid; no EM objective for profiles without EM
  rules.

## (iv) Electrostatic capacitance extraction

- **Inputs that must be specified.**
  - **Dielectric stack:** layer thicknesses and relative permittivities. For GF180 they are published in the
    Interconnect Specification §2.2 (typical/best/worst, ε_r 4 and 7).
  - **Conductor boundaries:** 3-D; the thin-sheet model is insufficient.
  - **Reference conductor:** substrate or ground plane.
  - **Fringing**, and the treatment of the outer boundary (open or truncated domain).
- **Method.** A separate 3-D (or 2.5-D layered) Laplace solver for the potential in the dielectric (FEM or boundary
  element). It must not be inferred from the DC resistance solver: the resistance problem is a 2-D sheet conduction
  problem, the capacitance problem a 3-D field in the insulator.
- **Validation.**
  - Analytical parallel plate with and without fringing corrections.
  - A coaxial or two-wire configuration.
  - The comparison with an independent solver (e.g. a published reference or a separate finite-difference code), mesh
    convergence and energy (charge) balance.
- **Risk.** A new numerical core with its own convergence questions. It must stay a separate capability with its own
  states.

## (i) GF180 nonlinear MOSFET coupling

- **Required.**
  - The GF180 PDK's own official MOSFET model cards for the 3.3 V / 6 V devices (model type and version to be
    established from the PDK at a pinned revision; not checked in SA-009), and their simulator runtime (ngspice).
  - The official GF180 LVS for device recognition and terminal binding.
  - Defined reference planes: where the PSP/BSIM device ends and the extracted metal begins (contacts, diffusion).
- **Never** use SG13G2 PSP parameters for GF180.
- **Licensing.** The GF180 PDK is Apache-2.0. The simulator and model runtime licences must be checked per component
  before redistribution, as done for PSP in the publication audit.
- **Validation.** Single-device circuit tests against the official model cards (I–V reproduction), then
  coupled-network equivalence tests as in SA-003 (B/D tests), with no silicon claim.
- **Effort.** Repeats a large part of SA-003 for a second technology.

## (iii) Multi-layer / thick-metal optimisation

- Extends (ii) to several conductors with interacting vias: a larger design space, a combinatorial via placement, and
  more expensive candidates (the SA-006 NG200 coupled solves took 8–53 min).
- Needs explicit constraints for every layer (area, spacing, via density), all from the profile or from the user.
- Recommended only after (ii) has a validated single-layer family.

## What can be done without compromising the accepted core

Candidates (ii) and (iii) reuse the verified passive path unchanged and add new code behind the capability gate. (iv)
is a separate solver. (i) is a new device binding with its own tests. None of them requires changing the FEM, the
sparse network, the PSP coupling, or the SG13G2 results and evidence.
