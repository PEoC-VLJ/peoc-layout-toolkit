"""SA-013 WP3.3: legal proposal-generation examples for both references (geometry + frozen-current prediction only).

Writes docs/SA-013/checkpoint1/wp3/proposals_<ref>.json and the generated GDS copies under
docs/SA-013/checkpoint1/wp3/layouts/ (small). No electrical solve, no DRC/LVS deck run.
Usage: python tools/sa013/wp3_proposals.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.multilayer import proposals as P, resources as R  # noqa: E402

OUT = ROOT / 'docs' / 'SA-013' / 'checkpoint1' / 'wp3'
REFS = {
    'O50_B': ('docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds', 'docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'),
    'O25_taper': ('docs/SA-012/corrective/layouts/CM_O25_taper.gds', 'docs/SA-012/corrective/fine.json', 'CM_O25_taper'),
}
ROW = P.VIA + P.V2SP           # one Via2 row pitch (0.48 um)


def interlock(fam, delta):
    """S bus taller by delta under S stripes, D bus taller under D stripes (step placement: proposals.split_spec)."""
    base = fam.bus_y['S'][1]
    return P.split_spec(fam, [base + (delta if n == 'S' else -delta) for _, _, n in P.stripe_plateaus(fam)])


def main():
    OUT.mkdir(parents=True, exist_ok=True); (OUT / 'layouts').mkdir(exist_ok=True)
    summary = {}
    for ref, (gds, recf, key) in REFS.items():
        rec = json.loads((ROOT / recf).read_text())['rows'][key]['record']['points'][0]
        fam = P.recognise(ROOT / gds)
        res = R.resource_table(ROOT / gds)['nets']
        counts = {n: {k: res[n][k]['cuts'] for k in ('Via1', 'Via2')} for n in ('S', 'D')}
        Ls = sum(b - a for a, b in fam.m3_stripes['S']); Ld = sum(b - a for a, b in fam.m3_stripes['D'])
        split_opt, alloc = P.split_from_allocation(fam, rec)
        hmin_v1 = P.capacity_h_min(fam)
        split_v1, alloc_v1 = P.split_from_allocation(fam, rec, h_min=hmin_v1)
        alt = {n: {k: (0.25 if (len(fam.straps[n]) % 2 and k == len(fam.straps[n]) - 1) else (0.23 if k % 2 == 0 else 0.27))
                   for k in range(len(fam.straps[n]))} for n in ('S', 'D')}
        props = {
            'A0_reconstruction': ('A', 'identity: the generator rebuilds the reference (consistency check)', {}),
            'A1_metal1_alternating': ('A', 'Metal1: alternate straps 0.23 / 0.27 um at equal per-net area (allocation rule: equal strap '
                                           'currents -> uniform width is optimal; expected to be predicted worse)',
                                      {'metal1_width': alt, 'counts': counts}),
            'A2_interlock_row_trimmed': ('A', f'Metal2+Via1+Via2 coupled: S/D boundary raised by one Via2 row pitch ({ROW:.2f} um) under S '
                                              'stripes and lowered under D stripes (area-neutral), cut counts trimmed back to the reference',
                                         {'split': interlock(fam, ROW), 'counts': counts, 'restore_area': True}),
            'A5_split_allocation': ('A', 'Metal2+Via1+Via2 coupled: S/D boundary per plateau from the analytic two-net split '
                                         '(allocation.split_allocation, frozen 1-D currents), area restored, counts trimmed to the reference',
                                    {'split': split_opt, 'counts': counts, 'restore_area': True}),
            'A6_split_allocation_site_capacity': ('A', 'as A5 with per-plateau minimum bus heights that keep the reference Via1 column '
                                                       f"per strap and Via2 rows per stripe ({hmin_v1['S_counts']}, {hmin_v1['D_counts']})",
                                                  {'split': split_v1, 'counts': counts, 'restore_area': True}),
            'A3_interlock_too_deep': ('A', 'rejection example: boundary moved by 2.0 um leaves the other net too short for its Via1 column',
                                      {'split': interlock(fam, 2.0), 'counts': counts, 'restore_area': True}),
            'A4_metal1_too_wide': ('A', 'rejection example: straps widened to 0.32 um (M1 spacing at 0.51 um pitch)',
                                   {'metal1_width': {'S': 0.32, 'D': 0.32}, 'counts': counts}),
            'B1_interlock_added_cuts': ('B', 'Contract B: interlock as A2 with Metal2 area restored but no count trimming (cut-count delta recorded, may be +/-)',
                                        {'split': interlock(fam, ROW), 'restore_area': True}),
            'B2_bus_extension_1um': ('B', 'Contract B: S bus extended 1.0 um below / D bus 1.0 um above the active (adds Metal2 area and Via2 rows)',
                                     {'extend': {'S': 1.0, 'D': 1.0}}),
            'B3_metal1_max_width': ('B', 'Contract B: every strap widened to the legal maximum 0.30 um', {'metal1_width': {'S': 0.30, 'D': 0.30}}),
        }
        rows = {}
        for name, (contract, why, spec) in props.items():
            if spec.get('split', 0) is None:
                rows[name] = dict(status='NOT_GENERATED', contract=contract, rationale=why, reasons=[f'allocation infeasible: {alloc_v1}'])
                continue
            out = OUT / 'layouts' / f'{ref}_{name}.gds'
            r = P.evaluate(ROOT / gds, spec, out, rec, contract=contract)
            r['gds'] = str(out.relative_to(ROOT)).replace('\\', '/')
            r['rationale'] = why
            if contract == 'B' and r['status'] == 'LEGAL':
                d = r['resources']['delta_vs_reference']
                added = dict(metal_um2=sum(d[n][k] for n in ('S', 'D') for k in R.METALS) * 1e-6,
                             cuts=sum(d[n][k] for n in ('S', 'D') for k in R.CUTS))
                dR = r['prediction']['dR_predicted_ohm']
                r['marginal'] = dict(added=added, dR_predicted_ohm=dR,
                                     ohm_per_um2=dR / added['metal_um2'] if added['metal_um2'] else None,
                                     ohm_per_cut=dR / added['cuts'] if added['cuts'] else None,
                                     label='FROZEN_CURRENT_1D_MODEL; separate from Contract A')
            rows[name] = r
        ranking = {c: sorted(((k, v['prediction']['dR_predicted_ohm']) for k, v in rows.items() if v['status'] == 'LEGAL' and v['contract'] == c
                              and k != 'A0_reconstruction'), key=lambda kv: (kv[1], kv[0])) for c in ('A', 'B')}
        (OUT / f'proposals_{ref}.json').write_text(json.dumps(P._jsonable(dict(reference=gds, stripe_lengths_um=dict(S=Ls, D=Ld),
                                                                          split_allocation=alloc, split_allocation_site_capacity=alloc_v1,
                                                                          ranking_frozen_current=ranking, proposals=rows)),
                                                               indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
        summary[ref] = {k: (v['status'], round(v['prediction']['dR_predicted_ohm'], 6) if 'prediction' in v else None, v['reasons'][:1],
                            {n: {q: w for q, w in d.items() if w} for n, d in v['resources']['delta_vs_reference'].items() if any(d.values())}
                            if 'resources' in v else {}) for k, v in rows.items()}
        summary[ref]['_ranking'] = ('', None, [], ranking)
    for ref, s in summary.items():
        print('==', ref)
        for k, v in s.items():
            print(' ', k, v[0], 'dR_pred', v[1], v[3], (str(v[2])[:160] if v[2] else ''))


if __name__ == '__main__':
    main()
