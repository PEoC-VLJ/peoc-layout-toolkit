# SA-012 errata to the pilot report (CHECKPOINT3)

Source: assessor decision docs/directives/SA-012_pilot_assessment.md s.2, s.5 and s.6. CHECKPOINT3.md and every pilot
evidence file stay unchanged. The corrections below supersede the quoted statements.

| # | CHECKPOINT3 statement | Correction |
|---|---|---|
| E1 | "O25 has 7.98 % lower R_DS(on) than the strongest historical O50 incumbent (D vs B, fine mesh)" (s.6 conclusion; table line 57) | This is a **total-Metal3-area** co-design result: total Metal3 equal, per-net Metal3 reallocated by ±34.25 µm². It is **not** a per-net-matched comparison. It stays a separately labelled study ("total_area_original"). The per-net-matched comparison is in docs/SA-012/corrective/ (REPORT.md section "Corrected comparison"). |
| E2 | Fairness row D "PARTIAL PASS"; row F "PASS (restricted)" | Row D stays **unsatisfied** for the original study (per-net Metal3 not matched). Row F is **PARTIAL PASS** until the corrected per-net comparison is done (see the A–J matrix in REPORT.md). |
| E3 | "−0.127368 Ω (46 % of C − A)" | Kept: about 46 % of C − A comes from the equipotential reference R_ideal. Added: about **48.8 %** of D − B (−0.127368 / −0.26104 Ω). |
| E4 | "a distributed-access part (R_excess)" | R_excess = R_DS(on) − R_ideal is **not purely metal/via** resistance: it also contains the device-current redistribution caused by the non-equipotential access (the PSP devices operate at different local biases). |
| E5 | "the per-finger PSP instance convention, which is the origin of 46 % of the organisation gain" (Limitations) | Withdrawn. The s.5 compact-model audit (docs/SA-012/corrective/psp_audit.json) gives the same R_ideal difference (−0.127368 Ω) with the per-finger and the aggregate (w = 250u, ng = 50 / 25) representations; they agree within about 1e-9 Ω. The difference is a property of the official PSP card for the two organisations. It is **not attributed to finger width alone** and is not decomposed further. |
| E6 | "The default (one segment per contact row) is the finest and gives the highest, conservative R" | The contact-row segmentation gives the **highest R of the bracket**; it is **not a demonstrated conservative bound**. |
| E7 | "At 30 mA every design fails the screen" | O25V2CAP is **EM_UNKNOWN** at both currents (5 of 66 required Metal3 regions not evaluable), not EM_FAIL. All other designs are EM_FAIL at 30 mA. |
| E8 | "R_DS(on) at 30 mA for the 9 designs, with fine/coarse pairs" | **8 distinct designs** have fine/coarse pairs (A, B, B′, O50 taper, C, D, E, O25V2CAP). The A repeat is a separate coarse repeatability check (relative difference 0), not a ninth design. |
| E9 | Search accounting "13 electrical evaluations" | Accepted as **13 search evaluations + 7 rejected proposals** (Via2 landing Vn.c / Vn.c1). The remaining search allocation is not spent. |
| E10 | Original ledger 74/107 | Closed at 74/107 (60 executed + 14 rejected); see docs/SA-012/corrective/ORIGINAL_LEDGER_CLOSEOUT.md. Not rewritten. |
