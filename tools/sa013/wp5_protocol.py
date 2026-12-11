"""SA-013 WP5: ablation / interaction matrix and proposed real-device budget (machine-readable), built from the WP1-WP3
evidence. No electrical solve. Writes docs/SA-013/checkpoint1/wp5/protocol.json.
Usage: python tools/sa013/wp5_protocol.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CP = ROOT / 'docs' / 'SA-013' / 'checkpoint1'
REFS = ('O50_B', 'O25_taper')

# measured SA-012 costs per operating point (docs/SA-013/PLAN_original.md s.8)
COST_S = dict(coarse_30mA=97, fine_30mA=242, fine_3p75mA=189, segmentation=63, drc_lvs_bundle=28)


def arms(ref, wp3):
    p = wp3['proposals']
    pred = lambda k: p[k]['prediction']['dR_predicted_ohm'] if p.get(k, {}).get('status') == 'LEGAL' else None
    st = lambda k: p.get(k, {}).get('status', 'NOT_GENERATED')
    return [
        dict(arm='baseline', contract='A', layers=[], source='archived SA-012 fine/low/coarse records',
             new_points=dict(coarse_30mA=1), note='one regenerated-geometry repeat (A0 reconstruction) = remeshing noise floor'),
        dict(arm='Metal1-only', contract='A', layers=['Metal1'], proposal='A1_metal1_alternating', status=st('A1_metal1_alternating'),
             dR_pred_ohm=pred('A1_metal1_alternating'), new_points=dict(coarse_30mA=1),
             note='negative control: allocation predicts uniform straps optimal under equal strap currents'),
        dict(arm='Metal2-only', contract='A', layers=['Metal2'], status='NOT_REPRESENTABLE',
             note='any Contract A bus change moves Via1/Via2 sites: classified as coupled (M2xV1xV2)'),
        dict(arm='Metal2-only', contract='B', layers=['Metal2'], proposal='B2 with counts fixed (to be generated)', status='PLANNED',
             new_points=dict(coarse_30mA=1), note='bus extension without new cuts; isolates the Metal2 share of B2'),
        dict(arm='Metal3-only / historical competitive reference', contract='A', layers=['Metal3'],
             source='SA-012 method C records (O50 B itself; O25 taper)', new_points={}, note='exact historical reference, no new point'),
        dict(arm='Via1-only', contract='A', layers=['Via1'], status='NOT_REPRESENTABLE',
             note='Via1 saturated (WP1): every strap holds its maximum column; redistribution needs Metal2 changes'),
        dict(arm='Via2-only', contract='A', layers=['Via2'], status='NOT_REPRESENTABLE',
             note='Via2 saturated per stripe (WP1); extra rows need Metal2 (and Metal3) landing'),
        dict(arm='coupled M2xV1xV2 (analytical allocation)', contract='A', layers=['Metal2', 'Via1', 'Via2'],
             proposal='A6_split_allocation_site_capacity', status=st('A6_split_allocation_site_capacity'),
             dR_pred_ohm=pred('A6_split_allocation_site_capacity'), new_points=dict(coarse_30mA=1)),
        dict(arm='coupled M2xV1xV2 (heuristic interlock)', contract='A', layers=['Metal2', 'Via1', 'Via2'],
             proposal='A2_interlock_row_trimmed', status=st('A2_interlock_row_trimmed'), dR_pred_ohm=pred('A2_interlock_row_trimmed'),
             new_points=dict(coarse_30mA=1 if st('A2_interlock_row_trimmed') == 'LEGAL' else 0)),
        dict(arm='sensitivity-guided legal proposals', contract='A', layers=['Metal2', 'Via1', 'Via2'],
             proposal='top-2 of a generated legal pool ranked by the frozen-current model', new_points=dict(coarse_30mA=2)),
        dict(arm='non-sensitivity-guided control', contract='A', layers=['Metal2', 'Via1', 'Via2'],
             proposal='3 seeded random legal splits from the same generator and contract', new_points=dict(coarse_30mA=3),
             note='plus the archived SA-012 deterministic search records (no new points)'),
        dict(arm='coupled M2xV2', contract='B', layers=['Metal2', 'Via2'], proposal='B2_bus_extension_1um', status=st('B2_bus_extension_1um'),
             dR_pred_ohm=pred('B2_bus_extension_1um'), new_points=dict(coarse_30mA=1)),
        dict(arm='Metal1 widening', contract='B', layers=['Metal1'], proposal='B3_metal1_max_width', status=st('B3_metal1_max_width'),
             dR_pred_ohm=pred('B3_metal1_max_width'), new_points=dict(coarse_30mA=1), note='also the Metal1 EM lever (O25 bottleneck)'),
        dict(arm='joint multilayer + via', contract='B', layers=['Metal1', 'Metal2', 'Via1', 'Via2'],
             proposal='A6 + B2 + B3 combined (to be generated)', status='PLANNED', new_points=dict(coarse_30mA=1)),
        dict(arm='M3xV2 interaction pair', contract='B', layers=['Metal3', 'Via2'],
             proposal='B2-type extension applied to the archived pre-method-C geometry', status='PLANNED', new_points=dict(coarse_30mA=1),
             note='R_0 and R_M3 archived; R_V2 new here, R_M3V2 = B2 above'),
    ]


def interactions(ref):
    return [
        dict(pair='Metal1 x Via1', status='NOT_REPRESENTABLE',
             reason='Via1 cannot be varied independently (column saturated; second column not representable at 0.51 um pitch)',
             substitute='M1 widening (B3) at fixed Via1; report the Metal1 term only'),
        dict(pair='Metal2 x Via2', status='PARTIAL', formula='Interaction_AB = R_AB - R_A - R_B + R_0',
             A='Metal2-only extension, counts fixed (B)', B='Via2-only: NOT_REPRESENTABLE', AB='B2',
             reason='R_B is not representable; report the conditional gain R_AB - R_A (extra Via2 given the extension) instead of an interaction'),
        dict(pair='Metal3 x Via2', status='PLANNED', formula='Interaction_AB = R_AB - R_A - R_B + R_0',
             R_0='archived pre-method-C geometry', A='archived method C (Metal3)', B='Via2 extension on R_0 geometry (new)', AB='B2 (new)'),
        dict(pair='Metal2 x Via1 (coupled through the bus split)', status='PLANNED',
             reason='measured jointly by A6; separable only through the frozen-current breakdown (labelled model)'),
    ]


def budget(arm_lists):
    coarse = sum(a.get('new_points', {}).get('coarse_30mA', 0) for arms_ in arm_lists for a in arms_)
    plan = dict(coarse_30mA=coarse, fine_30mA=2 * 2, fine_3p75mA=2 * 2, segmentation=2)
    total = sum(plan.values())
    wall = sum(COST_S[k] * v for k, v in plan.items()) / 3600
    bundles = 2 * 2 + 2
    return dict(points=plan, total_points=total, reserve_failed_or_aborted=max(2, round(0.1 * total)),
                cap_points=total + max(2, round(0.1 * total)), estimated_wall_h=round(wall, 2), cap_wall_h=2.5,
                drc_lvs_bundles=bundles, drc_lvs_wall_h=round(bundles * COST_S['drc_lvs_bundle'] / 3600, 2),
                previous_proposal=dict(points=98, bundles=24, cap_wall_h=6),
                cost_basis_s=COST_S, gating=['stop Contract A real-device points after the baseline repeat if the regenerated-geometry noise '
                                             'floor exceeds the largest predicted Contract A gain (then report NOT_RESOLVED)'],
                not_included=['real-device adjoint check (1 solve + 2 central-FD solves), only if separately authorised'])


def main():
    out = CP / 'wp5'; out.mkdir(parents=True, exist_ok=True)
    data = {}
    for ref in REFS:
        wp3 = json.loads((CP / 'wp3' / f'proposals_{ref}.json').read_text())
        data[ref] = dict(arms=arms(ref, wp3), interactions=interactions(ref), ranking_frozen_current=wp3['ranking_frozen_current'])
    data['budget'] = budget([data[r]['arms'] for r in REFS])
    data['operating_conditions'] = dict(primary=dict(I_D_a=0.03, V_GS_v=1.2, V_BS_v=0.0, T_c=27, corner='mos_tt', metallisation='SG13G2 target'),
                                        secondary=dict(I_D_a=0.00375), mesh=dict(coarse_h_um=0.15, fine_h_um=0.075))
    data['metrics'] = ['R_ON (external, static)', 'actual minus predicted dR per proposal (sign agreement, rank correlation)',
                       'evaluations to reach the best legal proposal per arm', 'max applicable EM utilisation and violation count/location',
                       'unresolved required EM checks', 'per-cut via currents where available']
    (out / 'protocol.json').write_text(json.dumps(data, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(data['budget'], indent=1))


if __name__ == '__main__':
    main()
