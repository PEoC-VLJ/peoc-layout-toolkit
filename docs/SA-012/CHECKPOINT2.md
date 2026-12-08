# SA-012 Checkpoint 2: generator, geometry and preflight (WP2)

Date: 2026-12-07. **WP2 gate: PASS** (section 6). Commit 98d279a.

## 1. Generator

`tools/sa012/generate.py` drives `tools/sa012/klayout_make_org.py`:
- the SA-005 PS_NG recipe;
- official `nmos` PCells;
- parameters `w_unit`, `ng`, `wa` and `v2rows`;
- unit cells spread evenly over WA with a fit check.

**Determinism**
- PS_NG50 and PS_NG10 regenerate byte-identically to the historical files (3 runs each).
- The historical file is still used as the anchor/incumbent. It is never regenerated for evaluation.

**Outputs** (`Examples/sa012/`: GDS, CDL and `generation.json` with hashes)
- SA12_NG50_O25x10;
- SA12_NG50_O25x10_V2CAP (Via2 rows capped: 150/150);
- SA12_NG10_O5x10, used for smoke only;
- O100x2.5 and O125x2 are recorded as EXCLUDED (they do not fit WA = 31 µm).

**Defect found and fixed before acceptance.** The gate Metal2 riser did not cover the gate Via1 when the finger was taller than about 1 µm above the strap, so the gate was floating.
- This affected all three new cells. LVS mismatch found it in the first bundle round.
- Fix: `min/max` riser extent.
- The NG50/NG10 bytes are unchanged, so the historical layouts were never affected.
- The prechecks now also verify that every gate stripe reaches G.
- Cost: 3 of the 10 initial DRC/LVS bundles were spent on the defective geometry.

## 2. Prechecks (`docs/SA-012/checkpoint2/prechecks.json`)

All pass for all three generated cells.

**Geometry checks**
- `geometry.recognise()` (the SA-006/SA-010 contract);
- markers, labels, Metal3 pads and Metal2 G/B pads identical;
- Metal3 headers and comb x-geometry identical;
- bbox inside the envelope;
- W_tot = 250 µm (NG50 family) and L = 0.13 µm;
- total Metal3 equal.

**Connectivity** (KLayout `LayoutToNetlist`)
- four distinct pad nets;
- every S/D diffusion reaches S or D;
- every gate stripe reaches G.

| Cell | Gates | Via1 | Via2 | Cont | Metal2 µm² | Metal3 S/D µm² |
|---|---|---|---|---|---|---|
| PS_NG50 (anchor) | 50 × 5 µm | 277 | 300 | 1017 | 349.12 | 328.30 / 328.30 |
| O25x10 | 25 × 10 µm | 362 | 600 | 1082 | 505.44 | 362.55 / 294.05 |
| O25x10_V2CAP | 25 × 10 µm | 362 | 300 | 1082 | 505.44 | 362.55 / 294.05 |

## 3. DRC/LVS (`docs/SA-012/checkpoint2/drc_lvs_*.json`, `tools/sa012/verify_bundles.py`)

**Decks used**
- vendored IHP decks: main sha256 22a570bf…, density ef143b29…, antenna e3e925d9…;
- rule values `sg13g2_tech_mod.json` 229029e2…;
- KLayout binary hash recorded.

| Cell | DRC main / antenna | LVS | Extracted device |
|---|---|---|---|
| O25x10 | 0 / 0 violations | match | 1 × sg13_lv_nmos W 250u L 0.13u AS/AD 55p PS/PD 311u |
| O25x10_V2CAP | 0 / 0 | match | same |
| NG10_O5x10 | 0 / 0 | match | W 50u, AS/AD 11p, PS/PD 62.2u |

- Density/fill rules (chip level) fail for any isolated test cell. They are listed and excluded from the device/routing verdict. Nothing here is fabrication-ready.
- Bundles used: 6 of 10 initial (3 defective + 3 accepted).

## 4. EM capacity proofs (`docs/SA-012/pilot/capacity.json`)

These are recomputed per topology; the historical proof is not transferred.

| Organisation | 30 mA | 3.75 mA |
|---|---|---|
| O50 | INFEASIBLE_PROVEN (reproduces SA-010) | NOT_DECIDED_BY_BOUND |
| O25, O25V2CAP | UNSUPPORTED | UNSUPPORTED |

For O25 the precondition T3 fails: Via2 lies under the drain header band, so the proof's cut construction does not apply. EM feasibility of O25 stays UNKNOWN unless the FEM screen decides it.

## 5. NG10 smoke / preflight (`docs/SA-012/pilot/smoke.json`; 2 of 3 smoke attempts)

Settings: 6 mA, h 0.15 µm.

| Cell | R_DS(on) Ω | R_ideal Ω | Setpoint error | KCL | Segments | Wall / peak RSS |
|---|---|---|---|---|---|---|
| PS_NG10 | 15.3773 | 13.3999 | 2.2e-11 | ~1e-7 | 140 | 38.5 s / 0.13 GB |
| NG10_O5x10 | 14.4075 | 12.7630 | ≤ 2e-11 | ~1e-7 | 145 | 41.6 s / 0.14 GB |

- Both are converged with four-terminal conservation.
- EM_FAIL on Metal1 in both (utilisation 1.91 / 3.45).
- The smoke results are not part of any ranking. They only show that the matched-current chain runs on the new geometry.

## 6. WP2 gate

| Item | Result | Evidence |
|---|---|---|
| Deterministic geometry | PASS | byte-identical NG50/NG10 reproduction; `generation.json` hashes |
| Electrical size and terminals verified | PASS | prechecks (W_tot, L, gates→G, S/D reach) + LVS match |
| Envelope and resources within the contract | PASS (per-net Metal3 ±34.25 µm² disclosed) | prechecks |
| Initial DRC/LVS accepted | PASS | drc_lvs_*.json |
| Incumbent preserved | PASS | historical hashes unchanged before and after |
| Preflight | PASS | smoke.json |

Proceeding to the bounded NG50 pilot without another approval request (decision s.2).
