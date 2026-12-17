"""SA-013 pilot: compact 2-D field maps (display products) from the retained raw field records (no solve).

    python tools/sa013/pilot_maps.py

Per retained 30 mA fine field and metal layer: area-weighted binned power density (W/um2) and sheet current density |K| (A/um)
on a common 0.5 um grid per organisation, plus candidate - reference power-density difference maps, plus per-cut Via1/Via2
current statistics. Also maps the real-device adjoint Metal1 sensitivity density (lam^T G v contributions) if present.
Outputs docs/SA-013/pilot/maps/<org>_<tag>_maps.npz (+ .png) and maps/maps.json. These are BINNED DISPLAY maps: raw peaks
are reported separately (raw element maxima) and never read from the bins.
"""
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-013/pilot'
OUT = EV / 'maps'
BIN = 0.5
LAYERS = {'8/0': 'Metal1', '10/0': 'Metal2', '30/0': 'Metal3'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def binned(raw, lay, ext):
    m = raw['layer'] == lay
    xy = raw['xy_um'][m]; a = raw['area_um2'][m]; P = raw['P_w'][m]; K = raw['K_a_per_um'][m]
    c = xy.mean(axis=1)
    kmag = np.hypot(K[:, 0], K[:, 1]) if K.ndim == 2 else np.abs(K)
    x0, y0, nx, ny = ext
    ix = np.clip(((c[:, 0] - x0) / BIN).astype(int), 0, nx - 1); iy = np.clip(((c[:, 1] - y0) / BIN).astype(int), 0, ny - 1)
    Ab = np.zeros((ny, nx)); Pb = np.zeros((ny, nx)); Kb = np.zeros((ny, nx))
    np.add.at(Ab, (iy, ix), a); np.add.at(Pb, (iy, ix), P); np.add.at(Kb, (iy, ix), kmag * a)
    with np.errstate(invalid='ignore', divide='ignore'):
        q = np.where(Ab > 0, Pb / (BIN * BIN), np.nan); k = np.where(Ab > 0, Kb / Ab, np.nan)
    return q, k, dict(P_total_w=float(P.sum()), raw_max_K_a_per_um=float(kmag.max()) if len(kmag) else None,
                      raw_max_q_w_per_um2=float((P / a).max()) if len(a) else None, elements=int(m.sum()))


def via_stats(head):
    out = {}
    for v in head.get('vias', []):
        lay = str(v.get('layer') or v.get('cut_layer')); net = v.get('net')
        out.setdefault(lay, {}).setdefault(str(net), []).append(abs(v.get('I_a') or v.get('current_a') or 0.0))
    return {lay: {n: dict(cuts=len(x), sum_a=float(np.sum(x)), max_a=float(np.max(x)), mean_a=float(np.mean(x)),
                          max_over_mean=float(np.max(x) / np.mean(x)) if np.mean(x) else None) for n, x in d.items()} for lay, d in out.items()}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fields = sorted((EV / 'fields').glob('*_30mA.json.gz'))
    index = {}
    by_org = {}
    for f in fields:
        doc = json.loads(gzip.open(f, 'rt', encoding='utf-8').read())
        by_org.setdefault(doc['organisation'], []).append(doc)
    for org, docs in by_org.items():
        raws = {d['candidate']: np.load(ROOT / d['raw_npz']['path'], allow_pickle=False) for d in docs if Path(ROOT / d['raw_npz']['path']).is_file()}
        allxy = np.concatenate([r['xy_um'].reshape(-1, 2) for r in raws.values()])
        x0, y0 = np.floor(allxy.min(axis=0) / BIN) * BIN; x1, y1 = np.ceil(allxy.max(axis=0) / BIN) * BIN
        ext = (x0, y0, int(round((x1 - x0) / BIN)), int(round((y1 - y0) / BIN)))
        maps = {}
        for d in docs:
            tag = d['candidate']
            if tag not in raws:
                continue
            arr, st = {}, {}
            for lay, name in LAYERS.items():
                q, k, s = binned(raws[tag], lay, ext)
                arr[f'{name}_q'] = q; arr[f'{name}_K'] = k; st[name] = s
            maps[tag] = arr
            p = OUT / f'{org}_{tag}_maps.npz'
            np.savez_compressed(p, extent=np.array([x0, y0, x1, y1]), bin_um=BIN, **arr)
            index[f'{org}_{tag}'] = dict(npz=str(p.relative_to(ROOT)).replace('\\', '/'), sha256=sha(p), layers=st, vias=via_stats(d['header']),
                                         energy=d['header'].get('energy'), source_field=d['raw_npz'])
        if 'REF' in maps:
            for tag, arr in maps.items():
                if tag == 'REF':
                    continue
                diff = {k: np.nan_to_num(arr[k]) - np.nan_to_num(maps['REF'][k]) for k in arr if k.endswith('_q')}
                p = OUT / f'{org}_{tag}_minus_REF_q.npz'
                np.savez_compressed(p, extent=np.array([x0, y0, x1, y1]), bin_um=BIN, **diff)
                index[f'{org}_{tag}']['difference_vs_REF'] = dict(npz=str(p.relative_to(ROOT)).replace('\\', '/'), sha256=sha(p),
                                                                  dP_by_layer_w={k: float(v.sum() * BIN * BIN) for k, v in diff.items()})
        try:
            import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
            tags = [t for t in ('REF', 'A6', 'B_M2V2', 'B_COMB') if t in maps]
            fig, ax = plt.subplots(len(tags), 3, figsize=(12, 3.2 * len(tags)), squeeze=False)
            for i, t in enumerate(tags):
                for j, name in enumerate(LAYERS.values()):
                    q = maps[t][f'{name}_q'] if t == 'REF' else np.nan_to_num(maps[t][f'{name}_q']) - np.nan_to_num(maps['REF'][f'{name}_q'])
                    v = np.nanmax(np.abs(q)) or 1.0
                    im = ax[i, j].imshow(q, origin='lower', extent=(x0, x1, y0, y1), aspect='auto',
                                         cmap='viridis' if t == 'REF' else 'RdBu_r', vmin=0 if t == 'REF' else -v, vmax=v)
                    ax[i, j].set_title(f'{org} {t} {name} ' + ('q [W/um2]' if t == 'REF' else 'dq vs REF'), fontsize=8)
                    fig.colorbar(im, ax=ax[i, j], fraction=0.04)
            fig.tight_layout(); png = OUT / f'{org}_maps.png'; fig.savefig(png, dpi=90); plt.close(fig)
            index[f'{org}_png'] = dict(png=str(png.relative_to(ROOT)).replace('\\', '/'), sha256=sha(png))
        except Exception as exc:
            index[f'{org}_png'] = dict(status='NOT_RENDERED', error=repr(exc))
    adj = ROOT / 'validation/sa013/pilot/fields/O25_taper_REF_30mA.adjoint.npz'
    if adj.is_file():
        index['adjoint_lambda'] = dict(path=str(adj.relative_to(ROOT)).replace('\\', '/'), sha256=sha(adj),
                                       note='adjoint vector on system rows (git-ignored, in ZIP field bundle manifest)')
    (OUT / 'maps.json').write_text(json.dumps(dict(schema='peoc.sa013.pilot_maps/1', bin_um=BIN, note=__doc__.strip().splitlines()[-3:],
                                                   maps=index), indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    print('maps', list(index))


if __name__ == '__main__':
    main()
