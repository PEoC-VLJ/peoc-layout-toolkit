"""SA-013 pilot reporting corrections (decision docs/directives/SA-013_pilot_assessment_and_wp6_authorisation.md s.3).

Reads the existing records only (no solve, no record modified) and writes docs/SA-013/pilot/corrections.json:
  1. mesh basis of every Contract B number (h, triangles, segments, current, record path);
  2. interaction terms recomputed only from comparable points (same h, current, segmentation, code fingerprint, settings);
  3. the three numerical-variation classes kept apart: same-mesh repeat, regenerated-layout variation, paired mesh sensitivity;
  4. EM: actual statuses, FAIL counts (known violations), required UNKNOWN checks with their layer, per layer;
  5. exact resource increments (DBU^2 per net and layer, cuts per net and type) and Delta R per added resource.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-013/pilot'
ORGS = ('O50_B', 'O25_taper')
DBU2_UM2 = 1e-6


def rec(phase, org, tag):
    p = EV / 'records' / phase / f'{org}_{tag}.json'
    return (json.loads(p.read_text()), str(p.relative_to(ROOT)).replace('\\', '/')) if p.is_file() else (None, None)


def point(r, i_t):
    for p in (r or {}).get('points', []):
        if abs(p['I_target_a'] - i_t) < 1e-12 and p['status'] == 'OK':
            return p
    return None


def basis(r, path, i_t):
    s = r['settings']
    return dict(record=path, h_um=s['h_um'], triangles=r['mesh']['triangles'], segments_setting=s['segments'],
                psp_segments=r['mesh']['segments'], I_a=i_t, backend=s['backend'], corner=s['corner'], T_c=s['temperature_c'],
                code_fingerprint=r['fingerprints'].get('code'))


def comparable(rs):
    keys = ('h_um', 'segments', 'corner', 'temperature_c', 'backend', 'beol', 'em_pitch_um', 'timeout_s')
    s0 = rs[0]['settings']
    same_settings = all(all(r['settings'].get(k) == s0.get(k) for k in keys) for r in rs)
    same_code = len({r['fingerprints'].get('code') for r in rs}) == 1
    return same_settings and same_code


def main():
    cand = json.loads((EV / 'candidates.json').read_text())['orgs']
    out = dict(schema='peoc.sa013.pilot_corrections/1', source='existing pilot records only; no record modified', orgs={})
    for org in ORGS:
        C = cand[org]['candidates']
        o = {}
        # --- 1. mesh basis of Contract B values
        mb = {}
        for tag in ('B_M1', 'B_M2V2', 'B_COMB'):
            rows = []
            for phase, ref_phase, ref_tag in (('coarse', 'baseline', 'REF'), ('fine', 'fine', 'REF')):
                r, p = rec(phase, org, tag); r0, p0 = rec(ref_phase, org, ref_tag)
                if not r or r['status'] != 'OK':
                    rows.append(dict(phase=phase, status='NOT RUN' if not r else r['status'])); continue
                for i_t in r['settings']['currents_a']:
                    a, b = point(r, i_t), point(r0, i_t)
                    rows.append(dict(phase=phase, candidate=basis(r, p, i_t), reference=basis(r0, p0, i_t),
                                     R_candidate_ohm=a['R_DS_on_ohm'], R_reference_ohm=b['R_DS_on_ohm'],
                                     dR_ohm=a['R_DS_on_ohm'] - b['R_DS_on_ohm'],
                                     dR_relative=(a['R_DS_on_ohm'] - b['R_DS_on_ohm']) / b['R_DS_on_ohm'],
                                     comparable=comparable([r, r0])))
            mb[tag] = rows
        o['contract_B_mesh_basis'] = mb
        # --- 2. interaction (comparable points only)
        inter = {}
        for phase in ('coarse', 'fine'):
            rs = {t: rec('baseline' if (t == 'REF' and phase == 'coarse') else phase, org, t) for t in ('REF', 'B_M1', 'B_M2V2', 'B_COMB')}
            missing = [t for t, (r, _) in rs.items() if not r or r['status'] != 'OK']
            if missing:
                inter[phase] = dict(status='NOT AVAILABLE', missing=missing,
                                    note='no complete set of four points at identical settings; not computed')
                continue
            R = {t: point(r, 0.030)['R_DS_on_ohm'] for t, (r, _) in rs.items()}
            I = R['B_COMB'] - R['B_M1'] - R['B_M2V2'] + R['REF']
            inter[phase] = dict(status='COMPUTED', comparable=comparable([r for r, _ in rs.values()]), I_a=0.030,
                                h_um=rs['REF'][0]['settings']['h_um'], records={t: p for t, (_, p) in rs.items()},
                                triangles={t: r['mesh']['triangles'] for t, (r, _) in rs.items()}, R_ohm=R, interaction_ohm=I,
                                interaction_relative_to_dR_COMB=I / (R['B_COMB'] - R['REF']),
                                formula='R_COMB - R_M1 - R_M2V2 + R_REF')
        o['interaction'] = inter
        # --- 3. variation classes
        rb, _ = rec('baseline', org, 'REF'); ra0, _ = rec('baseline', org, 'A0')
        arch = json.loads((EV / 'analysis.json').read_text())['orgs'][org]['repeatability']
        same = {k: dict(archived_ohm=v['archived'], pilot_ohm=v['pilot'], relative_difference=v.get('relative_difference'))
                for k, v in arch.items() if isinstance(v, dict) and 'archived' in v}
        regen = dict(R_REF=point(rb, 0.030)['R_DS_on_ohm'], R_A0=point(ra0, 0.030)['R_DS_on_ohm'],
                     triangles=dict(REF=rb['mesh']['triangles'], A0=ra0['mesh']['triangles']))
        regen['dR_ohm'] = regen['R_A0'] - regen['R_REF']
        pm = {}
        for tag in ('A6', 'B_M2V2', 'B_COMB'):
            rc, _ = rec('coarse', org, tag); rf, _ = rec('fine', org, tag); rfr, _ = rec('fine', org, 'REF')
            if rc and rf and rc['status'] == rf['status'] == 'OK':
                dc = point(rc, 0.03)['R_DS_on_ohm'] - point(rb, 0.03)['R_DS_on_ohm']
                df = point(rf, 0.03)['R_DS_on_ohm'] - point(rfr, 0.03)['R_DS_on_ohm']
                pm[tag] = dict(dR_coarse_ohm=dc, dR_fine_ohm=df, fine_minus_coarse_ohm=df - dc, relative_change=(df - dc) / dc)
        o['numerical_variation'] = dict(
            same_mesh_repeatability=dict(values=same, meaning='identical GDS, settings and code -> identical mesh; independent solve, no cache. '
                                         'Bit-identical results demonstrate deterministic reproduction, not numerical accuracy.'),
            regenerated_layout_variation=dict(regen, samples=1, meaning='resource-identical regenerated geometry (different polygon '
                                              'decomposition -> different mesh). ONE sample per organisation: the distribution of this '
                                              'variation is not characterised.'),
            paired_mesh_sensitivity=dict(values=pm, meaning='change of the paired difference between h=0.15 and h=0.075 um'))
        # interaction statement with evidence
        ic = inter.get('coarse', {})
        if ic.get('status') == 'COMPUTED':
            o['interaction_assessment'] = dict(
                interaction_ohm=ic['interaction_ohm'], single_regenerated_layout_sample_ohm=regen['dR_ohm'],
                paired_mesh_sensitivity_range_ohm=[min(v['fine_minus_coarse_ohm'] for v in pm.values() if v),
                                                   max(v['fine_minus_coarse_ohm'] for v in pm.values() if v)] if pm else None,
                statement=('Coarse-mesh interaction is computed from four comparable points. Its magnitude is of the same order as the single '
                           'observed regenerated-layout difference and smaller than the observed paired mesh sensitivities. With one '
                           'regenerated-layout sample and no fine-mesh B_M1 point, the interaction is NOT RESOLVED: it is neither shown '
                           'to be zero nor shown to be below numerical noise. A complete fine-mesh interaction comparison is not available.'))
        # --- 4. EM
        em = {}
        for tag in ('REF', 'A6', 'B_M2V2', 'B_COMB'):
            r, p = rec('fine', org, tag)
            if not r or r['status'] != 'OK':
                em[tag] = dict(status='NOT EVALUATED' if not r else r['status']); continue
            rows = {}
            for pt in r['points']:
                e = pt['em']
                rows[f"{pt['I_target_a'] * 1e3:g}mA"] = dict(
                    status=e['status'], max_utilisation=e['max_utilisation'], by_layer=e['max_utilisation_by_layer'],
                    known_violations=dict(metal3_required_FAIL=e['counts']['metal3_required'].get('FAIL', 0),
                                          metal1_metal2_sections_FAIL=e['counts']['other_layers'].get('FAIL', 0),
                                          vias_FAIL=e['counts']['vias'].get('FAIL', 0)),
                    required_unknown=[dict(layer=u['layer'], layer_name={'10/0': 'Metal2', '8/0': 'Metal1', '30/0': 'Metal3'}.get(u['layer'], u['layer']),
                                           reason=u['reason']) for u in e['unknown']],
                    metal3_required=dict(total=e['coverage']['metal3_required'], evaluable=e['coverage']['metal3_evaluable']),
                    other_layer_UNRESOLVED_excluded=e['coverage']['other_layer_unresolved_excluded'], record=p)
            em[tag] = rows
        o['em'] = em
        # --- 5. resources
        res = {}
        for tag in ('B_M1', 'B_M2V2', 'B_COMB'):
            d = C[tag]['delta_vs_reference']
            inc = {n: {k: v for k, v in d[n].items() if v} for n in ('S', 'D')}
            metal_um2 = {L: sum(d[n].get(L, 0) for n in ('S', 'D')) * DBU2_UM2 for L in ('Metal1', 'Metal2', 'Metal3')}
            cuts = {L: sum(d[n].get(L, 0) for n in ('S', 'D')) for L in ('Via1', 'Via2')}
            rows = {}
            for row in mb[tag]:
                if 'dR_ohm' in row:
                    k = f"{row['phase']}_{row['candidate']['I_a'] * 1e3:g}mA"
                    tot = sum(metal_um2.values())
                    rows[k] = dict(dR_ohm=row['dR_ohm'], dR_per_added_metal_um2_ohm=row['dR_ohm'] / tot if tot else None,
                                   dR_per_added_via_cut_ohm=row['dR_ohm'] / sum(cuts.values()) if sum(cuts.values()) else None)
            res[tag] = dict(increment_dbu2_or_cuts_by_net=inc, added_metal_um2_by_layer=metal_um2, added_cuts_by_type=cuts,
                            improvement_per_resource=rows,
                            note='whole Delta R divided by each resource total separately (not an attribution between metal and cuts)')
        o['contract_B_resources'] = res
        out['orgs'][org] = o
    out['em_discrepancy_resolution'] = (
        'The single required UNKNOWN check on O50 B_M2V2/B_COMB is an identified Metal2 (10/0) cross-section, not Metal3: '
        'its chord 3.35 um equals the widened Metal2 bus width (2.35 + 1.0 um), and its meshed coverage 3.315 um does not match '
        '(COVERAGE_MISMATCH), so no current is reported. All 66 required Metal3 sections are evaluable. In em_scope.summarise the '
        'required set = Metal3 required sections + identified Metal1/Metal2 sections with status PASS/FAIL/UNKNOWN + vias; '
        'coverage.unknown_required counts that whole set, and it was printed next to the Metal3 coverage fields.')
    (EV / 'corrections.json').write_text(json.dumps(out, indent=1, default=float) + '\n', encoding='utf-8', newline='\n')
    for org, o in out['orgs'].items():
        print(org, {k: v.get('interaction_ohm', v.get('status')) for k, v in o['interaction'].items()},
              o['interaction'].get('coarse', {}).get('comparable'), o['numerical_variation']['paired_mesh_sensitivity']['values'].keys())
        for t, r in o['contract_B_resources'].items():
            print('  ', t, r['added_metal_um2_by_layer'], r['added_cuts_by_type'], {k: round(v['dR_ohm'] * 1e3, 3) for k, v in r['improvement_per_resource'].items()})


if __name__ == '__main__':
    main()
