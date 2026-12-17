# FOOTPRINT_MISMATCH on O25 A6/CTRL — focused source audit (SA-013 s.5)

Status: **OPEN, fail-closed, documented limitation.** No tolerance changed, no via moved, no resource budget changed,
no production mesher change. Affected geometries stay unavailable for electrical ranking.

## Four distinct statuses

| Level | O25 A6 / CTRL | Evidence |
|---|---|---|
| Physical geometry legality | Construction-level LEGAL (SA-013 rule checker; Contract A resources identical). Pinned DRC/LVS was **not run** for these two (bundles went to evaluated finalists), so no DRC/LVS claim either way. | `candidates.json` |
| Contact and landing semantics (model) | A Via1 landing is contracted into ONE ideal node together with every finger contact-group patch it touches. In A6 one Via1 cut overlaps contact group 9 by 5 nm and abuts group 10 on a shared edge (y = 3.530 µm), so groups 9 and 10 and the landing become one node. In REF each landing touches one group only (15 nm overlap). | `case.json` `via1_cont_y_relations`; source below |
| Numerical footprint conformity | FOOTPRINT_MISMATCH: meshed (represented) patch 0.0865 µm² for **both** groups vs drawn 0.0609/0.0617 µm² (40–42 %, gate 0.5 %). Identical at h = 0.15 and 0.075 µm, so this is a model-semantics effect, not mesh resolution. | coarse/fine records, `--repro` |
| Electrical solve status | Not solved (prepare stage). Electrical performance **undetermined**. Not evidence of physical infeasibility or of inferior performance. | records |

## Source audit (code paths, unchanged)

1. `resistance/physical_network.py` `build_network.patch_nodes`: landing nodes = all lower-layer mesh nodes inside the cut
   outline with **closed** membership (`geometry/conforming._closed_member`, tolerance 1e-9 µm), so a shared edge counts as contact.
   Then `via_edges.append((uf.union(lower), uf.union(upper), 1/r))`: the whole landing is one union-find class.
2. The finger contact groups are extra electrodes (`mos_extraction.py`, `acc|device|t|segment`), each also one union-find class.
   A landing class that shares nodes with two contact-group classes unites all three.
3. `resistance/footprint_conformity.check` compares, per terminal, the intended pieces (group footprint ∪ landings contracted
   into its node) with the triangles whose three nodes are the terminal row. With two groups on one row, each group's
   represented patch is the merged patch → mismatch. `mos_extraction` raises `MosConfigurationError` (fail closed).
4. Consequence if not caught: two PSP width segments would be forced to one source/drain node (an over-idealised short of
   adjacent segment pins). The gate prevents that result from being reported.

## Quantitative confirmation

Cont footprint 0.16 x 0.16 = 0.0256 um2, Via1 landing 0.19 x 0.19 = 0.0361 um2.
Intended group 9 = Cont9 U landing (5 nm x 0.16 overlap) = 0.0256 + 0.0361 - 0.0008 = **0.0609** um2;
group 10 = Cont10 U landing (zero-width) = **0.0617** um2; represented merged patch = Cont9 U Cont10 U landing = **0.0865** um2.
These are exactly the reported values.

## Pre-mesh diagnostic (detection only)

`multilayer.proposals.landing_bridges(gds)` lists via cuts that touch two or more Cont footprints. On the pilot layouts it
flags exactly the two rejected geometries (O25 A6: 7 cuts, O25 CTRL: 10 cuts) and none of the 17 that solved. WP6 reports
such candidates as NOT_REPRESENTABLE before any job is queued; it never moves vias.

## Synthetic diagnostics (tests/test_sa013_conformity_semantics.py)

- Separate group rows conform; a landing bridging two groups on one row fails as FOOTPRINT_MISMATCH/TOPOLOGY for both groups.
- A node exactly on a cut edge is a member of the landing (zero-width abutment = contact under the current semantics).

## Possible future work (not authorised in SA-013; listed for a later directive)

- Landing semantics that never unite two distinct finger segment groups (e.g. landing as its own node with the via resistor,
  or an explicit "landing bridges segments" diagnostic before meshing).
