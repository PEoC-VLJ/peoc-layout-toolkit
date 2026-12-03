"""User-facing text for results and diagnostics (SA-008). Pure Python, no pya: the KLayout panels show
these strings and the tests check them headless.

Number format: engineering prefixes, 4 significant digits by default (full values stay in the JSON)."""
from __future__ import annotations

import math

_PREFIX = [(1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1.0, ''), (1e-3, 'm'), (1e-6, 'µ'), (1e-9, 'n'), (1e-12, 'p'), (1e-15, 'f')]


def eng(value, unit, digits=4, signed=False):
    """Engineering notation: eng(0.0123, 'A') -> '12.30 mA'. None -> 'n/a'."""
    if value is None:
        return 'n/a'
    if isinstance(value, float) and not math.isfinite(value):
        return f'{value} {unit}'
    v = float(value)
    if v == 0:
        return f"{'+' if signed else ''}0 {unit}"
    a = abs(v)
    for f, p in _PREFIX:
        if a >= f * 0.9999999:
            break
    x = v / f
    dec = max(0, digits - 1 - int(math.floor(math.log10(abs(x)))))
    s = f'{x:+.{dec}f}' if signed else f'{x:.{dec}f}'
    return f'{s} {p}{unit}'


CUT_STATUS_TEXT = {
    'COMPLETE': 'complete cross-section',
    'COMPLETE_UNRESOLVED': 'complete cross-section through an ideal patch (not resolved)',
    'PARTIAL': 'partial cut (ruler ends inside the metal)',
    'NOT_SEPARATING': 'cut does not separate the conductor (e.g. edge to a hole)',
    'PARTIAL_UNRESOLVED': 'partial cut through an ideal patch (not defined)',
    'NOT_SEPARATING_UNRESOLVED': 'non-separating cut through an ideal patch (not defined)',
    'COVERAGE_MISMATCH': 'mesh coverage differs from the drawn chord (not defined)',
}
ESTIMATOR_TEXT = {'consistent_flux': 'consistent (KCL) flux', 'line_integral': 'line integral of the element sheet current K'}


def format_cross_section(cs, fs=None):
    """Ruler cross-section result. Leads with the selected current, its estimator and scope; EM only for
    complete cuts; raw estimators as advanced details."""
    lines = [f"Cross-section on {cs['layer_name']} (net {cs['net']}): {CUT_STATUS_TEXT.get(cs['cut_status'], cs['cut_status'])}",
             f"  metal crossed by the ruler: {cs['conductor_width_um']:.4g} µm in {len(cs.get('intervals') or [])} interval(s)"]
    if cs.get('I_selected_a') is not None:
        lines.append(f"  Current I = {eng(cs['I_selected_a'], 'A', signed=True)}  [{ESTIMATOR_TEXT[cs['estimator']]}]"
                     f"  (positive = left to right of the ruler direction)")
    else:
        lines.append('  Current: not reported (' + cs['reason'] + ')')
    if cs['cut_status'] in ('PARTIAL', 'NOT_SEPARATING'):
        lines.append('  Scope: current through this segment only; mesh dependent, refine the mesh to check. '
                     'Not an EM check (needs a complete cut across the conductor).')
    physical = bool(getattr(fs, 'physical', True)) if fs is not None else True
    if cs['cut_status'] == 'COMPLETE' and fs is not None:
        from . import em_screening as em
        lim = em.metal_limit(fs.stack.conductor_by_gds(cs['layer']), cs['conductor_width_um'])
        if not physical:
            lines.append('  EM: not applicable (normalised 1 V solution, no physical current)')
        else:
            cl = em.classify_cut(cs, lim)
            rule = lim.get('rule') or lim.get('reason')
            lines.append(f"  EM screening at the reference conditions: {cl['status']}"
                         + (f", utilisation {cl['utilisation']:.3g} of {eng(lim['limit_mA'] * 1e-3, 'A')} ({rule})"
                            if cl.get('utilisation') is not None else f' ({rule})'))
    elif cs['cut_status'] != 'COMPLETE':
        lines.append('  EM: not evaluated for this cut (only complete cross-sections enter EM screening)')
    if cs.get('flags'):
        lines.append(f"  flags: {', '.join(cs['flags'])}")
    lines.append('  Advanced: I_line = ' + eng(cs['I_line_a'], 'A', 6, True) + '; I_consistent = ' + eng(cs['I_consistent_a'], 'A', 6, True)
                 + ('' if cs.get('I_consistent_applicable') else ' (NOT applicable to this cut: diagnostic only)'))
    return '\n'.join(lines)


# ----------------------------------------------------------------------------------- extraction results
STATUS_ADVICE = {
    'OK': '',
    'FOOTPRINT_MISMATCH': 'The terminal shape is not represented by the mesh: not a quantitative result.',
    'FOOTPRINT_TOPOLOGY': 'The terminal pieces are not represented one-to-one by the mesh: not a quantitative result.',
    'EMPTY_INTERSECTION': 'A marker does not overlap the selected conductor: draw the marker box over the metal.',
    'AMBIGUOUS_LAYER': 'A marker overlaps several conductors: choose the conductor layer explicitly.',
    'MULTIPLE_ISLANDS': 'A marker touches several unconnected metal islands: split it, or allow a common terminal.',
    'CONFLICTING_TERMINALS': 'The two terminals overlap on the same conductor.',
    'OPEN': 'No metal/via path joins the two terminals.',
    'OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH': 'The terminals connect only through diffusion/poly: use MOSFET mode for a transistor.',
    'SHORT': 'The terminals are joined by an ideal patch (e.g. one via landing touches both).',
}


LAYER_NAMES = {'8/0': 'Metal1', '10/0': 'Metal2', '30/0': 'Metal3', '50/0': 'Metal4', '67/0': 'Metal5', '126/0': 'TopMetal1',
               '134/0': 'TopMetal2'}         # SG13G2 GDS numbers (display only)


def badge(status):
    """Status text that does not rely on colour."""
    return f'[OK] {status}' if status in ('OK', 'SOLVED', 'CONVERGED', 'PREPARED') else f'[!] {status}'


def passive_summary(r):
    """(headline, details) of a passive probe extraction result."""
    st = r['status']
    mesh = (r.get('configuration') or {}).get('mesh_size_um')
    tech = r.get('technology') or {}
    if st == 'OK':
        R = r['resistance']['R_eff_ohm']
        head = (f"Passive resistance  R = {eng(R, 'Ω')}   (probe A to B, mesh {mesh} µm, "
                f"{tech.get('profile_id')} {tech.get('value_set')})")
    else:
        head = f"{badge(st)}  {STATUS_ADVICE.get(st, 'No result.')}"
    L = ['RESULT', f"  Status: {badge(st)}"]
    if st == 'OK':
        res = r['resistance']
        L.append(f"  R_eff = {res['R_eff_ohm']:.6g} Ω = (V_A - V_B) / I_A, linear passive network (bias independent)")
        pe = r.get('physical_excitation')
        if pe:
            L.append(f"  Excitation: I_A = {eng(pe['I_A_a'], 'A')} -> V_AB = {eng(pe['V_AB_v'], 'V')}, P = {eng(pe['power_w'], 'W')}")
            for name, f in r['fields']['per_layer'].items():
                j = f.get('max_current_density_MA_per_cm2')
                L.append(f"  {name}: raw peak |K| {f['max_sheet_current_mA_per_um']:.3g} mA/µm" + (f" (|J| {j:.3g} MA/cm²)" if j else '')
                         + ' - mesh dependent near corners')
    L.append('TERMINALS')
    for k in ('A', 'B'):
        p = (r.get('probes') or {}).get(k)
        if p:
            L.append(f"  Probe {k}: marker {p['marker']} -> {p['layer']} ({p['binding']}), footprint {p['footprint_area_um2']:.4g} µm²")
    fc = r.get('footprint_conformity')
    if fc:
        if fc['status'] == 'CONFORMING':
            worst = max((t['max_piece_symmetric_difference_relative'] or 0.0) for t in fc['terminals'].values())
            L.append(f"  Terminal footprints: conforming (worst shape mismatch {100 * worst:.2g} %, "
                     f"limit {100 * fc['gate']['max_relative_symmetric_difference']:.1f} %)")
        else:
            for n in fc['failures']:
                t = fc['terminals'][n]
                L.append(f"  Terminal {n} on {t.get('layer_name')}: drawn {t['intended_area_um2']:.4g} µm², meshed {t['represented_area_um2']:.4g} µm², "
                         f"mismatch {100 * (t['max_piece_symmetric_difference_relative'] or 0):.2f} % (limit 0.5 %)")
    if 'numerics' in r and 'conservation' in r:
        n = r['numerics']; c = r['conservation']
        L += ['NUMERICAL CHECKS (discretisation and solver; not physical accuracy)', f"  Mesh {mesh} µm: {n['matrix_dim']} nodes, {n['triangles']} triangles, {n['vias']} vias; solver {n['method']}, "
              f"residual {n['relative_residual']:.1e}",
              f"  Conservation: KCL {c['kcl_free_node_normalised']:.1e}, power balance {c['power_balance_relative']:.1e}",
              f"  Power split at 1 V: metal {c['p_metal_w']:.4g} W, vias {c['p_vias_w']:.4g} W"]
    L += ['MODEL', f"  Technology: {tech.get('profile_id')} [{tech.get('classification')}, {tech.get('value_set')}]; "
                   'sheet model with lumped vias; not silicon-validated (Model scope / help)']
    diag = [f"  Note: {d}" for d in r.get('diagnostics', [])] + [f"  Warning: {w}" for w in r.get('warnings', [])]
    if diag:
        L += ['DIAGNOSTICS'] + diag
    if r.get('timings'):
        L.append(f"Time {r['timings']['total_s']:.2f} s")
    return head, '\n'.join(L)


def mos_summary(prep, r, names=None):
    """(headline, details) of a MOSFET R_DS(on) point. names: GDS layer -> conductor name of the selected profile
    (falls back to the SG13G2 display names)."""
    names = names or LAYER_NAMES
    st = r.get('status') or prep.get('status')
    b = r.get('bias', {}) or {}
    drive = 'fixed current' if r.get('control') == 'fixed_current' else 'fixed voltage'
    if r.get('R_DS_on_ohm') is not None:
        e = r['external']['currents_into_network_a']
        head = (f"MOSFET  R_DS(on) = {eng(r['R_DS_on_ohm'], 'Ω')}  at V_DS {eng(b.get('VDS_v'), 'V')}, V_GS {b.get('VGS_v')} V, "
                f"I_D {eng(e['D'], 'A')} ({drive}; static V_DS/I_D, not differential)")
    else:
        diag = (r.get('diagnostics') or prep.get('diagnostics') or ['no result'])
        head = f"{badge(st)}  " + (STATUS_ADVICE.get(st) or str(diag[0])[:200])
    L = ['RESULT', '  Mode: MOSFET on-resistance (bias dependent, nonlinear: never rescaled)', f"  Status: {badge(st)}",
         f"  Bias: V_DS = {b.get('VDS_v')} V, V_GS = {b.get('VGS_v')} V, V_BS = {b.get('VBS_v')} V (external, V_S = 0); drive: {drive}"]
    if r.get('R_DS_on_ohm') is not None:
        e = r['external']['currents_into_network_a']
        L += [f"  R_DS(on) = {r['R_DS_on_ohm']:.6g} Ω = (V_D - V_S) / I_D",
              f"  I_D = {eng(e['D'], 'A')}, I_S = {eng(e['S'], 'A')}, I_G = {e['G']:.2e} A, I_B = {e['B']:.2e} A (into the network)"]
        eq = r['energy_equivalent_resistance_ohm']
        comp = eq['components']
        L.append('LOSS SPLIT (energy-equivalent resistance P_k / I_D²; the parts sum to R_DS(on) with the gate/body term)')
        tot = r['R_DS_on_ohm'] or 1.0
        rows = dict(devices='devices (PSP: channel and intrinsic)', vias='vias (lumped)', metals='metals (sheet FEM)')
        for k, v in sorted(((k, v) for k, v in comp.items() if not k.startswith('metal_')), key=lambda kv: -abs(kv[1])):
            L.append(f"  {rows.get(k, k):<38} {v:10.4g} Ω  {100 * v / tot:6.2f} %")
            if k == 'metals':
                for mk, mv in comp.items():
                    if mk.startswith('metal_'):
                        L.append(f"    {names.get(mk[6:], mk[6:]):<36} {mv:10.4g} Ω  {100 * mv / tot:6.2f} %")
        L.append(f"  {'gate/body term -(V_G I_G + V_B I_B)/I_D²':<38} {-eq['gate_body_term_ohm']:10.2e} Ω")
        L.append(f"  {'R_DS(on)':<38} {r['R_DS_on_ohm']:10.4g} Ω  100.00 %   (identity residual {eq['identity_residual_ohm']:.1e} Ω)")
        s = r['finger_current_statistics']
        L.append(f"  Finger I_D: min {eng(s['min_a'], 'A')}, max {eng(s['max_a'], 'A')}, spread {s['spread_relative'] * 100:.3g} %")
        L += ['NUMERICAL CHECKS (discretisation and solver; not physical accuracy)',
              f"  Conservation: KCL {r['kcl']['max_relative']:.1e}, power balance {r['power']['balance_relative']:.1e}"]
    if prep.get('status') == 'PREPARED':
        n = prep['numerics']
        L.append(f"  Devices: {len(prep['fingers'])} LVS fingers ({prep['fingers'][0]['model']}); gate -> {prep['gate']['net_name']}, "
                 f"body -> {prep['body']['net_name']}; width segments {prep.get('width_segments')}")
        L.append(f"  Network: mesh {n['mesh_size_um']} µm, {n['network_nodes']} nodes, {n['triangles']} triangles, {n['vias']} vias")
        fc = prep.get('footprint_conformity') or {}
        if fc:
            L.append(f"  Terminal patches: {fc['status']} ({fc.get('finger_groups_checked')} finger contact groups + D/S probes)")
        L += ['MODEL', '  ' + prep['model_boundary']['production'] + '. Excluded: ' + prep['model_boundary']['excluded']
              + '. Not silicon-validated (Model scope / help).']
    diag = [f"  Note: {d}" for d in (r.get('diagnostics') or prep.get('diagnostics') or [])] + [f"  Warning: {w}" for w in prep.get('warnings', [])]
    if diag:
        L += ['DIAGNOSTICS'] + diag
    return head, '\n'.join(L)


SCOPE_TEXT = (
    'Model scope and limitations (read before using a number)\n\n'
    'What it computes\n'
    ' - Passive: effective resistance between two marker-defined terminals from a full 2-D sheet-conductor FEM of the\n'
    '   metal layers of the SELECTED technology profile with lumped vias (its own values; see Selected profile below).\n'
    ' - MOSFET (IHP SG13G2 only): static V_DS/I_D at the entered bias: official LVS devices + PSP 103.6 (ngspice) coupled to\n'
    '   the extracted metal/via network. Nonlinear: never rescaled.\n'
    ' - Fields: potential, voltage drop, sheet current K (A/µm), thickness-averaged J (A/µm²), Joule power density and EM\n'
    '   utilisation on the FEM mesh. Native 2.5D extrudes 2-D sheet fields; it is not a 3-D solution.\n'
    ' - Optimisation (IHP SG13G2 only): the supported PS_NG Metal3 comb/header family, fixed current(s), fixed area,\n'
    '   bounded budget. Results are local, never claimed optimal.\n\n'
    'Not established / not modelled\n'
    ' - Silicon validation: NOT ESTABLISHED for any profile (SG13G2: no compatible Kelvin measurement; PSP card fitted by IHP).\n'
    ' - Contact/diffusion reference plane: unresolved; finger terminals are ideal equipotential Contact landings.\n'
    ' - Metal1 contact segmentation: convergence of Metal1 losses NOT demonstrated (total R is insensitive).\n'
    ' - Contact EM: NOT_MODELLED. EM screening exists only for profiles with published EM rules (IHP SG13G2: limits at\n'
    '   105 °C, 11 years, DC, < 0.01 % failures); other profiles: NOT_AVAILABLE.\n'
    '   A screening, not a lifetime prediction or sign-off.\n'
    ' - Temperature: sheet resistances at the profile reference temperature unless a temperature model is selected;\n'
    '   no self-heating (no electrothermal coupling).\n'
    ' - No layout in Examples/ is fabrication-ready. Not a sign-off tool.\n\n'
    'Uncertainty\n'
    ' - Mesh and solver uncertainty are reported per result. Physical model uncertainty (contact plane, segmentation,\n'
    '   PSP card) is not quantified and does not cancel exactly between layouts.\n'
    ' - SA-006 optimisation numbers in the demonstration are frozen reference evidence (with SA-007 errata), not\n'
    '   regenerated by this release.')


def proof_text(p):
    """User text for a drain-side capacity proof record."""
    if not p:
        return 'Capacity proof: not computed'
    s = p['status']
    if s == 'INFEASIBLE_PROVEN':
        return (f"EM infeasibility PROVEN at {eng(abs(p['current_a']), 'A')} (Metal3, drain side): capacity "
                f"{eng(p['capacity_a'], 'A')}, ratio {p['ratio']:.3g}. Every shape of the family fails Metal3 EM; the search can "
                'still minimise R or the violation.')
    if s == 'NOT_DECIDED_BY_BOUND':
        return (f"At {eng(abs(p['current_a']), 'A')}: capacity bound {eng(p['capacity_a'], 'A')} not exceeded (ratio {p['ratio']:.3g}); "
                'feasibility is decided only by evaluated candidates.')
    return f"Capacity proof not available: {p.get('reason')}"


OPT_CLASS_TEXT = {
    'OPTIMISED_LOCAL': 'local improvement within the budget (not a global optimum)',
    'NO_VALID_CANDIDATE': 'no valid candidate was evaluated',
    'FEASIBLE_IN_DECLARED_SCOPE': 'EM-feasible candidate found (scoped EM screening at the reference conditions)',
    'INFEASIBLE_PROVEN': 'EM infeasible for every shape of the family (drain-side capacity proof)',
    'NO_FEASIBLE_CANDIDATE_FOUND': 'no EM-feasible candidate among those evaluated (NOT a proof of infeasibility)',
    'EM_UNKNOWN': 'EM status unknown for all evaluated candidates (coverage)',
    'TARGET_UNREACHABLE': 'the fixed current is not reachable at the given V_GS',
    'RESOURCE_LIMIT': 'stopped by a resource limit',
    'EVALUATION_FAILED': 'evaluations failed (see the log)',
}
