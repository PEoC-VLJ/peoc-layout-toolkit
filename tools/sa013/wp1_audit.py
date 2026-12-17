"""SA-013 WP1: physical design-space audit of the two accepted SA-012 references (O50 incumbent B, O25 CM_O25_taper).

Writes docs/SA-013/checkpoint1/wp1/{references.json, resources_<ref>.json, geometry_<ref>.json, inventory.json,
contracts.json}. Geometry only: no electrical solve, no DRC/LVS run (the archived DRC/LVS verdicts are cited).

Usage: python tools/sa013/wp1_audit.py
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools' / 'sa013'))
import klayout.db as db  # noqa: E402

from klayout_power_switch_extractor.multilayer import resources as R  # noqa: E402
import geometry_probe as P  # noqa: E402

OUT = ROOT / 'docs' / 'SA-013' / 'checkpoint1' / 'wp1'
TECH = ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json'
PROFILE = ROOT / 'klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json'
GRID = 0.005

REFS = {
    'O50_B': dict(label='O50: 50 fingers x 5 um, historical SA-010 Method C incumbent B',
                  gds='docs/SA-012/checkpoint3/layouts/B_O50_hist_methodC_best.gds',
                  expect_sha256='e202a24fc2c7e881e3320e59a50021e4a791e514ab63a7a4cef6d69767872a1a',
                  geometry_hash='c93dc6cd6beeb982bee0ac2c93dbc1c0a747a4e3b653f10e5c5f3122ea9610d4',
                  record=('docs/SA-012/pilot/fine.json', 'B_O50_hist_methodC_best'),
                  low=('docs/SA-012/pilot/emfine.json', None),
                  drc_lvs='docs/SA-012/checkpoint3/drc_lvs_B_O50_hist_methodC_best.json',
                  organisation_source='Examples/sa005_benchmarks/PS_NG50.gds', expect_R=3.2727543685),
    'O25_taper': dict(label='O25: 25 fingers x 10 um, CM_O25_taper (SA-012 corrective, exact per-net Metal3)',
                      gds='docs/SA-012/corrective/layouts/CM_O25_taper.gds',
                      expect_sha256='b666aebfa576a01cbcf5f9421e747019f1c5bf9da3ea5ccd5e81f8c1feb7f8d2',
                      geometry_hash='5b0ed4073a7dcf31d3dd2b2faeb63a187fdeabafba517e6de76d86c345fb6aa8',
                      record=('docs/SA-012/corrective/fine.json', 'CM_O25_taper'),
                      low=('docs/SA-012/corrective/low.json', 'CM_O25_taper'),
                      drc_lvs='docs/SA-012/corrective/drc_lvs_CM_O25_taper.json',
                      organisation_source='Examples/sa012/SA12_NG50_O25x10.gds', expect_R=3.0189775353),
}


def jdump(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=str) + '\n', encoding='utf-8', newline='\n')


def rules():
    t = json.loads(TECH.read_text())['drc_rules']
    keys = ['M1_a', 'M1_b', 'M1_e', 'M1_e_w', 'M1_c', 'M1_c1', 'V1_a', 'V1_b', 'V1_b1', 'V1_b1_nr', 'V1_c', 'V1_c1',
            'Mn_a', 'Mn_b', 'Mn_e', 'Mn_e_w', 'Mn_f_w', 'Vn_a', 'Vn_b', 'Vn_b1', 'Vn_b1_nr', 'Vn_c', 'Vn_c1']
    return {k: t[k] for k in keys}


def profile_values():
    d = json.loads(PROFILE.read_text())
    out = {}
    for k in ('Metal1', 'Metal2', 'Metal3'):
        c = d['conductors'][k]
        out[k] = dict(Rs_target_ohm_sq=c['sheet_resistance']['target'], spec=c['sheet_resistance']['spec_name'])
    for k in ('Via1', 'Via2'):
        c = d['cuts'][k]
        out[k] = dict(R_cut_target_ohm=c['resistance_per_cut']['target'], spec=c['resistance_per_cut']['spec_name'],
                      I_max_per_cut_mA=c['electromigration']['limits'][0]['max'])
    return out


def record_point(path, key):
    d = json.loads((ROOT / path).read_text())
    rows = d['rows']
    if key is None:
        return None
    r = rows[key]['record'] if isinstance(rows, dict) else None
    return r


def metal2_corridor(gds, net, bus, rule_space):
    """Largest vertical extension (um) of a net's Metal2 bus away from the active (S down, D up) that keeps the wide-line
    spacing to every other-net Metal2 shape and stays inside the layout envelope (bbox). Pure geometry."""
    ly, top, l2n, nets, lay = R.extract_nets(gds)
    dbu = ly.dbu
    others = db.Region()
    for n, obj in nets.items():
        if n != net:
            others += l2n.shapes_of_net(obj, lay['Metal2'], True)
    bb = top.dbbox()
    x0, y0, x1, y1 = bus
    step = GRID
    ext = 0.0
    lim = (y0 - bb.bottom) if net == 'S' else (bb.top - y1)
    while ext + step <= lim + 1e-9:
        e = ext + step
        box = db.DBox(x0, y0 - e, x1, y0) if net == 'S' else db.DBox(x0, y1, x1, y1 + e)
        probe = db.Region(box.to_itype(dbu)).sized(round(rule_space / dbu))
        if not (probe & others).is_empty():
            break
        ext = e
    return round(ext, 4)


def via_rows(height, cut, space, enc):
    return max(0, int((height - 2 * enc + space) / (cut + space) + 1e-9))


def inventory(ref, geo, res, ru):
    n = geo['nets']
    s_strap, d_strap = n['S']['straps'], n['D']['straps']
    pitch = min(float(k) for k in geo['strap_pitch_hist_um'])
    w_now = s_strap[0]['width_um']; w_pcell = s_strap[0]['pcell_width_um']
    w_land = ru['V1_a'] + 2 * ru['V1_c']                     # Via1 landing: cut + side enclosure
    w_max_narrow = min(ru['M1_e_w'], pitch - ru['M1_b'])      # width <= wide threshold: normal spacing
    w_max_wide = pitch - ru['M1_e']                           # width > threshold: wide spacing
    w_max = w_max_narrow if w_max_wide <= ru['M1_e_w'] else max(w_max_narrow, w_max_wide)
    s_bus = n['S']['metal2_polygons_um'][0]; d_bus = n['D']['metal2_polygons_um'][0]
    hS, hD = s_bus[3] - s_bus[1], d_bus[3] - d_bus[1]
    gap = d_bus[1] - s_bus[3]
    H = hS + hD + gap
    enc1, sp1 = 0.06, ru['V1_b']                              # recipe: column enclosure 0.06 um (>= V1_c1), single column
    v1_max_S, v1_max_D = via_rows(hS, ru['V1_a'], sp1, enc1), via_rows(hD, ru['V1_a'], sp1, enc1)
    v2_rows_S = via_rows(hS, ru['Vn_a'], ru['Vn_b1'], 0.06); v2_rows_D = via_rows(hD, ru['Vn_a'], ru['Vn_b1'], 0.06)
    v2S, v2D = n['S']['via2_groups'][0], n['D']['via2_groups'][0]
    corridor = dict(S=metal2_corridor(ROOT / REFS[ref]['gds'], 'S', s_bus, ru['Mn_e']),
                    D=metal2_corridor(ROOT / REFS[ref]['gds'], 'D', d_bus, ru['Mn_e']))
    nets = res['nets']
    return dict(
        Metal1=dict(
            intrinsic='PCell S/D straps 0.16 um x finger width (inside the official nmos instances), gate/body PCell Metal1: immutable',
            discretionary=f'top-cell strap widening to {w_now} um on every S/D strap; gate straps and spine, body extension and spine (G/B nets, not on the S-D current path)',
            straps=dict(S=len(s_strap), D=len(d_strap), pitch_um=pitch, pcell_width_um=w_pcell, width_now_um=w_now,
                        strap_length_um=s_strap[0]['y_um'][1] - s_strap[0]['y_um'][0]),
            legal_width_range_um=[round(w_land, 4), round(w_max, 4)],
            width_bounds_reason=dict(lower=f"Via1 landing: V1.a {ru['V1_a']} + 2 x V1.c {ru['V1_c']}",
                                     upper=f"pitch {pitch} - M1.b {ru['M1_b']} with width <= M1.e_w {ru['M1_e_w']} (wider strips need M1.e {ru['M1_e']}: pitch - M1.e = {round(pitch - ru['M1_e'], 3)} < M1.e_w, so no legal wide strap)"),
            area_now_um2={k: nets[k]['Metal1']['area_um2'] for k in ('S', 'D')},
            intrinsic_um2={k: nets[k]['Metal1']['intrinsic_dbu2'] * 1e-6 for k in ('S', 'D')},
            contract_A='redistribute widening between straps of one net at fixed per-net Metal1 area (each strap in the legal range)',
            contract_B=f"widen all straps up to {round(w_max, 3)} um: +{round((w_max - w_now) * s_strap[0]['y_um'][1] * (len(s_strap) + len(d_strap)), 3)} um^2 at most",
            strap_extension='NOT_REPRESENTABLE inside the fixed device: strap length = active height (PCell); beyond the active the gate strap (top) and the body tap (bottom) occupy Metal1'),
        Via1=dict(
            sites='single cut column per strap where the strap overlaps its own-net Metal2 bus',
            per_strap_now=dict(S=n['S']['via1_per_strap_hist'], D=n['D']['via1_per_strap_hist']),
            per_strap_max_legal=dict(S=v1_max_S, D=v1_max_D), saturated=True,
            second_column=f"NOT_REPRESENTABLE: two columns need {round(2 * ru['V1_a'] + ru['V1_b'] + 2 * ru['V1_c'], 3)} um of Metal1 > legal strap width {round(w_max, 3)} um",
            cuts_now={k: nets[k]['Via1']['cuts'] for k in ('S', 'D')},
            contract_A='no free legal site: per-net Via1 count fixed and every site occupied -> Via1-only redistribution NOT_REPRESENTABLE; '
                       'cut positions can only move together with the Metal2 bus split (coupled Metal2+Via1)',
            contract_B='additional Via1 only with taller own-net Metal2 bus over the strap (coupled Metal2+Via1, at the cost of the other net) '),
        Metal2=dict(
            structure='one S bus (lower part of the active) and one D bus (upper part) per row, full array width; split gap '
                      f'{round(gap, 3)} um',
            bus_heights_um=dict(S=round(hS, 4), D=round(hD, 4), gap=round(gap, 4), active_height=round(H, 4)),
            area_now_um2={k: nets[k]['Metal2']['area_um2'] for k in ('S', 'D')},
            corridor_extension_um=corridor,
            corridor_reason=f"vertical growth away from the active until Mn.e {ru['Mn_e']} um to another net's Metal2 or the envelope",
            contract_A='x-dependent S/D split h_S(x) + h_D(x) = active height - gap at fixed per-net Metal2 area (moves Via1/Via2 sites with it)',
            contract_B='bus extension into the free corridor below (S) / above (D) the active: adds Metal2 area and new Via2 sites under own-net Metal3; no new Via1 sites (straps end at the active)'),
        Via2=dict(
            sites='arrays (0.29 um spacing) where an own-net Metal3 stripe crosses the own-net Metal2 bus',
            rows_now=dict(S=v2S['rows'], D=v2D['rows']), columns_now=dict(S=v2S['columns'], D=v2D['columns']),
            rows_max_legal=dict(S=v2_rows_S, D=v2_rows_D), saturated=v2S['rows'] == v2_rows_S and v2D['rows'] == v2_rows_D,
            cuts_now={k: nets[k]['Via2']['cuts'] for k in ('S', 'D')},
            contract_A='no free legal site -> Via2-only redistribution NOT_REPRESENTABLE; removal of cuts frees nothing usable at fixed count; '
                       'coupled with the Metal2 split (rows move with the bus height) or with Metal3 stripe widths (columns)',
            contract_B='more rows only with a taller own-net bus (Metal2 corridor), more columns only with wider own-net Metal3 stripes'),
        Metal3=dict(
            structure='interdigitated comb (10 stripes, gap 0.40 um) + per-net headers + pads',
            area_now_um2={k: nets[k]['Metal3']['area_um2'] for k in ('S', 'D')},
            contract_A='header profile (SA-012 exact-area taper, already optimised) and stripe-width redistribution between stripes of one net at fixed per-net area',
            contract_B='none proposed (Metal3 area is already equal to the O50 anchor per net)'),
    )


def main():
    ru = rules(); prof = profile_values()
    refs, inv = {}, {}
    for key, ref in REFS.items():
        gds = ROOT / ref['gds']
        sha = R.sha256(gds)
        res = R.resource_table(gds)
        src = R.resource_table(ROOT / ref['organisation_source'])
        geo = P.probe(gds)
        rec = record_point(*ref['record'])
        pt = rec['points'][0]
        refs[key] = dict(label=ref['label'], gds=ref['gds'], gds_sha256=sha, sha256_ok=sha == ref['expect_sha256'],
                         geometry_hash=ref['geometry_hash'], record=f"{ref['record'][0]} rows[{ref['record'][1]}]",
                         R_DS_on_fine_30mA_ohm=pt['R_DS_on_ohm'], R_matches_directive=abs(pt['R_DS_on_ohm'] - ref['expect_R']) < 1e-9,
                         R_ideal_ohm=pt['R_ideal_ohm'], R_equivalent_ohm=pt['R_equivalent_ohm'], em_30mA=dict(status=pt['em']['status'], max_by_layer=pt['em'].get('max_utilisation_by_layer'), max=pt['em'].get('max_utilisation')),
                         mesh=rec['mesh'], drc_lvs=ref['drc_lvs'], organisation_source=ref['organisation_source'],
                         frozen_device_identity=res['frozen_device_identity'],
                         device_identity_equals_organisation_source=res['frozen_device_identity'] == src['frozen_device_identity'],
                         bbox_um=res['bbox_um'], envelope_equals_source=res['bbox_um'] == src['bbox_um'],
                         delta_vs_organisation_source=R.compare(src, res))
        jdump(f'resources_{key}.json', res)
        jdump(f'geometry_{key}.json', geo)
        inv[key] = inventory(key, geo, res, ru)
    frozen = dict(device=['Activ, GatPoly, Cont, nSD/pSD, ThickGateOx (layer hashes)', 'official nmos / ptap1 PCell instances and placements',
                          'W, L, NG per instance (PCell variant cells)', 'gate and body connectivity (G/B nets: gate straps, spine, Via1, riser, pad)',
                          'external D/S Metal3 pads, G/B Metal2 pads and probe markers 9000..9003/0 (reference planes)',
                          'layout envelope (bbox)', 'PDK 5e6d592, PSP103 osdi 3d00d8fa, ngspice 22d5cae2, mos_tt, 27 C, V_GS 1.2 V, V_BS 0 V',
                          'numerical settings: partitioned backend, contact segmentation, h 0.15 / 0.075 um, EM pitch 0.1 um'],
                  check='frozen_device_identity (sha256 over device-layer hashes, PCell instance list and intrinsic Metal1/2/3) must equal the reference')
    contracts = dict(
        A=dict(name='Contract A: fixed resources (primary scientific comparison)',
               per_reference={k: dict(metal_area_dbu2={net: {l: R.resource_table(ROOT / REFS[k]['gds'])['nets'][net][l]['area_dbu2'] for l in R.METALS} for net in ('S', 'D')},
                                      via_cuts={net: {l: R.resource_table(ROOT / REFS[k]['gds'])['nets'][net][l]['cuts'] for l in R.CUTS} for net in ('S', 'D')},
                                      G_B_nets='byte-identical (not on the S-D current path)', envelope=refs[k]['bbox_um']) for k in REFS},
               rules=['per-layer, per-net metal area equal to the reference in exact DBU^2 (tolerance 0)',
                      'per-type, per-net via cut count equal to the reference (standard 0.19 um cuts only)',
                      'frozen device identity, pads, markers and envelope unchanged', 'redistribution of existing resources only',
                      'every proposal DRC-checked by construction (rule set below) and later by the pinned deck on exact bytes'],
               consequence='Both references use every legal Via1 and Via2 site; via changes under A are therefore always coupled with a Metal2 or Metal3 change.'),
        B=dict(name='Contract B: bounded resource expansion (PROPOSAL, not active until the assessor accepts its limits)',
               proposed_limits=dict(Metal1='strap widening up to the legal maximum (0.30 um)', Metal2='bus extension into the measured free corridor only',
                                    Via1='only sites created by the above', Via2='only sites created by the above',
                                    Metal3='no expansion'),
               reporting='marginal gain per added resource (ohm per um^2 of metal, ohm per cut), separate tables from Contract A; never called equal-resource'))
    import subprocess
    git = lambda *a: subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True).stdout.strip()
    rec0 = record_point(*REFS['O50_B']['record'])
    base = dict(develop=git('rev-parse', 'refs/heads/develop'), checkpoint_tag='sa012-joint-codesign',
                checkpoint_commit=git('rev-parse', 'sa012-joint-codesign^{commit}'), main=git('rev-parse', 'refs/heads/main'),
                tags=len(git('tag').splitlines()))
    runtime = dict(pdk_commit='5e6d592e4002946a4616f798c357f0f3c06cf3b6 (IHP-Open-PDK, pinned)',
                   fingerprints_of_reference_records='see docs/SA-012 records: code 73756e23, stack 58e6d394, ngspice 22d5cae2, osdi 3d00d8fa')
    jdump('references.json', dict(baseline=base, runtime=runtime, references=refs, rules=ru, profile=prof, frozen=frozen))
    jdump('inventory.json', inv)
    jdump('contracts.json', contracts)
    print(json.dumps({k: dict(sha256_ok=v['sha256_ok'], R=v['R_DS_on_fine_30mA_ohm'], R_ok=v['R_matches_directive'],
                              dev_eq=v['device_identity_equals_organisation_source'], env_eq=v['envelope_equals_source'],
                              delta=v['delta_vs_organisation_source']) for k, v in refs.items()}, indent=1))


if __name__ == '__main__':
    main()
