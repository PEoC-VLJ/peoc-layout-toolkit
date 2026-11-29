# SA-007 research tables (regenerated from frozen records by tools/sa007/figures_tables.py)


**Table 1-PS_NG50.** R_DS(on) [ohm] and scoped EM screening at fixed drain current, VGS 1.2 V, mos_tt, 27 C, h = 0.075 um, partitioned backend; I_ref = 30 mA, I_low = 3.75 mA. EM = published SG13G2 Rev. 1.2 reference limits within the declared scope (not reliability). Aliases: NG50 R2 = Elow2 = R1.

| layout | R @ I_ref | vs taper | EM @ I_ref (max util) | R @ I_low | EM @ I_low (max util) |
|---|---|---|---|---|---|
| uniform | 3.343800 | +1.972 % | EM_FAIL (2.047) | 3.127710 | EM_PASS_IN_DECLARED_SCOPE (0.256) |
| taper_SA005 | 3.279135 | +0.000 % | EM_FAIL (1.920) | 3.066870 | EM_PASS_IN_DECLARED_SCOPE (0.240) |
| R1 | 3.280816 | +0.051 % | EM_FAIL (1.919) | 3.068452 | EM_PASS_IN_DECLARED_SCOPE (0.239) |
| Eref2 | 3.293907 | +0.450 % | EM_FAIL (1.918) | 3.080774 | EM_PASS_IN_DECLARED_SCOPE (0.239) |

**Table 1-PS_NG200.** R_DS(on) [ohm] and scoped EM screening at fixed drain current, VGS 1.2 V, mos_tt, 27 C, h = 0.075 um, partitioned backend; I_ref = 120 mA, I_low = 15 mA. EM = published SG13G2 Rev. 1.2 reference limits within the declared scope (not reliability). Aliases: NG50 R2 = Elow2 = R1.

| layout | R @ I_ref | vs taper | EM @ I_ref (max util) | R @ I_low | EM @ I_low (max util) |
|---|---|---|---|---|---|
| uniform | 1.167984 | +5.163 % | EM_FAIL (8.621) | 1.093248 | EM_FAIL (1.078) |
| taper_SA005 | 1.110642 | +0.000 % | EM_FAIL (7.756) | 1.039626 | EM_PASS_IN_DECLARED_SCOPE (0.969) |
| R1 | 1.108393 | -0.203 % | EM_FAIL (7.711) | 1.037519 | EM_PASS_IN_DECLARED_SCOPE (0.964) |
| R2 | 1.106104 | -0.409 % | EM_FAIL (6.150) | 1.035377 | EM_PASS_IN_DECLARED_SCOPE (0.769) |
| Elow2 | 1.105492 | -0.464 % | EM_FAIL (6.156) | 1.034803 | EM_PASS_IN_DECLARED_SCOPE (0.769) |
| Eref2 | 1.110719 | +0.007 % | EM_FAIL (5.289) | 1.039695 | EM_PASS_IN_DECLARED_SCOPE (0.660) |

**Table 2.** Improvement vs the SA-005 manual taper, paired empirical budget (mesh + reference + setpoint + area proxy; not a confidence interval), h 0.075 um. Physical-model uncertainty is NOT included.

| comparison | improvement | budget | ratio | verdict |
|---|---|---|---|---|
| PS_NG50:R1_vs_taper_SA005@I_ref | -0.0512 % | 0.00075 % | -68.8 | WORSE |
| PS_NG50:Eref2_vs_taper_SA005@I_ref | -0.4505 % | 0.00668 % | -67.5 | WORSE |
| PS_NG50:R1_vs_taper_SA005@I_low | -0.0516 % | 0.00075 % | -68.7 | WORSE |
| PS_NG50:Eref2_vs_taper_SA005@I_low | -0.4534 % | 0.00670 % | -67.7 | WORSE |
| PS_NG200:R1_vs_taper_SA005@I_ref | +0.2026 % | 0.00123 % | 165.0 | IMPROVEMENT_ROBUST |
| PS_NG200:R2_vs_taper_SA005@I_ref | +0.4086 % | 0.00081 % | 504.0 | IMPROVEMENT_ROBUST |
| PS_NG200:Eref2_vs_taper_SA005@I_ref | -0.0069 % | 0.00085 % | -8.2 | WORSE |
| PS_NG200:Elow2_vs_taper_SA005@I_ref | +0.4637 % | 0.00106 % | 439.2 | IMPROVEMENT_ROBUST |
| PS_NG200:R1_vs_taper_SA005@I_low | +0.2027 % | 0.00123 % | 165.2 | IMPROVEMENT_ROBUST |
| PS_NG200:R2_vs_taper_SA005@I_low | +0.4088 % | 0.00081 % | 503.3 | IMPROVEMENT_ROBUST |
| PS_NG200:Eref2_vs_taper_SA005@I_low | -0.0066 % | 0.00084 % | -7.8 | WORSE |
| PS_NG200:Elow2_vs_taper_SA005@I_low | +0.4639 % | 0.00105 % | 441.3 | IMPROVEMENT_ROBUST |

**Table 3.** PS_NG200 one-at-a-time scenarios (nominal + 12), h = 0.15 um (NOT the 0.075 um finalist mesh), 120 mA for R, 15 mA for EM; scenarios are not statistics; 125 C rows use reference EM limits.

| scenario | R2 vs taper | Elow2 vs taper | EM 15 mA taper | EM 15 mA Elow2 |
|---|---|---|---|---|
| nominal | +0.409 % | +0.468 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| Metal3_Rs_max | +0.555 % | +0.642 % | EM_PASS_IN_DECLARED_SCOPE 0.997 | EM_PASS_IN_DECLARED_SCOPE 0.792 |
| Metal3_Rs_min | +0.259 % | +0.286 % | EM_PASS_IN_DECLARED_SCOPE 0.943 | EM_PASS_IN_DECLARED_SCOPE 0.748 |
| T125C_BEOL_reference | +0.360 % | +0.412 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| T125C_BEOL_tc1 | +0.498 % | +0.574 % | EM_PASS_IN_DECLARED_SCOPE 0.993 | EM_PASS_IN_DECLARED_SCOPE 0.788 |
| Via1_R_max | +0.394 % | +0.450 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| Via1_R_min | +0.415 % | +0.474 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| Via2_R_max | +0.188 % | +0.193 % | EM_PASS_IN_DECLARED_SCOPE 0.905 | EM_PASS_IN_DECLARED_SCOPE 0.720 |
| Via2_R_min | +0.509 % | +0.590 % | EM_FAIL 1.010 | EM_PASS_IN_DECLARED_SCOPE 0.801 |
| corner_mos_ff | +0.410 % | +0.468 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| corner_mos_fs | +0.410 % | +0.468 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| corner_mos_sf | +0.404 % | +0.462 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |
| corner_mos_ss | +0.399 % | +0.455 % | EM_PASS_IN_DECLARED_SCOPE 0.973 | EM_PASS_IN_DECLARED_SCOPE 0.772 |

**Table 4.** PS_NG1000 transfer of NG200 shape rules: coarse mesh h = 0.15 um, NOT refined; R at 600 / 75 mA; EM capacity proof (drain cut set): capacity 26.87 mA -> INFEASIBLE_PROVEN at both currents (Metal3 scope).

| layout | R @ 600 mA | R @ 75 mA | EM |
|---|---|---|---|
| transfer_R2 | 0.644328 | 0.590085 | EM_FAIL / EM_FAIL |
| transfer_Elow2 | 0.637983 | 0.584539 | EM_FAIL / EM_FAIL |
| uniform | 0.747163 | 0.678228 | EM_FAIL / EM_FAIL |

**Table 5.** Independent numerical references (finest FEM level vs analytic / own FV code; Test D vs own netlist).

| case | R error | field / current error | verdict |
|---|---|---|---|
| P1 rectangle (analytic) | 1.9e-12 | - | PASS |
| P2 | 6.9e-04 | 1.0e-03 | PASS |
| P3 | 1.0e-03 | 6.5e-05 | PASS |
| P4a series (exact) | 1.7e-13 | - | PASS |
| P4b | 1.0e-11 | 2.3e-11 | PASS |
| P4c_supplementary | 3.9e-04 | 7.6e-05 | PASS |
| D coupled vs reference (5 points) | 1.5e-14 | node V 3.2e-16 V | PASS |
| D partitioned vs reference | 7.0e-10 | node V 2.4e-11 V | PASS |
