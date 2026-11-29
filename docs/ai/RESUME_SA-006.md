# SA-006 resume checkpoint (historical)

SA-006 was completed and tagged `sa006-implementation` on 2026-11-29; see docs/SA-006/REPORT.md and docs/ai/STATUS.md.
The checkpoint instructions below are kept for the record.


(At checkpoint time, 2026-11-29 morning: SA-006 in progress, not tagged.)
Directives: `docs/directives/SA-006.md` and `docs/directives/SA-006-interim.md` (assessor interim observations 1-6).

## Done (do NOT recompute)
- Implementation: `klayout_power_switch_extractor/optimisation/` (analytic, geometry, em_scope, evaluate, search, workflow,
  provenance), KLayout tab `ui/optimiser_panel.py`; tests `tests/test_sa006_*.py` (analytic, geometry, em, search, mos).
- Declaration (frozen before the searches): `docs/SA-006/evidence/declaration.json`. Never regenerate (declare.py refuses).
- All 8 searches finished: `docs/SA-006/evidence/search_PS_NG{50,200}_{R1,R2,Eref2,Elow2}.json`.
  Superseded (defective stage-2 moves) run kept as `superseded_search_PS_NG50_R2_uniform_compensation.json`.
- Candidate cache: `validation/sa006/PS_NG50/cache` (143 geometries), `validation/sa006/PS_NG200/cache` (120). Git-ignored: keep the folder.
- Finalist GDS + provenance: `Examples/sa006_results/PS_NG{50,200}_*.gds/.json`; `finalists_PS_NG{50,200}.json` (aliases: NG50 R2, Elow2 = R1).
- PS_NG50 verification complete: `drc_lvs_PS_NG50.json`, `verify_mesh_PS_NG50.json` (0.15/0.1/0.075), `verify_bias_PS_NG50.json`,
  `test_i_uncertainty_PS_NG50.json` (R1 vs taper: WORSE -0.05 %; vs uniform +1.88 % robust).
- PS_NG200: `drc_lvs_PS_NG200.json` (6 layouts clean, LVS match); `verify_mesh_PS_NG200.json` partial (uniform@0.15, uniform@0.1 done).
- Test B evidence `test_b_analytic.json`; archive aggregates `archive_summary.json`.
- GUI demo ran (`test_l_klayout_demo_log.json`, screenshots) but must be RE-RUN once (rendering fixes committed after it).

## Remaining (in this order; every step is resumable and skips completed results)
1. NG200 light verification (h 0.15; ~3-4 h):
   `python tools/sa006/verify.py PS_NG200 coupled,bias,sens > validation/sa006/verify_PS_NG200_light.log 2>&1`
2. NG200 mesh refinement then NG1000 transfer (heavy, ~5 GB each; run ALONE or next to step 1 only; ~3-4 h + ~1 h):
   `python tools/sa006/verify.py PS_NG200 mesh > validation/sa006/verify_PS_NG200_mesh.log 2>&1`
   `python tools/sa006/verify.py PS_NG1000 transfer > validation/sa006/transfer_PS_NG1000.log 2>&1`
3. Analysis (seconds): `python tools/sa006/uncertainty.py PS_NG200 PS_NG50`, `python tools/sa006/baselines.py`,
   `python tools/sa006/archive_summary.py`. Interim point 4: the NG200 R1/R2 lead over the taper (~0.2 %) is claimed only if
   the verdict in `test_i_uncertainty_PS_NG200.json` exceeds the budget (else NUMERICALLY_INCONCLUSIVE).
4. GUI demo re-run (~10 min, KLayout window opens):
   `rm -rf validation/sa006/gui_demo docs/SA-006/screenshots/*.png` then
   `PEOC_PYTHON='C:\Python313\python.exe' "$APPDATA/KLayout/klayout_app.exe" -e -rm tools/sa006/klayout_demo.py`
5. Full regression (Test A, ~30 min, background): `python tools/sa006/acceptance.py`
6. Report `docs/SA-006/REPORT.md` (tables: `python tools/sa006/report_tables.py`), including the full cut-set derivation
   (interim point 3), comb-modified counts from `archive_summary.json` (point 2), best-R / best-feasible / min-violation kept
   separate (point 5). Update STATUS.md, commit, then tag `sa006-implementation`. Do not push.

## Rules for resuming
- Do not edit files listed in `optimisation/evaluate.py` CODE_FILES: that invalidates the cache (all searches would re-solve).
- Do not rerun `campaign.py` or `declare.py`: searches and declaration are final.
- Machine memory is shared with other applications (~6 GB free observed): do not run two heavy (h 0.075 / NG1000) jobs at once.
