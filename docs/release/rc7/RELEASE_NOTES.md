# Release notes: 0.5.0rc7 (integrated academic pre-release candidate)

**Status: prepared, under assessor review, NOT RELEASED.** There is no `v0.5.0rc7` tag and no GitHub Release yet. Until
publication, the latest published candidate is 0.5.0rc6. Research use only. Not production-qualified, not
silicon-validated, not an official university or foundry product. Verification is automated and scripted; independent
manual group acceptance was not performed (not a release gate).

## 1. What is in rc7

| Workflow (Workflow selector / tab) | Scope | Since |
|---|---|---|
| Manual probes (default) | Passive R between marker terminals; MOSFET R_DS(on) with the official SG13G2 LVS and unmodified PSP103; fields, EM screening, native 2.5D | rc1–rc6 |
| Metal3 optimisation (tab) | Bounded, deterministic, fixed-area Metal3 shape search for the PS_NG comb/header family | rc1–rc6 |
| Resistance Explorer | Passive candidate search on one common mesh; PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL; effective resistance from a full voltage solve (never shortest path) | **new (SA-011)** |
| Device + Metal3 co-design | Finger organisation + Metal3 bus for the verified SG13G2 LV NMOS PS_NG50 generator family; matched-current nonlinear evaluation; exact-geometry DRC/LVS status | **new (SA-012)** |
| Multilayer & Via co-design | Metal1/Via1/Metal2/Via2 recipes for two audited references (O50_B, O25_taper); Contract A (fixed resources) and Contract B (expanded resources) kept apart; separate R and EM rankings; labelled sensitivities; non-destructive export | **new (SA-013)** |

Unchanged from rc6: the GF180MCU passive profile and user-defined passive profiles (passive R/K/J only; EM, 2.5D, MOSFET
and optimisation NOT_AVAILABLE).

## 2. Statuses and scope rules shown by the new workflows

- **Fixed vs expanded resources.** Contract A keeps every layer and via budget of the reference. Contract B adds metal or
  vias up to frozen per-layer and per-net limits. A Contract B improvement is bought with resources and is never
  presented as an equal-resource improvement.
- **NOT_REPRESENTABLE.** The generated geometry is construction-legal, but the solver's contact model cannot represent it.
  Example: a Via1 landing that touches two contact groups. Such a candidate is never evaluated, and its electrical
  performance is *undetermined*. This does not mean it is physically infeasible.
- **EM_FAIL / EM_UNKNOWN.** EM_FAIL: at least one evaluable check exceeds the reference limit. EM_UNKNOWN: a required
  check could not be evaluated (for example, coverage mismatch). Neither is ever ranked or counted as a pass. EM is a
  scoped DC screen with published reference limits, not a reliability sign-off.
- **DRC/LVS.** Only geometries whose exact bytes (SHA-256) have a pinned verification record are VERIFIED. Newly
  generated candidates are NOT_VERIFIED until the pinned decks have run.
- **Sensitivity categories.**

| Category | Meaning |
|---|---|
| Exact passive | Exact for linear passive networks; not applicable to the MOSFET operating point |
| Frozen-current screening (P/I²) | Approximate; for Metal1 it is 5.8 % low at the verified point |
| Nonlinear VERIFIED | Only dR_DS(on)/d ln ρ_Metal1 at the O25 reference, 30 mA, h 0.075 µm: adjoint 0.025126 Ω vs central finite difference 0.025135 Ω (0.037 %). Single bracket, local parameter, numerically approximated Jacobian |
| Nonlinear PROVISIONAL | All other adjoint values (Metal2, Metal3, vias, other points) |

  There is no geometric shape derivative and no demonstrated optimisation-efficiency advantage. Loss-density maps are
  not sensitivity maps.
- **SA-010 Gaussian-process search** stays experimental. Its code is present only as research tooling, used to
  reconstruct one historical reference geometry. It is not a default, not exposed as a GUI optimiser, and not accepted
  general-purpose optimisation.
- **Accounting.** The co-design workflows run operational jobs only. The closed scientific ledgers of SA-012/SA-013 are
  read-only.

## 3. Restrictions (unchanged scientific limits)

- Technology: IHP SG13G2 (spec Rev. 1.2, PDK 5e6d592). Device: `sg13_lv_nmos` only. Operating point: static DC, typical
  corner, 27 °C (co-design: V_GS 1.2 V, 30 mA and 3.75 mA).
- Co-design: only the verified PS_NG50 family (SA-012) and the two audited references with six recipes (SA-013).
  Arbitrary layouts are not regenerated.
- Contact/diffusion reference plane unresolved; contact level NOT_MODELLED; Metal1 contact-segmentation convergence not
  demonstrated; junction regions have no applicable EM rule.
- Isolated device test cells only: no chip-level density/fill, no fabrication readiness, no silicon validation.
- SA-013 findings: O50 Contract A was negative (+0.72 mΩ), which does not show global optimality. O25 Contract A is
  undetermined (NOT_REPRESENTABLE). Contract B gives −60 to −61 mΩ (O50) and −28 to −32 mΩ (O25) with added resources.
  Whether the effects add up is NOT RESOLVED.

## 4. Distribution contents and exclusions

The source ZIP `peoc-layout-toolkit-0.5.0rc7.zip` contains the committed source tree of the release-preparation commit,
byte-identical to git, with these exceptions. The exceptions stay in the private repository.

| Excluded | Why | Effect |
|---|---|---|
| `Examples/1.gds`, `Examples/inverter.gds` and 3 layouts derived from `1.gds` (incl. `Examples/sa002_demo/drain_bus_probes.gds`, `Examples/library/demo/drain_bus_probes_metal2_plus_0p1um.gds`) | redistribution rights UNCONFIRMED | The passive "Load verified settings" demonstration (README quick start, SA-008 demo/acceptance guides) needs the repository checkout. With the ZIP, use `Examples/sa005_benchmarks/PS_NG50.gds` (MOSFET mode, Metal3 optimisation), the Resistance Explorer, or the two co-design workflows. 14 test files read these layouts or excluded records and need the repository checkout (listed in the release manifest) |
| Review and archive ZIPs under `docs/` (SA-009 … SA-013) | historical archives | none (no code or test reads them) |
| Committed files that contain private machine paths or host names: 229 files, mostly historical evidence records (raw JSON, logs, session records), plus 7 documents: `docs/SA-009/REPORT.md`, `docs/BACKEND_SETUP.md`, `docs/DEV5_INSTALL.md`, `docs/MOS_PEX_ARCHITECTURE.md`, `docs/TESTING_KLAYOUT.md`, `docs/migration/MIGRATION_REPORT.md`, `docs/migration/REPOSITORY_INTEGRATION_REPORT.md`; also 6 developer scripts in `tools/backend/` with a hard-coded local path, the SA-003/SA-005 generation records and 4 saved field mappings in `Examples/library/current_density/` | privacy | None of them is read by the plug-in or linked from the user documents. The SA-009 report and the developer setup notes are available in the private repository. Exception, kept and disclosed as an open item: the 10 provenance sidecars `Examples/sa006_results/*.json`, which the Metal3-optimisation library examples need at run time. Full list: `release-manifest.json` |

**Licences.** The distribution is not exclusively Apache-2.0. Project code and documentation are Apache-2.0 (`LICENSE`,
`NOTICE`). The vendored IHP PDK subsets are Apache-2.0. `pycell4klayout-api` and 11 PCell callback files are GPL-3.0,
shipped unmodified with source and licence. `pypreprocessor` is MIT. The PSP103/JUNCAP model source carries the Si2 CMC
in-code licence. Details: `third_party/THIRD_PARTY_NOTICES.md`; inventory: `docs/release/rc7/licence_inventory.json`.

## 5. Install, upgrade, rollback, uninstall (Windows; after publication)

Requirements: KLayout 0.30.x (reference 0.30.12, embedded Python 3.11 with numpy/scipy); CPython ≥ 3.10 (reference
3.13) with numpy, scipy, klayout for the background workers; for MOSFET mode, the pinned ngspice + PSP runtime
(`docs/runtime/BOOTSTRAP.md`). Check the runtime with `python tools/runtime/verify_psp_runtime.py`; it must report
`AVAILABLE`.

**Fresh install**
1. Check the downloads: `Get-FileHash` must equal `SHA256SUMS.txt` for the ZIP, the macro and `release-manifest.json`.
2. Extract the ZIP to a permanent folder, for example `C:\PEoC\peoc-layout-toolkit-0.5.0rc7`.
3. Close KLayout. Back up any existing `%USERPROFILE%\KLayout\pymacros\PEoC_Probe_Resistance.lym`, then copy the
   macro there.
4. `[Environment]::SetEnvironmentVariable('PEOC_REPO', 'C:\PEoC\peoc-layout-toolkit-0.5.0rc7', 'User')`
5. Start KLayout. The dialog title under **Tools > Power-transistor resistance extractor …** reads
   *Power-transistor resistance extractor 0.5.0rc7*. The Workflow selector lists four workflows. The fifth, Metal3
   optimisation, is a tab.

**Upgrade from rc6.** Steps 1–4 for a new folder; keep the rc6 folder. The macro file is byte-identical to rc6's, so
pointing `PEOC_REPO` at the rc7 folder is the actual switch. KLayout settings (window geometry, `peoc-extractor-window`) and the co-design operational job records (`~/.peoc/codesign/`) are kept.

**Rollback to rc6.** Point `PEOC_REPO` back at the rc6 folder (or a checkout of `v0.5.0rc6`) and restart KLayout. The
title then reads 0.5.0rc6.

**Uninstall.** Delete the macro file and the `PEOC_REPO` user variable, then delete the extracted folder.

**Collaborators with a repository clone** (private repository access) update without the ZIP:

```powershell
git -C C:\GitHub\peoc-layout-toolkit status --short      # must be empty
git -C C:\GitHub\peoc-layout-toolkit pull --ff-only origin develop
```

Then restart KLayout. The repository clone also contains the excluded demonstration layouts. Steps for `PEOC_REPO`, the
macro and the runtime: `docs/SA-013/pilot/TEAM_ACCESS.md`.

## 6. Verification

- Full regression on `4b1bf2c` (SA-013 final): 956 passed + 8 subtests; 0 failed, errors or skipped; PSP AVAILABLE.
- Integration tests on develop: 275 passed + 8 subtests.
- Release-specific checks (version consistency, distribution closure for all five workflows, packaging and licence
  inventory, install/upgrade/rollback/uninstall in disposable KLayout homes, workflow launch checks, PSP runtime):
  `docs/release/rc7/RC7_RELEASE_READINESS.md`.
- No solver, PSP, profile value, scientific algorithm or optimiser change for the release.
