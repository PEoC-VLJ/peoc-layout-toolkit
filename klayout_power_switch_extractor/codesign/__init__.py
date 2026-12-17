"""SA-012 WP5: Device + Metal3 co-design workflow (SG13G2 LV NMOS PS_NG generator family only).

Separate from the manual probes, the fixed-device Metal3 optimiser and the passive Resistance Explorer. Only the verified
generator family is offered (official nmos PCell, W_tot 250 um, L 0.13 um, five unit cells over WA = 31 um, PS_NG feed);
imported layouts are never treated as regenerable PCell families.

Modules: family (legality, verified organisations), contract (per-net Metal3 budgets, resource tables), designs (uniform /
analytical taper with exact per-net matching), job (worker: prepare, matched-current evaluation), ranking (separate
resistance and scoped EM rankings, one mesh and operating point at a time), export (non-destructive GDS + manifest),
payloads (accepted SA-012 records, labelled ARCHIVED), scope (backend boundary of the verified family), operations
(operational vs scientific accounting, resource safeguards, job records)."""
