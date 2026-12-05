# SA-020 — Integrated intelligent chip-design workbench (long-term vision)

**Hypothetical research roadmap, not an authorised implementation directive or promised release.** Milestone numbers SA-011 through SA-019 are illustrative; order and scope depend on evidence, licences, resources and academic supervision. SA-010 is the only next proposed optimisation milestone. An LLM is not needed for it.

| Possible milestone | Research capability | Dependency / acceptance gate |
|---|---|---|
| SA-011 | User-defined passive geometry optimisation: selected regions, explicit variables, legal constraints, area budget | Verified arbitrary-layout reference cases and source safety |
| SA-012 | GF180 nonlinear MOSFET extraction using its own official models and recognition | Model/runtime provenance, reference planes, circuit and silicon comparison where available |
| SA-013 | Technology-specific EM and native 2.5D extension | Published applicable rules and vertical geometry; unknown coverage explicit |
| SA-014 | Multilayer, thick-metal and via placement optimisation | Connectivity, DRC/LVS, fair resource budgets, independent finalist verification |
| SA-015 | Robust multi-bias and multi-corner optimisation, Pareto fronts | Predeclared conditions, calibrated uncertainty, feasible candidates |
| SA-016 | Capacitance and RC extraction | Dielectric stack, electrostatic solver, analytical and independent numerical references |
| SA-017 | Electrothermal and transient operating-point studies | Thermal boundaries, temperature models, dynamic validation; no DC-to-transient inference |
| SA-018 | Measured test structures and external reference comparisons | Same geometry/reference planes, Kelvin/de-embedding, measurement uncertainty and rights |
| SA-019 | Scaling and release engineering: profiling, optional GPU acceleration and learned graph representations if justified | Measured accuracy, speed, memory, reproducibility, independent baselines |
| SA-020 | Optional local language-model design assistant integrating the verified capabilities | Evidence-grounded tool use, safety, usability, no unsupported claims |

## SA-020 conceptual architecture

An optional offline local LLM would sit above the verified extraction, field and optimisation tools, not inside the numerical solver. It could explain diagnostics, propose experiments, help configure jobs, compare solved candidates and cite relevant technical documentation. A retrieval layer would use licensed PDK documentation, the manual and structured result records; data access would be explicit and local. The LLM would receive bounded, schema-validated summaries and identify their source layout, technology digest, excitation and result status. Numerical calculations and final feasibility decisions remain with the deterministic tools. Surrogates nominate candidates; electrical solvers and verification decide. Unknown data stay unknown. No cloud API, hidden network transfer, unauthorised shell execution, arbitrary code execution, or unreviewed changes to a source layout. Require explicit human approval for geometry changes, expensive jobs and export/publication. Preserve audit logs, cancellation, worker isolation and a normal non-AI workflow. Benchmark model size/latency/VRAM before selection (the current 8 GB GPU is a constraint, not a guarantee of suitability). Do not ship an LLM until it demonstrates helpful and correct behaviour on blinded engineering tasks and safely refuses unsupported inferences. The future workbench could integrate passive/nonlinear resistance, fields, EM, RC, electrothermal studies, geometry optimisation and measured comparisons, only as each capability is independently verified. None of these future capabilities are present merely because they appear in this roadmap.
