# Website content update: SA-013 (draft for the separate website repository)

Status: **prepared, not published**. The findings were scientifically accepted on 2026-12-17 (`docs/directives/SA-013_final_scientific_acceptance.md`); the Metal1 derivative may be described as locally verified, with its limitations. Target: `peoc-layout-toolkit-website` (separate repository; nothing was changed there).
Publication needs assessor approval of this text and of the figures listed at the end. Rules applied (decision s.13):
- the provisional adjoint values are not advertised as verified derivatives;
- fixed-resource and expanded-resource results are kept apart;
- the EM limitations are kept;
- there are no rc7 installation instructions before the release is published.

---

## Multilayer and via co-design (SA-013)

**Question.** With the transistor fingers, the Metal3 bus and the pads fixed, can the lower routing layers be re-allocated or extended to lower the on-resistance R_DS(on)? The lower layers are the Metal1 straps, the Via1 cuts, the Metal2 source/drain buses and the Via2 cuts.

**Method.**
- Every candidate layout is solved with the full nonlinear extraction: a 2-D finite-element solve of the metal stack with vias, coupled to the official PSP103 transistor model.
- All candidates are compared at the same drain current (30 mA; 3.75 mA for the electromigration screen) and on the same mesh.
- Two audited references were used:
  - a 50-finger switch with the strongest earlier Metal3 bus;
  - a 25-finger organisation with a corrected Metal3 taper.
- Candidates come from audited, rule-checked recipes.
- Results that need more metal or more vias are reported separately from results with identical resources.

### Result 1: identical resources (Contract A)

- 50-finger reference:
  - the physics-guided re-allocation of the Metal2/via budget was **slightly worse** than the reference: +0.72 mΩ on ≈ 3.27 Ω (fine mesh);
  - so was a matched non-guided control.
  - The simple 1-D model had predicted a small improvement, so the sign was wrong.
- 25-finger reference: the corresponding candidates could not be represented by the solver's contact model. A via landing touches two contact groups. Their electrical performance is therefore **undetermined**; this is not proof that they are infeasible.
- This is a negative result for the tested proposals. It does **not** show that the reference is globally optimal.

### Result 2: added resources (Contract B)

The table gives the effect of adding metal and vias. These are not equal-resource improvements.

| Reference | Change | Added resources | ΔR_DS(on) at 30 mA (fine mesh) |
|---|---|---|---|
| 50 fingers | Metal2 buses +1 µm per net, with the Via2 rows this creates | +61.9 µm² Metal2, +120 Via2 | −60.1 mΩ (−1.8 %) |
| 50 fingers | as above + Metal1 straps at 0.30 µm | +75.65 µm², +120 Via2 | −61.4 mΩ |
| 25 fingers | Metal2 buses +1 µm per net | +61.9 µm² Metal2, +108 Via2 | −28.2 mΩ (−0.9 %) |
| 25 fingers | as above + Metal1 straps at 0.30 µm | +76.9 µm², +108 Via2 | −31.6 mΩ |

- Most of the gain comes from lower Metal3 and via losses. The finalists shown are DRC-clean (device/routing) and LVS-matched as isolated device test cells.
- Whether the two changes combine additively is **not resolved**: the measured interaction is of the same order as the numerical variation.

### Result 3: one verified sensitivity

- For the 25-finger reference at 30 mA, the solver computes the derivative of R_DS(on) with respect to the Metal1 sheet resistance using an adjoint method:
  - adjoint 0.025126 Ω per unit ln ρ_Metal1;
  - an independent central finite difference with full conservation checks gives 0.025135 Ω (0.04 % apart).
- This one value is verified. It is local and numerically approximated, and it is not a shape derivative.
- The corresponding values for Metal2, Metal3 and the vias come from the same solve but are **not** verified.
- The simple "frozen-current" estimate is 5.8 % low.

### Electromigration (scoped screen, not a reliability sign-off)

- At 30 mA every tested design has known violations. The limiting element is the Metal1 finger straps, which no candidate changes.
- At 3.75 mA the designs pass within the declared scope, except the extended 50-finger buses. There, one required Metal2 cross-section cannot be evaluated, so the result is "unknown" and is never counted as a pass.
- Junction regions and the contact level are not modelled.

### Software

- The toolkit's KLayout extractor gains a separate **Multilayer & Via co-design** workflow, limited to the audited references and recipes. It shows:
  - candidates with their construction, representability, budget and DRC/LVS status kept apart;
  - matched-current evaluation;
  - separate resistance and EM rankings;
  - labelled sensitivity information;
  - a non-destructive export with a manifest.
- New candidates are not DRC/LVS-verified unless their exact bytes have a verification record.
- The release that will include it is under review; installation instructions will follow its publication.

**Limitations.** Static operating point only (typical corner, 27 °C, V_GS 1.2 V). No silicon validation, fabrication, efficiency or dynamic claims. Two references only.

---

## Figures proposed (from committed evidence; captions must keep the labels)

- `docs/SA-013/wp6/gui_session/04_o50_contract_b_candidates.png`: candidate table with four statuses.
- `docs/SA-013/wp6/gui_session/10_o50_rankings_archived.png`: separate fixed / expanded rankings.
- `docs/SA-013/wp6/gui_session/11_sensitivity_categories.png`: sensitivity categories (verified vs provisional vs frozen).
- `docs/SA-013/pilot/maps/*.png`: loss-density maps. The caption must say they are *not* sensitivity maps.

Provenance for every number: `docs/SA-013/REPORT.md` and `docs/SA-013/pilot/corrections.json`.
