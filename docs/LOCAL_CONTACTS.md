# 0.4.0.dev2 — boundary contacts, adaptive seeding and validation

## Electrical boundary conditions

Captured D/S polygons identify the actual selected metal, including every selected
island and its holes and hierarchy transform. They are not automatically local
bond pads. The UI explicitly offers two boundary conditions:

* **Full-Plane Electrode**: retained compatibility mode. Every node under the
  selection is clamped; multiple patches share an ideal external bus.
* **Local Contact Footprints**: only explicitly supplied contact patches are
  clamped. All remaining metal is a distributed sheet. Both terminals must have
  at least one patch; missing patches cause an error, never a plane fallback.

`geometry.contact_footprints.ContactFootprint` accepts rectangles or arbitrary
polygon contours with holes in top-cell micrometres. Containment is checked
against the union of selected metal polygons, excluding holes. Multiple disjoint
patches share the terminal potential as an explicit external connection assumption.
Contacts are immutable selection snapshots. Editing a ruler afterward requires
clearing/reappending that contact. Switching mode or replacing patches invalidates
solutions; export also checks the complete physical input signature.

The native ruler is a temporary graphical input: two points define opposite
rectangle corners; three or more points define a closed polygon. Coordinates are
already in view micrometres, so no second hierarchy transform or DBU scaling is
applied. Yellow contact contours are drawn over the captured conductor previews.
No GDS shape, layer, ruler template or user profile is created or overwritten.
The application does not clear the user's rulers.

## Mesh and landing semantics

Geometry Extraction remains independent of Passive Network Construction and
Numerical Solving. Before meshing, cut/electrode footprints are intersected with
the real conductor domains using KLayout Boolean operations. An absent cut
landing reports **Missing physical landing**; failure to represent a geometrically
present landing reports **Insufficient mesh resolution**. Neither substitutes a
synthetic conductor or guessed connection.

Each clipped feature seeds its boundary and interior before P1 FEM assembly, with
local spacing `min(global_target/4, feature_bbox_width/4, feature_bbox_height/4)`.
Boundary seeds split existing domain constraints, avoiding collinear T-junctions.
The rest of the domain retains the requested global grid. Polygon/hole contour
recovery and exact domain-area checks remain mandatory. Native iterator scalar
coordinates are copied before advancing transient point wrappers.

The conductor domain is conforming. Internal ideal landing boundaries are sampled
voltage regions, **not guaranteed recovered internal constraint edges**. Their
discretization error must be assessed by convergence. This is feature-based local
refinement, not an a posteriori error estimator or a universal accuracy guarantee.
Thin/oblique or pathological footprints may still be refused explicitly; resource
limits remain enforced. KCL/power balance proves the discrete solve, not continuum
convergence or physical material calibration.

Boolean feature clipping uses a 0.01 nm grid. The original conductor contours,
dimensions and GDS are unchanged. Native 32-bit compatibility limits Boolean
coordinates to approximately ±21474 um; larger offsets are refused explicitly.
Very small shapes near this Boolean grid require separate precision assessment.

Via landings remain ideal equipotential patches with one explicit lumped cut
resistance per actual cut. Current spreading inside the landing, vertical field
distributions, MOS channels and temperature corrections are not simulated.

## Reproducing acceptance benchmarks

From an extracted release with the documented Python dependencies:

```powershell
python -m pytest Testing tests
python -m klayout_power_switch_extractor.resistance.validation_benchmarks --output results.json --gds Examples/1.gds
```

`docs/dev2_benchmarks.json` records the delivered run. All constructed layouts are
labeled numerical benchmarks; none is represented as the experimental device.
The same 10×2 um, 1 ohm/square metal sheet gives exactly 2.3 ohm and 4.8 ohm for
two full-width local contact positions, matching `R = R_sq L_eff / W` as the mesh
is refined. The smaller 0.2×0.5 um pads exhibit spreading resistance and decreasing
mesh increments, recorded separately from the analytic case.

The 0.16×0.16 um, off-grid via benchmark resolves at global target 0.5 um with
670 total nodes, rather than a globally sub-0.04 um mesh. Its resistance is
approximately 1.49940, 1.50908, 1.51388 and 1.51623 ohm at global targets 0.5,
0.25, 0.125 and 0.0625 um. The final increment is 0.155%; this is an observed
convergence indicator, not a certified error bound. Constant material values are
explicit benchmark assumptions, not silicon calibration.

## Experimental fixture provenance

`Examples/1.gds` is preserved byte-for-byte:
`a197f9c56a6cebf88330558b30dd421f1a4d9aa9ca55025d8e4703cb92f16e33`.
The user supplied this same path again; its hash still identifies the original
fixture. The audit records actual Metal2 islands and overlapping Via1 cuts and
does not infer D/S assignment from geometry or fabricate a three-added-via device.
A separately identifiable before/after three-via fixture and explicit D/S ports
are still required for that experimental comparison. Existing serialized toy GDS
tests exercise absent vias, connected cuts, OPEN, SHORT and metal bypass, and are
explicitly separate from experimental validation.

Passive OPEN between separate metal networks is compatible with an unmodeled ON
MOS channel. A finite metal bypass is CONNECTED_PASSIVE, not transistor R_DS(on).

## Windows / KLayout 0.30.12

Install only into a separate test directory, using the shipped installer or
version manager with an explicitly isolated KLAYOUT_HOME. Launch KLayout with
that same home. Existing custom profiles and historical releases are retained.

1. Open a **copy** of the layout. Select actual D metal, then Capture Drain;
   Shift-select all desired S polygons, then Capture Source.
2. Draw a ruler inside selected metal. Edit ruler properties for exact coordinates
   if needed. Click **Append D/S contact from last ruler**. Repeat for more pads.
3. Select Local Contact Footprints, confirm yellow patches in both previews, set
   VDS and global mesh target, then solve passive D/S. VGS does not enter this solve.
4. Repeat with finer mesh targets. Move a contact by clearing and capturing a new
   ruler; verify the result invalidates and compare the newly solved resistance.
5. Export the passive report, which includes electrode mode, actual patches,
   original selected conductors, geometry/profile hashes and mesh diagnostics.

`KLAYOUT_DEV2_CHECK.py` exercises real native Qt and in-memory disposable layouts.
Set KLAYOUT_HOME to an existing isolated directory and PEOC_TEST_OUTPUT to a log
path; `-nc -t -rx -r` runs without reading the ordinary configuration. Some Windows
launchers mishandle a macro path containing spaces: copy the check script to a
path without spaces and set PEOC_NATIVE_SOURCE to the extracted release root.
Programmatic native multiselection does not certify a physical Shift-key gesture;
manual input and interactive ruler placement still require a desktop walkthrough.

## MOS–PEX boundary and future integration

`resistance.mos_pex` defines separately verified PDK artifacts, G/S/D/B terminal
associations, pinned model bundles and coupled DC backend requests. Associations
must come from reviewed technology-specific LVS recognition; generic mask overlap
does not identify a transistor. Stale geometry, missing terminals, changed rule
hashes and unbound model names are refused. These are integration contracts, not
an operational MOS recognizer or SPICE adapter.

Use the official [IHP PDK](https://github.com/IHP-GmbH/IHP-Open-PDK) LVS deck and
[SG13G2 PSP model cards](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.tech/ngspice/models/cornerMOShv.lib).
Pin the PDK commit, model-card include closure, corner, model selector, Verilog-A
source/OSDI binary and simulator version. The official
[ngspice integration instructions](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/main/ihp-sg13g2/libs.tech/gnucap/README.md)
describe OSDI objects built with OpenVAF; Windows ABI support must be verified for
the exact binary/backend. No new runtime dependency or model binary is installed
by dev2. Future work must solve local terminal voltages and branch currents
self-consistently, validate KCL/power and compare held-out measured bias/device
conditions. Electrothermal coupling follows that validated electrical solve.
Intrinsic transistor R_ON and terminal R_ON stay unavailable until then.
