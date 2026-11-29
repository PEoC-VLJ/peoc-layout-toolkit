"""SA-007 WP5: regenerate the research tables and figures from FROZEN records only (no solver).

    python tools/sa007/figures_tables.py  -> docs/SA-007/evidence/tables.md, docs/SA-007/figures/*.png, figures_manifest.json

Inputs: docs/SA-006/evidence (tag sa006-implementation) and docs/SA-007/evidence (Tests B-F). Every caption states units,
mesh, operating point and scope."""
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
E6, E7 = ROOT / 'docs/SA-006/evidence', ROOT / 'docs/SA-007/evidence'
FIG = ROOT / 'docs/SA-007/figures'
L = lambda p: json.loads(Path(p).read_text(encoding='utf8'))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
INK, MUTED, GRID = '#1f2328', '#6e7781', '#d0d7de'
COL = {'uniform': '#8c959f', 'taper_SA005': '#bf8700', 'R1': '#0969da', 'R2': '#1a7f37', 'Elow2': '#8250df', 'Eref2': '#cf222e'}


def style(ax):
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    ax.spines['left'].set_color(MUTED); ax.spines['bottom'].set_color(MUTED)
    ax.tick_params(colors=INK, labelsize=8); ax.grid(axis='y', color=GRID, lw=0.6); ax.set_axisbelow(True)


def mesh_rows(bench):
    m = L(E6 / f'verify_mesh_{bench}.json')['results']
    rows = {}
    for key, v in m.items():
        lay, h = key.split('@')
        if h != '0.075':
            continue
        for p in v['points']:
            rows[(lay, round(p['I_target_a'], 6))] = dict(R=p['R_DS_on_ohm'], em=p['em']['status'], util=p['em'].get('max_utilisation'))
    return rows


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    out, used = [], set()
    out.append('# SA-007 research tables (regenerated from frozen records by tools/sa007/figures_tables.py)\n')
    # ---- Table 1: R and EM at h = 0.075 um
    for bench, iref, ilow in (('PS_NG50', 0.03, 0.00375), ('PS_NG200', 0.12, 0.015)):
        rows = mesh_rows(bench); used.add(E6 / f'verify_mesh_{bench}.json')
        lays = [l for l in ('uniform', 'taper_SA005', 'R1', 'R2', 'Elow2', 'Eref2') if (l, iref) in rows]
        out.append(f'\n**Table 1-{bench}.** R_DS(on) [ohm] and scoped EM screening at fixed drain current, VGS 1.2 V, mos_tt, 27 C, '
                   f'h = 0.075 um, partitioned backend; I_ref = {iref * 1e3:g} mA, I_low = {ilow * 1e3:g} mA. EM = published SG13G2 '
                   'Rev. 1.2 reference limits within the declared scope (not reliability). Aliases: NG50 R2 = Elow2 = R1.\n')
        out.append('| layout | R @ I_ref | vs taper | EM @ I_ref (max util) | R @ I_low | EM @ I_low (max util) |\n|---|---|---|---|---|---|')
        tap = rows[('taper_SA005', iref)]['R']
        for l in lays:
            a, b = rows[(l, iref)], rows[(l, round(ilow, 6))]
            out.append(f"| {l} | {a['R']:.6f} | {(a['R'] / tap - 1) * 100:+.3f} % | {a['em']} ({a['util']:.3f}) | {b['R']:.6f} | {b['em']} ({b['util']:.3f}) |")
    # ---- Table 2: paired numerical uncertainty (exact ratios)
    er = L(E7 / 'sa006_errata_data.json'); used.add(E7 / 'sa006_errata_data.json')
    out.append('\n**Table 2.** Improvement vs the SA-005 manual taper, paired empirical budget (mesh + reference + setpoint + area '
               'proxy; not a confidence interval), h 0.075 um. Physical-model uncertainty is NOT included.\n')
    out.append('| comparison | improvement | budget | ratio | verdict |\n|---|---|---|---|---|')
    for k, v in er['uncertainty'].items():
        if 'taper' in k:
            out.append(f"| {k} | {v['improvement_finest'] * 100:+.4f} % | {v['budget_total'] * 100:.5f} % | {v['ratio_to_budget']:.1f} | {v['verdict']} |")
    # ---- Table 3: sensitivity range (h 0.15 um)
    sens = L(E6 / 'test_j_sensitivity_summary_PS_NG200.json')['rows']; used.add(E6 / 'test_j_sensitivity_summary_PS_NG200.json')
    out.append('\n**Table 3.** PS_NG200 one-at-a-time scenarios (nominal + 12), h = 0.15 um (NOT the 0.075 um finalist mesh), 120 mA '
               'for R, 15 mA for EM; scenarios are not statistics; 125 C rows use reference EM limits.\n')
    out.append('| scenario | R2 vs taper | Elow2 vs taper | EM 15 mA taper | EM 15 mA Elow2 |\n|---|---|---|---|---|')
    for r in sens:
        out.append(f"| {r['scenario']} | {r['R2_vs_taper'] * 100:+.3f} % | {r['Elow2_vs_taper'] * 100:+.3f} % | "
                   f"{r['em_low']['taper_SA005'][0]} {r['em_low']['taper_SA005'][1]:.3f} | {r['em_low']['Elow2'][0]} {r['em_low']['Elow2'][1]:.3f} |")
    # ---- Table 4: NG1000 transfer
    tr = L(E6 / 'transfer_PS_NG1000.json'); used.add(E6 / 'transfer_PS_NG1000.json')
    dc = L(E7 / 'drain_cutset_proof.json'); used.add(E7 / 'drain_cutset_proof.json')
    out.append('\n**Table 4.** PS_NG1000 transfer of NG200 shape rules: coarse mesh h = 0.15 um, NOT refined; R at 600 / 75 mA; EM '
               f"capacity proof (drain cut set): capacity {dc['benchmarks']['PS_NG1000']['T5_capacity']['stage2']['capacity_a'] * 1e3:.2f} mA "
               '-> INFEASIBLE_PROVEN at both currents (Metal3 scope).\n')
    out.append('| layout | R @ 600 mA | R @ 75 mA | EM |\n|---|---|---|---|')
    for k, v in tr['results'].items():
        pts = {round(p['I_target_a'], 4): p for p in v['run']['points']}
        out.append(f"| {k} | {pts[0.6]['R_DS_on_ohm']:.6f} | {pts[0.075]['R_DS_on_ohm']:.6f} | {pts[0.6]['em']['status']} / {pts[0.075]['em']['status']} |")
    # ---- Table 5: independent references (Tests C, D)
    c = L(E7 / 'test_c_passive_reference.json'); d = L(E7 / 'test_d_coupled_reference.json'); used |= {E7 / 'test_c_passive_reference.json', E7 / 'test_d_coupled_reference.json'}
    out.append('\n**Table 5.** Independent numerical references (finest FEM level vs analytic / own FV code; Test D vs own netlist).\n')
    out.append('| case | R error | field / current error | verdict |\n|---|---|---|---|')
    out.append(f"| P1 rectangle (analytic) | {c['P1']['max_rel_error']:.1e} | - | {c['P1']['verdict']} |")
    for k in ('P2', 'P3'):
        out.append(f"| {k} | {c[k]['finest']['R_rel_error']:.1e} | {c[k]['finest']['worst_field_rel_error']:.1e} | {c[k]['verdict']} |")
    out.append(f"| P4a series (exact) | {c['P4a']['rel_error']:.1e} | - | {c['P4a']['verdict']} |")
    for k in ('P4b', 'P4c_supplementary'):
        out.append(f"| {k} | {c[k]['finest']['R_rel_error']:.1e} | {c[k]['finest']['worst_via_rel_error']:.1e} | {c[k]['verdict']} |")
    worst = lambda path: max(p[path]['R_rel'] for p in d['points'])
    out.append(f"| D coupled vs reference (5 points) | {worst('coupled_vs_reference'):.1e} | node V {max(p['coupled_vs_reference']['node_voltage_max_abs_v'] for p in d['points']):.1e} V | {d['verdict']} |")
    out.append(f"| D partitioned vs reference | {worst('partitioned_vs_reference'):.1e} | node V {max(p['partitioned_vs_reference']['node_voltage_max_abs_v'] for p in d['points']):.1e} V | {d['verdict']} |")
    (E7 / 'tables.md').write_text('\n'.join(out) + '\n', encoding='utf8')

    # ---- Figure 1: NG200 / NG50 R vs taper at I_ref, h 0.075
    figs = {}
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.8))
    for ax, (bench, iref) in zip(axs, (('PS_NG50', 0.03), ('PS_NG200', 0.12))):
        rows = mesh_rows(bench); tap = rows[('taper_SA005', iref)]['R']
        lays = [l for l in ('uniform', 'R1', 'R2', 'Elow2', 'Eref2') if (l, iref) in rows]
        vals = [(rows[(l, iref)]['R'] / tap - 1) * 100 for l in lays]
        ax.bar(lays, vals, color=[COL[l] for l in lays], width=0.6)
        ax.axhline(0, color=INK, lw=0.8)
        for i, v in enumerate(vals):
            ax.text(i, v, f'{v:+.2f}', ha='center', va='bottom' if v >= 0 else 'top', fontsize=7, color=INK)
        ax.set_title(f'{bench}, {iref * 1e3:g} mA', fontsize=9, color=INK); ax.set_ylabel('R vs manual taper [%]', fontsize=8, color=INK)
        style(ax)
    fig.suptitle('R_DS(on) relative to the SA-005 manual taper (h 0.075 um, VGS 1.2 V, 27 C; numerical model, not silicon)', fontsize=8, color=MUTED)
    fig.tight_layout(); p = FIG / 'fig1_R_vs_taper.png'; fig.savefig(p, dpi=200); plt.close(fig); figs[p.name] = 'Table 1'
    # ---- Figure 2: 15 mA EM utilisation across scenarios (h 0.15)
    fig, ax = plt.subplots(figsize=(7.2, 2.8))
    sc = [r['scenario'] for r in sens]
    for lay, mk in (('uniform', 'o'), ('taper_SA005', 's'), ('R2', '^'), ('Elow2', 'D')):
        ax.plot(range(len(sc)), [r['em_low'][lay][1] for r in sens], mk, color=COL[lay], ms=4, label=lay)
    ax.axhline(1.0, color=COL['Eref2'], lw=0.8, ls='--'); ax.text(len(sc) - 0.5, 1.005, 'limit', fontsize=7, color=COL['Eref2'], ha='right')
    ax.set_xticks(range(len(sc))); ax.set_xticklabels(sc, rotation=60, ha='right', fontsize=7)
    ax.set_ylabel('max EM utilisation @ 15 mA', fontsize=8, color=INK); style(ax)
    ax.legend(fontsize=7, frameon=False, ncol=4, loc='upper left')
    ax.set_title('PS_NG200 scoped EM screening at 15 mA, one-at-a-time scenarios (h 0.15 um; reference limits; not reliability)', fontsize=8, color=MUTED)
    fig.tight_layout(); p = FIG / 'fig2_em_15mA_scenarios.png'; fig.savefig(p, dpi=200); plt.close(fig); figs[p.name] = 'Table 3'
    # ---- Figure 3: Test C refinement (P3, P4c) and segmentation (Test F)
    f = L(E7 / 'test_f_segmentation.json'); used.add(E7 / 'test_f_segmentation.json')
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.8))
    for k, lab in (('P2', 'P2 annulus (analytic)'), ('P3', 'P3 constriction (FV)'), ('P4c_supplementary', 'P4c vias (FV)')):
        lv = c[k]['levels']
        axs[0].loglog([x['h_um'] for x in lv], [max(x.get('R_rel_error', x.get('rel_error_vs_mid', 0)), 1e-7) for x in lv], 'o-', ms=3, label=lab)
    from matplotlib.ticker import FixedLocator, NullLocator, FormatStrFormatter
    axs[0].xaxis.set_major_locator(FixedLocator([0.05, 0.1, 0.2, 0.4])); axs[0].xaxis.set_minor_locator(NullLocator())
    axs[0].xaxis.set_major_formatter(FormatStrFormatter('%g'))
    axs[0].set_xlabel('FEM mesh h [um]', fontsize=8); axs[0].set_ylabel('|R error| vs reference', fontsize=8); axs[0].legend(fontsize=7, frameon=False)
    axs[0].set_title('Test C: FEM vs independent references', fontsize=8, color=MUTED); style(axs[0])
    keys = list(f['levels']); xs = range(len(keys))
    ref = f['levels']['contacts']
    axs[1].plot(xs, [(f['levels'][k]['P_metal_by_layer_uW']['8/0'] / ref['P_metal_by_layer_uW']['8/0'] - 1) * 100 for k in keys], 'o-',
                color=COL['R1'], ms=3, label='P_Metal1')
    axs[1].plot(xs, [(f['levels'][k]['R_DS_on_ohm'] / ref['R_DS_on_ohm'] - 1) * 100 for k in keys], 's--', color=COL['taper_SA005'], ms=3, label='R_DS(on)')
    axs[1].set_yscale('symlog', linthresh=0.1); axs[1].legend(fontsize=7, frameon=False)
    axs[1].set_xticks(list(xs)); axs[1].set_xticklabels([f'k={k}' for k in keys], fontsize=7)
    axs[1].set_ylabel('change vs k = contacts [%]', fontsize=8)
    axs[1].set_title('Test F: NG10 segmentation (h 0.1 um): NOT_DEMONSTRATED', fontsize=8, color=MUTED); style(axs[1])
    fig.tight_layout(); p = FIG / 'fig3_references_segmentation.png'; fig.savefig(p, dpi=200); plt.close(fig); figs[p.name] = 'Table 5, Test F'
    man = dict(generator='tools/sa007/figures_tables.py', inputs={str(Path(u).relative_to(ROOT)).replace('\\', '/'): sha(u) for u in sorted(used)},
               outputs={**{f'docs/SA-007/figures/{k}': sha(FIG / k) for k in figs}, 'docs/SA-007/evidence/tables.md': sha(E7 / 'tables.md')})
    (E7 / 'figures_manifest.json').write_text(json.dumps(man, indent=1), encoding='utf8')
    print('\n'.join(out[:40]))


if __name__ == '__main__':
    main()
