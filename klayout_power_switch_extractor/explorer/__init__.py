"""SA-011 Resistance Explorer: Checkpoint 1 reference implementation (passive linear DC only).

Small, explicit reference code for the port/contact contract, effective-resistance queries on a fixed passive
operator, exact spatial reduction with reconstruction, and candidate discovery semantics on constructed fixtures.
It does not change the production solvers (resistance/*); it reuses them read-only. No GUI integration, no MOS
coupling, no optimisation (SA-011 decision of 2026-12-07, s.8).

Modules
    contract    quantities, port semantics, candidate schema, pair classification, result records
    nodal       effective resistance (grounded factorisations), port response Z, weighted injection,
                pair-specific equipotential electrodes (direct and exact reusable footprint Schur)
    partition   common conforming P1 mesh, element/via ownership, exact local condensation with RHS reduction,
                global assembly, reconstruction, slice loss contributions
    discovery   finite-footprint candidate generation on constructed fixtures, transforms, ROI/exclusion,
                stable identities, pair classification
"""
