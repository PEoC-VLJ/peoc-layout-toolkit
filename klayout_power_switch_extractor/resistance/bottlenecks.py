"""Ranked physical interconnect bottleneck report (SA-004 s.11).

Five SEPARATE rankings, never combined into one score:
  1. total power loss per physical region (exact trapezoid partition of every polygon; vias
     per array and per cut);
  2. resistance-equivalent contribution R_eq,k = P_k / I_D^2 (I_D = external drain or probe
     current; same order as 1, reported in ohm);
  3. EM utilisation (identified straight-conductor cross-sections and individual vias);
  4. maximum resolved region-averaged sheet-current density (fixed physical tiles; tiles
     touching a model-constrained equipotential region are excluded, singular
     neighbourhoods are marked);
  5. via overload (individual cuts, by utilisation, then by |I|).
High dissipation and high current density are reported separately: they need not coincide.
"""
from __future__ import annotations

from .field_analysis import power_partition, tile_averages


def bottleneck_report(fs, em_report, *, reference_current_a, top=10, tile_um=0.5):
    if not fs.physical:
        return dict(status='NOT_APPLICABLE', reason='No physical excitation; rankings of absolute power and current density need one.')
    i2 = reference_current_a ** 2
    regions = power_partition(fs)
    st = fs.stack
    name = lambda gds: (st.conductor_by_gds(gds).name if st.conductor_by_gds(gds) else gds)
    net_of_pid = {e['pid']: e['net'] for e in fs.elements()}
    rows = []
    for r in regions:
        rows.append(dict(kind='metal_region', layer=name(r['layer']), net=net_of_pid.get(r['pid']), pid=r['pid'], box_um=r['box_um'],
                         area_um2=r['area_um2'], power_w=r['power_w'], R_eq_ohm=r['power_w'] / i2,
                         mean_K_mA_per_um=None if r['mean_K_magnitude_a_per_um'] is None else r['mean_K_magnitude_a_per_um'] * 1e3,
                         flagged_area_um2=r['flagged_area_um2']))
    vias = em_report.get('vias', []) if em_report else fs.vias()
    for a in (em_report or {}).get('arrays', []):
        p = sum(vias[k]['power_w'] for k in a['members'])
        rows.append(dict(kind='via_array', layer=a['cut_name'] or a['cut_layer'], net=a['net'], box_um=a['bbox_um'], n_cuts=a['n_cuts'],
                         power_w=p, R_eq_ohm=p / i2, total_current_mA=a['total_current_a'] * 1e3))
    by_power = sorted(rows, key=lambda r: -r['power_w'])
    total = sum(r['power_w'] for r in rows)
    for k, r in enumerate(by_power):
        r['rank'] = k + 1; r['share_of_interconnect_power'] = r['power_w'] / total if total else None
    em_items = []
    for s in (em_report or {}).get('sections', []):
        if s['utilisation'] is not None:
            em_items.append(dict(kind='cross_section', layer=s['layer_name'], net=s['net'], p0_um=s['p0_um'], p1_um=s['p1_um'],
                                 width_um=s['conductor_width_um'], current_mA=s['I_consistent_a'] * 1e3, rule=s['limit'].get('rule'),
                                 limit_mA=s['limit'].get('limit_mA'), utilisation=s['utilisation'], status=s['status']))
    for v in vias:
        if v.get('utilisation') is not None:
            em_items.append(dict(kind='via', layer=v.get('cut_name'), net=v['net'], center_um=v['center_um'], current_mA=v['current_a'] * 1e3,
                                 rule=v['limit'].get('rule'), limit_mA=v['limit'].get('limit_mA'), utilisation=v['utilisation'],
                                 status=v['status'], cut_id=v['cut_id']))
    em_rank = sorted(em_items, key=lambda r: -r['utilisation'])
    tiles = []
    for gds in sorted({e['layer'] for e in fs.elements()}):
        for t in tile_averages(fs, gds, tile_um=tile_um):
            tiles.append(dict(t, layer_name=name(gds), mean_K_mA_per_um=t['mean_K_magnitude_a_per_um'] * 1e3))
    resolved = [t for t in tiles if t['resolved']]
    k_rank = sorted(resolved, key=lambda t: -t['mean_K_magnitude_a_per_um'])
    via_rank = sorted([v for v in vias if v.get('utilisation') is not None], key=lambda v: (-v['utilisation'], -abs(v['current_a'])))
    def top_n(lst):
        return lst[:top]
    hot_power = {(r.get('pid'), tuple(r.get('box_um') or ())) for r in by_power[:top] if r['kind'] == 'metal_region'}
    hot_k = {(t['pid'], tuple(t['box_um'])) for t in k_rank[:top]}
    overlap = []
    for pid, box in hot_k:
        for ppid, pbox in hot_power:
            if pid == ppid and pbox and box[0] < pbox[2] and pbox[0] < box[2] and box[1] < pbox[3] and pbox[1] < box[3]:
                overlap.append(dict(pid=pid, tile_box_um=list(box), region_box_um=list(pbox)))
    return dict(schema='peoc.bottlenecks/1', status='OK', field_id=fs.field_id, reference_current_a=reference_current_a,
                interconnect_power_w=total,
                rankings=dict(
                    power=dict(definition='P_k integrated over the physical region (W); metal regions = exact trapezoid partition of each '
                                          'polygon, vias = per array', items=top_n(by_power)),
                    resistance_equivalent=dict(definition='R_eq,k = P_k / I_D^2 (ohm); same order as the power ranking',
                                               items=[dict(rank=r['rank'], kind=r['kind'], layer=r['layer'], net=r['net'],
                                                           box_um=r.get('box_um'), R_eq_ohm=r['R_eq_ohm']) for r in top_n(by_power)]),
                    em_utilisation=dict(definition='|I| / published limit; cross-sections (I_consistent) and individual vias',
                                        items=top_n(em_rank)),
                    region_averaged_sheet_current=dict(definition=f'area-weighted mean |K| on fixed {tile_um} um tiles (global grid), ideal '
                                                                  'patches excluded; tiles touching an equipotential-constrained region are '
                                                                  'not ranked; SINGULARITY_NEIGHBOURHOOD marks tiles near re-entrant or ideal-'
                                                                  'patch corners', items=top_n(k_rank),
                                                       excluded_unresolved_tiles=len(tiles) - len(resolved)),
                    via_overload=dict(definition='individual cuts by utilisation (then |I|)',
                                      items=[dict(cut_id=v['cut_id'], layer=v.get('cut_name'), net=v['net'], center_um=v['center_um'],
                                                  current_mA=v['current_a'] * 1e3, utilisation=v['utilisation'], status=v['status'])
                                             for v in top_n(via_rank)],
                                      n_over_limit=sum(1 for v in via_rank if v['status'] == 'FAIL'))),
                dissipation_vs_density=dict(top_power_regions_overlapping_top_density_tiles=len(overlap), overlaps=overlap,
                                            note='High dissipation and high current density are ranked independently; they need not '
                                                 'be co-located (large regions at moderate |K| can dissipate more than small hot spots).'),
                not_ranked=['contact-level (Cont) currents: NOT_MODELLED', 'device (PSP) power: not an interconnect bottleneck in this report'])
