# Academic delivery: KLayout power-transistor resistance extractor (IHP SG13G2)

**Release identifier.** 0.5.0rc7.post1 (19 Dec 2026), integrated academic pre-release candidate; corrected re-publication of 0.5.0rc7 (published 17 Dec 2026, superseded). It adds the accepted
SA-011 Resistance Explorer, SA-012 Device + Metal3 co-design and SA-013 Multilayer & Via co-design to rc6. Release
notes, installation from the ZIP, update of a repository checkout, rollback to rc6 and uninstall:
`docs/release/rc7/RELEASE_NOTES.md` (section 5); readiness and evidence: `docs/release/rc7/`. The rc6 text
below is kept for history and stays valid for the workflows it describes.

**Previous release identifier.** 0.5.0rc6, academic release candidate (tag `v0.5.0rc6`): accepted for publication as a release
candidate, not production-qualified or silicon-validated; independent manual group acceptance was not performed (no
longer a gate, assessor decision of 2026-12-06). rc6 notes: `docs/SA-008/RELEASE_NOTES.md`; verification:
`docs/rc6_hardening/RELEASE_VERIFICATION.md`, `docs/rc6_hardening/release/`. The rc5 text below is kept for history.

**Git.**
- Branch `sa008-release`.
- Delivery tag `v0.5.0rc5` (to resolve it: `git rev-parse v0.5.0rc5`). The earlier `v0.5.0rc1` to `v0.5.0rc4` are kept.
- rc2 added the live layout check after the first user acceptance test.
- rc3 is the urgent release correction (installation, layout awareness, guided configuration, field display):
  `docs/SA-008/RELEASE_CORRECTION.md`.
- rc4 corrects the rc3 user acceptance failures (background extraction, field-view state, vectors at full view,
  compact dialog, instructions): `docs/SA-008/RELEASE_CORRECTION.md`, section 6.
- rc5 contains the Scientific Assessor's rc4 review corrections (acceptance-test A10/A11, wording, overlay after undo) and
  the requested evidence: `docs/SA-008/RELEASE_CORRECTION.md`, section 7.
- Production code last changed in the commit tagged `v0.5.0rc5`.
- Accepted scientific implementation: tag `sa008-implementation` (`38763aa`).
- Earlier milestones: `sa007-implementation` (`cfe2f4f`), `sa006-implementation` (`4d60c3b`).

**What it does.** From a real GDS layout it computes:
- the resistance between two marked terminals (full 2-D solve of the metal stack with vias);
- the on-resistance of NMOS transistors (official LVS + PSP model, coupled to the metal);
- current density, Joule power and EM screening, with native KLayout 2.5D views;
- an optimised Metal3 bus shape for one supported power-switch family.

## 1. Install and launch

| Step | How |
|---|---|
| This PC | `%USERPROFILE%\KLayout\pymacros\PEoC_Probe_Resistance.lym` is the rc3 macro, unchanged in rc4 and rc5 (identical to `resources/PEoC_Probe_Resistance.lym`, replaced on 2026-12-02 to fix the import error); `PEOC_REPO` is set to this folder. Only restart KLayout |
| Install on another PC | 1. Copy `resources/PEoC_Probe_Resistance.lym` into `<KLayout home>\pymacros\` (Windows: `%USERPROFILE%\KLayout\pymacros\`). 2. Set the user variable: `[Environment]::SetEnvironmentVariable('PEOC_REPO', '<project folder>', 'User')` in PowerShell. 3. Restart KLayout. The macro reads `PEOC_REPO` from the process or, on Windows, from the stored user variable, so a KLayout started earlier also finds it |
| Check | Tools menu shows the entry below; opening it shows *Power-transistor resistance extractor 0.5.0rc6*. If the project folder is not found, a message lists what was checked |
| Requirements | KLayout 0.30.x; CPython 3.13 with numpy, scipy, klayout (optimiser worker); the pinned ngspice + PSP runtime for MOSFET mode, checked with `python tools/runtime/verify_psp_runtime.py` |
| Launch | open a layout in KLayout, then **Tools > Power-transistor resistance extractor (passive R, MOSFET R_DS(on), fields, Metal3 optimisation)**. Keep the dialog open: it follows the layouts you open, switch and close |
| Uninstall | delete that one `.lym` file and the `PEOC_REPO` variable |

**This extractor is not the legacy dev6 toolkit.** On this PC, older items remain installed and were left unchanged:
- the older *PEoC Layout Toolkit* (dev6) and several `PEoC_Probes_*` macros in `%USERPROFILE%\KLayout\pymacros`;
- an old copy of the package in `%USERPROFILE%\KLayout\python\klayout_power_switch_extractor` (31 Oct).

Only the Tools entry named above is this release. It loads the code from the project folder; the old package copy in
`KLayout\python` is ignored (since rc3). The ZIP installer in `tools/install/` installs the legacy toolkit, not this extractor.

## 2. Use it

| Task | Where |
|---|---|
| Step-by-step use (extraction, fields, cross-sections, 2.5D, optimisation, troubleshooting) | `docs/SA-008/USER_GUIDE.md` |
| Demonstration (7 parts, 5–10 min, offline) | `docs/SA-008/DEMO_GUIDE.md` |
| Your own acceptance test (20 min, one session) | `docs/SA-008/ACCEPTANCE_TEST.md` |
| Continuous scripted GUI session (14 steps, screenshots) | `docs/SA-008/session/`, `tools/sa008/gui_session.py` |
| Presentation figures F1–F6 | `docs/SA-008/figures/` (raw KLayout renders in `figures/raw/`) |
| GUI screenshots (unedited) | `docs/SA-008/screenshots/raw/` |

## 3. Editable examples (open copies, never the originals)

| Folder | Content |
|---|---|
| `Examples/sa002_demo/` | passive probe example (`drain_bus_probes.gds`; repository checkout only, not in the release ZIP: derived from a layout with unconfirmed redistribution rights) |
| `Examples/library/demo/` | the same with Metal2 widened by 0.1 µm (geometry-change demo; repository checkout only, as above) |
| `Examples/sa003_nmos/` | NMOS 1 and 10 fingers (IHP PCells) |
| `Examples/sa005_benchmarks/` | power switches PS_NG10/50/200/1000 (uniform) and manual tapers |
| `Examples/sa006_results/` | optimised Metal3 designs with provenance `.json` |
| `Examples/library/configs/` | saved extraction and optimiser settings |
| `Examples/README.md` | catalogue and 10 exercises with expected results |

## 4. Principal verified results

| Result | Value | Source |
|---|---|---|
| Passive example; geometry change | 8.171 Ω -> 8.116 Ω | live, `test_f_gui_extract.json` |
| NMOS NG1 at V_DS 0.1 V, V_GS 1.2 V | R_DS(on) = 141.5 Ω, I_D = 706.5 µA | live, `test_f_gui_extract.json` |
| Independent references | R and fields within 1e-3 of analytic and own finite-volume solutions; partial-cut current 0.095 % | `docs/SA-007/REPORT.md`, `docs/SA-008/REPORT.md` |
| PS_NG50 optimisation (this release, 8 evaluations) | 3.3415 -> 3.2794 Ω at 30 mA | `docs/SA-008/figures/F2_current_density_uniform_vs_optimised.png` |
| PS_NG200 automated (Elow2) at 120 mA | −5.35 % vs uniform, −0.464 % vs manual taper (439× numerical budget) | frozen SA-006, F5 |
| PS_NG200 EM at 15 mA | 0.769 (PASS in scope) vs manual 0.969, uniform 1.078 FAIL | frozen SA-006, F6 |
| PS_NG50 automated vs manual | 0.051 % worse (negative result) | frozen SA-006, F5 |
| PS_NG1000 transfer at 600 mA | −14.6 % vs uniform, coarse mesh; EM proven infeasible | frozen SA-006, F5 |
| Metal3 capacity proof | 26.78 / 26.78 / 26.87 mA (NG50 / NG200 / NG1000) | `docs/SA-008/evidence/test_d_capacity_proof.json` |
| Full regression | 500 / 500 passed (PSP runtime required) | `docs/SA-008/evidence/test_i_full_regression.json` |

## 5. Known limitations

**Scientific.**
- Not silicon-validated.
- The contact/diffusion reference plane is unresolved.
- Metal1 contact-segmentation convergence is not demonstrated.
- Contact EM is not modelled.
- EM is a screening at 105 °C / 11 years / DC, not a lifetime or sign-off check.
- No electrothermal coupling.
- Optimisation covers only the PS_NG family, with a bounded budget and local results.
- NG1000 is a coarse-mesh transfer.
- No layout is fabrication-ready.

**Software.**
- Passive and MOSFET extraction run in the KLayout process: seconds for the examples, with no cancel.
- Only the optimiser runs in a separate, cancellable process.
- Native 2.5D needs OpenGL.
- Only sg13_lv_nmos devices are supported.
- High-DPI was tested only at this PC's 175 % scaling.
- No new installer was built; the ZIP installer still installs the legacy app.

## 6. Scientific record

| Document | Content |
|---|---|
| `docs/SA-008/REPORT.md` | release consolidation: Tests A–J, findings, limitations |
| `docs/SA-008/ERRATA.md` | corrections after the SA-008 review |
| `docs/SA-008/RELEASE_CORRECTION.md` | rc3, rc4 (section 6) and rc5 (section 7): root causes, corrections, verification, limitations |
| `docs/SA-008/RELEASE_NOTES.md` | changes, compatibility, rollback |
| `docs/SA-007/REPORT.md` | independent validation, prior art, Kelvin protocol |
| `docs/SA-006/REPORT.md` | Metal3 optimisation results (with SA-007 errata) |
| `docs/SA-001/README.md`, `docs/SA-002/REPORT.md` to `docs/SA-005/REPORT.md` | earlier milestones (SA-001 is a baseline audit without a REPORT.md) |
| `docs/ai/STATUS.md` | project status |
