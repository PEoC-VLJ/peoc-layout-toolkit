"""SA-010 pilot: figures and machine-readable summary from docs/SA-010/pilot/<case>/pilot_<case>.json.
Output: docs/SA-010/pilot/figures/r_vs_evaluations.png, r_vs_walltime.png, docs/SA-010/pilot/pilot_summary.json"""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PIL = ROOT / 'docs/SA-010/pilot'
FIG = PIL / 'figures'; FIG.mkdir(parents=True, exist_ok=True)
COL = dict(A='#2a78d6', B='#eb6834', C='#1baf7a')                 # validated categorical slots 1-3 (fixed order)
MK = dict(A='o', B='s', C='^')
NAME = dict(A='A pattern search', B='B physics reallocation', C='C physics + GP')
INK, MUTED = '#2b2b2b', '#8a8a86'


def load(case):
    p = PIL / case / f'pilot_{case}.json'
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def chart(xkey, xlabel, fname):
    cases = [c for c in ('PS_NG50', 'PS_NG200') if load(c)]
    fig, axes = plt.subplots(1, len(cases), figsize=(6.2 * len(cases), 4.4), squeeze=False)
    for ax, case in zip(axes[0], cases):
        d = load(case); r0 = d['start']['R_ohm']
        for m in ('A', 'B', 'C'):
            s = d.get('search', {}).get(m)
            if not s:
                continue
            xs = [c['n'] if xkey == 'n' else c.get('end_time_s', c['time_s']) / 60 for c in s['curve']]
            best = [(c['best_so_far_ohm'] - r0) * 1e3 for c in s['curve']]
            pts = [((c['n'] if xkey == 'n' else c.get('end_time_s', c['time_s']) / 60), (c['R_ohm'] - r0) * 1e3) for c in s['curve'] if c['R_ohm'] is not None]
            ax.step(xs, best, where='post', color=COL[m], lw=2, label=NAME[m])
            ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=22, marker=MK[m], facecolor='none', edgecolor=COL[m], lw=1)
            ax.annotate(f'{m} {best[-1]:+.2f}', (xs[-1], best[-1]), textcoords='offset points', xytext=(4, 0), fontsize=8, color=INK, va='center')
        ax.axhline(0, color=MUTED, lw=1, ls='--')
        ax.annotate(f"start {d['start']['name']} {r0:.6f} ohm", (0.01, 0.0), xycoords=('axes fraction', 'data'), textcoords='offset points',
                    xytext=(0, 4), fontsize=8, color=MUTED)
        man = d['init']['manual_SA005']['record']['R_ohm'][0]
        ax.axhline((man - r0) * 1e3, color=MUTED, lw=1, ls=':')
        ax.annotate('manual SA-005', (0.01, (man - r0) * 1e3), xycoords=('axes fraction', 'data'), textcoords='offset points', xytext=(0, 4),
                    fontsize=8, color=MUTED)
        ax.set_title(f'{case}: R_ON at I_ref, h 0.15 um (line: best so far; marker: one solve)', fontsize=10, color=INK)
        ax.set_xlabel(xlabel, color=INK); ax.set_ylabel('R_ON - start (mOhm)', color=INK)
        ax.grid(True, color='#e6e6e3', lw=0.6); ax.tick_params(colors=INK, labelsize=8)
        for sp in ('top', 'right'):
            ax.spines[sp].set_visible(False)
        ys = [(c['R_ohm'] - r0) * 1e3 for m in d.get('search', {}).values() for c in m['curve'] if c['R_ohm'] is not None]
        ax.set_ylim(min(ys) - 0.5, max(max(ys), (man - r0) * 1e3) + 0.6)
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8, frameon=False, loc='lower center', ncol=3)
    fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(FIG / fname, dpi=150); plt.close(fig)


def summary():
    out = dict(schema='peoc.sa010.pilot_summary/1', cases={})
    for case in ('PS_NG50', 'PS_NG200'):
        d = load(case)
        if not d:
            continue
        fine = {tuple(r['names']): r for r in d.get('fine', {}).get('rows', [])}
        row = dict(start=d['start'], parameterisation_effect=d['parameterisation_effect'], drift=d['drift'],
                   capacity_proof=dict(same_maximal_union=d['capacity_proof_revalidation']['same_maximal_union'],
                                       same_status=d['capacity_proof_revalidation']['same_status'],
                                       status={k: v['status'] for k, v in d['capacity_proof_revalidation']['sa010_common20']['proofs'].items()}),
                   init_cost=d['init_cost'], seeds={k: v['record']['R_ohm'] for k, v in d['init'].items()}, methods={})
        for m in ('A', 'B', 'C'):
            s = d.get('search', {}).get(m)
            if not s:
                continue
            bn = s.get('best_new') or {}
            f = next((r for k, r in fine.items() if f'best_new_{m}' in k), None)
            row['methods'][m] = dict(termination=s['termination'], accounting=s['accounting'], wall_s=s['wall_s'],
                                     best_new_R_ohm=bn.get('R_ohm'), best_new_dR_vs_start_mohm=(bn['R_ohm'] - d['start']['R_ohm']) * 1e3 if bn else None,
                                     best_new_at_solve=bn.get('n'), best_new_origin=bn.get('origin'),
                                     best_new_four_station_representable=bn.get('four_station_representable'),
                                     best_verified_R_ohm=s['best_verified']['R_ohm'],
                                     invariants=(bn.get('record') or {}).get('invariants'), area_error=(bn.get('record') or {}).get('area_error_by_net_um2'),
                                     em=(bn.get('record') or {}).get('em'), fine=f and dict(R_fine_ohm=f['R_fine_ohm'], paired=f.get('paired_vs_start')),
                                     peak_rss_mb=s['peak_rss_bytes_max'] / 1e6, storage_mb=s['storage_bytes'] / 1e6)
        row['fine'] = [dict(names=r['names'], R_coarse_ohm=r.get('R_coarse_ohm'), R_fine_ohm=r['R_fine_ohm'], paired=r.get('paired_vs_start'),
                            wall_s=r['record'].get('wall_s')) for r in d.get('fine', {}).get('rows', [])]
        row['source_unchanged'] = d.get('source_unchanged'); row['phase_wall_s'] = d.get('phase_wall_s')
        out['cases'][case] = row
    (PIL / 'pilot_summary.json').write_bytes(json.dumps(out, indent=1, default=str).encode('utf8'))
    return out


if __name__ == '__main__':
    chart('n', 'electrical solver calls (search budget)', 'r_vs_evaluations.png')
    chart('t', 'cumulative wall time of the method at solve completion (min)', 'r_vs_walltime.png')
    s = summary()
    for c, r in s['cases'].items():
        print(c, {m: (round(v['best_new_dR_vs_start_mohm'], 3), v['fine'] and v['fine']['paired'] and v['fine']['paired']['verdict']) for m, v in r['methods'].items()})


# ----------------------------------------------------------------------------- loss decomposition (existing records only)
def _records(workdir, sub):
    out = {}
    for f in (Path(workdir) / sub).glob('*.json'):
        r = json.loads(f.read_text(encoding='utf8'))
        out.setdefault(r.get('geometry_hash'), r)
    return out


def decomposition():
    """Energy-equivalent split of R_ON = P_all / I_D^2 (record field R_equivalent_ohm): PSP devices, Metal1 (8/0), Metal2 (10/0),
    Metal3 (30/0), vias; plus R_ideal (all PSP segments at the external bias, no interconnect). Finalists at h 0.075 (I_ref),
    the uniform seed at h 0.15. No new solve."""
    res = dict(definition=decomposition.__doc__, cases={})
    for case in ('PS_NG50', 'PS_NG200'):
        d = load(case)
        if not d or 'fine' not in d:
            continue
        wd = d.get('work_dir') or str(ROOT / f'validation/sa010/pilot/{case}')
        fine = _records(wd, 'cache_fine'); init = _records(wd, 'cache_init')
        rows = []
        for r in d['fine']['rows']:
            rows.append(('h0.075', ' / '.join(r['names']), fine.get(r['geometry_hash'])))
        rows.append(('h0.15', 'uniform', init.get(d['init']['uniform']['record']['geometry_hash'])))
        out = []
        for mesh, name, rec in rows:
            if not rec:
                continue
            p = rec['points'][0]; q = p['R_equivalent_ohm']; by = q['by_layer']
            tot = p['P_all_terminals_w'] / p['I_D_a'] ** 2
            out.append(dict(name=name, mesh=mesh, R_DS_on_ohm=p['R_DS_on_ohm'], R_energy_total_ohm=tot, devices_ohm=q['devices'],
                            metal1_ohm=by.get('8/0'), metal2_ohm=by.get('10/0'), metal3_ohm=by.get('30/0'), vias_ohm=q['vias'],
                            R_ideal_ohm=p.get('R_ideal_ohm'), devices_minus_ideal_ohm=q['devices'] - (p.get('R_ideal_ohm') or 0),
                            share=dict(devices=q['devices'] / tot, metal3=by.get('30/0', 0) / tot, metal1_2=(by.get('8/0', 0) + by.get('10/0', 0)) / tot,
                                       vias=q['vias'] / tot)))
        res['cases'][case] = out
    (PIL / 'loss_decomposition.json').write_bytes(json.dumps(res, indent=1, default=str).encode('utf8'))
    return res


if __name__ == '__main__':
    for c, rows in decomposition()['cases'].items():
        for r in rows:
            print(c, r['mesh'], r['name'][:28].ljust(28), 'R %.6f dev %.4f M1 %.4f M2 %.4f M3 %.4f via %.4f ideal %.4f' % (
                r['R_DS_on_ohm'], r['devices_ohm'], r['metal1_ohm'], r['metal2_ohm'], r['metal3_ohm'], r['vias_ohm'], r['R_ideal_ohm']))


# ----------------------------------------------------------------------------- GP and direction diagnostics
def diagnostics():
    import math
    import re
    res = {}
    for case in ('PS_NG50', 'PS_NG200'):
        d = load(case)
        if not d or 'C' not in d.get('search', {}):
            continue
        out = {}
        c = d['search']['C']['diagnostics']
        pr = [p for p in c['proposals'] if p.get('predicted_R_ohm') is not None and p.get('R_ohm') is not None]
        z = [(p['R_ohm'] - p['predicted_R_ohm']) / p['predicted_sd_ohm'] for p in pr if p['predicted_sd_ohm'] > 0]
        err = [p['R_ohm'] - p['predicted_R_ohm'] for p in pr]
        ls = [float(m.group(1)) for g in c['gp'] if g.get('kernel') for m in [re.search(r'length_scale=([0-9.e+-]+)', g['kernel'])] if m]
        out['C'] = dict(mode=c['mode'], gp_fits=len(c['gp']), fit_status={s: sum(1 for g in c['gp'] if g['status'] == s) for s in {g['status'] for g in c['gp']}},
                        fallbacks=sum(1 for g in c['gp'] if g.get('fallback')), explore_iterations=sum(1 for g in c['gp'] if g['explore']),
                        gp_wall_s_total=sum(g['wall_s'] for g in c['gp']), warnings=sorted({w for g in c['gp'] for w in (g.get('warnings') or [])}),
                        length_scale_range=[min(ls), max(ls)] if ls else None,
                        predictions=dict(n=len(pr), rmse_mohm=1e3 * math.sqrt(sum(e * e for e in err) / len(err)) if err else None,
                                         mean_sd_mohm=1e3 * sum(p['predicted_sd_ohm'] for p in pr) / len(pr) if pr else None,
                                         within_1sd=sum(abs(x) <= 1 for x in z) / len(z) if z else None,
                                         within_2sd=sum(abs(x) <= 1.96 for x in z) / len(z) if z else None,
                                         z_mean=sum(z) / len(z) if z else None),
                        solves_from_gp=sum(1 for p in c['proposals'] if p['origin'].startswith('C:') and p.get('R_ohm') is not None),
                        solves_from_b_fallback=sum(1 for p in c['proposals'] if p['origin'].startswith('C-fallback') and p.get('R_ohm') is not None))
        for m in ('B', 'C'):
            ps = [p for p in d['search'][m]['diagnostics']['proposals'] if p.get('predicted_separable_dR_ohm') is not None and p.get('observed_dR_ohm') is not None]
            if ps:
                agree = sum(1 for p in ps if (p['predicted_separable_dR_ohm'] < 0) == (p['observed_dR_ohm'] < 0))
                pa = [p['predicted_separable_dR_ohm'] for p in ps]; ob = [p['observed_dR_ohm'] for p in ps]
                mp, mo = sum(pa) / len(pa), sum(ob) / len(ob)
                cov = sum((a - mp) * (b - mo) for a, b in zip(pa, ob)); va = sum((a - mp) ** 2 for a in pa); vb = sum((b - mo) ** 2 for b in ob)
                out.setdefault('direction_checks', {})[m] = dict(n=len(ps), sign_agreement=agree / len(ps),
                                                                 correlation=cov / math.sqrt(va * vb) if va > 0 and vb > 0 else None,
                                                                 note='predicted = separable header model from the incumbent solve; observed = solved change '
                                                                      'vs the incumbent at proposal time')
        res[case] = out
    (PIL / 'gp_and_direction_diagnostics.json').write_bytes(json.dumps(res, indent=1, default=str).encode('utf8'))
    return res


if __name__ == '__main__':
    print(json.dumps(diagnostics(), indent=1, default=str)[:2500])
