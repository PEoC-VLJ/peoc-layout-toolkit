# SA-011 errata (final passive acceptance closeout)

Decision: `docs/directives/SA-011_final_passive_acceptance.md`. The original records stay unchanged. Each correction
is a new versioned record, a corrected document statement or a code fix, and is listed here.

## E1. Richardson extrapolation sign (decision s.2)

- **Defect.** `tools/sa011/cp3_campaign.py` (commits 0e21694 to 3291133) computed
  `R_inf = R_fine + (R_medium − R_fine)/(r**p − 1)`. The correction had the wrong sign. The observed order p and every
  raw resistance were correct.
- **Correct formula** (r = 2):
  `p = log2(|(R_c − R_m)/(R_m − R_f)|)`, `R_inf = R_f + (R_f − R_m)/(2**p − 1)`.
- **Fix.**
  - `klayout_power_switch_extractor/explorer/convergence.py` holds the correct helper. `cp3_campaign.py` now calls it.
  - `tests/test_sa011_convergence.py` checks it on exact `R_inf + C·h^p` sequences, on the assessor's reference values
    and on unresolved cases.
- **Corrected record:** `checkpoint3/closeout_corrected_v2.json`. It supersedes only the derived fields of
  `checkpoint3/closeout.json` (sha256 f15e5041…e396), which is kept byte-identical. No electrical rerun.
- **Scope check.**
  - CP1 has no extrapolation.
  - The CP2 FVM reference values come from `tools/sa009/fvm_reference.richardson`, which uses the correct sign. The
    FVM references 2.2627393 Ω and 0.3596144 Ω are unaffected.
  - Only the CP3 closeout extrapolations were affected.

| Fixture, pair | p | R_inf original (Ω) | R_inf corrected (Ω) | Corrected vs FVM |
|---|---|---|---|---|
| Three-cut A–B | 1.48489 | 2.2615174 | **2.2623942** | **−0.0153 %** (was −0.054 %) |
| Three-cut A–top_9.1 | 1.46960 | 2.1507017 | 2.1514900 | no FVM reference |
| Three-cut m5_2.6–B | 1.58374 | 2.0964436 | 2.0970602 | no FVM reference |
| Three-cut m5_3.9–top_6.5 | 1.51745 | 1.8412404 | 1.8418035 | no FVM reference |
| Three-cut m5_6.5–top_3.9 | — | UNRESOLVED | UNRESOLVED (fine level FAILED) | — |
| L-path A–B | 1.15827 | 0.3593625 | **0.3596375** | **+0.0064 %** (was −0.070 %) |
| L-path A–x1 | 0.91980 | 0.1028690 | 0.1031994 | no FVM reference |
| L-path A–x2 | 1.23348 | 0.2784098 | 0.2788209 | no FVM reference |
| L-path B–x1 | 1.05220 | 0.2489059 | 0.2494959 | no FVM reference |
| L-path B–x2 | 1.34308 | 0.0790447 | 0.0791858 | no FVM reference |
| L-path x1–x2 | 1.13229 | 0.1679596 | 0.1686729 | no FVM reference |

The finest-level comparisons (three-cut −0.035 %, L-path −0.032 %) are measured values and are unchanged. Row D stays
PASS: both measured and extrapolated values are within the 0.5 % target. The extrapolations remain empirical estimates,
not error bounds.

## E2. Invalid JSON in `checkpoint3/regression/summary.json` (decision s.3)

- **Defect.** Windows paths were written with unescaped backslashes (`\P`, …), so the file was not valid JSON.
- **Fix.** The file was rewritten with `json.dumps`. Values and test counts are unchanged, and a `serialisation_correction`
  note was added. The JUnit XML is untouched.
- **Check.** `tools/sa011/check_package_parse.py` parses every JSON and XML file of the review package.

## E3. User guide: candidate layers vs electrical domain (decision s.4)

- **Defect (documentation only).** `USER_GUIDE.md` said: "Only these layers and their vias are meshed."
- **Actual behaviour.**
  - The candidate-search layer filter only selects where candidates are placed.
  - The electrical domain is every conductor island of every profile layer, joined by every profile cut, in the
    connected components that hold a candidate.
- **Evidence.** `closeout/layer_domain.json` and `tests/test_sa011_layer_domain.py`:
  - Synthetic SG13G2 case: a Metal1 strip with a parallel Metal2 strip and 2 × 6 Via1, and two Metal1 footprints.
  - Filters [Metal1] and [Metal1, Metal2] give the same operator identity and the same R, 1.4066398 Ω.
  - Metal2 and 12 vias are meshed. The Metal1-only reference layout gives 2.0393593 Ω.
- **Fix.** Guide corrected. No code change: a restricted electrical domain is not offered.

## E4. Explorer panel layout and inherited statements (decision s.5)

- **Defect (UI only).** In KLayout's Python binding, a layout object with no remaining Python reference is deleted. The
  Explorer panel created its row layouts as locals, so after construction the buttons lost their layout:
  - every button fell back to the default 640 × 480 geometry, stacked at one position;
  - the panel showed a large blank area.
  
  This is the blank area in the CP3 panel screenshots. Evidence: `closeout/gui_usability/run1_before_layout_fix/`,
  where Discover, Preflight, Evaluate, Cancel, Draw, Verify, Show field, Save, Load and Export all measure 640 × 480.
- **Second finding.** Explorer mode still showed the manual-mode operating-point line. The profile note listed general
  profile capabilities (EM rules, MOSFET model) without saying that the Explorer does not use them.
- **Fix.**
  - `ui/explorer_panel.py` keeps every layout object.
  - In Explorer mode, `ui/probe_tool.py` shows an Explorer scope line: no device operating point, no semiconductor
    conduction and no EM evaluation.
  - `ui/explorer_logic.explorer_capability_text` separates what the Explorer implements from general profile
    capabilities.
  - Manual mode is unchanged.
- **Evidence.** `closeout/gui_usability/`: all buttons laid out, every listed control reachable in the scroll viewport,
  and window renders of each control group.
