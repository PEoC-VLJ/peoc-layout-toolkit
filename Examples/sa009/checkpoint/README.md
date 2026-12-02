# SA-009 checkpoint fixtures (original, project licence Apache-2.0)

Created by `tools/sa009/checkpoint_reference.py` (deterministic; re-running rewrites identical geometry). No third-party
geometry. Layer numbers are deliberately synthetic and do not denote a technology.

| File | Geometry (µm) | Conductor layer | Terminals |
|---|---|---|---|
| `strip_201.gds` | strip 20 × 1 | 201/0 | A 9000/0 box 0–1, B 9001/0 box 19–20 (full width) |
| `strip_8.gds` | same strip | 8/0 (SG13G2 Metal1 number, used only for the remapping test) | same |
| `junction_201.gds` | 8 × 2 strip joined to a centred 8 × 0.5 strip | 201/0 | A over the wide end, B over the narrow end |
