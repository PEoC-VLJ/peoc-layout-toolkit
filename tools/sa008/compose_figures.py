"""Final delivery: six presentation figures from actual KLayout outputs and frozen evidence.

    python tools/sa008/compose_figures.py -> docs/SA-008/figures/F1..F6_*.png + figures_manifest.json

Inputs (never modified): docs/SA-008/figures/raw/* (KLayout save_image renders, tools/sa008/klayout_figures.py),
docs/SA-004/screenshots/14_native_2p5d_fit_left_z1.png (frozen SA-004 output), docs/SA-007/evidence/tables.md (frozen
SA-006 numbers), docs/SA-008/figures/raw/render_log.json (release compare values). Crops are recorded in the manifest."""
import hashlib
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib import colors, cm

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'docs/SA-008/figures/raw'
OUT = ROOT / 'docs/SA-008/figures'
INK, INK2, SURF = '#0b0b0b', '#52514e', '#fcfcfb'
BLUE, ORANGE, AQUA = '#2a78d6', '#eb6834', '#1baf7a'        # uniform / manual taper / automated (validated order)
CRIT, GOOD = '#d03b3b', '#0ca30c'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.edgecolor': '#c9c8c3', 'axes.labelcolor': INK,
                     'xtick.color': INK2, 'ytick.color': INK2, 'axes.titleweight': 'bold', 'axes.titlesize': 12,
                     'figure.facecolor': 'white', 'axes.facecolor': SURF, 'savefig.dpi': 200})
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
manifest = dict(figures={}, note='Composite figures for presentation; raw inputs unchanged; crops listed per figure.')


def foot(fig, text, width=190):
    import textwrap
    fig.text(0.01, -0.01, '\n'.join(textwrap.wrap(text, width)), fontsize=9, color=INK2, ha='left', va='top')


def img(ax, path, crop=None, title=None):
    a = mpimg.imread(str(path))
    if crop:
        x0, y0, x1, y1 = crop; a = a[y0:y1, x0:x1]
    ax.imshow(a); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    if title:
        ax.set_title(title, loc='left')
    return dict(source=str(Path(path).relative_to(ROOT)).replace('\\', '/'), sha256=sha(path), crop_px=crop)


def save(fig, name, inputs, caption):
    p = OUT / name
    fig.savefig(p, bbox_inches='tight', facecolor='white'); plt.close(fig)
    manifest['figures'][name] = dict(inputs=inputs, caption=caption, sha256=sha(p))


def table(text, title):
    block = text.split(title, 1)[1].split('\n\n', 2)[1]
    rows = [l.strip('|').split('|') for l in block.splitlines() if l.startswith('|') and not l.startswith('|---')]
    head = [c.strip() for c in rows[0]]
    return {r[0].strip(): dict(zip(head[1:], [c.strip() for c in r[1:]])) for r in rows[1:]}


num = lambda s: float(re.match(r'[-+]?[0-9.]+', s).group())
util = lambda s: float(re.search(r'\(([0-9.]+)\)', s).group(1))


def main():
    log = json.loads((RAW / 'render_log.json').read_text(encoding='utf8'))
    T = (ROOT / 'docs/SA-007/evidence/tables.md').read_text(encoding='utf8')
    t50, t200, t1000 = table(T, '**Table 1-PS_NG50.**'), table(T, '**Table 1-PS_NG200.**'), table(T, '**Table 4.**')

    # F1 layouts
    fig, axs = plt.subplots(1, 2, figsize=(15, 4.6)); fig.subplots_adjust(wspace=0.08)
    ins = [img(axs[0], RAW / 'layout_NMOS_NG10_all_layers.png', title='NMOS, 10 fingers (W 5 µm, L 0.13 µm)'),
           img(axs[1], RAW / 'layout_PS_NG200_all_layers.png', title='Power switch PS_NG200 (200 fingers)')]
    foot(fig, 'KLayout renders (LayoutView.save_image) of Examples/sa003_nmos/NMOS_NG10_W5_L013.gds and '
              'Examples/sa005_benchmarks/PS_NG200.gds with the official SG13G2 layer properties. Not fabrication-ready layouts.')
    save(fig, 'F1_multifinger_layouts.png', ins, 'Representative multifinger layouts analysed by the tool.')

    # F2 current density
    sc = log['K_scale']; vmin, vmax, nb = sc['vmin'], sc['vmax'], sc['nbins']
    fig = plt.figure(figsize=(15, 5.0)); gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 0.035], wspace=0.10)
    a0, a1, cax = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]), fig.add_subplot(gs[2])
    ins = [img(a0, RAW / 'K_PS_NG50_uniform_30mA.png', title=f"Uniform header:  R_DS(on) = {log['R_uniform']:.4f} Ω"),
           img(a1, RAW / 'K_PS_NG50_automated_30mA.png', title=f"Automated, 8 evaluations:  R_DS(on) = {log['R_automated']:.4f} Ω")]
    cmap = plt.get_cmap('viridis', nb); norm = colors.BoundaryNorm([vmin + (vmax - vmin) * k / nb for k in range(nb + 1)], nb)
    cb = fig.colorbar(cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax); cb.set_label('Metal3 sheet current |K|  [mA/µm]')
    foot(fig, f"PS_NG50 at a fixed drain current of 30 mA, V_GS = 1.2 V, h = 0.15 µm; one locked colour range "
              f"{vmin:.0f}-{vmax:.2f} mA/µm ({nb} bins, top bin set by corner peaks). Scoped EM screening: uniform "
              f"{log['EM_uniform'][0]} (max utilisation {log['EM_uniform'][1]:.2f}), automated {log['EM_automated'][0]} "
              f"({log['EM_automated'][1]:.2f}); 30 mA exceeds the proven Metal3 capacity (23.48 mA, stage 1). Release 0.5.0rc1, live compare.")
    save(fig, 'F2_current_density_uniform_vs_optimised.png', ins, 'Sheet-current density before and after optimisation, same scale.')

    # F3 native 2.5D (frozen SA-004 output), crop to the view + legend
    p = ROOT / 'docs/SA-004/screenshots/14_native_2p5d_fit_left_z1.png'
    fig, ax = plt.subplots(figsize=(12, 7.2))
    ins = [img(ax, p, crop=(0, 45, 1290, 600), title='Native KLayout 2.5D view of |K| (Metal1, Metal2, Via1), NMOS 10 fingers')]
    foot(fig, 'KLayout native 2.5D (OpenGL) of NMOS_NG10_W5_L013 at V_DS = 0.1 V, V_GS = 1.2 V; colour bins in mA/µm; Z at physical '
              'scale (x1). An extruded display of 2-D sheet fields, not a 3-D field solution. Frozen SA-004 output.')
    save(fig, 'F3_native_2p5d.png', ins, 'Native 2.5D visualisation of the sheet-current field.')

    # F4 geometry
    fig, axs = plt.subplots(1, 3, figsize=(16, 3.9)); fig.subplots_adjust(wspace=0.05)
    ins = [img(axs[0], RAW / 'metal3_ng200.png', title='Uniform header'),
           img(axs[1], RAW / 'metal3_ng200_taper.png', title='Manual 10-step taper'),
           img(axs[2], RAW / 'metal3_ng200_elow2.png', title='Automated (Elow2)')]
    foot(fig, 'PS_NG200 Metal3 only, identical zoom; equal Metal3 area per net; all other layers identical to the source. '
              'Examples/sa005_benchmarks/PS_NG200(_TAPER).gds, Examples/sa006_results/PS_NG200_Elow2.gds.')
    save(fig, 'F4_metal3_geometry_uniform_manual_automated.png', ins, 'Uniform, manual and automated Metal3 geometry.')

    # F5 resistance comparison (relative to uniform), small multiples
    sets = [('PS_NG50 @ 30 mA', t50, [('uniform', 'uniform', BLUE), ('taper_SA005', 'manual taper', ORANGE), ('R1', 'automated R1', AQUA)], 'R @ I_ref'),
            ('PS_NG200 @ 120 mA', t200, [('uniform', 'uniform', BLUE), ('taper_SA005', 'manual taper', ORANGE), ('Elow2', 'automated Elow2', AQUA)], 'R @ I_ref'),
            ('PS_NG1000 @ 600 mA (transfer, coarse mesh)', t1000, [('uniform', 'uniform', BLUE), ('transfer_Elow2', 'transferred Elow2', AQUA)], 'R @ 600 mA')]
    fig, axs = plt.subplots(1, 3, figsize=(16, 4.4)); fig.subplots_adjust(wspace=0.55)
    for ax, (title, t, rows, col) in zip(axs, sets):
        base = num(t['uniform'][col])
        labels = [r[1] for r in rows]; vals = [100 * (num(t[r[0]][col]) / base - 1) for r in rows]; cols = [r[2] for r in rows]
        y = range(len(rows))[::-1]
        ax.barh(list(y), vals, color=cols, height=0.55, edgecolor=SURF, linewidth=2)
        lo = min(vals)
        for yy, v, r in zip(y, vals, rows):
            txt = 'reference' if r[0] == 'uniform' else f"{v:+.2f} %"
            ax.text(abs(lo) * 0.04, yy, f"{txt}\n{num(t[r[0]][col]):.4f} Ω", va='center', ha='left', fontsize=9.5, color=INK)
        ax.set_yticks(list(y)); ax.set_yticklabels(labels); ax.axvline(0, color=INK2, lw=1)
        ax.set_xlim(lo * 1.15, abs(lo) * 0.75); ax.set_title(title, loc='left'); ax.set_xlabel('R_DS(on) change vs uniform  [%]')
        ax.grid(axis='x', color='#e6e5e0'); ax.set_axisbelow(True)
    foot(fig, 'Frozen SA-006 results (SA-007 tables): fixed drain current, V_GS 1.2 V, mos_tt, 27 °C; NG50/NG200 at h = 0.075 µm, '
              'NG1000 at h = 0.15 µm unrefined. NG200 Elow2 is 0.464 % below the manual taper (439x its empirical numerical budget); '
              'NG50 automated is 0.051 % WORSE than manual. Comparisons within one model; physical-model uncertainty not included.')
    save(fig, 'F5_resistance_comparison.png', [dict(source='docs/SA-007/evidence/tables.md', sha256=sha(ROOT / 'docs/SA-007/evidence/tables.md'))],
         'R_DS(on) relative to the uniform layout (frozen SA-006 evidence).')

    # F6 EM screening NG200
    rows = [('uniform', 'uniform', BLUE), ('taper_SA005', 'manual taper', ORANGE), ('Elow2', 'automated Elow2', AQUA)]
    fig, axs = plt.subplots(1, 2, figsize=(14, 4.4))
    for ax, (col, title) in zip(axs, (('EM @ I_low (max util)', 'PS_NG200 @ 15 mA'), ('EM @ I_ref (max util)', 'PS_NG200 @ 120 mA  (proven infeasible: > 26.78 mA capacity)'))):
        vals = [util(t200[r[0]][col]) for r in rows]
        y = range(len(rows))[::-1]
        ax.barh(list(y), vals, color=[r[2] for r in rows], height=0.55, edgecolor=SURF, linewidth=2)
        for yy, v in zip(y, vals):
            status = 'PASS in scope' if v <= 1 else 'FAIL'
            ax.text(v + max(vals) * 0.02, yy, f"{v:.3f}  {status}", va='center', fontsize=9.5, color=INK)
        ax.axvline(1.0, color=CRIT, lw=1.5, ls='--'); ax.text(1.0, len(rows) - 0.62, ' limit = 1', color=CRIT, fontsize=9, va='bottom')
        ax.set_yticks(list(y)); ax.set_yticklabels([r[1] for r in rows]); ax.set_xlim(0, max(vals) * 1.35)
        ax.set_xlabel('maximum EM utilisation  |I| / published limit  [-]'); ax.set_title(title, loc='left')
        ax.grid(axis='x', color='#e6e5e0'); ax.set_axisbelow(True)
    foot(fig, 'Scoped EM screening against the published SG13G2 Rev. 1.2 limits at the reference conditions (105 °C, 11 years, DC, '
              '< 0.01 % failures): a screening, not a lifetime prediction or sign-off. Contact EM is NOT modelled. Frozen SA-006 results, h = 0.075 µm. Drain-side capacity proof: 120 mA exceeds the 26.78 mA Metal3 capacity, so every Metal3 shape of the family fails at 120 mA.')
    save(fig, 'F6_em_screening_ng200.png', [dict(source='docs/SA-007/evidence/tables.md', sha256=sha(ROOT / 'docs/SA-007/evidence/tables.md'))],
         'EM screening of PS_NG200 layouts and the capacity proof.')
    (OUT / 'figures_manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf8')
    print('\n'.join(manifest['figures']))


if __name__ == '__main__':
    main()
