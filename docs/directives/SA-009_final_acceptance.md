# SA-009 / SA-009-C1 — Final Scientific Assessment

**Date:** 2026-12-03  
**Reviewed branch and commit:** `sa009-corrections`, `6959fc6376f6eaf4c96e451f914bf19609c022b3`  
**Decision:** Accepted as the scientific development baseline. SA-010 is authorised to begin at its first checkpoint. Release acceptance is separate and remains conditional. This is an internal project assessment, not an external certification.

## Evidence independently inspected

- Complete Git bundle cloned and verified; 14 tags retained. C1 archive manifest: 29/29 payload hashes and lengths match. Original SA-009 evidence/session directories unchanged. Production diff against the SE regression revision `8b683ee` is empty ignoring CR at end of line.
- Archived full regression JUnit: 639 reported cases, zero errors, failures or skips, 1443.301 s. SE reports 631 passed and 8 subtests, PSP runtime available. Recorded 10-step KLayout session passes; not mouse-driven. Native KLayout, full Windows regression and PSP were not independently rerun.
- Independently executed `python -m pytest -q tests/test_sa009_profile_validation.py tests/test_sa009_gf180_profile.py tests/test_sa009_c1_reporting.py`: 43 passed. Inspected canonical layer identity, profile validation/frozen bytes, capability and refusal paths, fresh export validity checks, settings code and recorded GUI evidence.
- Independently reran `tools/sa009/fvm_reference.py` for asymmetric three-cut geometry at d = 0.065, 0.0325, 0.01625, 0.008125 um, using Metal5 0.09 ohm/sq, MetalTop 0.04 ohm/sq, Via5 4.5 ohm. R = 2.2656778762135494, 2.2639154308020144, 2.2632068298071175, 2.2629251487815965 ohm. Max absolute discrepancy from archived FVM levels 1.61e-11 ohm. Richardson extrapolation 2.2627392961491823 ohm. Finest FVM cut currents at 1 mA: 0.37927751027130063, 0.31072946087274217, 0.30999302864383016 mA. Archived finest FEM values: 0.3792397562034487, 0.31075000468582057, 0.3100102390515448 mA. Max absolute cut discrepancy about 37.75 nA; spread about 22.33% relative to smallest FEM current. Accept within stated numerical model, not silicon validation or certified enclosure.

## Disposition

C1.1, C1.2 and C1.5 accepted. C1.3 accepted within tested lifecycle scope. C1.4 reporting and ordinary configuration round trip accepted, with residual release conditions below. GF180 scope remains passive R/K/J only (where thickness is known); EM, 2.5D, MOSFET and optimisation unavailable. No minimum resistance set, reference temperature unknown. User profiles remain unverified. No full-chip sign-off, silicon accuracy or global optimum claim.

## Residual release conditions (not a new scientific milestone)

Before rc6 release, apply a small bounded configuration hardening patch, without solver changes:

1. `ui/probe_tool.py:_config_problems.num`: very large JSON integers can raise OverflowError on `float(v)` before a refusal. Independently reproduced by executing the exact nested helper with `mesh_um=10**400` and a stand-in widget. Reject non-finite/out-of-range/overflow values; add a regression.
2. `_config_problems` currently calls `registry.import_file` and `_refill_tech` when the requested profile is not already registered, before the remainder of settings is validated. Inspection shows this is not fully transactional. Stage any import without side effects until validation succeeds, or require explicit import first. Test registry and control state on refusal.
3. Validate nested source metadata types before applying controls: e.g. non-string `source.path` could reach `Path(...)` in the mismatch warning after applying settings. Add malformed-source regression. These last two findings are source inspection, not reproduced in native KLayout. Check export freshness again after modal file selection as a precaution against reentrancy; retain explicit archived Compare scope. No broad refactor.

Run targeted tests and short real KLayout session for these cases, then manual user acceptance on a copy of the layouts. Retain all historical tags; do not relabel rc5. A complete regression on final rc6 production revision is required before public release; do not run it solely to start SA-010. Public redistribution rights and privacy checks remain separate. Do not publish a release or move a tag prematurely.

## Authorisation for SA-010

Proceed from `6959fc6` on a separate `sa010-physics-ml-optimisation` branch under `docs/directives/SA-010.md`. Record this assessment. The first checkpoint (architecture audit, analytical reference, historical data inventory, candidate representation, constraints, fair benchmark preregistration and compute budget) is authorised now. No need to wait for rc6 publication or manual GUI acceptance to begin this checkpoint. Complete the small release hardening on a separate branch or bounded commit before shared release integration; preserve the reviewed baseline. Do not launch the long pilot before checkpoint review. No LLM, mandatory CUDA, cloud inference or SA-020 implementation. Keep the existing deterministic method and best admissible manual incumbent; ML must demonstrate benefit beyond numerical uncertainty or measured computational cost. Do not push without separate authorisation/rights clearance.
