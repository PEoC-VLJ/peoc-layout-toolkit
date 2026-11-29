"""Markdown tables for docs/SA-006/REPORT.md from docs/SA-006/evidence (no numbers typed by hand).

    python tools/sa006/report_tables.py [section ...]   sections: searches, compare, mesh, coupled, bias, sens, transfer, archive"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVID, load, currents  # noqa: E402

TAGS = ['uniform', 'taper_SA005', 'R1', 'R2', 'Eref2', 'Elow2']


def f(x, nd=4):
    if x is None:
        return '-'
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        if not math.isfinite(x):
            return 'inf'
        if x == 0:
            return '0'
        if abs(x) >= 1e4 or abs(x) < 1e-3:
            return f'{x:.{nd}g}'
        return f'{x:.{nd}f}'
    return str(x)


def pct(x, nd=2):
    return '-' if x is None else f'{100 * x:+.{nd}f} %'


def searches(bench):
    print(f'\n**{bench} searches** (budget, distinct evaluations, proposals incl. rejected/duplicate, termination, classification, '
          f'incumbent f [ohm], wall [min], python CPU [min], ngspice CPU [min, sampled lower bound])\n')
    print('| search | budget | distinct | proposals | rejected | termination | classification | incumbent f | best feasible f | wall | CPU py | CPU ngspice |')
    print('|' + '---|' * 12)
    for p in ('R1', 'R2', 'Eref2', 'Elow2'):
        r = load(f'search_{bench}_{p}.json')
        if not r:
            print(f'| {p} | NOT RUN |' + ' |' * 10); continue
        res, c = r['result'], r['cost']
        inc = (res.get('incumbent') or {}).get('score') or {}
        bf = (res.get('best_feasible') or {}).get('score') or {}
        print(f"| {p} | {res['budget']} | {res['distinct_evaluations']} | {res['proposals']} | {res['rejected']} | {res['termination']} | "
              f"{res['classification']} | {f(inc.get('f'), 6)} | {f(bf.get('f'), 6)} | {f(c['wall_s'] / 60, 1)} | {f(c['python_cpu_s'] / 60, 1)} | "
              f"{f(c['child_cpu_s_sampled_lower_bound'] / 60, 1)} |")


_IDEAL = {}


def r_ideal(bench, i_target, vgs=1.2, corner='mos_tt', temperature_c=27.0):
    """R_ideal (all PSP segments at the external bias) is independent of the Metal3 geometry: taken from any
    cached search evaluation of the same benchmark, current, VGS, corner and temperature."""
    key = (bench, round(i_target, 12), vgs, corner, temperature_c)
    if key not in _IDEAL:
        import glob
        _IDEAL[key] = None
        for fn in glob.glob(str(Path(__file__).resolve().parents[2] / 'validation/sa006' / bench / 'cache' / '*.json')):
            rec = json.loads(Path(fn).read_text(encoding='utf8'))
            st = rec.get('settings') or {}
            if st.get('vgs_v') != vgs or st.get('corner') != corner or st.get('temperature_c') != temperature_c:
                continue
            for p in rec.get('points') or []:
                if p.get('R_ideal_ohm') and abs(p['I_target_a'] - i_target) <= 1e-12 * i_target:
                    _IDEAL[key] = p['R_ideal_ohm']; break
            if _IDEAL[key]:
                break
    return _IDEAL[key]


def _pt(run, k):
    pts = (run or {}).get('points') or []
    return pts[k] if len(pts) > k else {}


def compare(bench, h=0.15):
    m = load(f'verify_mesh_{bench}.json')
    if not m:
        print('NOT RUN'); return
    res = m['results']
    rows = [(t, res.get(f'{t}@{h}')) for t in TAGS if res.get(f'{t}@{h}')]
    for k, lab in ((0, 'I_ref'), (1, 'I_low')):
        base = {t: _pt(r, k) for t, r in rows}
        u, tp = base.get('uniform', {}), base.get('taper_SA005', {})
        print(f'\n**{bench}, {lab} = {f(currents(bench)[k] * 1e3, 4)} mA, h = {h} um (fixed current, VGS 1.2 V)**\n')
        print('| layout | R_DS(on) [ohm] | vs uniform | vs taper | P_DS [mW] | P_all [mW] | P_Metal3 [mW] | P_Metal2 | P_Metal1 | P_vias | P_dev | '
              'R_excess [ohm] | seg. VDS min..max [mV] | seg. current spread | EM status | max util (M3 / M2 / M1 / V1 / V2) | coverage req/eval/unknown |')
        print('|' + '---|' * 17)
        for t, r in rows:
            p = base[t]
            if not p.get('R_DS_on_ohm'):
                print(f'| {t} | {p.get("status")} |' + ' |' * 15); continue
            pl = p['P_metal_by_layer_w']; em = p.get('em') or {}
            by = em.get('max_utilisation_by_layer') or {}
            seg = p.get('segments') or {}
            cov = em.get('coverage') or {}
            ri = p.get('R_ideal_ohm') or r_ideal(bench, currents(bench)[k])
            rex = p['R_DS_on_ohm'] - ri if ri else None
            print(f"| {t} | {f(p['R_DS_on_ohm'], 6)} | {pct(p['R_DS_on_ohm'] / u['R_DS_on_ohm'] - 1) if u.get('R_DS_on_ohm') else '-'} | "
                  f"{pct(p['R_DS_on_ohm'] / tp['R_DS_on_ohm'] - 1) if tp.get('R_DS_on_ohm') else '-'} | {f(p['P_DS_w'] * 1e3, 5)} | "
                  f"{f(p['P_all_terminals_w'] * 1e3, 5)} | {f(pl.get('30/0', 0) * 1e3, 5)} | {f(pl.get('10/0', 0) * 1e3, 4)} | {f(pl.get('8/0', 0) * 1e3, 4)} | "
                  f"{f(p['P_vias_w'] * 1e3, 4)} | {f(p['P_devices_w'] * 1e3, 5)} | {f(rex, 5)} | "
                  f"{f((seg.get('segment_vds_v') or {}).get('min', 0) * 1e3, 3)}..{f((seg.get('segment_vds_v') or {}).get('max', 0) * 1e3, 3)} | "
                  f"{f((p.get('finger_current_statistics') or {}).get('spread_relative'), 3)} | {em.get('status')} | "
                  f"{f(by.get('Metal3'), 3)} / {f(by.get('Metal2'), 3)} / {f(by.get('Metal1'), 3)} / {f(by.get('Via1'), 3)} / {f(by.get('Via2'), 3)} | "
                  f"{cov.get('metal3_required')}/{cov.get('metal3_evaluable')}/{cov.get('unknown_required')} |")


def mesh(bench):
    m = load(f'verify_mesh_{bench}.json')
    if not m:
        print('NOT RUN'); return
    res = m['results']
    hs = m['levels_um']
    print(f'\n**{bench} mesh refinement (I_ref)**: R_DS(on) [ohm] per level, relative change between the two finest levels, '
          f'triangles at the finest level\n')
    print('| layout | ' + ' | '.join(f'h = {h}' for h in hs) + ' | last change | P_Metal3 last change | P_Metal1 last change | max M3 util last change | triangles |')
    print('|' + '---|' * (len(hs) + 6))
    for t in TAGS:
        rs = [_pt(res.get(f'{t}@{h}'), 0) for h in hs]
        if not rs[0]:
            continue
        R = [p.get('R_DS_on_ohm') for p in rs]
        ok = [p for p in rs if p.get('R_DS_on_ohm')]
        if len(ok) >= 2:
            a, b = ok[-2], ok[-1]
            dR = b['R_DS_on_ohm'] / a['R_DS_on_ohm'] - 1
            dm3 = b['P_metal_by_layer_w']['30/0'] / a['P_metal_by_layer_w']['30/0'] - 1
            dm1 = b['P_metal_by_layer_w']['8/0'] / a['P_metal_by_layer_w']['8/0'] - 1
            du = (b['em']['max_utilisation_by_layer'].get('Metal3') or 0) / (a['em']['max_utilisation_by_layer'].get('Metal3') or 1) - 1
        else:
            dR = dm3 = dm1 = du = None
        tri = (res.get(f'{t}@{hs[-1]}') or {}).get('mesh', {}).get('triangles')
        print(f"| {t} | " + ' | '.join(f(x, 6) for x in R) + f" | {pct(dR, 3)} | {pct(dm3, 3)} | {pct(dm1, 3)} | {pct(du, 3)} | {f(tri)} |")


if __name__ == '__main__':
    secs = sys.argv[1:] or ['searches', 'compare', 'mesh']
    for b in ('PS_NG50', 'PS_NG200'):
        for s in secs:
            dict(searches=searches, compare=compare, mesh=mesh)[s](b)
