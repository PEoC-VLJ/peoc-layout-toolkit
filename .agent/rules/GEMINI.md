# Workspace Rules: `klayout-power-switch-extractor`

- **Planning & Safety First:** Always inspect context and plan changes before modifying code; never execute destructive shell commands or file removals without explicit approval (see [GEMINI.md](file:///GEMINI.md#section-3-strict-coding--safety-rules)).
- **Modular KLayout Architecture:** Maintain strict separation between UI hooks, `pya` geometry parsers, PDK profile loaders, and the $R_{ON}$ resistance calculation engine.
- **Dynamic Parameters Only:** Never hardcode extraction constants, sheet resistances, or physical layer parameters—always load them dynamically from PDK profile configurations.
- **Continuous Test Verification:** Run `pytest Testing/` after every modification to guarantee algorithmic stability and prevent regressions against reference benchmarks.
- **Subagent Routing Protocol:** Delegate strategic geometry/$R_{ON}$ algorithm design to `@architect` (`pro`), implementation and testing to `@executor` (`flash`), and verification and code audits to `@reviewer` (`pro`).
