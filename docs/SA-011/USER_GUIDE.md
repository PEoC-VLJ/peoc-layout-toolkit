# Resistance Explorer: user guide (SA-011)

The Resistance Explorer is a second workflow in the KLayout extractor window (**Tools → PEoC extractor**). It finds
candidate contact footprints on chosen conductor layers. It then computes the passive resistance between pairs of them,
or from one reference to all others, on one common mesh, and lets you verify a selected pair with the production
manual extraction.

**What the numbers are.** Every value is **PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL**: the DC resistance of the BEOL between
two ideal equipotential footprints, with thin-sheet metals, ideal via landings and lumped cut resistance. It is **not**
R_DS(on), a differential resistance or a device on-resistance.

- Contact-interface resistance is NOT_MODELLED.
- A path that would need the semiconductor is reported as OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH (or DISCONNECTED, with
  a note).
- Rankings apply only to the declared candidates.
- Near ties are empirical.
- Nothing here is an EM, DRC/LVS, manufacturability or silicon-validation statement.

## 1. Switch the workflow

At the top of the window, set **Workflow** to *Resistance Explorer*. The default is *Manual probes*.

- Switching removes the overlays of the mode you leave and restores the layer display.
- Settings and results of both modes are kept. They are checked again before any reuse.
- The manual Extract, Check and Export buttons are disabled while the Explorer is active.
- The line under the status shows the **Explorer scope**: PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL, R independent of the
  excitation, no device operating point, no semiconductor conduction and no EM evaluation. The manual-mode operating
  point does not apply here.
- The profile note lists what the Explorer implements: passive R, plus sheet current K and volume current J where the
  profile gives a thickness. It lists separately the general profile capabilities (EM rules, MOSFET model, 2.5D,
  optimisation), which only the other workflows use. **The Explorer gives no EM screening or signoff.**
- The panel scrolls. Configuration, Discover and Preflight, the candidate table, mode and reference, Evaluate and
  Cancel, the pair table, Draw, Verify, Save, Load and Export are all in the scroll area (`closeout/gui_usability/`).

## 2. Scope and configuration (group A)

| Control | Meaning |
|---|---|
| Technology profile / value set | A registered profile (canonical SG13G2 Rev. 1.2, verified GF180MCU, or an imported profile). A profile that fails validation blocks discovery: nothing is substituted. |
| Conductor layers searched | The layers on which candidates are placed. This filter does **not** limit the electrical problem: every conductor layer and cut of the profile is meshed in the connected components that hold a candidate, so parallel paths through other layers and vias are always included (`closeout/layer_domain.json`; correction of an earlier statement, `ERRATA.md` E3). |
| Mesh (µm) | Common-mesh target size. Footprints are refined locally. |
| Footprint side (µm) | Finite square contact footprint (ideal equipotential patch). Footprint size changes R. This is a modelling choice, not a mesh error (section 8). |
| Pitch, min. separation | Grid generation and spacing between accepted candidates. |
| ROI | Search window `x1,y1,x2,y2` (µm); *From last ruler* takes the last ruler. |
| Exclusions | Rectangles where no candidate is placed (recorded as unsearched). |
| Access A / B | Rectangles that define the role sets for the A × B mode. |
| Markers, labels, manual | Marker shapes (`layer/datatype:Conductor`), text labels, and manual squares `Conductor,x,y,side`. |

## 3. Discovery preview (group B)

Press **Discover**. A background KLayout worker computes the candidates; KLayout stays usable while it runs. You get:

- A candidate table: short ID (C01…), origin (GRID / LABEL / MANUAL / USER), layer, centre, area, access set, validity
  and the stable ID.
- Rejected positions by reason, and the unsearched regions.
- A green or red overlay of the footprints. These are view markers only: the layout and the GDS are not changed.

## 4. Evaluation (group C)

1. Choose the **mode**:
   - *Exhaustive*: all pairs of the candidates, or of the rows you select with **Selected rows only**.
   - *Role-restricted A × B*: pairs across the two access sets.
   - *Reference map*: a reference candidate to every other candidate.
2. Press **Preflight**. It shows the candidate count, the requested pairs (the maximum number of electrical solves), the
   estimated mesh rows, the memory and the time, against the limits. A request beyond any limit is refused before any
   computation.
3. Press **Evaluate**. Records stream into the pair table as they are solved.
4. **Cancel** keeps the solved records. Every other requested pair is marked CANCELLED; such pairs are never OPEN and
   never ranked. **Evaluate remaining** completes the request without solving the kept pairs again.

Default limits (they can only be lowered in a settings file):

| Limit | Value |
|---|---|
| Mesh rows | 2 M |
| Preflight memory | 6 GiB |
| Worker RSS (the worker is stopped above it) | 8 GiB |
| Time per run | 30 min |
| Exhaustive | 16 candidates / 120 pairs |
| Map | 64 candidates / 63 queries |
| A × B | 256 queries |

## 5. Results (group D)

- Each pair has a status:
  - OK, with R in Ω and the solver residual;
  - OPEN or DISCONNECTED;
  - OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH;
  - TRIVIAL_ZERO, for an equivalent pair, such as one via landing;
  - REFUSED_*, for invalid, overlapping or limit cases;
  - FAILED, when the solver acceptance check is not met;
  - CANCELLED.
- Only OK pairs are ranked. Rankings are grouped so that pairs with different footprints, planes or access sets are
  never mixed.
- Near-tie groups use the tie tolerance shown, with its basis.
- The result text always carries the scope statement and the coverage counts.

## 6. Visualisation (group E)

- **Draw** shows the candidate preview or, in map mode, the discrete map. Each footprint is coloured by its value on
  the Ω scale in the legend; there is no interpolation between footprints.
- The reference is drawn with a black frame. OPEN and invalid footprints use their own colours and hatching.
- *Map layer* restricts the view to one layer; *log* switches to a logarithmic scale.
- To select a pair, click a row of the pair table, select two candidate rows, or use **Pick in layout**. In map mode a
  pick selects the reference plus the clicked candidate.
- **Clear** removes all Explorer overlays. No overlay is drawn while the window is closed or minimised; the result is
  kept and you press Draw when the window is back.

## 7. Verify a selected pair (group F)

**Verify selected pair** runs two solves of the same pair:

- **Common mesh.** One solve on the Explorer's common mesh, with the potential, sheet current density K, via currents,
  layer and via loss shares, and the conservation residuals.
- **Production.** The production manual extraction on a derived copy of the frozen layout. The same footprints become
  temporary marker layers; the layers and the profile are the same.

The two values are shown separately. Their difference is a measured difference between two meshes, not a proven
discretisation error.

**Show field** opens either field in the production field viewer, with its singularity and equipotential warnings.
Volume current density J needs a thickness: it is NOT_AVAILABLE for conductors whose thickness is missing in the
profile, and only K is shown for them.

## 8. Save, load and export (group G)

- **Save / Load settings** writes and reads a versioned file (`peoc.explorer_config/1`) that holds settings only.
  - Loading is atomic: an invalid file is refused completely and nothing changes.
  - Loading clears the current candidates and results.
  - Manual-mode settings files are unchanged.
- **Export** writes these files plus a `MANIFEST.json` with SHA-256 values:
  - `explorer_settings.json`, `candidates.json`;
  - `result.json`, `pairs.csv`;
  - `resistance_matrix.json` (exhaustive) or `resistance_map.json` (map);
  - `selected_pair.json`.

  Each file carries the provenance: source hash, frozen-copy hash, cell, profile key and digest, operator digest,
  coverage, verification status and limitations.

## 9. When results are refused (freshness)

Every analysis is computed on a frozen copy of the layout in the view; the source GDS is never written. Candidates,
results, drawings and exports are cleared or refused when any of these changes:

- the layout, cell or view;
- the solve-relevant geometry, including unsaved edits;
- the file on disk;
- the profile;
- any setting that affects the operator.

The check runs at completion, reuse, Draw, Export and verification, and again after the export folder dialog closes.
Press **Discover** again after such a change.

**Wrong profile.** A wrong profile or value set whose layer IDs match the layout cannot be detected from the layout. For
example, SG13G2 *max* instead of *target* finds the same candidates with different sheet resistances. Check the profile
shown in every result and export.

## 10. End-to-end example

The example is the scripted KLayout session in `docs/SA-011/checkpoint3/gui_session/`. It uses a copy of
`Examples/sa005_benchmarks/PS_NG10.gds` with no labels or markers.

1. Workflow *Resistance Explorer*, profile *IHP SG13G2 Rev. 1.2 (target)*, layer Metal3, footprint 0.3 µm, pitch
   3 µm, separation 1.5 µm, mesh 0.15 µm, ROI `-12,-14,18,19`.
2. **Discover**: 24 GRID candidates on the source-side and drain-side Metal3 pads (screenshot
   `02_discovery_preview.png`).
3. Exhaustive mode on 12 selected rows (66 pairs). Preflight, Evaluate, Cancel, then Evaluate remaining. Pairs between
   the two pads are DISCONNECTED (separate nets in passive mode) and are not ranked.
4. Reference map from C18 on the drain pad: 23 queries, drawn on Metal3 with the Ω legend (`05_map_view.png`).
5. Pick C13 in the layout, then **Verify selected pair** and **Show field** (`07_field_view.png`).
6. **Export** (`export_*` files) and **Save settings** (`example_explorer_settings.json`).

The measured values of this run are in `docs/SA-011/CHECKPOINT3.md`, section 3.
