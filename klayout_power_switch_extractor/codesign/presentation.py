"""Plain-data presentation and freshness logic of the Device + Metal3 co-design workflow (no Qt; tested directly).

Freshness (fail closed): a prepared design set, an evaluation result, a displayed field and an export are valid only while
  * the canonical technology profile digest is unchanged,
  * every organisation source still has its verified SHA-256,
  * every candidate GDS on disk still has the SHA-256 recorded when it was generated, and
  * (results) the evaluated GDS SHA-256 and geometry hash equal the prepared design's.
"""
from __future__ import annotations

from pathlib import Path

from .family import VERIFIED, sha256

SCOPE = ('Device + Metal3 co-design of the verified SG13G2 LV NMOS PS_NG50 generator family only (fixed W_tot and L, '
         'verified finger organisations, per-net Metal3 equal to the O50 anchor in exact DBU^2). Static matched-current '
         'FEM-PSP extraction (official PSP103, mos_tt, 27 C, V_GS 1.2 V, V_BS 0). Arbitrary imported layouts are NOT '
         'regenerable here. EM is a scoped screen, not a reliability sign-off. No silicon, fabrication, efficiency or '
         'dynamic claim.')
SNAPSHOT_LAYERS = ('1/0', '5/0', '6/0', '8/0', '10/0', '19/0', '29/0', '30/0', '9000/0', '9001/0', '9002/0', '9003/0')


def scope_text(profile=None, active=None):
    """Visible scope: fixed device, the bound canonical profile and (if different) the dialog's active profile."""
    from .family import FAMILY
    from .scope import CURRENTS_A, MESHES_UM, ORGANISATIONS, PROFILE_ID, VALUE_SET
    pr = profile or {}
    t = (f"Fixed scope: {FAMILY['id']}, W_tot = {FAMILY['w_tot_um']:g} um and L = {FAMILY['l_um']:g} um (not adjustable); "
         f"organisations {', '.join(ORGANISATIONS)} (uniform / legal taper); currents {', '.join(f'{c * 1e3:g}' for c in CURRENTS_A)} mA; "
         f"meshes h = {', '.join(f'{m:g}' for m in MESHES_UM)} um. Profile: bound to {PROFILE_ID} ('{VALUE_SET}' values, digest "
         f"{str(pr.get('digest'))[:12]}); the technology selector of the other workflows is not used here.")
    if active and active != PROFILE_ID:
        t += f' The active profile of the dialog ({active}) is NOT used by this workflow.'
    return t


def view_stale(design, layout, cell):
    """Reasons the in-memory candidate layout differs from the prepared candidate geometry (empty = identical). Unsaved
    edits that leave the geometry identical (edit + undo) are valid; any difference or an unreadable snapshot is not."""
    from ..ui.geometry_snapshot import snapshot
    ref = (design or {}).get('snapshot') or {}
    if not ref.get('snapshot'):
        return ['no geometry snapshot was recorded for this candidate (prepare again)']
    why = []
    if cell is None or layout is None:
        return ['the candidate cell is not available in the view']
    if cell.name != ref.get('cell'):
        why.append(f"the view shows cell {cell.name!r}, not the candidate cell {ref.get('cell')!r}")
    if abs(layout.dbu - (ref.get('dbu') or 0)) > 1e-15:
        why.append('the database unit differs from the candidate')
    cur = snapshot(layout, cell, SNAPSHOT_LAYERS)
    if cur is None:
        why.append('the in-memory geometry could not be read (fail closed)')
    elif cur != ref['snapshot']:
        why.append('the in-memory candidate geometry differs from the evaluated candidate (unsaved or foreign edit)')
    return why


FAMILY_TEXT = dict(per_net_matched='Per-net matched (primary contract: S and D Metal3 each equal to the O50 anchor)',
                   total_area_original='Original total-area study (SEPARATE: total Metal3 equal, per-net reallocated)')


def profile_digest():
    try:
        from ..profiles.canonical import load_canonical
        prov = getattr(load_canonical(), 'provenance', None) or {}
        return prov.get('profile_digest') or prov.get('profile_sha256')
    except Exception:
        return None


def context(designs=None):
    """Snapshot of everything a co-design result depends on (outside the code itself)."""
    src = {}
    for k, v in VERIFIED.items():
        try:
            src[k] = sha256(Path(v['path']) if 'path' in v else _root() / v['gds'])
        except Exception:
            src[k] = None
    files = {}
    for name, d in (designs or {}).items():
        p = d.get('gds')
        try:
            files[name] = sha256(p) if p and Path(p).is_file() else None
        except Exception:
            files[name] = None
    return dict(profile_digest=profile_digest(), sources=src, files=files)


def _root():
    from .family import ROOT
    return ROOT


def stale_reasons(ref, cur, designs=None):
    """-> list of reasons (empty = fresh). ref/cur from context(); designs: the prepared public records."""
    why = []
    if ref is None or cur is None:
        return ['no recorded context']
    if ref.get('profile_digest') is None or cur.get('profile_digest') != ref.get('profile_digest'):
        why.append('the technology profile changed (or its digest could not be read)')
    for k, v in VERIFIED.items():
        if cur['sources'].get(k) != v['sha256']:
            why.append(f'the {k} organisation source changed or is missing')
    for name, d in (designs or {}).items():
        if d.get('gds_sha256') and cur['files'].get(name) != d['gds_sha256']:
            why.append(f'the candidate file of {name} changed or is missing')
    return why


def result_stale(design, result):
    """Reasons a stored evaluation result no longer belongs to the prepared design (empty = consistent)."""
    why = []
    if not design or not result:
        return ['no design or result']
    if result.get('gds_sha256') != design.get('gds_sha256'):
        why.append('evaluated GDS differs from the prepared design')
    if result.get('geometry_hash') != design.get('geometry_hash'):
        why.append('evaluated geometry hash differs from the prepared design')
    return why


# ------------------------------------------------------------------------------------------------ tables (lists of rows)
def legality_rows(orgs):
    return [[o['n_f'], f"{o['w_f_um']:.4g}", o['status'], ', '.join(o.get('verified_keys') or []) or '-',
             '; '.join(o.get('reasons') or []) or '-'] for o in orgs]


def resource_rows(res):
    rows = []
    for k, r in (res.get('rows') or {}).items():
        a, c, d = r['area_um2'], r['counts'], r.get('delta_vs_O50') or {}
        da, dc = d.get('area_um2', {}), d.get('counts', {})
        rows.append([k, f"{a['Metal1']:.2f} ({da.get('Metal1', 0):+.2f})", f"{a['Metal2']:.2f} ({da.get('Metal2', 0):+.2f})",
                     f"{a['Metal3']:.2f}", f"{c['Cont']} ({dc.get('Cont', 0):+d})", f"{c['Via1']} ({dc.get('Via1', 0):+d})",
                     f"{c['Via2']} ({dc.get('Via2', 0):+d})", r.get('bbox_um')])
    return rows


def budget_text(b):
    pn = b['per_net_dbu2']
    return (f"Per-net Metal3 budgets (exact, from the O50 anchor): S {pn['S']} DBU² ({pn['S'] / 1e6:.3f} µm²), "
            f"D {pn['D']} DBU² ({pn['D'] / 1e6:.3f} µm²); total {b['total_um2']:.3f} µm². Lower layers (Metal1, Metal2, "
            "Cont, Via1, Via2) are frozen per organisation and disclosed below (not equalised).")


def design_rows(designs):
    out = []
    for name, d in designs.items():
        v = (d.get('verification') or {}).get('status', '-')
        err = d.get('area_error_dbu2') or {}
        out.append([name, d.get('kind'), d.get('status'), d.get('geometry_hash') or '-', d.get('gds_sha256') or '-',
                    f"S {err.get('S', '-')} / D {err.get('D', '-')}", v])
    return out


def _em_cell(p):
    from .payloads import em_text, known_violations
    e = p.get('em') or {}
    if not e.get('status'):
        return '-'
    return em_text(dict(status=e['status'], violations=known_violations(e.get('counts'))))


def _prov(p):
    pv = p.get('provenance') or {}
    fp = (pv.get('fingerprints') or {}).get('code')
    return f"SESSION; {pv.get('evaluator', '-')}; code {str(fp)[:8]}; {pv.get('accounting', '-')}"


def result_rows(results):
    """Session evaluations: operating point, mesh, status, resistances, numerics, EM with known violations, provenance."""
    out = []
    for name, r in results.items():
        for p in r.get('points') or []:
            out.append([name, f"{p.get('I_target_a', 0) * 1e3:.4g}", p.get('mesh_h_um'), p.get('eval_status') or p.get('status'),
                        _f(p.get('R_DS_on_ohm')), _f(p.get('R_ideal_ohm')), _f(p.get('R_excess_ohm')),
                        _e(p.get('setpoint_relative_error')), _e(p.get('kcl_max_relative')), _e(p.get('power_balance_relative')),
                        _em_cell(p), f"{p.get('wall_s') or 0:.0f}", _prov(p)])
    return out


def _src(r):
    s = r.get('source') or ''
    return 'ARCHIVED' if s.startswith('ARCHIVED') else ('SESSION' if s.startswith('SESSION') else (s or '-'))


def ranking_rows(rank):
    return [[r['rank'], r['name'], _src(r), _f(r['R_ohm']), f"{(r.get('I_a') or 0.03) * 1e3:g}", r.get('mesh_h_um'),
             (r.get('validation') or {}).get('status', '-')] for r in rank]


def em_rows(rank):
    from .payloads import em_text
    return [[r['rank'] if r['rank'] is not None else 'not ranked', r['name'], _src(r),
             '-' if r.get('I_a') is None else f"{r['I_a'] * 1e3:g}", '-' if r.get('h_um') is None else r['h_um'],
             r['em_status'], '-' if r.get('max_utilisation') is None else f"{r['max_utilisation']:.3f}",
             em_text(dict(status=r['em_status'], violations=r.get('violations'))) if r.get('violations') else '-']
            for r in rank]


def paired_text(records, family):
    from .ranking import paired
    by = {r['name']: r for r in records if r['family'] == family}
    refs = [n for n in ('A_O50_uniform', 'B_O50_hist_methodC_best') if n in by]
    lines = []
    for n, r in by.items():
        if n in refs:
            continue
        for ref in refs:
            p = paired(r, by[ref])
            if p['verdict'] == 'NOT_AVAILABLE':
                lines.append(f'{n} vs {ref[0]}: NOT_AVAILABLE (fine and coarse records of both needed)')
            else:
                lines.append(f"{n} vs {ref[0]}: dR_fine {p['d_fine_ohm'] * 1e3:+.2f} mΩ ({100 * p['d_fine_rel']:+.2f} %), "
                             f"paired mesh indicator {p['sensitivity_indicator_ohm'] * 1e3:.2f} mΩ -> {p['verdict']}")
    return '\n'.join(lines) or 'no paired comparison available'


def _f(x):
    return '-' if x is None else f'{x:.6f}'


def _e(x):
    return '-' if x is None else f'{x:.1e}'
