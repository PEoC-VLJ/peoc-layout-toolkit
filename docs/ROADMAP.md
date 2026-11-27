# Development status — 0.4.0.dev1

Completed in this consolidation:

- [x] Verified pre-change snapshot, source inventory and non-destructive merge record.
- [x] Canonical root sources; eliminate historical builder/installer/import dependencies.
- [x] Consistent release version, dependencies, joint test collection and documentation.
- [x] Geometry tuple fix, explicit electrodes, no silent synthetic geometry substitution.
- [x] Conforming Delaunay segment recovery, hole/domain checks and unit correctness.
- [x] Analytic resistance, nonuniform mesh convergence, KCL/energy, open/short tests.
- [x] Real-geometry passive multilayer API with explicit cut/material definitions.
- [x] Classification/provenance and reserved compact-model interface.
- [x] Reproducible hashed releases, exact ownership manifests, backup/rollback tests.
- [x] Preserve historical releases, GDS, MDM measurements and user profile safety.

Pending engineering / native integration:

- [x] Acquire, inventory and selectively integrate the actual v0.3.3 archive.
- [x] Multi-polygon D/S previews, per-patch metal probes and captured-port passive solve.
- [x] Cache-aware release validation with strict declared SHA checks and injection rejection.
- [ ] Run native KLayout 0.30.12 Windows/Qt acceptance checklist.
- [x] Bridge captured electrode groups to the existing real-layout passive network API.
- [ ] Validate this workflow with native Qt/embedded runtime and independently reviewed PDK cells.
- [ ] Refine local contact patches and cut landing discretization with convergence criteria.
- [ ] Validate Salt/wheel activation and decide an authoritative open-source license.

Pending scientific validation / models:

- [ ] Verify PDK sheet/cut parameters and corner/temperature dependence independently.
- [ ] Integrate PSP/BSIM with explicit D/S/G/B terminals and nonlinear KCL coupling.
- [ ] Contact/semiconductor recognition without treating MOS channels as metallic shorts.
- [ ] De-embedding, held-out measurement validation and error budgets.
- [ ] Coupled electrothermal system with verified thermal boundaries and material stack.
- [ ] PDK EM limits per layer/cut, process corners and optimized-bus comparisons.

Prior checked-off milestones are preserved in `docs/history/ROADMAP_preconsolidation.md`.
They are historical development claims, not current scientific acceptance criteria.

## dev2 remaining scientific milestones

- Obtain a separately identified three-added-Source-via GDS and explicit D/S mapping; the supplied Examples/1.gds retains its original hash.
- Recover internal landing constraint edges or add a posteriori error estimation for difficult thin/oblique contacts; continue convergence assessment.
- Implement reviewed PDK LVS G/S/D/B recognition, official PSP/OSDI backend and self-consistent MOS–metal coupling. Validate held-out measured devices/biases before terminal MOS R_ON claims.
- Complete physical Shift-key and interactive ruler-placement walkthrough on Windows; native scripted selection is a separate check.
# Dev3 status (2026-10-29)

Native Windows viewer/editor flow passed; conforming local-contact meshes and independent distributed-resistance benchmarks implemented. Official IHP single-NMOS LVS/PEX binding and PSP deck preparation executed. Verified ngspice/OSDI execution, independent SPICE baseline, calibrated contact partition, multifinger coupling and electrothermal validation remain pending. See docs/DEV3_VALIDATION.md and docs/MOS_PEX_ARCHITECTURE.md.

# Dev4 status (2026-10-29)

Official PSP compilation, reference DC bench, bias sweeps and actual single-NMOS GDS/PEX coupled DC execution verified. Independent process replay and MOS-only circuit comparison use the same PSP model, not an independent physical model. Native GUI Gate bias now reaches PSP. Signed FEM export has a checked passive multiport representation. Ten original fingers remain individually identified; simultaneous multifinger binding/solving, calibrated semiconductor-contact partition, independent silicon/model validation and electrothermal closure remain future work. See docs/MODEL_VERIFICATION.md.

# Dev5 status (2026-10-30)

Ten-instance PSP/PEX binding and constructed conduction experiment executed; original external Source remains OPEN. Individual currents, local voltages, via/triangle energy and native table/map are implemented. Explicit ideal G/B/contact access, DRC violations and uncalibrated contact/material parameters remain physical limitations. Pad-position results are not a robust optimization claim. Authentic three-via data, physical Gate/Body routing, distributed semiconductor access and silicon validation remain pending. See docs/DEV5_MULTIFINGER.md.

