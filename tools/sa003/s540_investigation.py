"""SA-003 section 10: official S540 / S542 measurement structures (EXPLORATORY).

    python tools/sa003/s540_investigation.py   -> docs/SA-003/evidence/s540_s542_investigation.json

Sources (PDK 5e6d592 archive): libs.doc/meas/MOS/test_structures/S540_S565.gds and S540_565.pdf
(pad table), libs.doc/meas/MOS/SG13_nmosXm1Y3/*S540_*, *S542_* (IC-CAP MDM, 300 K).

M0 = official PSP alone, at the pad (SMU) voltages, with the MDM W/L/AS/AD/PS/PD.
M1 = M0 + BEOL access resistance. The access routing of these structures is a full
Metal1..TopMetal2 stack with dense via arrays (about 3.4 million cuts in S540); meshing
every cut is outside the present mesher's scope. M1 is therefore BOUNDED, not solved:
  upper bound: Metal1 alone carries the current (FEM, SA-002 passive extractor);
  lower bound: every metal layer in parallel with ideal vias (sheet-parallel scaling).
No series resistance is fitted. The measurement is two-wire at the pads (one force SMU per
terminal, no sense lines in the MDM header or pad table), so probe-needle/pad contact
resistance is inside the measured current and unknown.
"""
import json
import sys
import tempfile
import zipfile
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.resistance.mdm_parser import read_mdm  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime, FingerDevice, CoupledProblem, solve_operating_point  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical, illustrative_stack  # noqa: E402

ZIP = ROOT / 'IHP-Open-PDK-main/IHP-Open-PDK-main.zip'
GDS = ROOT / 'IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/test_structures/S540_S565.gds'
DUTS = {'S540_1': 'SG13_nmos~W10u0_L0u12_S540_1~dc_idvd~300K.mdm', 'S540_2': 'SG13_nmos~W10u0_L0u13_S540_2~dc_idvd~300K.mdm',
        'S542_1': 'SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm'}
VDS_POINTS = (0.05, 0.1)
EXT = {'D': 'nd', 'G': 'ng', 'S': 'ns', 'B': 'nb'}


def um(s):
    s = s.strip()
    mult = {'u': 1.0, 'n': 1e-3, 'p': 1.0}   # W/L in um; AS/AD in pm^2 -> um^2 with p (1e-12 m^2 = 1 um^2)
    return float(s[:-1]) * mult[s[-1]] if s[-1] in mult else float(s) * 1e6


def beol_bound(tmp):
    """S540_2 (W10 L0.13): Metal1-only FEM resistance of the two access straps."""
    import klayout.db as db
    ly = db.Layout(); ly.read(str(GDS)); c = ly.cell('S540')
    out = db.Layout(); out.dbu = ly.dbu; top = out.create_cell('S540_2_M1')
    win = db.Region(db.DBox(78, 800, 157, 895).to_itype(ly.dbu))
    pads = db.Region()
    for y in range(0, 1126, 125):
        pads.insert(db.DBox(0, y, 80, y + 80).to_itype(ly.dbu)); pads.insert(db.DBox(155, y, 235, y + 80).to_itype(ly.dbu))
    m1 = (db.Region(c.begin_shapes_rec(ly.layer(8, 0))).merged() - pads) & win   # pad stacks: ideal equipotentials
    # keep only the two access straps (the window also cuts sub-precision slivers of other shapes)
    straps = [db.DBox(80, 815, 129.66, 852.39), db.DBox(109.83, 852.62, 155, 890)]
    keep = db.Region()
    for poly in m1.each():
        bb = poly.bbox().to_dtype(ly.dbu)
        if any(abs(bb.left - s.left) < 0.02 and abs(bb.top - s.top) < 0.02 for s in straps):
            keep.insert(poly)
    if keep.count() != 2:
        raise RuntimeError(f'expected 2 access straps, found {keep.count()}')
    # The strap outlines carry nm-scale jogs below the mesher's segment precision; remove jogs
    # up to 20 nm (Region.smoothed). Changes the strap area by < 0.01 %; recorded.
    smooth = keep.smoothed(20)
    smoothing_area_change = abs(smooth.area() - keep.area()) / keep.area()
    # The source GDS DBU is 0.0010000000000000005 um: rebuild on an exact 1 nm grid, shifted
    # by (-80, -815) um, so coordinates carry no binary noise.
    out.dbu = 0.001
    for poly in smooth.each():
        pts = [db.Point(round(q.x * ly.dbu * 1000) - 80000, round(q.y * ly.dbu * 1000) - 815000) for q in poly.each_point_hull()]
        top.shapes(out.layer(8, 0)).insert(db.Polygon(pts))
    marks = {9000: (80.0, 815, 80.5, 852.39), 9001: (95.5, 847.19, 129.7, 848.86),     # left strap: pad edge -> diffusion row
             9002: (154.5, 852.62, 155.0, 890), 9003: (95.5, 856.15, 129.74, 857.82)}   # right strap
    for l, b in marks.items():
        top.shapes(out.layer(l, 0)).insert(db.DBox(b[0] - 80, b[1] - 815, b[2] - 80, b[3] - 815))
    p = Path(tmp) / 's540_2_m1.gds'; out.write(str(p))
    st = illustrative_stack('sg13g2_metal1_only', {'Metal1': ('8/0', 0.110)}, {}, note='SG13G2 target Metal1 only (upper bound)')
    res = {}
    for name, a, b in (('left_strap', '9000/0', '9001/0'), ('right_strap', '9002/0', '9003/0')):
        r = extract_probe_resistance(str(p), st, ProbeSpec(a), ProbeSpec(b), mesh_size_um=0.5, allow_common_terminal=True)
        res[name] = dict(status=r['status'], R_metal1_only_ohm=r.get('resistance', {}).get('R_eff_ohm'), diagnostics=r['diagnostics'])
    can = load_canonical()
    g_par = sum(1.0 / c.sheet_resistance_ohm_sq for c in can.conductors.values())
    scale = (1.0 / g_par) / 0.110
    total_up = sum(v['R_metal1_only_ohm'] for v in res.values() if v['R_metal1_only_ohm'])
    return dict(straps=res, smoothing_relative_area_change=smoothing_area_change, upper_bound_ohm=total_up, lower_bound_ohm=total_up * scale, parallel_stack_sheet_ohm_sq=1.0 / g_par,
                note='Both straps in series with the device (drain and source). The device-side marker is the Metal1 over the '
                     'diffusion contact row (ideal), the pad-side marker the strap edge at the pad (pad stack ideal).')


def main():
    rt = PspRuntime()
    tmp = Path(tempfile.mkdtemp(prefix='s540_'))
    z = zipfile.ZipFile(ZIP)
    pre = 'IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/SG13_nmosXm1Y3/'
    validity = rt.verify()['model_validity_um']
    bound = beol_bound(tmp)
    duts = {}
    for dut, fn in DUTS.items():
        f = tmp / fn; f.write_bytes(z.read(pre + fn))
        head = f.read_text(errors='replace')
        params, recs = read_mdm(f)
        meta = {k: re.search(rf'{k}\s+"([^"]*)"', head).group(1).strip() for k in ('MODULE', 'PIN_D', 'PIN_G', 'PIN_S', 'PIN_B', 'TEMP')}
        smus = re.findall(r'^\s+(v[dgsb])\s+V\s+\w\s+GROUND\s+(SMU\d)', head, re.M)
        w, l = um(params['MAIN.W']), um(params['MAIN.L'])
        geo = dict(AS=um(params['MAIN.AS']), AD=um(params['MAIN.AD']), PS=um(params['MAIN.PS']), PD=um(params['MAIN.PD']))
        row = dict(mdm=fn, mdm_header=meta, smu_force_only=dict(smus), w_um=w, l_um=l, geometry_um=geo, points=[])
        inside = validity['length'][0] - 1e-12 <= l <= validity['length'][1] and validity['width'][0] - 1e-12 <= w <= validity['width'][1]
        if not inside:
            row['status'] = 'UNSUPPORTED_GEOMETRY'
            row['diagnostic'] = f'L = {l} um outside the pinned PSP card validity {validity["length"]} um: no model comparison.'
            duts[dut] = row; continue
        vgs_values = sorted({round(r['vgs_V'], 6) for r in recs if 0.6 < r['vgs_V'] <= 1.2})
        for vgs in vgs_values:
            for vds in VDS_POINTS:
                m = min(recs, key=lambda r: abs(r['vgs_V'] - vgs) + abs(r['vds_V'] - vds))
                f0 = FingerDevice('M0', dict(EXT), w_um=w, l_um=l, geometry=geo)
                o = solve_operating_point(CoupledProblem(None, [f0], dict(EXT)), {'D': m['vds_V'], 'G': m['vgs_V'], 'S': 0.0, 'B': m['vbs_V']},
                                          rt, tmp / f'{dut}_{vgs}_{vds}')
                i0 = o['external']['currents_into_network_a']['D']
                r_meas = m['vds_V'] / m['id_A']; r0 = m['vds_V'] / i0
                pt = dict(vgs_v=m['vgs_V'], vds_v=m['vds_V'], id_measured_a=m['id_A'], id_M0_a=i0,
                          M0_minus_measured_relative=(i0 - m['id_A']) / m['id_A'], R_measured_ohm=r_meas, R_M0_ohm=r0)
                if dut == 'S540_2':
                    pt['R_M1_bounds_ohm'] = [r0 + bound['lower_bound_ohm'], r0 + bound['upper_bound_ohm']]
                    pt['BEOL_share_of_R_bounds'] = [bound['lower_bound_ohm'] / r0, bound['upper_bound_ohm'] / r0]
                row['points'].append(pt)
        row['status'] = 'COMPARED_EXPLORATORY'
        duts[dut] = row
        print(dut, [(p['vgs_v'], p['vds_v'], round(p['M0_minus_measured_relative'] * 100, 2)) for p in row['points']], flush=True)
    out = dict(classification='EXPLORATORY - measurement reference plane not established; not silicon validation',
               structures=dict(gds='libs.doc/meas/MOS/test_structures/S540_S565.gds (cells S540, S542)',
                               pad_table='libs.doc/meas/MOS/test_structures/S540_565.pdf: per device Sub/Gate/Source/Drain pads; '
                                         'S540: W 10 um, L 0.12/0.13/0.14/0.15/0.18 um; S542: W 5 um L 0.13/5/10, W 2 um L 0.13/2',
                               lvs='Official LVS on cell S540: 5 single-finger sg13_lv_nmos, W 10 um, AS = AD = 3.4 pm^2, '
                                   'PS = PD = 20.68 um, equal to the MDM header values'),
               reference_plane=dict(arrangement='two-wire: one force SMU per terminal (MDM ICCAP_INPUTS), one pad per terminal (pad table); '
                                                'no sense pads, no Kelvin connection',
                                    de_embedding='none documented in the MDM header or pad table',
                                    included_in_measurement='probe needle + pad contact, pad stack, access straps, Contact/diffusion, device',
                                    used_for_psp_extraction=('not established: the PDK documents these data as model-vs-measurement comparison '
                                                             '(libs.doc/meas/MOS/doc/report_nmos_lv.pdf); whether they entered the fit '
                                                             'is not stated'),
                                    temperature_c=27.0, bias='VS = VB = 0 V; VG 0.474-1.35 V; VD 0-1.35 V (MDM)',
                                    observation='Measured I_D at VDS = 0 is not zero (e.g. 68 nA, S540_2, VG 0.474 V): SMU offset/leakage '
                                                'floor; low-VDS points carry this absolute error'),
               beol_bound_S540_2=bound, duts=duts,
               conclusion=('The BEOL access of S540_2 is bounded between the full-stack and Metal1-only estimates; both are small '
                           'compared with the device resistance, and the unknown two-wire probe/pad contact resistance is of the same '
                           'order or larger. M1 cannot be distinguished from M0 with these data; no series resistance was fitted.'))
    dst = ROOT / 'docs/SA-003/evidence/s540_s542_investigation.json'
    dst.write_text(json.dumps(out, indent=2))
    print(json.dumps(bound, indent=1))


if __name__ == '__main__':
    main()
