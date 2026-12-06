# SA-010 — Scientific Assessor pilot decision

Reviewed package: `SA-010_pilot_review.zip`, manifest revision `dba2ecd14f4a5ffaa1f44e7f020e4bf8dff4b4ad`, based on `6959fc6`.

## Decision

Accept the bounded electrical pilot as a scientific experiment within the declared nominal model. Close the Metal3-only electrical campaign. Do not run the proposed 12-seed campaign, sheet-resistance headroom experiment, extra replication or any new electrical simulations under SA-010 without separate explicit approval. Do not promote method C to the production default, claim general superiority, or tag/push a release. This is pilot acceptance, not full production/GUI acceptance of every original SA-010 deliverable.

## Independent evidence

All 38 manifest-listed files match SHA-256 and length. The frozen split digest matches the amended preregistration. The NG50 geometry split is 85/28/29 and NG200 71/23/25, disjoint with the uniform anchor excluded. All six search histories contain 20 successful recorded candidate evaluations. Six fine finalists per case are recorded. Sixteen analytical reference tests passed in the assessor environment using the submitted physics_reference module and analytic.py from the accepted 6959fc6 bundle. No native KLayout/PSP rerun, complete SA-010 Git history verification, full regression, or full candidate GDS/DRC/LVS audit was performed. The package does not include every raw search ledger/cache record, so the all-180-record invariant assertion is developer-reported rather than independently reconstructed.

Fine mesh h=0.075 um, fixed 30/120 mA, VGS=1.2 V, VBS=0, 27 C, nominal profile:

| Design | NG50 ohm | NG200 ohm |
|---|---:|---:|
| Common start | 3.277231853419 | 1.105492489397 |
| Best new A | 3.280264339523 | 1.107303467832 |
| B | 3.275274328420 | 1.101366207436 |
| C | 3.272754368517 | 1.099188975030 |
| Manual | 3.279136038329 | 1.110642836859 |

A retains the common start. C beats B by 2.519960 / 2.177232 mOhm (0.07694 / 0.19768 percent); direct paired coarse/fine differences in this contrast are 0.001802 / 0.015961 mOhm. These are empirical mesh-sensitivity indicators, not certified error bounds. One electrical seed does not support a general statistical ranking.

## Bounded closeout (records and documentation only)

1. Correct EM reporting: the fine NG200 rows have raw `EM_UNKNOWN`, 104 unknown required checks, and known Metal3 utilisation above 1 (C=6.068868). Distinguish the raw aggregate status from demonstrated violations and the separately revalidated family infeasibility proof. At low current report the coarse evaluated scope only, not a fine-mesh or full-device reliability pass. NG50 maximum overall utilisation near 1.92 is not its Metal3 maximum; report both. Do not change EM semantics or solver code in this closeout.
2. Distinguish historical best resistance (NG50 R1/R2/Elow2 alias, historical fine value 3.280816; NG200 Elow2 = common start) from Eref2 (minimum-violation reference). A's best new candidate is worse, its retained incumbent is unchanged.
3. Correct energy bookkeeping: R_energy_total = R_DS_on + (P_G + P_B)/I_D^2 under inward sign convention. Record the signed correction where raw terminal data exist. The approximate 7.9% and 27.8% M3 fractions are present-state power-equivalent shares, not rigorous headroom ceilings for a nonlinear coupled model. Near-lossless hypothetical material experiments are sensitivity studies, not attainable fixed-area shape bounds. Avoid mixed-fidelity causal comparisons for component losses; label coarse uniform vs fine finalists, or use already retained matched mesh records.
4. Qualify design-space dominance as a plausible engineering interpretation, not a proven global optimum or exhaustion of search. Report B's weak local direction predictor and C's negative analytical result; GP coverage is 17/18 within 2 SD per case, not evidence of population calibration. 19 fits per case, 18 chosen solves per case. Historical labels select GP target form (offline validation); call this common-seed, no historical training-label warm-start, rather than a fully history-blind cold start. No claim that B/C are globally optimal.
5. Clarify budget units: 120 search candidate evaluations, each with two requested operating points, not 120 individual nonlinear bias solves. Report actual initialisation and fine costs and do not double count reused initial results; preserve interrupted-run logs. Resolve the 180-record count from retained raw records and distinguish aliases/cache copies and unique geometries. Preserve per-candidate provenance, geometry vectors/hash, invariants, terminal/KCL/energy residuals, finalists, DRC/LVS evidence if already available, raw ledger/cache and test logs. If unavailable, explicitly label missing; no expensive reruns authorised. Keep work outside OneDrive and scratch policy.
6. Record exact limitations: no robustness across process/bias/temperature, no new final full regression or GUI integration evidence in review package; production integration deferred. Do not relabel pilot as released. Preserve all prior tags and evidence. Closeout can run alongside next checkpoint planning; it need not block new research.

## Roadmap decision

Authorise SA-011 Checkpoint 1 now (planning/audit and small analytical references per directive, not expensive campaign), on a separate branch from an accepted compatible baseline. Do not silently merge experimental SA-010 code or rc6 branch. Prioritise passive finite-contact resistance exploration and physically admissible terminal configurations. A single terminal pair and multiple taps with equal external reference planes and access resources are different experiments. Revalidate feasibility and EM constraints for any changed topology. Before SA-012's pilot, audit legal finger organisations and matched area/terminal/width constraints. Fixed W_total and L_ch keep the ideal first-order channel term approximately unchanged; fixed-width finger reorganisation targets access losses and debiasing, not automatically the dominant intrinsic resistance. A separately authorised fixed-footprint, variable-total-width study with R_ON*A, gate charge/capacitance and device reliability constraints may target intrinsic resistance; do not claim dynamic performance without models. Future multilayer/via co-design is a high-priority lever. Use the best simple physics-guided strategy and keep GP optional/experimental until meaningful reproducible advantage is established. SA-010 experimental methods may be reused after scoped verification, without claiming release readiness.

## Release

Complete rc6 GUI hardening and hands-on group acceptance independently. No automatic release candidate, tag, remote push or production integration from this decision. Public documentation may report SA-010 as an experimental one-seed study after the factual closeout, with nominal conditions and infeasible EM scope prominently stated.
