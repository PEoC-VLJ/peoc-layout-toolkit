# SA-013 — KLayout integration requirements (preparation only)

Status: requirements for review. No GUI is implemented ("Do not implement the final GUI before the scientific pilot review").
Scope: what a KLayout plug-in front end for the SA-013 multilayer analysis must provide, derived from the pilot as it was run.

## R1 Inputs and identity
- R1.1 Open one GDS top cell; record its SHA-256 before and after any action (original GDS never modified; proposals are written to new files only).
- R1.2 Recognise the power-switch family (`multilayer.proposals.recognise`): straps, buses, Metal3 stripes, envelope. If recognition fails, show the reason and stop (no fallback geometry).
- R1.3 Show the reference consistency gate (`tools/sa013/pilot_gate.py` logic): per-net Metal3 area by two methods, lower-layer XOR, pads, labels, envelope. Any mismatch blocks evaluation.
- R1.4 Settings come from the canonical profile `ihp_sg13g2_spec_rev1p2.json` only; operating point (I, V_GS, V_BS, T, corner) is user input with the SA-013 defaults (30 mA, 1.2 V, 0 V, 27 °C, mos_tt).

## R2 Proposal construction (screening level)
- R2.1 Contract selector: A (fixed resources) / B (limited expansion: B-M1 straps 0.30 µm, B-M2V2 bus +1 µm per net, combined ≤ sum). No other contract is selectable.
- R2.2 Every proposal shows: construction status LEGAL/REJECTED with reasons, resource deltas per net and layer (DBU², cuts), frozen-identity check, and the 1-D model prediction labelled "FROZEN_CURRENT_1D_MODEL (low confidence)".
- R2.3 "LEGAL" must be labelled "construction-level screening — not DRC/LVS". A candidate becomes "verified" only after a pinned DRC/LVS bundle (R5).
- R2.4 Must surface the solver-representability limit found in the pilot: Via1 re-centring that changes the Via1/Cont overlap pattern can fail the production mesher terminal-footprint conformity check (`FOOTPRINT_MISMATCH`). Show it as NOT_REPRESENTABLE, never as a resistance.

## R3 Evaluation
- R3.1 Use only the production path (`Evaluator._solve` → partitioned Newton, matched current, official PSP). No shortest-path or linear rescaling in MOSFET mode.
- R3.2 Each solve runs in a background worker (one at a time) with a timeout, a memory/disk preflight and a cancel button; failed/cancelled attempts are listed, not hidden.
- R3.3 Report R_DS(on), V_DS, terminal currents and the four-terminal energy balance (P_devices + P_metals + P_vias vs P_terminals), KCL and setpoint errors.
- R3.4 Paired comparison view: candidate − reference at identical settings, with the regenerated-layout (A0) and repeat differences shown next to it as the resolution floor. Contract A and B are never shown in one ranking.
- R3.5 Coarse/fine selector (h 0.15 / 0.075 µm) and segmentation convention shown on every number.

## R4 Fields and sensitivities
- R4.1 Per-layer maps (Metal1/2/3 power density, |K|) and per-cut Via1/Via2 currents, from the retained raw records; binned display maps labelled as such; raw peaks reported separately with singular/equipotential flags.
- R4.2 Difference maps candidate − reference.
- R4.3 Sensitivity display: frozen-current indicator (P/I²) per layer/group; the adjoint value only where validated (pilot: Metal1 sheet-resistance scale on O25, "numerically approximated nonlinear adjoint"). No shape-derivative display.

## R5 Verification
- R5.1 Button "Verify (DRC/LVS)" runs the pinned decks (`tools/sa003/drc_lvs.py`) on the exact GDS with the matching CDL and cell; shows device/routing DRC separately from chip-level density; LVS match and extracted device parameters.
- R5.2 Failure excludes the candidate from the verified ranking; the record stays visible.

## R6 EM
- R6.1 EM is a separate objective: status, max utilisation, per-layer and per-cut, failed and unresolved counts, bottleneck locations, at the low-current nonlinear operating point (3.75 mA) and at 30 mA. EM_PASS only within the declared scope.

## R7 Records
- R7.1 Every evaluation writes a versioned JSON record (settings, code and GDS fingerprints, ledger index, Newton history, timings, peak memory) and, on request, the field record with SHA-256.
- R7.2 Export of a review bundle (records + GDS + manifest).

## Non-requirements (explicitly excluded)
Optimisation loops, automatic search, GP/ML, dynamic or capacitance models, TTC, SA-014 features.
