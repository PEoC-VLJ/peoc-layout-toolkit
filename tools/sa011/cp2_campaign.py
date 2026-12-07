"""SA-011 Checkpoint 2 campaign (decision of 2026-12-07): P1-P8 on real layout geometry under the hard ledger caps.

Usage: python tools/sa011/cp2_campaign.py <stage> [<stage> ...]     stages: s1 s2 s3 s4 s5 s6 s7
Every stage is resumable and writes docs/SA-011/checkpoint2/<stage>_*.json; the ledger (docs/SA-011/checkpoint2/ledger.json)
accumulates across runs and is charged BEFORE every expensive action (failed and aborted attempts stay charged).
Derived layout copies (production comparison markers) and raw field arrays go to the git-ignored validation/sa011/.
Original GDS files are only read; their SHA-256 is checked before and after every stage (a change aborts the campaign).

Stages
  s1  GF180 asymmetric_three_cuts: 9-candidate exhaustive pilot (M, F, S x4) at h = 0.104; production comparison and
      [B, A] production-equivalence; independent FVM case 1 (A-B, per-cut currents); fields of A-B.
  s2  GF180 parallel_cuts_four and l_path_metaltop: 4 candidates (2 markers + 2 unused squares) at h = 0.104,
      independent FVM cases 2 and 3, production comparison and [B, A] equivalence.
      (Refinement studies at h = 0.052 / 0.026 were attempted three times and aborted (contact-node cap, then the
      grounded-factorisation probe); the refined-reference cap of 3 is exhausted by those attempts, so CP2 has no
      refined FEM study. SA-009-C1 production refinement vs FVM for the same fixtures is cited, not re-run.)
  s3  explorer_bus (SG13G2): discovery (grid, label, marker, exclusion, min separation, access sets), 12-candidate
      exhaustive pilot M/F, partition study P2 (S with 1/2/4/8 slices in x and y = 8 configurations), production
      comparisons on a derived marker copy, [B, A] equivalence, operator cache cold/warm; P8: the same pilot with GF180
      and the imported synthetic profile.
  s4  drain_bus_probes (SG13G2, private repository only): markers + grid, exhaustive M/F/S, production comparisons
      including the OPEN marker 9002.
  s5  NMOS_NG1_W5_L013 passive: markers + grid on Metal1/Metal2, exhaustive M/F (many DISCONNECTED pairs).
  s6  PS_NG10 passive: 16 candidates (2 um pad-centre squares + 1 um grid squares), exhaustive M/F, S on a subset,
      role-restricted queries, production comparisons, full workflow example with field reconstruction export.
  s7  PS_NG50 map (only after s6 and a preflight memory estimate): 64 candidates, 63 F queries from the drain pad.
"""
import hashlib
import json
import math
import sys
import time
import traceback
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools' / 'sa009'))
import numpy as np  # noqa: E402
import klayout.db as kdb  # noqa: E402

from klayout_power_switch_extractor.explorer import engine as en  # noqa: E402
from klayout_power_switch_extractor.explorer import layout_discovery as ld  # noqa: E402
from klayout_power_switch_extractor.explorer.assembly import (LayoutScope, OperatorCache, build_model,  # noqa: E402
                                                              code_digest)
from klayout_power_switch_extractor.explorer.contract import Candidate  # noqa: E402
from klayout_power_switch_extractor.geometry.contact_footprints import QUANTUM_UM as Q  # noqa: E402
from klayout_power_switch_extractor.explorer.ledger import GIB, BudgetExceeded, Ledger, rss_bytes  # noqa: E402
from klayout_power_switch_extractor.explorer.operator import from_system  # noqa: E402
from klayout_power_switch_extractor.explorer.partition import assign_slices  # noqa: E402
from klayout_power_switch_extractor.profiles.registry import make_stack  # noqa: E402
from klayout_power_switch_extractor.profiles.technology import load_profile  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import ProbeSpec, extract_probe_resistance  # noqa: E402
import fvm_reference as fvm  # noqa: E402

OUT = ROOT / 'docs/SA-011/checkpoint2'; OUT.mkdir(parents=True, exist_ok=True)
DER = ROOT / 'validation/sa011'; DER.mkdir(parents=True, exist_ok=True)
LEDGER = Ledger(OUT / 'ledger.json')
I_PHYS = 1e-3                                   # physical excitation for exported fields (A); R does not depend on it
GF = load_profile(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json', 'nominal', builtin=True)
SG = make_stack('sg13g2:target')
SYN = load_profile(json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8')))
FIX = dict(
    three=ROOT / 'Examples/sa009/gf180/asymmetric_three_cuts.gds',
    par4=ROOT / 'Examples/sa009/gf180/parallel_cuts_four.gds',
    lpath=ROOT / 'Examples/sa009/gf180/l_path_metaltop.gds',
    bus_sg13g2=ROOT / 'Examples/sa011/sg13g2/explorer_bus.gds',
    bus_gf180=ROOT / 'Examples/sa011/gf180/explorer_bus.gds',
    bus_synthetic=ROOT / 'Examples/sa011/synthetic/explorer_bus.gds',
    drain_bus=ROOT / 'Examples/sa002_demo/drain_bus_probes.gds',
    nmos_ng1=ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds',
    ps_ng10=ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds',
    ps_ng50=ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')


# ================================================================================================ utilities
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


HASH0 = {k: sha(p) for k, p in FIX.items()}


def check_hashes():
    now = {k: sha(p) for k, p in FIX.items()}
    bad = [k for k in FIX if now[k] != HASH0[k]]
    if bad:
        raise RuntimeError(f'original GDS changed: {bad}')
    return now


def jdefault(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    if isinstance(o, Path):
        return str(o.relative_to(ROOT)).replace('\\', '/') if o.is_absolute() and ROOT in o.parents else str(o)
    return str(o)


def save(name, obj):
    p = OUT / f'{name}.json'
    p.write_text(json.dumps(obj, indent=1, default=jdefault, sort_keys=False) + '\n', encoding='utf8', newline='\n')
    print('wrote', p.relative_to(ROOT))
    return p


def rel(p):
    return str(Path(p).relative_to(ROOT)).replace('\\', '/')


def lay_of(stack, cname):
    return tuple(int(x) for x in stack.conductors[cname].gds.split('/'))


def sq(stack, cname, cx, cy, s, origin='USER', **kw):
    h = s / 2
    fp = tuple((round(x, 9), round(y, 9)) for x, y in ((cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)))
    return Candidate(layer=lay_of(stack, cname), footprint=fp, origin=origin, **kw)


def cand_rec(b):
    c = b.cand
    return dict(stable_id=c.stable_id, origin=c.origin, layer=b.gds, layer_name=b.layer_name, footprint=c.footprint,
                bbox=c.bbox, area_um2=c.area_um2, status=b.status, reason=b.reason, access_set=c.access_set,
                contact_rows=None if b.rows is None else int(len(b.rows)), conformity=b.conformity,
                contact_interface=c.contact.interface_state, notes=c.notes)


def short(sid, ids):
    return ids.get(sid, sid)


def pick(found, n_total, keep=('MANUAL', 'LABEL', 'USER')):
    """Deterministic subset: every manual/marker/label/user candidate, then GRID candidates evenly spaced in the
    stable discovery order until n_total. Unselected generated candidates get a reasoned record."""
    fixed = [c for c in found['candidates'] if c.origin in keep]
    grid = [c for c in found['candidates'] if c.origin not in keep]
    k = max(0, n_total - len(fixed))
    if k >= len(grid):
        sel = grid
    else:
        idx = sorted({int(round(i * (len(grid) - 1) / max(1, k - 1))) for i in range(k)}) if k > 1 else ([0] if k else [])
        sel = [grid[i] for i in idx]
    dropped = [dict(stable_id=c.stable_id, origin=c.origin, bbox=c.bbox,
                    reason='NOT_SELECTED_CANDIDATE_CAP (deterministic even subsampling of accepted grid candidates)')
               for c in grid if c not in sel]
    return fixed + sel, dropped


def timed(fn, *a, **kw):
    t0 = time.perf_counter(); r = fn(*a, **kw); return r, time.perf_counter() - t0


def ok_records(recs):
    return {(r['a'], r['b']): r for r in recs if r['status'] == 'OK'}


def compare(ref, got):
    """Relative R difference (got vs ref) over pairs OK in both; class / status agreement over all pairs."""
    rr, gg = ok_records(ref), ok_records(got)
    common = sorted(set(rr) & set(gg))
    d = [abs(gg[k]['R'] - rr[k]['R']) / rr[k]['R'] for k in common]
    same_class = all(x['pair_class'] == y['pair_class'] and x['status'] == y['status'] for x, y in zip(ref, got))
    return dict(pairs_compared=len(common), max_rel_diff=max(d) if d else None, mean_rel_diff=float(np.mean(d)) if d else None,
                classes_and_statuses_identical=same_class, ok_only_in_ref=len(set(rr) - set(gg)), ok_only_in_got=len(set(gg) - set(rr)))


def strip(recs):
    keep = ('a', 'b', 'pair_class', 'status', 'reason', 'method', 'R', 'I_A', 'time_s', 'residual', 'factor_nnz', 'n_free',
            'bordered_dim', 'bordered_residual', 'bordered_cond_1norm_est', 'fallback_reason', 'reduced_residual', 'reduced_free')
    return [{k: v for k, v in r.items() if k in keep} for r in recs]


# ================================================================================================ method runner
def mfs(model, fixture, *, m=True, s_configs=(), s_pairs=None, pairs=None, f_rows=None, use_f=True, s_max_pairs=None, f_force=()):
    """Exhaustive (or given) pair set with M, F and S on ONE common model. Returns dict with records and costs."""
    pairs = en.pair_list(model) if pairs is None else pairs
    out = dict(pairs=len(pairs), methods={}, costs={})
    nvd = 0
    if m:
        rss0 = rss_bytes()
        rm, t = timed(en.run_pairs, model, pairs, 'M', ledger=LEDGER, fixture=fixture)
        out['methods']['M'] = strip(rm)
        okm = [r for r in rm if r['status'] == 'OK']
        nvd = len(okm)
        out['costs']['M'] = dict(total_s=t, pairs_solved=nvd, per_pair_s=(sum(r['time_s'] for r in okm) / nvd) if nvd else None,
                                 factor_nnz_mean=float(np.mean([r['factor_nnz'] for r in okm])) if okm else None,
                                 rss_delta_bytes=rss_bytes() - rss0)
    if not use_f:
        out['F_contact_set'] = dict(note='F not run for this model (contact-response RHS budget reserved); M is the result')
        out['_rm'] = out['_rf'] = rm; out['_cr'] = None; out['_in_f'] = set()
        out['valid_distinct_pairs'] = sum(1 for r in rm if r['pair_class'] == 'VALID_DISTINCT')
        out['classes'] = {c: sum(1 for r in rm if r['pair_class'] == c) for c in {r['pair_class'] for r in rm}}
        return out
    rhs_left = LEDGER.caps['contact_response_rhs'] - LEDGER.data['totals']['contact_response_rhs']
    cap = min(LEDGER.caps['unique_contact_nodes_per_run'], f_rows or 10 ** 9, rhs_left)
    sel = [model.candidate(x) for x in f_force]
    rows = set(int(r) for b in sel for r in b.rows)
    for b in sorted([b for b in model.valid() if b not in sel], key=lambda b: (len(b.rows), b.cand.stable_id)):  # greedy
        new = rows | set(int(r) for r in b.rows)
        if len(new) <= cap:
            sel.append(b); rows = new
    excl = [b for b in model.valid() if b not in sel]
    out['F_contact_set'] = dict(cap=cap, f_rows_budget=f_rows, rhs_left_before=rhs_left, all_valid_unique_rows=int(len(model.unique_contact_rows())), F_rows=len(rows),
                                F_candidates=len(sel), excluded_from_F=[b.cand.stable_id for b in excl],
                                rule=('F evaluates pairs whose two candidates are in the contact set (greedy by contact rows, '
                                      'smallest first, under the cap); every other valid pair is evaluated by M'))
    LEDGER.check_contact_nodes(len(rows))
    rss0 = rss_bytes()
    LEDGER.check_rss()
    cr, t_setup = timed(en.ContactResponse, model, sel, LEDGER, fixture)
    LEDGER.check_rss()
    in_f = set(b.cand.stable_id for b in sel)
    fp = [p for p in pairs if not (p[0].status == 'VALID' and p[1].status == 'VALID') or
          (p[0].cand.stable_id in in_f and p[1].cand.stable_id in in_f)]
    mp = [p for p in pairs if p not in fp]
    rf_f, t_q = timed(en.run_pairs, model, fp, 'F', engine=cr, ledger=LEDGER, fixture=fixture)
    if mp and m:
        mm = {(r['a'], r['b']): r for r in rm}
        rf_m = [dict(mm[(a.cand.stable_id, b.cand.stable_id)], method='M (outside F contact set)') for a, b in mp]
    else:
        rf_m = en.run_pairs(model, mp, 'M', ledger=LEDGER, fixture=fixture) if mp else []
        for r in rf_m:
            r['method'] = 'M (outside F contact set)'
    order = {(a.cand.stable_id, b.cand.stable_id): k for k, (a, b) in enumerate(pairs)}
    rf = sorted(rf_f + rf_m, key=lambda r: order[(r['a'], r['b'])])
    out['methods']['F'] = strip(rf)
    okf = [r for r in rf_f if r['status'] == 'OK']
    out['costs']['F'] = dict(setup_s=t_setup, timings_s=cr.timings_s, queries_s=t_q,
                             per_query_s=(sum(r['time_s'] for r in okf) / len(okf)) if okf else None,
                             stats=cr.stats, symmetry=cr.symmetry, fill_in_factor_nnz_over_matrix_nnz=cr.stats['factor_nnz'] / model.system.matrix.nnz,
                             z_block_bytes=cr.stats['z_bytes'], rss_delta_bytes=rss_bytes() - rss0,
                             max_bordered_residual=max((r.get('bordered_residual', 0) for r in okf), default=None),
                             max_bordered_cond=max((r.get('bordered_cond_1norm_est', 0) for r in okf), default=None),
                             fallbacks=cr.stats['fallbacks'])
    if m:
        fk = {(r['a'], r['b']) for r in rf_f}
        out['F_vs_M'] = compare([r for r in rm if (r['a'], r['b']) in fk], rf_f)
    out['_in_f'] = in_f
    s_res = {}
    for axis, n in s_configs:
        LEDGER.run.check_time()
        sub = pairs if s_pairs is None else [p for p in pairs if (p[0].cand.stable_id, p[1].cand.stable_id) in s_pairs]
        if s_max_pairs:
            sub = [p for p in sub if p[0].status == 'VALID' and p[1].status == 'VALID'][:s_max_pairs]
        rss0 = rss_bytes()
        try:
            red, t_setup = timed(en.Reduced, model, axis, n, None, LEDGER, fixture)
            rs, t_q = timed(en.run_pairs, model, sub, 'S', engine=red, ledger=LEDGER, fixture=fixture)
        except BudgetExceeded as e:
            s_res[f'{axis}{n}'] = dict(status='NOT_RUN_BUDGET', reason=str(e)); continue
        oks = [r for r in rs if r['status'] == 'OK']
        ref = rm if m else rf
        refsub = [r for r in ref if (r['a'], r['b']) in {(x['a'], x['b']) for x in rs}]
        s_res[f'{axis}{n}'] = dict(records=strip(rs), vs_ref=compare(refsub, rs), ref_method='M' if m else 'F',
                                   setup_s=t_setup, queries_s=t_q, per_query_s=(sum(r['time_s'] for r in oks) / len(oks)) if oks else None,
                                   ownership=red.red.ownership, landing_rows_on_interfaces=landing_interface_rows(model, red.red),
                                   rss_delta_bytes=rss_bytes() - rss0)
    if s_res:
        out['methods']['S'] = s_res
    out['_rm'] = rm if m else None
    out['_rf'] = rf
    out['_cr'] = cr
    out['valid_distinct_pairs'] = sum(1 for r in rf if r['pair_class'] == 'VALID_DISTINCT')
    out['classes'] = {c: sum(1 for r in rf if r['pair_class'] == c) for c in {r['pair_class'] for r in rf}}
    return out


def landing_interface_rows(model, red):
    """Via-landing rows (contracted patches) that are interface rows of the partition (landing groups spanning slices)."""
    rows = set()
    for i, j, _, _ in model.system.lumped:
        rows.add(int(i)); rows.add(int(j))
    iface = set(int(x) for x in red.interface)
    return dict(landing_rows=len(rows), landing_rows_on_interface=len(rows & iface))


def public(res):
    return {k: v for k, v in res.items() if not k.startswith('_')}


def p5_checks(model, res, fixture, n_recip=6):
    """P5: reciprocity (F pair(a,b) vs pair(b,a)), nonnegativity, coverage, exhaustive truth (F ranking = M ranking)."""
    rf, rm, cr = res['_rf'], res['_rm'], res['_cr']
    ok = [r for r in rf if r['status'] == 'OK']
    recip = []
    for r in ([r for r in ok if r['method'] == 'F'][:n_recip] if cr is not None else []):
        a, b = model.candidate(r['a']), model.candidate(r['b'])
        q = cr.pair(b, a, LEDGER, fixture)
        recip.append(abs(q['R'] - r['R']) / r['R'])
    out = dict(reciprocity_pairs=len(recip), reciprocity_max_rel=max(recip) if recip else None,
               nonnegative=all(r['R'] > 0 for r in ok), pairs_total=len(rf),
               pairs_classified=sum(1 for r in rf if r['pair_class']), statuses={s: sum(1 for r in rf if r['status'] == s) for s in {r['status'] for r in rf}},
               mixed_semantics=False, semantics='PAIR_EQUIPOTENTIAL (every record)')
    if rm is not None:
        om = [(r['a'], r['b']) for r in sorted([r for r in rm if r['status'] == 'OK'], key=lambda r: r['R'])]
        of = [(r['a'], r['b']) for r in sorted(ok, key=lambda r: r['R'])]
        out['exhaustive_truth_rank_order_identical'] = om == of
        rmap = {(r['a'], r['b']): r['R'] for r in rm if r['status'] == 'OK'}
        svals = sorted(rmap.values())
        gaps = [(y - x) / x for x, y in zip(svals, svals[1:])] if len(svals) > 1 else []
        out['smallest_adjacent_rel_gap_M'] = min(gaps) if gaps else None
    return out


# ================================================================================================ fields (P6)
def fields(model, a, b, cr, stack, tag, slices=(('x', 1), ('x', 2), ('x', 4), ('x', 8), ('y', 1), ('y', 2), ('y', 4), ('y', 8)),
           m_check=True, fixture=None, export_npz=True):
    if cr is not None and all(int(r) in cr.upos for r in np.concatenate([a.rows, b.rows])):
        pr = cr.pair(a, b, LEDGER, fixture)
        v, t_rec = timed(cr.potentials, a, b, pr)
    else:                                   # outside the F contact set: the verified M potential is the field
        pr, t_rec = timed(en.direct_pair, model, a, b, LEDGER, fixture, keep_potential=True)
        pr['method'] = 'M'; v = pr['v']; m_check = False
    out = dict(pair=(a.cand.stable_id, b.cand.stable_id), R_F=pr['R'], reconstruction_s=t_rec, method=pr['method'])
    if m_check:
        d = en.direct_pair(model, a, b, LEDGER, fixture, keep_potential=True)
        act = ~np.isnan(d['v'])
        out['M_potential_max_abs_diff_V'] = float(np.max(np.abs(v[act] - d['v'][act])))
        out['R_M'] = d['R']; out['R_F_vs_M_rel'] = abs(pr['R'] - d['R']) / d['R']
    chk = en.conservation_checks(model, a, b, v)
    p_tri, p_via = chk.pop('p_tri'), chk.pop('p_via')
    out['conservation_1V'] = chk
    fs, ia = en.field_solution(model, a, b, v, stack, current_a=I_PHYS)
    e = fs.energy_check()
    vias = fs.vias()
    out['field_energy_at_I'] = dict(I_A=I_PHYS, P_field_w=e['P_field_integrated_w'], I2R_w=I_PHYS ** 2 * pr['R'],
                                    field_vs_I2R_rel=abs(e['P_field_integrated_w'] / (I_PHYS ** 2 * pr['R']) - 1),
                                    field_vs_quadratic_rel=e['field_vs_quadratic_relative'], free_node_kcl_max_abs_a=e['free_node_kcl_max_abs_a'],
                                    P_vias_w=e['P_vias_w'], P_by_layer_w=e['P_elements_by_layer_w'])
    out['per_cut'] = [dict(center_um=[round(c, 6) for c in x['center_um']], current_a=x['current_a'], power_w=x['power_w'])
                      for x in vias]
    # current through the cut array: the net A->B current crossing all cuts equals I only for a single bridge layer pair
    out['sum_cut_currents_a'] = float(sum(x['current_a'] for x in vias))
    out['raw_maxima'] = fs.raw_maxima()
    sp_ = fs.singular_points()
    out['singular_points'] = len(sp_) if hasattr(sp_, '__len__') else sp_
    out['singular_points_sample'] = list(sp_)[:5] if hasattr(sp_, '__iter__') else None
    ls = fs.layer_summary()
    out['layer_summary'] = {k: {kk: vv for kk, vv in s.items() if kk != 'raw_max'} for k, s in ls['layers'].items()}
    # slice losses: sum_s P_s / I^2 = R for this ONE excitation (1 V normalisation: I = I_A, P = I_A)
    op = from_system(model.system)
    sl = {}
    for axis, n in slices:
        t_own, v_own = assign_slices(op, axis, n)
        ps = np.zeros(n); np.add.at(ps, t_own, p_tri)
        if len(p_via):
            np.add.at(ps, v_own, p_via)
        sl[f'{axis}{n}'] = dict(P_s_over_I2_ohm=(ps / chk['I_A'] ** 2).tolist(), sum_over_I2_ohm=float(ps.sum() / chk['I_A'] ** 2),
                                sum_vs_R_rel=abs(ps.sum() / chk['I_A'] ** 2 - pr['R']) / pr['R'],
                                landing_groups_spanning_slices=landing_groups_spanning(model, op, t_own, v_own))
    out['slice_losses'] = sl
    out['slice_note'] = ('slice dissipations of one excitation sum to I^2 R; resistances computed independently per slice '
                         'are not additive (except in series) and are not reported as such')
    if export_npz:
        dest = DER / 'fields' / f'{tag}.npz'; dest.parent.mkdir(parents=True, exist_ok=True)
        head = fs.export_raw_npz(dest)
        out['raw_export'] = dict(path=rel(dest), sha256=sha(dest), bytes=dest.stat().st_size, header_energy=head['energy']['P_field_integrated_w'],
                                 note='git-ignored raw P1 element arrays (validation/sa011/fields)')
    return out, fs


def landing_groups_spanning(model, op, t_own, v_own):
    """Via-landing rows touched by elements of more than one slice: the patch is ONE row in the operator and is
    represented once (interface row), never duplicated."""
    rows = set()
    for i, j, _, _ in model.system.lumped:
        rows.add(int(i)); rows.add(int(j))
    pairs = [np.stack([b['rows'].ravel(), np.repeat(t_own[b['tid']], 3)], axis=1) for b in op.blocks]
    if op.vias:
        iv = np.array([[v['i'], v['j']] for v in op.vias]); pairs.append(np.stack([iv.ravel(), np.repeat(v_own, 2)], axis=1))
    pairs = np.unique(np.concatenate(pairs), axis=0)
    cnt = np.bincount(pairs[:, 0], minlength=op.n)
    return dict(landing_rows=len(rows), spanning=int(sum(1 for r in rows if cnt[r] > 1)))


# ================================================================================================ production comparison
def derived_copy(fixture, src, cands, tag):
    """Copy of `src` with each candidate footprint written as marker layer 9100+k (original shapes untouched)."""
    ly = kdb.Layout(); ly.read(str(src))
    top = ly.top_cells()[0] if len(ly.top_cells()) == 1 else ly.cell('TOP')
    mk = {}
    for k, c in enumerate(cands):
        li = ly.layer(9100 + k, 0)
        top.shapes(li).insert(kdb.DPolygon([kdb.DPoint(x, y) for x, y in c.footprint]))
        mk[c.stable_id] = f'{9100 + k}/0'
    dest = DER / 'derived' / f'{fixture}_{tag}.gds'; dest.parent.mkdir(parents=True, exist_ok=True)
    opt = kdb.SaveLayoutOptions(); opt.write_context_info = False
    ly.write(str(dest), opt)
    return dest, mk, top.name


def production(fixture, path, stack, cell, pa, pb, h):
    LEDGER.charge('production_manual_total', fixture=fixture, note=f'{pa} {pb} h={h}')
    t0 = time.perf_counter()
    r = extract_probe_resistance(str(path), stack, ProbeSpec(*pa), ProbeSpec(*pb), cell_name=cell, mesh_size_um=h)
    out = dict(status=r['status'], wall_s=time.perf_counter() - t0, probe_a=pa, probe_b=pb, h_um=h)
    if r['status'] == 'OK':
        out.update(R_ohm=r['resistance']['R_eff_ohm'], triangles=r['numerics']['triangles'],
                   nodes=r['numerics'].get('nodes'), kcl=r['conservation']['kcl_free_node_normalised'])
    else:
        out['diagnostics'] = [str(x)[:200] for x in r.get('diagnostics', [])][:3]
    return out


def prod_compare(fixture, src, stack, model, rf, pairs, h, tag='explorer_markers'):
    """Production manual extraction of selected candidate pairs on a derived copy (candidate footprints as markers),
    compared with the explorer F value on the common mesh. The difference is discretisation of a DIFFERENT mesh
    (the common mesh also refines around every other candidate footprint) unless shown otherwise."""
    cands = []
    for a, b in pairs:
        for x in (a, b):
            if x.cand not in cands:
                cands.append(x.cand)
    dest, mk, cell = derived_copy(fixture, src, cands, tag)
    fmap = {(r['a'], r['b']): r for r in rf}
    out = dict(derived_copy=rel(dest), derived_sha256=sha(dest), source_sha256=sha(src), comparisons=[])
    for a, b in pairs:
        p = production(fixture, dest, stack, cell, (mk[a.cand.stable_id], a.layer_name), (mk[b.cand.stable_id], b.layer_name), h)
        e = fmap.get((a.cand.stable_id, b.cand.stable_id)) or fmap.get((b.cand.stable_id, a.cand.stable_id))
        rec = dict(a=a.cand.stable_id, b=b.cand.stable_id, production=p, explorer_status=e['status'] if e else None,
                   explorer_class=e['pair_class'] if e else None, explorer_R=e.get('R') if e else None)
        if p['status'] == 'OK' and e and e['status'] == 'OK':
            rec['rel_diff'] = (e['R'] - p['R_ohm']) / p['R_ohm']
        rec['status_agree'] = (p['status'] == 'OK') == (e is not None and e['status'] == 'OK')
        out['comparisons'].append(rec)
    return out


def equivalence(fixture, scope, a_cand, b_cand, h, prod_rec):
    """[B, A]-only common model: identical to production electrode model -> R must agree to round-off."""
    m = get_model(scope, [b_cand, a_cand], h, fixture)
    r = en.direct_pair(m, m.candidate(a_cand.stable_id), m.candidate(b_cand.stable_id), LEDGER, fixture)
    out = dict(R_explorer_BA_only=r.get('R'), status=r['status'], triangles=m.summary()['triangles'],
               production_R=prod_rec.get('R_ohm'), production_triangles=prod_rec.get('triangles'))
    if r['status'] == 'OK' and prod_rec.get('R_ohm'):
        out['rel_diff'] = abs(r['R'] - prod_rec['R_ohm']) / prod_rec['R_ohm']
        out['same_triangle_count'] = out['triangles'] == prod_rec.get('triangles')
    return out


def ranked(rf, tol, ids):
    rk = en.rank(rf, tol)
    rows = [dict(rank=r['rank'], a=short(r['a'], ids), b=short(r['b'], ids), R=r['R'], tie_group=r['tie_group'],
                 order_resolved=r['order_resolved']) for r in rk['ranked']]
    return dict(rel_uncertainty=tol, ranked=rows, near_tie_groups=rk['near_tie_groups'],
                not_ranked={k: [(short(a, ids), short(b, ids)) for a, b in v] for k, v in rk['not_ranked'].items()})


CACHE = OperatorCache(DER / 'cache')


def get_model(scope, cands, h, fixture):
    m, ident = CACHE.get(scope, cands, h)
    if m is not None:
        LEDGER.event('CACHE_HIT', fixture=fixture, identity=ident[:16], note='verified identity; no assembly charged')
        m.timings_s = dict(m.timings_s, cache_hit=True)
        return m
    m = build_model(scope, cands, h, ledger=LEDGER, fixture=fixture)
    CACHE.put(m)
    return m


def peak_wset():
    try:
        import psutil
        mi = psutil.Process().memory_info()
        return int(getattr(mi, 'peak_wset', 0) or 0) or None
    except Exception:
        return None


def stage_wrap(name, fn):
    LEDGER.event('STAGE_START', stage=name)
    pre = check_hashes()
    LEDGER.run = LEDGER.start(name)
    t0 = time.perf_counter()
    status = 'OK'
    try:
        res = fn()
    except BudgetExceeded as e:
        status = 'RESOURCE_STOP'; res = dict(status=status, reason=str(e), trace=traceback.format_exc()[-1500:])
    except Exception as e:                                      # recorded, charged, not hidden
        status = 'FAILED'; res = dict(status=status, reason=repr(e), trace=traceback.format_exc()[-3000:])
    post = check_hashes()
    LEDGER.finish(LEDGER.run, status)
    res = dict(res, stage=name, stage_status=status, wall_s=time.perf_counter() - t0,
               peak_additional_rss_bytes=LEDGER.peak_additional_rss, process_peak_working_set_bytes=peak_wset(),
               rss_note='peak_additional_rss is sampled at ledger checkpoints; process_peak_working_set is the OS peak of the whole process',
               original_gds_sha256_before=pre,
               original_gds_sha256_after=post, originals_unchanged=pre == post, code_digest=code_digest(),
               ledger_totals=dict(LEDGER.data['totals']))
    save(name, res)
    return res


# ================================================================================================ S1
def s1():
    fx = 'gf180_asymmetric_three_cuts'
    sc = LayoutScope(FIX['three'], GF, 'TOP')
    (a, b), _ = ld.marker_candidates(sc, [('9000/0', 'Metal5'), ('9001/0', 'MetalTop')])
    extra = [sq(GF, 'Metal5', x, 0.26, 0.26) for x in (2.6, 3.9, 6.5, 7.8)] + [sq(GF, 'MetalTop', x, 0.26, 0.26) for x in (3.9, 6.5, 9.1)]
    cands = [a, b] + extra
    ids = {c.stable_id: n for c, n in zip(cands, ['A', 'B', 'm5_2.6', 'm5_3.9', 'm5_6.5', 'm5_7.8', 'top_3.9', 'top_6.5', 'top_9.1'])}
    LEDGER.check_pairs(len(cands), len(cands) * (len(cands) - 1) // 2, 'exhaustive')
    out = dict(fixture=rel(FIX['three']), profile=GF.profile_id, candidates_short=ids, levels={})
    # The refined-reference cap (3) was exhausted by three aborted refinement-study attempts (ledger): single level only.
    for h in (0.104,):
        LEDGER.run.check_time()
        m = get_model(sc, cands, h, fx)
        lv = dict(model=m.summary(), candidates=[cand_rec(x) for x in m.bound])
        if h == 0.104:
            res = mfs(m, fx, s_configs=(('x', 4),))
            lv['methods'] = public(res)
            lv['P5'] = p5_checks(m, res, fx)
        else:
            res = mfs(m, fx, m=False)
            lv['methods'] = public(res)
        A, B = m.candidate(a.stable_id), m.candidate(b.stable_id)
        f, _ = fields(m, A, B, res['_cr'], GF, f'{fx}_h{h}', fixture=fx)
        lv['fields_AB'] = f
        lv['_rf'] = res['_rf']
        lv['production_AB'] = production(fx, FIX['three'], GF, 'TOP', ('9000/0', 'Metal5'), ('9001/0', 'MetalTop'), h)
        rab = [r for r in res['_rf'] if {r['a'], r['b']} == {a.stable_id, b.stable_id}][0]
        lv['common_mesh_vs_production_AB_rel'] = (rab['R'] - lv['production_AB']['R_ohm']) / lv['production_AB']['R_ohm']
        if h == 0.104:
            lv['equivalence_BA_only'] = equivalence(fx, sc, a, b, h, lv['production_AB'])
        out['levels'][str(h)] = lv
    rf0 = out['levels']['0.104'].pop('_rf')
    out['ranking'] = ranked(rf0, 1e-3, ids)
    out['sa009_c1_production_refinement'] = sa009('6_asymmetric_three_cuts')
    # independent FVM case 1 (A-B)
    LEDGER.charge('independent_fvm_cases', fixture=fx, note='asymmetric_three_cuts A-B')
    st = GF
    layers = {'Metal5': (st.conductors['Metal5'].sheet_resistance_ohm_sq, [(0, 0, 11.7, 0.52)]),
              'MetalTop': (st.conductors['MetalTop'].sheet_resistance_ohm_sq, [(0.78, 0, 12.48, 0.52)])}
    cuts = [('Metal5', 'MetalTop', rc, st.cuts['Via5'].resistance_ohm) for rc in
            ((1.04, 0.13, 1.30, 0.39), (5.2, 0.13, 5.46, 0.39), (11.18, 0.13, 11.44, 0.39))]
    fv = [fvm.solve(layers, cuts, ('Metal5', (0, 0, 0.52, 0.52)), ('MetalTop', (11.96, 0, 12.48, 0.52)), d) for d in (0.065, 0.0325, 0.01625, 0.008125)]
    out['fvm'] = fvm_block(fv, out, ids, cuts)
    return out


def fvm_block(fv, out, ids, cuts):
    rf_, pf = fvm.richardson([(x['d'], x['R']) for x in fv])
    lev = [dict(d_um=x['d'], R_ohm=x['R'], unknowns=x['n_unknowns'], cut_currents_at_I_a=[c * I_PHYS / x['I_A'] for c in x['cut_currents']]) for x in fv]
    fem = [(float(h), out['levels'][h]['fields_AB']['R_F']) for h in out['levels']]
    blk = dict(levels=lev, richardson_R=rf_, observed_order=pf, explorer_levels=fem,
               explorer_finest_vs_fvm_richardson_rel=(fem[-1][1] - rf_) / rf_,
               explorer_finest_vs_fvm_finest_rel=(fem[-1][1] - fv[-1]['R']) / fv[-1]['R'],
               note='explorer at one mesh level (refined-reference cap exhausted); common mesh WITH the unused candidates')
    eq = out['levels'][list(out['levels'])[0]].get('equivalence_BA_only') or out.get('equivalence_BA_only')
    if eq and eq.get('R_explorer_BA_only'):
        blk['explorer_BA_only_vs_fvm_richardson_rel'] = (eq['R_explorer_BA_only'] - rf_) / rf_
    if cuts:
        fin = out['levels'][list(out['levels'])[-1]]['fields_AB']['per_cut']
        per = []
        for (lo, up, r, _), ifv in zip(cuts, lev[-1]['cut_currents_at_I_a']):
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            mm = min(fin, key=lambda v: (v['center_um'][0] - cx) ** 2 + (v['center_um'][1] - cy) ** 2)
            per.append(dict(cut_center_um=[cx, cy], explorer_current_a=mm['current_a'], fvm_current_a=ifv,
                            diff_rel_to_I=(mm['current_a'] - ifv) / I_PHYS, same_sign=(mm['current_a'] > 0) == (ifv > 0)))
        blk['per_cut'] = per
        blk['per_cut_max_abs_diff_rel_to_I'] = max(abs(x['diff_rel_to_I']) for x in per)
        blk['per_cut_sum_explorer_vs_I_rel'] = abs(sum(x['explorer_current_a'] for x in per) / I_PHYS - 1)
    return blk


def sa009(case):
    """Cited prior evidence (not re-run): SA-009-C1 production refinement vs the independent FVM for the same fixture and
    terminals. Transferable to the explorer because the [B, A]-only common operator equals production to round-off."""
    p = ROOT / 'docs/SA-009/corrections_c1/gf180_references_c1.json'
    c = json.loads(p.read_text(encoding='utf8'))['cases'][case]
    return dict(source=rel(p), sha256=sha(p), fem_levels=[(x['h_um'], x.get('R_ohm')) for x in c['fem_levels']],
                fvm_richardson_R_ohm=c.get('fvm_richardson_R_ohm'), fem_finest_rel_error=c.get('fem_finest_rel_error'),
                fem_richardson_rel_error=c.get('fem_richardson_rel_error'),
                fem_h0104_rel_error=(c['fem_levels'][0]['R_ohm'] - c['fvm_richardson_R_ohm']) / c['fvm_richardson_R_ohm'],
                status='CITED (SA-009-C1 evidence), not re-run in CP2')


# ================================================================================================ S2
def s2():
    out = {}
    W4, W = 1.04, 0.78
    st = GF
    specs = dict(
        gf180_parallel_cuts_four=dict(
            path=FIX['par4'], ma=('9000/0', 'Metal1'), mb=('9001/0', 'Metal2'),
            extra=[sq(GF, 'Metal1', 1.56, 0.52, 0.26), sq(GF, 'Metal2', 5.2, 0.52, 0.26)],
            layers={'Metal1': (st.conductors['Metal1'].sheet_resistance_ohm_sq, [(0, 0, 3.9, W4)]),
                    'Metal2': (st.conductors['Metal2'].sheet_resistance_ohm_sq, [(2.86, 0, 6.76, W4)])},
            cuts=[('Metal1', 'Metal2', r, st.cuts['Via1'].resistance_ohm) for r in
                  ((2.99, 0.13, 3.25, 0.39), (3.51, 0.13, 3.77, 0.39), (2.99, 0.65, 3.25, 0.91), (3.51, 0.65, 3.77, 0.91))],
            ta=('Metal1', (0, 0, 0.52, W4)), tb=('Metal2', (6.24, 0, 6.76, W4)), sa009='3_parallel_cuts_four'),
        gf180_l_path_metaltop=dict(
            path=FIX['lpath'], ma=('9000/0', 'MetalTop'), mb=('9001/0', 'MetalTop'),
            extra=[sq(GF, 'MetalTop', 2.6, 0.39, 0.26), sq(GF, 'MetalTop', 4.68, 2.6, 0.26)],
            layers={'MetalTop': (st.conductors['MetalTop'].sheet_resistance_ohm_sq, [(0, 0, 5.2, W), (4.16, 0, 5.2, 5.2)])},
            cuts=[], ta=('MetalTop', (0, 0, 0.52, W)), tb=('MetalTop', (4.16, 4.68, 5.2, 5.2)), sa009='5_L_path_MetalTop'))
    for fx, s in specs.items():
        sc = LayoutScope(s['path'], GF, 'TOP')
        (a, b), _ = ld.marker_candidates(sc, [s['ma'], s['mb']])
        cands = [a, b] + s['extra']
        ids = {c.stable_id: n for c, n in zip(cands, ['A', 'B', 'x1', 'x2'])}
        rec = dict(fixture=rel(s['path']), candidates_short=ids, levels={})
        for h in (0.104,):
            LEDGER.run.check_time()
            m = get_model(sc, cands, h, fx)
            res = mfs(m, fx, m=(h == 0.104))
            A, B = m.candidate(a.stable_id), m.candidate(b.stable_id)
            f, _ = fields(m, A, B, res['_cr'], GF, f'{fx}_h{h}', fixture=fx)
            rec['levels'][str(h)] = dict(model=m.summary(), methods=public(res), fields_AB=f)
            if h == 0.104:
                p = production(fx, s['path'], GF, 'TOP', s['ma'], s['mb'], h)
                rab = [r for r in res['_rf'] if {r['a'], r['b']} == {a.stable_id, b.stable_id}][0]
                rec['production_AB_h0.104'] = p
                rec['common_mesh_vs_production_AB_rel'] = (rab['R'] - p['R_ohm']) / p['R_ohm']
                rec['equivalence_BA_only'] = equivalence(fx, sc, a, b, h, p)
                rec['ranking'] = ranked(res['_rf'], 1e-3, ids)
        rec['sa009_c1_production_refinement'] = sa009(s['sa009'])
        LEDGER.charge('independent_fvm_cases', fixture=fx)
        fv = [fvm.solve(s['layers'], s['cuts'], s['ta'], s['tb'], d) for d in (0.065, 0.0325, 0.01625, 0.008125)]
        rec['fvm'] = fvm_block(fv, rec, ids, s['cuts'])
        out[fx] = rec
    return out


# ================================================================================================ S3
def bus_discovery(sc, names, label_layer):
    lo, up = names
    found = ld.discover(sc, layers=[lo, up], roi=(-0.5, -0.5, 33.0, 9.5), pitch_um=2.0, side_um=0.4,
                        exclusions=[(16.0, -1.0, 18.0, 5.0)], min_separation_um=0.5,
                        markers=[('9000/0', lo), ('9001/0', up)], labels=[(label_layer, up, 0.5)],
                        access_regions=dict(A=[(-0.5, -0.5, 4.0, 4.5)], B=[(22.0, 4.0, 27.0, 9.5)]))
    return found


def disc_record(found, ids=None):
    return dict(searched=found['searched'], unsearched=found['unsearched'], counts=found['counts'],
                rejected=found['rejected'], accepted=[dict(stable_id=c.stable_id, origin=c.origin, layer=c.layer, bbox=c.bbox,
                                                           access_set=c.access_set, notes=c.notes) for c in found['candidates']])


def s3():
    out = {}
    fx = 'explorer_bus_sg13g2'
    sc = LayoutScope(FIX['bus_sg13g2'], SG, 'TOP')
    found = bus_discovery(sc, ('Metal2', 'Metal3'), '30/25')
    cands, dropped = pick(found, 12)
    ids = {c.stable_id: f'{c.origin[0]}{k}' for k, c in enumerate(cands)}
    LEDGER.check_pairs(len(cands), len(cands) * (len(cands) - 1) // 2, 'exhaustive')
    rec = dict(fixture=rel(FIX['bus_sg13g2']), profile=SG.profile_id, hierarchy=sc.hierarchy(), discovery=disc_record(found),
               not_selected=dropped, candidates_short=ids)
    h = 0.2
    hit, ident = CACHE.get(sc, cands, h)
    if hit is None:
        m, t_build = timed(build_model, sc, cands, h, ledger=LEDGER, fixture=fx)
        _, t_put = timed(CACHE.put, m)
    else:
        m, t_build, t_put = hit, None, None
    (m2, ident2), t_get = timed(CACHE.get, sc, cands, h)
    rec['cache'] = dict(first_lookup_hit=hit is not None, cold_build_s=t_build, put_s=t_put, warm_get_s=t_get,
                        warm_hit=m2 is not None, identity_equal=ident2 == m.identity,
                        note='warm lookup verifies the full identity record and the GDS hash (fail closed)')
    rec['model'] = m.summary(); rec['candidates'] = [cand_rec(x) for x in m.bound]
    res = mfs(m, fx, s_configs=[(ax, n) for ax in ('x', 'y') for n in (1, 2, 4, 8)], f_rows=1200, s_max_pairs=16)
    rec['methods'] = public(res)
    rec['P5'] = p5_checks(m, res, fx)
    # production comparisons on a derived copy: the marker pair and up to 3 further VALID_DISTINCT pairs
    okp = [(m.candidate(r['a']), m.candidate(r['b'])) for r in res['_rf'] if r['status'] == 'OK']
    mk = [x for x in m.bound if x.cand.origin == 'MANUAL']
    first = [p for p in okp if {p[0].cand.stable_id, p[1].cand.stable_id} == {mk[0].cand.stable_id, mk[1].cand.stable_id}]
    others = [p for p in okp if p not in first]
    sel = first + [others[i] for i in sorted({0, len(others) // 2, len(others) - 1}) if others]
    rec['production'] = prod_compare(fx, FIX['bus_sg13g2'], SG, m, res['_rf'], sel, h)
    if first:
        pm = rec['production']['comparisons'][0]
        rec['equivalence_BA_only'] = equivalence(fx, sc, mk[0].cand, mk[1].cand, h, pm['production'])
    else:
        rec['equivalence_BA_only'] = dict(status='NOT_RUN', reason='marker pair not VALID_DISTINCT on the common mesh')
    diffs = [abs(c['rel_diff']) for c in rec['production']['comparisons'] if 'rel_diff' in c]
    tol = max(1e-3, max(diffs) if diffs else 1e-3)
    rec['ranking'] = ranked(res['_rf'], tol, ids)
    rec['ranking']['tolerance_basis'] = ('max |common mesh - production| relative difference measured on this fixture '
                                         '(mesh sensitivity to the other candidates), floor 1e-3; not a converged error bound')
    # fields of the top-ranked verified pair
    top = rec['ranking']['ranked'][0]
    inv = {v: k for k, v in ids.items()}
    f, _ = fields(m, m.candidate(inv[top['a']]), m.candidate(inv[top['b']]), res['_cr'], SG, f'{fx}_top', fixture=fx)
    rec['fields_top'] = f
    out[fx] = rec
    # P8: identical geometry with GF180 and the imported synthetic passive profile (same pilot size, M/F)
    for key, stack, names, lab in (('gf180', GF, ('Metal2', 'Metal3'), '250/0'), ('synthetic', SYN, ('LowerMetal', 'UpperMetal'), '250/0')):
        fx8 = f'explorer_bus_{key}'
        sc8 = LayoutScope(FIX[f'bus_{key}'], stack, 'TOP')
        f8 = bus_discovery(sc8, names, lab)
        c8, d8 = pick(f8, 8)
        ids8 = {c.stable_id: f'{c.origin[0]}{k}' for k, c in enumerate(c8)}
        LEDGER.check_pairs(len(c8), len(c8) * (len(c8) - 1) // 2, 'exhaustive')
        m8 = get_model(sc8, c8, h, fx8)
        r8 = mfs(m8, fx8, use_f=False)
        inval = [x for x in ld.discover(sc8, layers=['NotALayer'], roi=(0, 0, 1, 1), pitch_um=1, side_um=0.2)['rejected']]
        out[fx8] = dict(fixture=rel(FIX[f'bus_{key}']), profile=stack.profile_id, classification=stack.classification,
                        discovery=dict(counts=f8['counts']), candidates_short=ids8, model=m8.summary(),
                        candidates=[cand_rec(x) for x in m8.bound], methods=public(r8), P5=p5_checks(m8, r8, fx8),
                        ranking=ranked(r8['_rf'], 1e-3, ids8), invalid_layer_request=inval,
                        layer_999_handling='layer 999/0 is not in the profile: never meshed, never a candidate layer')
    return out


# ================================================================================================ S4
def s4():
    fx = 'drain_bus_probes'
    sc = LayoutScope(FIX['drain_bus'], SG, None)
    reg = sc.conductor_region(SG.conductors['Metal2'].gds).bbox(); r1 = sc.conductor_region(SG.conductors['Metal1'].gds).bbox()
    bb = [min(reg.left, r1.left) * Q, min(reg.bottom, r1.bottom) * Q, max(reg.right, r1.right) * Q, max(reg.top, r1.top) * Q]
    found = ld.discover(sc, layers=['Metal2', 'Metal1'], roi=tuple(bb), pitch_um=0.8, side_um=0.2, min_separation_um=0.4,
                        markers=[('9000/0', 'Metal2'), ('9001/0', 'Metal1'), ('9002/0', 'Metal1')])
    cands, dropped = pick(found, 12)
    ids = {c.stable_id: (['A', 'B', 'C9002'][k] if k < 3 else f'G{k}') for k, c in enumerate(cands)}
    LEDGER.check_pairs(len(cands), len(cands) * (len(cands) - 1) // 2, 'exhaustive')
    h = 0.1
    m = get_model(sc, cands, h, fx)
    rec = dict(fixture=rel(FIX['drain_bus']), note='private repository only', profile=SG.profile_id, roi_um=bb,
               discovery=disc_record(found), not_selected=dropped, candidates_short=ids, model=m.summary(),
               candidates=[cand_rec(x) for x in m.bound])
    res = mfs(m, fx, s_configs=(('x', 4),), f_rows=1000)
    rec['methods'] = public(res); rec['P5'] = p5_checks(m, res, fx)
    # production: original markers A-B and A-C (C = 9002, expected OPEN) on the ORIGINAL file, plus 3 grid pairs on a copy
    A, B, C = (m.candidate(c.stable_id) for c in cands[:3])
    pab = production(fx, FIX['drain_bus'], SG, sc.cell_name, ('9000/0', 'Metal2'), ('9001/0', 'Metal1'), h)
    pac = production(fx, FIX['drain_bus'], SG, sc.cell_name, ('9000/0', 'Metal2'), ('9002/0', 'Metal1'), h)
    fmap = {(r['a'], r['b']): r for r in res['_rf']}
    eab = fmap.get((A.cand.stable_id, B.cand.stable_id)); eac = fmap.get((A.cand.stable_id, C.cand.stable_id))
    rec['production_markers'] = dict(
        AB=dict(production=pab, explorer=eab and {k: eab.get(k) for k in ('pair_class', 'status', 'R')},
                rel_diff=(eab['R'] - pab['R_ohm']) / pab['R_ohm'] if pab['status'] == 'OK' and eab and eab['status'] == 'OK' else None),
        AC=dict(production=pac, explorer=eac and {k: eac.get(k) for k in ('pair_class', 'status', 'R')}))
    if pab['status'] == 'OK':
        rec['equivalence_BA_only'] = equivalence(fx, sc, A.cand, B.cand, h, pab)
    okp = [(m.candidate(r['a']), m.candidate(r['b'])) for r in res['_rf'] if r['status'] == 'OK' and r['a'] not in (A.cand.stable_id,)]
    sel = [okp[i] for i in sorted({0, len(okp) // 2, len(okp) - 1})] if okp else []
    rec['production_grid'] = prod_compare(fx, FIX['drain_bus'], SG, m, res['_rf'], sel, h)
    diffs = [abs(c['rel_diff']) for c in rec['production_grid']['comparisons'] if 'rel_diff' in c]
    if rec['production_markers']['AB']['rel_diff'] is not None:
        diffs.append(abs(rec['production_markers']['AB']['rel_diff']))
    rec['ranking'] = ranked(res['_rf'], max(1e-3, max(diffs) if diffs else 1e-3), ids)
    rec['ranking']['tolerance_basis'] = 'max |common mesh - production| on this fixture, floor 1e-3 (not a converged bound)'
    return rec


# ================================================================================================ S5
def s5():
    fx = 'nmos_ng1_passive'
    sc = LayoutScope(FIX['nmos_ng1'], SG, None)
    mk = [(f'{9000 + k}/0', 'Metal2') for k in range(4)]
    b2 = sc.conductor_region(SG.conductors['Metal2'].gds).bbox()
    roi = (b2.left * Q - 0.5, b2.bottom * Q - 0.5, b2.right * Q + 0.5, b2.top * Q + 0.5)
    found = ld.discover(sc, layers=['Metal2', 'Metal1'], roi=roi, pitch_um=1.5, side_um=0.5, min_separation_um=1.0, markers=mk)
    cands, dropped = pick(found, 10)
    ids = {c.stable_id: f'{c.origin[0]}{k}' for k, c in enumerate(cands)}
    LEDGER.check_pairs(len(cands), len(cands) * (len(cands) - 1) // 2, 'exhaustive')
    h = 0.15
    m = get_model(sc, cands, h, fx)
    res = mfs(m, fx, f_rows=1000)
    rec = dict(fixture=rel(FIX['nmos_ng1']), profile=SG.profile_id, mode='PASSIVE (no device conduction; MOS nets are separate components)',
               discovery=disc_record(found), not_selected=dropped, candidates_short=ids, model=m.summary(),
               candidates=[cand_rec(x) for x in m.bound], methods=public(res), P5=p5_checks(m, res, fx))
    okp = [(m.candidate(r['a']), m.candidate(r['b'])) for r in res['_rf'] if r['status'] == 'OK']
    disc = [(m.candidate(r['a']), m.candidate(r['b'])) for r in res['_rf'] if r['pair_class'] == 'DISCONNECTED']
    sel = okp[:2] + disc[:1]
    rec['production'] = prod_compare(fx, FIX['nmos_ng1'], SG, m, res['_rf'], sel, h)
    diffs = [abs(c['rel_diff']) for c in rec['production']['comparisons'] if 'rel_diff' in c]
    rec['ranking'] = ranked(res['_rf'], max(1e-3, max(diffs) if diffs else 1e-3), ids)
    return rec


# ================================================================================================ S6
def s6():
    fx = 'ps_ng10_passive'
    sc = LayoutScope(FIX['ps_ng10'], SG, None)
    pads = [sq(SG, 'Metal3', 10.4, 13.0, 0.8, notes=('D pad centre',)), sq(SG, 'Metal3', -5.0, -8.0, 0.8, notes=('S pad centre',)),
            sq(SG, 'Metal2', -6.5, 11.5, 0.8, notes=('G pad centre',)), sq(SG, 'Metal2', 11.9, -7.92, 0.8, notes=('B pad centre',))]
    pads = [replace(c, source_revision=sc.sha256, cell=sc.cell_name) for c in pads]
    found = ld.discover(sc, layers=['Metal3', 'Metal2'], roi=(-12.0, -14.0, 18.0, 19.0), pitch_um=3.0, side_um=0.3,
                        min_separation_um=1.5, manual=pads,
                        access_regions=dict(A=[(6.4, 9.0, 14.4, 17.0)], B=[(-12.0, -14.0, 18.0, 8.0)]))
    cands, dropped = pick(found, 16)
    ids = {c.stable_id: (['D', 'S', 'G', 'Bk'][k] if k < 4 else f'G{k}') for k, c in enumerate(cands)}
    LEDGER.check_pairs(len(cands), len(cands) * (len(cands) - 1) // 2, 'exhaustive')
    h = 0.15
    rss0 = rss_bytes()
    m, t_b = timed(get_model, sc, cands, h, fx)
    rec = dict(fixture=rel(FIX['ps_ng10']), profile=SG.profile_id, mode='PASSIVE (BEOL only; D, S, G, B nets are separate components)',
               discovery=disc_record(found), not_selected=dropped, candidates_short=ids, model=m.summary(), build_s=t_b,
               build_rss_delta_bytes=rss_bytes() - rss0, candidates=[cand_rec(x) for x in m.bound])
    res = mfs(m, fx, f_rows=2000)
    rec['methods'] = public(res); rec['P5'] = p5_checks(m, res, fx)
    okr = [r for r in res['_rf'] if r['status'] == 'OK']
    s_pairs = {(r['a'], r['b']) for r in okr[:12]}
    s_res = {}
    for axis, n in (('x', 4), ('y', 4)):
        red, t_s = timed(en.Reduced, m, axis, n, None, LEDGER, fx)
        pl = [p for p in en.pair_list(m) if (p[0].cand.stable_id, p[1].cand.stable_id) in s_pairs]
        rs, t_q = timed(en.run_pairs, m, pl, 'S', engine=red, ledger=LEDGER, fixture=fx)
        refsub = [r for r in res['_rm'] if (r['a'], r['b']) in s_pairs]
        oks = [r for r in rs if r['status'] == 'OK']
        s_res[f'{axis}{n}'] = dict(records=strip(rs), vs_M=compare(refsub, rs), setup_s=t_s, queries_s=t_q,
                                   per_query_s=(sum(r['time_s'] for r in oks) / len(oks)) if oks else None,
                                   ownership=red.red.ownership, landing_rows_on_interfaces=landing_interface_rows(m, red.red))
        del red
    rec['S_subset'] = s_res
    # role-restricted queries (access set A = D pad region, B = lower half), PAIR_EQUIPOTENTIAL semantics only
    role = en.pair_list(m, 'role')
    LEDGER.charge('role_restricted_queries', len(role), fixture=fx)
    rr = en.run_pairs(m, role, 'F', engine=res['_cr'], ledger=LEDGER, fixture=fx)
    rec['role_restricted'] = dict(queries=len(role), records=strip(rr), ranking=ranked(rr, 1e-3, ids))
    # production comparisons (derived copy with the candidate footprints as markers): D pad to 4 same-net candidates
    D = m.candidate(cands[0].stable_id)
    dpairs = [(m.candidate(r['a']), m.candidate(r['b'])) for r in okr if D.cand.stable_id in (r['a'], r['b'])]
    sel = dpairs[:4] + [p for p in [(m.candidate(r['a']), m.candidate(r['b'])) for r in res['_rf'] if r['pair_class'] == 'DISCONNECTED'][:1]]
    rec['production'] = prod_compare(fx, FIX['ps_ng10'], SG, m, res['_rf'], sel, h)
    diffs = [abs(c['rel_diff']) for c in rec['production']['comparisons'] if 'rel_diff' in c]
    tol = max(1e-3, max(diffs) if diffs else 1e-3)
    rec['ranking'] = ranked(res['_rf'], tol, ids)
    rec['ranking']['tolerance_basis'] = 'max |common mesh - production| on this fixture, floor 1e-3 (not a converged bound)'
    # full workflow example: generation -> verified ranking -> field reconstruction of the lowest-R verified D pair
    best = min((r for r in okr if D.cand.stable_id in (r['a'], r['b'])), key=lambda r: r['R'])
    f, _ = fields(m, m.candidate(best['a']), m.candidate(best['b']), res['_cr'], SG, f'{fx}_workflow', fixture=fx,
                  slices=(('x', 1), ('x', 4), ('y', 4)))
    rec['workflow_example'] = dict(selected_pair=(ids[best['a']], ids[best['b']]), R=best['R'], fields=f,
                                   steps=['discovery (manual pad centres + grid, Metal3/Metal2)', 'common mesh (one assembly)',
                                          'exhaustive F with M truth', 'ranking with near-tie groups',
                                          'field reconstruction of the selected verified pair (one extra solve)'])
    rec['nodes_per_byte_basis'] = dict(nodes=m.n, peak_additional_rss=LEDGER.peak_additional_rss)
    return rec


# ================================================================================================ S7
def s6b():
    """Supplement to s6 (no new assembly: the s6 model is reused from the verified operator cache): F contact set
    restricted to the drain-pad candidate and its same-component candidates, F field reconstruction of the selected
    verified pair with an M potential check (the s6 F run had excluded the pad under its 2000-row budget)."""
    fx = 'ps_ng10_passive'
    s6r = json.loads((OUT / 's6.json').read_text(encoding='utf8'))
    sc = LayoutScope(FIX['ps_ng10'], SG, None)
    pads = [sq(SG, 'Metal3', 10.4, 13.0, 0.8, notes=('D pad centre',)), sq(SG, 'Metal3', -5.0, -8.0, 0.8, notes=('S pad centre',)),
            sq(SG, 'Metal2', -6.5, 11.5, 0.8, notes=('G pad centre',)), sq(SG, 'Metal2', 11.9, -7.92, 0.8, notes=('B pad centre',))]
    pads = [replace(c, source_revision=sc.sha256, cell=sc.cell_name) for c in pads]
    found = ld.discover(sc, layers=['Metal3', 'Metal2'], roi=(-12.0, -14.0, 18.0, 19.0), pitch_um=3.0, side_um=0.3,
                        min_separation_um=1.5, manual=pads,
                        access_regions=dict(A=[(6.4, 9.0, 14.4, 17.0)], B=[(-12.0, -14.0, 18.0, 8.0)]))
    cands, _ = pick(found, 16)
    m = get_model(sc, cands, 0.15, fx)
    if m.identity != s6r['model']['identity']:
        raise RuntimeError('s6b: operator identity differs from s6 (stale reuse refused)')
    ids = s6r['candidates_short']
    D = m.candidate(cands[0].stable_id)
    labels = en.components(m.system.matrix)
    same = [b for b in m.valid() if b is not D and labels[b.rows[0]] == labels[D.rows[0]]]
    bound = [D] + same
    LEDGER.check_contact_nodes(len(m.unique_contact_rows(bound)))
    cr, t_setup = timed(en.ContactResponse, m, bound, LEDGER, fx)
    pairs = [(D, b) for b in same]
    rf = en.run_pairs(m, pairs, 'F', engine=cr, ledger=LEDGER, fixture=fx)
    ok = [r for r in rf if r['status'] == 'OK']
    s6f = {(r['a'], r['b']): r['R'] for r in s6r['methods']['methods']['F'] if r['status'] == 'OK'}
    vs6 = [abs(r['R'] - (s6f.get((r['a'], r['b'])) or s6f.get((r['b'], r['a'])))) / r['R'] for r in ok]
    best = min(ok, key=lambda r: r['R'])
    f, _ = fields(m, m.candidate(best['a']), m.candidate(best['b']), cr, SG, f'{fx}_workflow_F', fixture=fx,
                  slices=(('x', 1), ('x', 4), ('y', 4)))
    return dict(operator_identity=m.identity, cache_hit=bool(m.timings_s.get('cache_hit')), F_setup_s=t_setup, F_stats=cr.stats,
                F_timings_s=cr.timings_s, records=strip(rf), vs_s6_max_rel=max(vs6) if vs6 else None,
                selected_pair=(ids.get(best['a'], best['a']), ids.get(best['b'], best['b'])), R=best['R'], fields=f,
                workflow=['s6 discovery (manual pad centres + grid)', 's6 common mesh', 's6 exhaustive F/M + ranking',
                          's6b verified-cache reuse, F with the pad in the contact set', 'F field reconstruction + M check'])


def s7():
    fx = 'ps_ng50_map'
    s6r = json.loads((OUT / 's6.json').read_text(encoding='utf8'))
    if s6r.get('stage_status') != 'OK':
        return dict(status='NOT_RUN', reason='s6 did not complete successfully; the NG50 map requires the small checks first')
    # preflight: NG10 measured sizes scaled by the Metal3 bounding-box area ratio (NG50 / NG10), with a factor 2 margin
    n10 = s6r['model']['nodes']
    fnnz10 = sum(x['n'] for x in s6r['methods']['costs']['F']['stats']['grounded_factorisations'])
    fnnz10 = s6r['methods']['costs']['F']['stats']['factor_nnz'] / max(1, fnnz10)
    area_ratio = (51.0 * 31.0) / (25.4 * 31.0)
    n50 = int(n10 * area_ratio)
    rhs_left = LEDGER.caps['contact_response_rhs'] - LEDGER.data['totals']['contact_response_rhs']
    f_rows = min(LEDGER.caps['unique_contact_nodes_per_run'], rhs_left - 200)
    est = int(2 * (n50 * fnnz10 * 2 * 16 + n50 * 2000) + f_rows ** 2 * 8 + 1.5 * GIB)
    LEDGER.preflight(est, f'PS_NG50 map h=0.15: ~{n50} rows (NG10 {n10} x Metal3 bbox ratio), factor fill {fnnz10:.1f}/row x2, '
                          f'Z {f_rows}^2, +1.5 GiB process, x2 margin')
    sc = LayoutScope(FIX['ps_ng50'], SG, None)
    dpad = replace(sq(SG, 'Metal3', 36.0, 13.0, 0.8, notes=('D pad centre',)), source_revision=sc.sha256, cell=sc.cell_name)
    found = ld.discover(sc, layers=['Metal3'], roi=(-10.0, -13.0, 41.0, 18.0), pitch_um=2.5, side_um=0.2, min_separation_um=1.0,
                        manual=[dpad])
    cands, dropped = pick(found, 64)
    LEDGER.check_pairs(len(cands), len(cands) - 1, 'map')
    h = 0.15
    m, t_b = timed(get_model, sc, cands, h, fx)
    LEDGER.check_rss()
    ids = {c.stable_id: ('D' if k == 0 else f'G{k}') for k, c in enumerate(cands)}
    rec = dict(fixture=rel(FIX['ps_ng50']), preflight_estimate_bytes=est, discovery=disc_record(found), not_selected=dropped,
               candidates_short=ids, model=m.summary(), build_s=t_b, candidates=[cand_rec(x) for x in m.bound])
    pairs = en.pair_list(m, 'map', reference=dpad.stable_id)
    LEDGER.charge('map_queries', len(pairs), fixture=fx)
    res = mfs(m, fx, m=False, pairs=pairs, f_rows=f_rows, f_force=(dpad.stable_id,))
    LEDGER.check_rss()
    rf = res['_rf']
    rec['methods'] = public(res)
    ok = sorted([r for r in rf if r['status'] == 'OK' and r['method'] == 'F'], key=lambda r: r['R'])
    chk = []
    for r in ([ok[0], ok[len(ok) // 2], ok[-1]] if ok else []):
        d = en.direct_pair(m, m.candidate(r['a']), m.candidate(r['b']), LEDGER, fx)
        chk.append(dict(a=ids[r['a']], b=ids[r['b']], R_F=r['R'], R_M=d.get('R'), rel=abs(r['R'] - d['R']) / d['R'] if d.get('R') else None,
                        M_time_s=d.get('time_s')))
    rec['M_checks'] = chk
    cen = lambda b: [(b.cand.bbox[0] + b.cand.bbox[2]) / 2, (b.cand.bbox[1] + b.cand.bbox[3]) / 2]
    rec['map'] = [dict(candidate=ids[r['b']], centre=cen(m.candidate(r['b'])), pair_class=r['pair_class'], status=r['status'],
                       method=r['method'], R=r.get('R')) for r in rf]
    rec['ranking'] = ranked(rf, 1e-3, ids)
    rec['ranking']['tolerance_basis'] = 'floor 1e-3 only (no production comparison on NG50 in this checkpoint)'
    return rec


STAGES = dict(s1=s1, s2=s2, s3=s3, s4=s4, s5=s5, s6=s6, s6b=s6b, s7=s7)

if __name__ == '__main__':
    for st in sys.argv[1:]:
        r = stage_wrap(st, STAGES[st])
        print(st, r['stage_status'], round(r['wall_s'], 1), 's', r.get('reason', ''))
