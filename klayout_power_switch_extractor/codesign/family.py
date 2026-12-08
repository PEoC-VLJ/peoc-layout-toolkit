"""Verified SG13G2 LV NMOS generator family and finger-organisation legality (SA-012 WP1/WP2 audit)."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRID_UM = 0.005

FAMILY = dict(
    id='SG13G2_LV_NMOS_PS_NG50/1', device='sg13_lv_nmos', pcell='official IHP nmos PCell (third_party/ihp_sg13g2_pycell, pinned)',
    w_tot_um=250.0, l_um=0.13, unit_cells=5, rows=1, wa_um=31.0, min_cell_gap_um=1.0, gate_pitch_um=0.51, active_overhead_um=0.3,
    max_finger_w_um=10.0, min_finger_w_um=0.15, max_ng_per_cell=100,
    envelope_bbox_um=(-11.5, -13.0, 42.5, 18.0), feed='SA-005 PS_NG single-row feed: Metal2 S/D buses, Via2 under own-net comb stripes, '
    'Metal3 comb of 10 stripes with S/D headers; D/S Metal3 pads, G/B Metal2 pads, markers 9000..9003/0',
    anchor='Examples/sa005_benchmarks/PS_NG50.gds',
    evidence='docs/SA-012/CHECKPOINT1.md, CHECKPOINT2.md, docs/SA-012/corrective/contract.json')

# Organisations whose generated layout is verified (deterministic generator, prechecks, pinned DRC/LVS). Only these run.
VERIFIED = {
    'O50': dict(label='50 x 5 um (historical incumbent)', n_f=50, w_f_um=5.0, variant='standard', gds='Examples/sa005_benchmarks/PS_NG50.gds',
                cdl='Examples/sa005_benchmarks/PS_NG50.cdl', sha256='8eb7eabb7622f55c1795fb77e5eaed170541d2d696534e76a0db682bde489854',
                drc_lvs='docs/SA-012/checkpoint3/drc_lvs_A_O50_uniform.json'),
    'O25': dict(label='25 x 10 um', n_f=25, w_f_um=10.0, variant='standard', gds='Examples/sa012/SA12_NG50_O25x10.gds',
                cdl='Examples/sa012/SA12_NG50_O25x10.cdl', sha256='e26ccbbcd502b55b4d4fcdc3ce6e1f761ce592c25134b72b44ea55a63a8ec643',
                drc_lvs='docs/SA-012/checkpoint2/drc_lvs_SA12_NG50_O25x10.json'),
    'O25V2CAP': dict(label='25 x 10 um, Via2 rows capped', n_f=25, w_f_um=10.0,
                     variant='Via2-capped: Via2 count = O50 only; Metal2, Via1, Metal1 and Cont still differ (NOT a strict equal-all-resource design)',
                     gds='Examples/sa012/SA12_NG50_O25x10_V2CAP.gds', cdl='Examples/sa012/SA12_NG50_O25x10_V2CAP.cdl',
                     sha256='8eff90c201210a36590aafe17be39cfb581ad6dba26681c5474e9b81e8d5bee5',
                     drc_lvs='docs/SA-012/checkpoint2/drc_lvs_SA12_NG50_O25x10_V2CAP.json'),
}


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def on_grid(v):
    return abs(v / GRID_UM - round(v / GRID_UM)) < 1e-9


def legality(n_f, w_tot_um=FAMILY['w_tot_um'], l_um=FAMILY['l_um']):
    """-> dict(status, reasons, ...) for one equal-width single-row organisation of the family."""
    f = FAMILY
    reasons = []
    if abs(w_tot_um - f['w_tot_um']) > 1e-9:
        reasons.append(f"W_tot {w_tot_um:g} um not supported: the verified family has W_tot = {f['w_tot_um']:g} um")
    if abs(l_um - f['l_um']) > 1e-12:
        reasons.append(f"L {l_um:g} um not supported: channel length is fixed at {f['l_um']:g} um")
    out = dict(n_f=n_f, w_f_um=None, ng_per_cell=None, active_w_um=None, min_array_um=None)
    if n_f <= 0 or n_f % f['unit_cells']:
        reasons.append(f"N_f must be a positive multiple of the {f['unit_cells']} unit cells")
    else:
        w_f = w_tot_um / n_f
        ng = n_f // f['unit_cells']
        act = f['gate_pitch_um'] * ng + f['active_overhead_um']
        span = f['unit_cells'] * act + (f['unit_cells'] - 1) * f['min_cell_gap_um']
        out.update(w_f_um=w_f, ng_per_cell=ng, active_w_um=round(act, 6), min_array_um=round(span, 6))
        if not on_grid(w_f):
            reasons.append(f'finger width {w_f:.6g} um is not on the {GRID_UM * 1e3:g} nm grid (equal widths impossible)')
        if w_f > f['max_finger_w_um'] + 1e-12:
            reasons.append(f"finger width {w_f:g} um > PCell maximum {f['max_finger_w_um']:g} um")
        if w_f < f['min_finger_w_um'] - 1e-12:
            reasons.append(f"finger width {w_f:g} um < PCell minimum {f['min_finger_w_um']:g} um")
        if ng > f['max_ng_per_cell']:
            reasons.append(f"ng {ng} per unit cell > PCell maximum {f['max_ng_per_cell']}")
        if span > f['wa_um'] + 1e-9:
            reasons.append(f"does not fit the envelope: {f['unit_cells']} cells of {act:.3f} um active + gaps need {span:.2f} um > WA = "
                           f"{f['wa_um']:g} um (single row, fixed pads and feed)")
    ver = [k for k, v in VERIFIED.items() if v['n_f'] == n_f]
    if reasons:
        status = 'EXCLUDED'
    elif ver:
        status = 'VERIFIED'
    else:
        status = 'LEGAL_NOT_VERIFIED'
        reasons.append('legal and fits, but no generated layout of this organisation has been DRC/LVS-verified: not runnable')
    return dict(out, status=status, reasons=reasons, verified_keys=ver)


def enumerate_organisations(w_tot_um=FAMILY['w_tot_um'], l_um=FAMILY['l_um'], n_max=125):
    """Every multiple of the unit-cell count up to n_max, with its legality status and reasons (nothing hidden)."""
    return [legality(n, w_tot_um, l_um) for n in range(FAMILY['unit_cells'], n_max + 1, FAMILY['unit_cells'])]


def verify_sources():
    """-> {key: dict(path, sha256, ok)}: a verified organisation runs only if its file is byte-identical to the record."""
    out = {}
    for k, v in VERIFIED.items():
        p = ROOT / v['gds']
        h = sha256(p) if p.is_file() else None
        out[k] = dict(path=str(p), sha256=h, ok=h == v['sha256'])
    return out
