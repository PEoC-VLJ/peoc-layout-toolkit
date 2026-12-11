"""Plain-data presentation and freshness helpers of the Multilayer & Via co-design tab (no Qt; testable without KLayout)."""
from __future__ import annotations

from pathlib import Path

SCOPE = ('Multilayer & Via co-design of the audited SG13G2 LV NMOS references of SA-013 (O50_B, O25_taper) with the audited '
         'legal Metal1 / Via1 / Metal2 / Via2 recipes only. Devices, Metal3, pads, G/B routing and the envelope are fixed. '
         'Contract A keeps every per-net resource fixed; Contract B adds resources within per-net budgets (<= the frozen '
         'SA-013 limit). Static matched-current FEM-PSP extraction (official PSP103, mos_tt, 27 C, V_GS 1.2 V, V_BS 0). '
         'EM is a scoped screen, not a reliability sign-off. New candidates are NOT DRC/LVS-verified unless their exact bytes '
         'have a pinned bundle. Arbitrary imported layouts are not supported here. No silicon, fabrication or dynamic claim.')
BUDGET_KEYS = ('Metal1', 'Metal2', 'Metal3', 'Via1', 'Via2')


def _f(v, n=6):
    return '-' if v is None else f'{v:.{n}g}'


def profile_digest():
    from ..codesign.presentation import profile_digest as pd
    return pd()


def context(cfg=None, candidates=None):
    """Everything a prepared candidate set depends on outside the code: profile digest, pinned reference bytes, configuration
    digest and every candidate file's SHA-256 (None = missing)."""
    from ..multilayer.resources import sha256
    from .references import REFERENCES
    from ..codesign.family import ROOT
    refs = {}
    for k, v in REFERENCES.items():
        p = ROOT / v['gds']
        refs[k] = sha256(p) if p.is_file() else None
    files = {}
    for n, c in (candidates or {}).items():
        p = Path(c.get('gds') or '')
        files[n] = sha256(p) if c.get('gds') and p.is_file() else None
    return dict(profile_digest=profile_digest(), references=refs, config_digest=(cfg or {}).get('digest'), files=files)


def stale_reasons(ref, cur, candidates=None):
    why = []
    if ref is None or cur is None:
        return ['no prepared candidate set']
    if ref.get('profile_digest') != cur.get('profile_digest'):
        why.append('the canonical technology profile changed')
    for k, h in (ref.get('references') or {}).items():
        if (cur.get('references') or {}).get(k) != h:
            why.append(f'the pinned reference {k} changed on disk')
    if ref.get('config_digest') != cur.get('config_digest'):
        why.append('the frozen configuration changed')
    for n, c in (candidates or {}).items():
        if c.get('gds') and (cur.get('files') or {}).get(n) != c.get('gds_sha256'):
            why.append(f'candidate {n}: file changed or missing since generation')
    return why


def result_stale(cand, result):
    why = []
    if not cand or not result:
        return ['candidate or result missing']
    if result.get('gds_sha256') and result['gds_sha256'] != cand.get('gds_sha256'):
        why.append('the result was computed on different GDS bytes')
    return why


def identity_text(ident, cfg=None):
    if not ident:
        return '-'
    x0, y0, x1, y1 = ident['envelope_bbox_um']
    dev = ident.get('frozen_device_identity') or {}
    dtxt = dev if isinstance(dev, str) else ', '.join(f'{k}: {str(v)[:40]}' for k, v in list(dev.items())[:3])
    return (f"{ident['label']}\nGDS SHA-256 {ident['gds_sha256'][:16]}; envelope ({x0:g}, {y0:g}; {x1:g}, {y1:g}) µm.\n"
            f"Fixed devices: {dtxt}\nReference planes: {ident['reference_planes']}.\nModel scope: {ident['model_scope']}."
            + (f"\nFrozen configuration digest {cfg['digest'][:16]}." if cfg else ''))


def limit_text(limit):
    return '; '.join(f"{n}: " + ', '.join(f"{k} {limit[n][k]:g}{' µm²' if k.startswith('Metal') else ''}" for k in BUDGET_KEYS)
                     for n in ('S', 'D'))


def candidate_rows(cands):
    out = []
    for n, c in cands.items():
        inc = ((c.get('budget') or {}).get('increments') or {}).get('total') or {}
        out.append([n, c.get('resource_class'), c.get('status'), (c.get('construction') or {}).get('status', 'LEGAL' if c.get('recipe') == 'REF' else '-'),
                    (c.get('representability') or {}).get('status', '-'), (c.get('budget') or {}).get('status', '-'),
                    (c.get('verification') or {}).get('status', '-'),
                    f"+{inc.get('metal_um2', 0):g} µm², {inc.get('cuts', 0):+d} cuts" if inc else '-',
                    _f((c.get('prediction') or {}).get('dR_predicted_ohm'), 4), str(c.get('gds_sha256') or '-')[:12]])
    return out


def diagnostics_text(cands):
    lines = []
    for n, c in cands.items():
        if c.get('status') != 'LEGAL':
            lines.append(f"{n}: {c.get('status')}: {'; '.join(c.get('reasons') or []) or '-'}")
        if (c.get('verification') or {}).get('status') != 'VERIFIED' and c.get('status') in ('LEGAL', 'NOT_REPRESENTABLE'):
            lines.append(f"{n}: DRC/LVS {c['verification']['status']}: {c['verification'].get('reason', '')}")
    return '\n'.join(lines) or 'All candidates LEGAL, representable, within budget and DRC/LVS VERIFIED on their exact bytes.'


def result_rows(results):
    from .ranking import em_text
    out = []
    for name, r in results.items():
        pts = r.get('points') or []
        if not pts:
            out.append([name, '-', r.get('h_um'), r.get('status'), '-', '-', '-', '-', '-', str(r.get('error') or r.get('reason') or '')[:120], '-'])
        for p in pts:
            em = p.get('em') or {}
            out.append([name, f"{(p.get('I_target_a') or 0) * 1e3:g}", p.get('mesh_h_um'), p.get('eval_status'), _f(p.get('R_DS_on_ohm')),
                        _f(p.get('R_excess_ohm'), 4), _f(p.get('setpoint_relative_error'), 2), _f(p.get('kcl_max_relative'), 2),
                        _f(p.get('power_balance_relative'), 2),
                        em_text(dict(status=em.get('status'), max_utilisation=em.get('max_utilisation'), counts=em.get('counts'),
                                     coverage=em.get('coverage'), unknown=em.get('unknown'), by_layer=em.get('max_utilisation_by_layer')))
                        if em.get('status') else (p.get('note') or '-'),
                        f"{((p.get('provenance') or {}).get('evaluator'))}; code {str((((p.get('provenance') or {}).get('fingerprints') or {}).get('code')))[:8]}"])
    return out


def src(r):
    s = r.get('source') or ''
    return 'ARCHIVED' if s.startswith('ARCHIVED') else ('SESSION' if s.startswith('SESSION') else s or '-')


def ranking_rows(rank, candidates=None):
    from .ranking import em_text, per_resource
    out = []
    for d in rank:
        r = d['row']
        c = next((v for v in (candidates or {}).values() if v.get('gds_sha256') == r.get('gds_sha256')), None)
        inc = ((c or {}).get('budget') or {}).get('increments')
        pr = per_resource(d.get('dR_measured_ohm'), inc) if r.get('contract') == 'B' else {}
        out.append([d['rank'], r['name'], src(r), _f(r['R_ohm']), _f(d.get('dR_measured_ohm'), 4), d.get('reference') or 'NOT_COMPARABLE',
                    _f(pr.get('ohm_per_um2'), 3) if pr else '-', _f(pr.get('ohm_per_cut'), 3) if pr else '-',
                    (r.get('verification') or {}).get('status', '-'), em_text(r.get('em'))])
    return out


def em_rows(ranked, unranked):
    from .ranking import em_text
    return ([[d['rank'], d['row']['name'], src(d['row']), em_text(d['row'].get('em'))] for d in ranked]
            + [['not ranked', r['name'], src(r), em_text(r.get('em'))] for r in unranked])


def loss_table(rows):
    from .ranking import loss_rows
    out = []
    for L in loss_rows(rows):
        p, t = L['parts'], L['total_w']
        out.append([L['name'], src(L)] + [f"{_f(p[k] * 1e3 if p[k] is not None else None, 4)} ({100 * p[k] / t:.1f} %)" if (p[k] is not None and t) else '-'
                                         for k in ('Metal1', 'Metal2', 'Metal3', 'vias', 'devices')])
    return out


def pvm_rows(pvm):
    return [[x['name'], src(x), _f(x['dR_predicted_ohm'], 4), _f(x['dR_measured_ohm'], 4), x['prediction_label']] for x in pvm]


def sensitivity_rows(rows):
    from .sensitivity import CATEGORY_TEXT
    return [[x['quantity'], _f(x['value_ohm'], 5), CATEGORY_TEXT[x['category']], x.get('note') or '-'] for x in rows]
