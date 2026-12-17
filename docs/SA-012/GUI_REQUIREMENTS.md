# SA-012 GUI integration requirements (WP5, not implemented)

Decision s.11: prepare the requirements only. Nothing here is implemented, and the passive SA-011 Resistance Explorer is unchanged.

## R1 Inputs

- **Device organisation selector.** It lists only organisations that pass the legality audit for the active envelope (`tools/sa012/generate.py` rules):
  - finger width ≤ 10 µm, ng ≤ 100;
  - L = 0.13 µm (fixed);
  - single row, fixed pads and feed;
  - ≥ 1 µm between unit cells.
- Excluded organisations are shown greyed out, with the reason (e.g. "does not fit WA = 31 µm"). They are never hidden silently.
- **Operating point.** I_D (matched current), V_GS, V_BS, temperature and corner are shown read-only from the preregistered set. The EM low current is shown as a separate operating point.

## R2 Contract display

- **Per-net and per-layer resources.** Show the per-net Metal3 area and the per-layer Metal1/Metal2/Via1/Via2/Cont totals next to the anchor.
- **Resource labels.** Mark each difference as intrinsic (PCell/diffusion sharing) or discretionary (recipe), and flag the comparison basis: equal-Metal3, resource-matched (V2CAP) or NOT_REPRESENTABLE (strict equal-all-metal).
- **Envelope check.** Show the envelope overlay and the reference planes (pads and markers) as frozen.

## R3 Results

- **Matched-current results**, each with its numerical status:
  - R_DS(on), R_ideal and R_excess (with the definition);
  - R_energy_total, including the signed P_G and P_B;
  - the per-layer, via and device power split;
  - finger-current spread;
  - setpoint, KCL and power balance.
- **Coarse/fine results** are shown as a pair, with the paired mesh-sensitivity indicator. A difference is labelled IMPROVES / WORSE / NOT_RESOLVED, never just as a number.
- **Rankings.** The resistance-only and EM-aware rankings are in separate tabs.
  - EM status shows EM_FAIL / UNKNOWN / NOT_MODELLED / UNSUPPORTED verbatim, with the capacity-proof status per topology.
  - Raw peaks carry singularity flags.
- **Area metrics.** Footprint, channel area and R_ON·footprint; the footprint is the common envelope.

## R4 Provenance and guards

- **Provenance.** Each result is tied to its geometry hash, its settings and its ledger event. Cache hits are marked as such.
- **No optimisation trigger from the GUI.** The search stays a scripted, budgeted campaign (ledger caps). The GUI can only display archived campaigns.
- **Guards.**
  - Original GDS files are read-only (hash before/after).
  - No silicon, reliability, efficiency or dynamic claims in any label or tooltip.
  - MOSFET results are never rescaled linearly between currents.

## R5 Tests needed when implemented

- Organisation selector legality: excluded organisations cannot be run.
- Labelling of a paired NOT_RESOLVED difference.
- EM status passthrough (no PASS from UNKNOWN).
- Offscreen render tests, without desktop capture.
