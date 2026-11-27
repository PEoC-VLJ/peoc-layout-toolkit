# PEoC 0.4.0.dev1 — selected D/S previews, topology and passive PEX

This integrates the actual v0.3.3 archive's preview/probe capabilities into the
canonical v0.4.0 architecture. The old v0.3.3 numerical dialog was not copied over
the v0.4.0 conforming geometry or passive-network implementation.

## Workflow in KLayout 0.30.12

1. Open the desired layout and displayed top cell. In Device Analysis open the
   Power Switch Extractor and select a reviewed Technology Profile.
2. Select Drain metal polygon(s), extending selection with Shift. Press **Capture
   Drain (D)**. Clear selection and capture Source separately. Every selected
   polygon is retained, transformed to the displayed top cell's coordinate frame.
3. The two views use identical XY extent/scale, with the other electrode as grey
   context. They show actual polygon contours, including holes, not current maps.
   If compound Qt filling is unavailable, holes are shown as exact unfilled
   contours. An unsupported graphics binding reports preview unavailable; it never
   substitutes an unlabeled bounding box.
4. **Check selected D/S metal nets** places an interior probe in EVERY captured
   polygon and uses KLayout LayoutToNetlist. One resolved patch cannot stand for a
   disconnected remainder. Thin/ambiguous patches that cannot be probed refuse a
   complete topology claim.
5. Set a **Passive mesh target [um]** small enough to resolve all electrode and
   cut footprints. Press **Solve passive D/S / Legacy estimate**. With captured
   ports this calls `run_passive_extraction` and the v0.4 real-layout API. It does
   not call the educational finger pipeline. Refinement limits or unresolved
   footprints produce an explicit error rather than another geometry/model.
6. Export an experimental report. Passive HTML/JSON contains geometry/profile
   provenance, electrode patches, model assumptions, status, current/power and
   balance errors; transistor R_ON fields remain null. No independent EM/thermal
   plot is attached as though it were the coupled terminal field.

## Interpretation

- **DIFFERENT metal nets** is a topology result, not proof that an ON MOS switch
  is open. Semiconductor channels are not part of this diagnostic.
- **METAL PATH / BYPASS** means some captured D/S patches share a metal/via net.
  Distributed metal can have finite resistance: shared topology is not an ideal
  zero-ohm SHORT and is not transistor conduction.
- **CONNECTED_PASSIVE** is the resistance of the specified metal/cut FEM model.
- **OPEN** means the assembled passive model cannot connect the defined ports.
  It is not a statement about MOS gate bias or a future compact-model path.
- **SHORT** means the ideal electrode boundary constraints collapse to the same
  node (e.g. overlapping footprints). An ideal-source current is unbounded; the
  report represents infinities explicitly rather than writing invalid JSON numbers.

Multiple patches assigned to one electrode are explicitly modeled as one ideal
external equipotential contact. This can externally bridge otherwise separate
metal islands: it must be intentional. Selected whole conductor plates describe
full-plane electrodes; a smaller local pad needs an explicit patch. No local pad
position is invented from a bounding box or probe point.

Only VDS is applied in passive extraction. VGS does not enable a MOS model, and
the temperature field does not automatically adjust the supplied sheet/cut data.
Those requested values and this limitation are recorded in provenance.

## Context and invalidation

Changing the layout/view/top cell or Technology Profile requires recapture.
Changed on-disk GDS bytes, in-memory geometry, profile contents, electrode shapes,
mesh target or bias invalidate solutions and prevent stale exports. A failed
solve clears the previous passive result. Previews remain capture snapshots until
recapture; actions recheck their geometry/profile/cellview context.

The Python/headless bridge is `set_captured_ports(layout_input, {'D': d, 'S': s})`
using `TerminalPort` snapshots. New `ElectrodeGroup` adds multiple `(outer, holes)`
patches to the kernel without changing existing `Electrode` calls. The GUI adapts
capture snapshots into these groups. Geometry, network construction, solving,
compact-model interfaces and reporting remain separate modules.

Single-sheet FEM, exploratory EM/thermal and the original educational tools remain
available. The educational pipeline still requires explicit opt-in when no ports
are defined. Selected D/S never silently enter that pipeline. General multilayer
passive work uses the main solve action; the single-sheet analysis intentionally
refuses multiple islands/layers rather than discarding them.

## Scientific and native-runtime limits

This release does not implement PSP/BSIM, a nonlinear MOS/PEX co-solve, calibrated
temperature-dependent PDK data, contact-spreading models, silicon holdout validation
or EM/thermal sign-off. The bundled parameter tables still need independent review.

Headless tests exercise actual KLayout DB/L2N 0.30.12, hierarchy transforms, holes,
multi-patch physics, KCL/power and Qt render/callback adapters. They do not establish
native mouse-selection or all Qt/C++ binding behavior. Follow
[the native test matrix](docs/NATIVE_MATRIX_040dev1.md) and the read-only
`KLAYOUT_RUNTIME_CHECK_v033.py` on the embedded KLayout interpreter.
