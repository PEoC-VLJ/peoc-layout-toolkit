"""Multilayer & Via co-design workflow (SA-013 WP6).

A separate user-facing workflow next to Manual probes, the fixed-device Metal3 optimiser, the passive Resistance Explorer
and the Device + Metal3 co-design (all unchanged). Scope: the two audited SG13G2 LV NMOS references of the SA-013 pilot
(O50_B = PS_NG50 with the historical Method C Metal3, O25_taper = the corrected O25 taper of SA-012) and the audited legal
Metal1 / Via1 / Metal2 / Via2 routing recipes of SA-013 WP3. Fixed devices, fixed Metal3, fixed pads and envelope.

Modules: scope (backend boundary), references (identity, budgets, reference evaluation objects), recipes (deterministic
candidate generation), verification (byte-exact DRC/LVS registry), job (worker), payloads (archived pilot records),
ranking (separate resistance / scoped EM rankings), sensitivity (labelled sensitivity representations), export."""
