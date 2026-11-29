# SA-007 WP4: prior art, novelty and positioning (Test G)

## 1. Search record

- **Search date:** 2026-11-29.
- **How:** a web search engine (standard mode, one extended query), reading the bibliographic metadata, abstracts and
  publisher or repository records returned.
- **What was not done:** full texts behind paywalls were **not** read. Where a statement below rests only on an abstract,
  catalogue record or vendor page, it says so. Coverage is **not exhaustive.** In particular, no IEEE Xplore, Scopus or Web
  of Science query was run, and patents were not reviewed systematically.

| # | query terms |
|---|---|
| Q1 | Ershov ISPSD 2010 power MOSFET metallization on-resistance current density simulation |
| Q2 | distributed on-resistance extraction power MOSFET layout metallization compact model coupling IEEE |
| Q3 | integrated power transistor metal interconnect layout optimization source drain bus width current density electromigration |
| Q4 | Silvaco ParagonX / Diakopto power device Rdson metal extraction electromigration LDMOS |
| Q5 | Kolda Lewis Torczon 2003 optimization by direct search SIAM Review doi |
| Q6 | Kniffin Thoma Victory "physical compact modeling of layout dependent metal resistance in integrated LDMOS power devices" |
| Q7 | Audet Dennis 2006 mesh adaptive direct search SIAM J. Optim. doi |
| Q8 | Gildenblat PSP IEEE TED 2006 doi |
| Q9 (extended) | layout optimization integrated power MOSFET metallization finger width on-resistance minimization lateral DMOS |
| Q10 | Black 1969 electromigration IEEE TED doi |
| Q11 | "Optimisation of metal connections in Lateral DMOS transistors for driving applications" |
| Q12 | Sagneri Anderson Perreault optimization of integrated transistors VHF IEEE TPEL doi |
| Q13 | IHP SG13G2 open source PDK KLayout PSP ngspice OSDI |
| Q14 | large-area power transistor Rdson metal interconnect distributed model hybrid waffle thesis |
| Q15 | open-source parasitic resistance extraction KLayout PEX |
| Q16 | Vemuru layout comparison of MOSFETs with large W/L ratios |

## 2. Evidence matrix

Verification levels: **V** means the DOI or stable record was confirmed by two independent records. **M** means metadata
only, from one record. **U** means unverified: the venue, year or DOI is missing, and the source must be obtained before it
is cited.

| ref | level | method | geometry | physical model | optimisation | validation reported | comparable to this project |
|---|---|---|---|---|---|---|---|
| [1] Ershov et al., "Numerical simulation of metal interconnects of power semiconductor devices", ISPSD 2010, Hiroshima, pp. 185–188 (IEEE Xplore record 5544002; DOI not confirmed) | M | commercial tool R3D: extraction and simulation of potential and current density in the metal, vias and contacts of large-area power devices; R_DS(on) split into device and interconnect | large-area power MOSFET, 3 metals, trapezoidal top-metal fingers | distributed metal + device (abstract; device model not verified) | layout analysis and "optimisation" (abstract: insight and error finding; no formal optimiser stated) | abstract: agreement with test-structure measurements (data not seen) | closest prior art for distributed R_DS(on) + current density; **commercial, closed, validated by measurement (claimed)** |
| [2] Synopsys PowerX (formerly Ansys PowerX), vendor pages | vendor claim | 2-D mesh R_DS(on), current density, EM analysis for PowerFETs/PMICs | arbitrary layouts (claimed) | not disclosed | "optimise RDSon" (vendor wording) | not public | an industrial sign-off-class capability exists; the capabilities cannot be verified independently |
| [3] M. L. Kniffin, R. Thoma, J. Victory, "Physical compact modeling of layout dependent metal resistance in integrated LDMOS power devices" | U | closed-form compact equations for layout-dependent metal resistance | large-area LDMOS | analytical metal model + device | – | abstract: numerical simulation and measurement | an analytical counterpart to our sheet FEM; **venue and year must be obtained** |
| [4] P. Gassot, B. Desoete, R. Gillon, D. Bolognesi, M. Tack, "Optimisation of metal connections in lateral DMOS transistors for driving applications", ESSDERC 2003, doi:10.1109/ESSDERC.2003.1256880 | M | FE domain decomposition for on-resistance of arbitrary metal layouts; routing of multi-finger LDMOS drivers | multi-finger LDMOS | metal FE + device | routing variants (abstract) | not stated in the record | **close methodological precedent** (FE metal R_on + layout routing study) |
| [5] A. D. Sagneri, D. I. Anderson, D. J. Perreault, "Optimization of integrated transistors for very high frequency DC-DC converters", IEEE TPEL 28(7):3614–3626, 2013, doi:10.1109/TPEL.2012.2222048 | V | parameterised LDMOS layout (gate interconnect widths, D/S metal width ratio) optimised for converter loss | integrated LDMOS | device + layout parasitics, switching loss | yes (layout parameters; loss −74 %) | yes (integrated process, VHF converter) | layout-parameter optimisation of integrated power transistors **has precedent**; it targets switching loss, not EM-constrained fixed-area DC R_DS(on) |
| [6] S. R. Vemuru, "Layout comparison of MOSFETs with large W/L ratios", Electronics Letters 28(25):2327–2329, 1992, doi:10.1049/el:19921498 | M | layout-style comparison (finger vs waffle) | large W/L MOSFETs | geometric / analytical | style comparison | – | topology alternatives beyond our fixed comb family |
| [7] T. G. Kolda, R. M. Lewis, V. Torczon, "Optimization by direct search: new perspectives on some classical and modern methods", SIAM Review 45(3):385–482, 2003, doi:10.1137/S0036144502428893 | M (one record gives the DOI without the final "3"; check at doi.org) | direct-search theory (pattern / compass search) | – | – | method | – | our search is a compass/pattern search; no convergence claim beyond this theory |
| [8] C. Audet, J. E. Dennis Jr., "Mesh adaptive direct search algorithms for constrained optimization", SIAM J. Optim. 17(1):188–217, 2006, doi:10.1137/040603371 (erratum: SIAM J. Optim. 18(4):1501–1503, 2008) | V | MADS | – | – | method | – | the constrained direct search we did **not** implement (SA-006 states "not MADS") |
| [9] G. Gildenblat et al., "PSP: an advanced surface-potential-based MOSFET model for circuit simulation", IEEE TED 53(9):1979–1993, 2006, doi:10.1109/TED.2005.881006 | V | compact model | – | PSP (used unmodified, IHP card) | – | – | the device model of this project |
| [10] J. R. Black, "Electromigration—a brief survey and some recent results", IEEE TED 16(4):338–347, 1969, doi:10.1109/T-ED.1969.16754 | V | EM lifetime model | – | – | – | – | background: our EM screening uses published limits only; **no lifetime model** |
| [11] IHP-GmbH, IHP-Open-PDK (SG13G2), github.com/IHP-GmbH/IHP-Open-PDK, Apache-2.0; pinned commit 5e6d592 including the process spec Rev. 1.2 and the MOS measurements | V (local copy) | open PDK, KLayout tech, PSP cards, measurement data | – | – | – | measured MOS data (S540/S542) | the technology basis; see Test E |
| [12] KLayout-PEX (kpex), Johannes Kepler University, iic-jku.github.io/klayout-pex-website, GPL-3.0 | M | open parasitic extraction inside KLayout: capacitance engines and a prototype 2.5-D resistance engine ("early stage") | general IC layouts | R/C extraction, no compact-model coupling found | – | none found | nearest open-source KLayout tool; **no coupled MOS R_DS(on), current-density/EM or optimisation found in its documentation** |
| [13] University of Toronto thesis on low-voltage lateral power MOSFET layouts ("hybrid waffle", on-resistance −30 %) | U | layout study | lateral CMOS power MOSFET | – | layout comparison | yes (abstract) | author, year and title must be confirmed (record seen without metadata) |

Requested for verification before any manuscript: full texts of [1], [3], [4] and [13], the DOI of [1], and the confirmed
DOI of [7].

## 3. What is and is not novel

**Not novel in itself.** Each of these has clear precedent ([1]–[8]):
- distributed metal resistance of power transistors;
- FE extraction of on-resistance;
- compact-model coupling;
- a 1-D tapered bus;
- compass/pattern search;
- current-density analysis;
- EM screening against published limits;
- a cut-set (min-cut) capacity argument.

**Candidate contributions**, each with its evidence status:

| candidate | status | why |
|---|---|---|
| A. An open, reproducible KLayout workflow on an open PDK: sheet FEM with explicit vias, the unmodified official PSP via ngspice/OSDI, fixed-current mode, field/EM views and native 2.5D, with independent numerical references (Test C/D) | defensible as a **reproducible engineering contribution / case study** | no open equivalent with compact-model coupling was found ([12] is extraction only); commercial tools ([1], [2]) are closed. This is "not found in a non-exhaustive search", not "first". |
| B. Topology-aware EM coverage for a fixed-area Metal3 family (every required section derived from the geometry, UNKNOWN never PASS) and a capacity proof of infeasibility (drain-side cut set, verified on the GDS) | defensible as a **methodological detail within the case study** | generic idea (max-flow/min-cut), specific application; no general-topology claim |
| C. A scoped, EM-constrained, fixed-area comparison: uniform vs manual taper vs automated (NG50: no gain; NG200: −0.41/−0.46 % vs taper, robust within the numerical budget; 15 mA EM-feasible with margin, where the taper is marginal) | **case-study result** | small effect on a thin-Metal3 test family; not a general optimum (local, budget-limited) |
| D. Measured scalability and transfer (NG10…NG1000 extraction; the NG200 shape transferred to NG1000 −14 % R, EM proven infeasible) | **engineering evidence** | NG1000 coarse mesh, not refined; transfer is not optimisation |
| Physical accuracy of R_DS(on) | **not established** | Test E: SILICON_VALIDATION_NOT_ESTABLISHED; contact segmentation NOT_DEMONSTRATED (Test F) |

**Not supported:** "first", "state of the art", "superior to commercial tools", "publication-ready", silicon accuracy, EM
lifetime, global optimality.

## 4. Positioning and recommended venue (after the review above)

- **Type of paper:** a reproducible open-source engineering paper or case study, with the negative results kept (NG50, the
  infeasibility proofs, physical validation not established).
- **Venues that fit the current evidence:** open-source silicon / PDK and compact-modelling workshops and conferences
  (for example the Free Silicon Conference or the MOS-AK workshops), or a software/methods track.
- **Venues that do not fit yet.** A device or power-electronics venue (ISPSD, IEEE TPEL, IEEE TED) would need at least:
  - the silicon validation of Test E, using the protocol in the SA-007 report;
  - the fair full-stack comparator below;
  - full-text verification of [1], [3], [4] and [13].
- No manuscript is submitted and nothing is published externally.

## 5. Why the thin-Metal3 experiment is a controlled case study, and the missing full-stack comparator

SA-006 varied only Metal3: 0.49 µm, 0.088 Ω/sq. SG13G2 also offers Metal4/Metal5 (0.088 Ω/sq), TopMetal1 (2 µm,
0.018 Ω/sq) and TopMetal2 (3 µm, 0.011 Ω/sq). In a product layout the source and drain buses would use the thick top metals.

**What follows from the NG1000 transfer.**
- The headers dominate R, the transfer gives −14 %, and EM fails by a factor of 22 at I_ref.
- So the thin-Metal3 family is metal-limited by construction.
- Its gains therefore say little about an optimised full-stack design. They show the method on a controlled problem.

**Fair comparator (design only; no layout is generated or optimised in SA-007):**
- **The same device array.** Same active region: identical PCell fingers, Metal1/Metal2 comb and via arrays. Same terminal
  pads and positions, same load definition (fixed I_D per finger, VGS 1.2 V, 27 °C).
- **Candidates:**
  - (i) the SA-006 best thin-Metal3 design;
  - (ii) a uniform full-stack bus: Metal3 → Via3 → Metal4 → … → TopVia2 → TopMetal2 headers, with official via-array rules;
  - (iii) a full-stack bus whose header and stripe widths are optimised under the same EM scope, extended to every layer
    and via level.
- **The same cost metric.** R_DS(on) and P_interconnect at equal current, plus the cost of the metal used: per layer, a
  weighted routing area (e.g. area × layer cost factor), with the weights declared beforehand.
- **Constraints:** the official thick-metal rules (TopMetal width/space/density, TopVia enclosure), the same EM-reference
  limits per layer, and the same EM coverage rule (UNKNOWN never PASS).
- **Outputs:** R, losses, the EM margin per layer, and the metal-area cost. The uncertainty budget is computed as in SA-006.
- **Requirements before it can run:** stack extension of the EM scope to every layer and via level (new code), the
  multi-layer mesh cost at NG200, and a new directive.
