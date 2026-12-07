"""SA-011 Checkpoint 3: user-facing passive Resistance Explorer service (backend M only).

This module is what the KLayout GUI runs in its background worker (ui/explorer_job.py). It contains no Qt code and no
new numerics: discovery (layout_discovery), the common-mesh operator (assembly), pair classification and the direct pair
solve M (engine.direct_pair) and field reconstruction (engine.field_solution) are the Checkpoint 2 implementations.
Methods F and S stay research implementations (engine.ContactResponse / engine.Reduced) and are not offered here
(decision of 2026-12-07 on Checkpoint 2, s.2).

Quantity and scope of every result
    PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL: for one unordered candidate pair, only the two selected footprints are ideal
    equipotential patches (V_A = 1 V, V_B = 0 V); every other candidate footprint is an ordinary free part of the
    conductor. R = 1 V / I_A on the common mesh. Not a transistor R_DS(on), not a differential resistance, not a full
    device on-resistance. The physical contact-interface resistance is NOT_MODELLED. Passive connectivity is not
    semiconductor connectivity. A ranking applies only to the declared finite candidate set, the declared footprint
    convention and the electrical scope of the profile.

Pair record statuses (never mixed):
    OK                                   finite R from one verified M solve (residual recorded)
    OPEN                                 passive DISCONNECTED: different electrical components of the supported
                                         conductors and cuts; semiconductor conduction is not modelled
    OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH  as OPEN, and the production recogniser finds a path through Contact and a
                                         semiconductor layer of the profile (same rule as probe_extraction)
    TRIVIAL_ZERO                         ELECTRICALLY_EQUIVALENT footprints (share an ideal patch); not ranked
    REFUSED_OVERLAP / REFUSED_INVALID / REFUSED_INACCESSIBLE   refused queries; never ranked
    FAILED                               the solver did not deliver a verified solution; never ranked
    CANCELLED                            requested but not attempted (user cancel or a resource limit); never OPEN
Candidate positions that were not searched (outside the ROI, unselected layers) are UNSEARCHED records of the
discovery, never pair records.
"""
from __future__ import annotations

import ctypes
import hashlib
import itertools
import json
import math
import os
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import engine as en
from . import layout_discovery as ld
from .assembly import LayoutScope, OperatorCache, bind, build_model, gds_key, layer_tuple
from .contract import Candidate

GIB = 2 ** 30
CONFIG_SCHEMA = 'peoc.explorer_config/1'
RESULT_SCHEMA = 'peoc.explorer_result/1'
CANDIDATES_SCHEMA = 'peoc.explorer_candidates/1'
PAIR_SCHEMA = 'peoc.explorer_selected_pair/1'
LABELS = ('PASSIVE_LINEAR', 'PAIR_EQUIPOTENTIAL')
BACKEND = 'M (direct pair solve on the reusable common mesh)'
SCOPE_STATEMENT = ('PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL effective resistance between two finite candidate footprints held as '
                   'ideal equipotential patches (1 V / I_A on the common mesh). The ranking applies only to the declared finite '
                   'candidate set, the declared footprint convention and the electrical scope of the selected profile. Not a '
                   'transistor R_DS(on), not a differential resistance, not a full device on-resistance. Contact-interface '
                   'resistance: NOT_MODELLED. Passive connectivity is not semiconductor connectivity. No EM, DRC/LVS or '
                   'manufacturability conclusion follows from a valid candidate or a low resistance.')
TIE_BASIS = ('empirical comparison threshold: adjacent OK values whose difference is <= tol * (R_i + R_j) form one near-tie '
             'group (order not resolved); not a certified uncertainty interval')
STATUS_TEXT = dict(
    OK='finite passive effective resistance (verified M solve)',
    OPEN='passive DISCONNECTED (different components of the supported conductors and cuts; semiconductor conduction is not modelled)',
    OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH='passive open; connected only through Contact and a semiconductor layer (not modelled)',
    TRIVIAL_ZERO='electrically equivalent footprints (shared ideal patch); not ranked',
    REFUSED_OVERLAP='refused: footprints overlap or touch on one conductor',
    REFUSED_INVALID='refused: invalid candidate', REFUSED_INACCESSIBLE='refused: candidate not accessible',
    FAILED='solver did not deliver a verified solution', CANCELLED='requested, not attempted (cancelled or limit)')

# User-facing limits of the M-only workflow (decision s.2 and s.7). The historical CP2 contact-row bound is not used:
# it was a property of method F's dense response storage, and M has no such storage. Candidate footprints are never
# shrunk; a configuration that does not fit is refused with the reason.
DEFAULT_LIMITS = dict(
    mesh_nodes_max=2_000_000,             # assembly bound (unchanged)
    preflight_memory_bytes=6 * GIB,       # estimated additional memory of the worker before assembly
    worker_rss_bytes=8 * GIB,             # hard additional worker RSS (enforced by the worker and by the GUI)
    run_seconds=30 * 60,                  # one worker run
    exhaustive_candidates_max=16, exhaustive_pairs_max=120,
    map_candidates_max=64, map_queries_max=63,
    role_queries_max=256,
    grid_positions_max=200_000,
)
# Preflight model (empirical, calibrated on the Checkpoint 2 fixtures, docs/SA-011/CHECKPOINT3.md s.2):
#   rows ~ K_AREA * A_meshed / h^2 + K_PER * P_meshed / h + K_FOOT * sum(A_footprint) / h^2
#          (A, P: area and perimeter of the conductor islands of every component holding a valid candidate),
#   bytes ~ BASE + rows * BYTES_PER_ROW,  seconds per pair ~ T0 + T_ROW * rows (direct sparse LU, one per pair).
# Calibration (tools/sa011/cp3_preflight_calibration.py): estimated/measured rows 1.09-1.27 on all seven CP2 models.
PREFLIGHT_MODEL = dict(K_AREA=1.25, K_PER=1.1, K_FOOT=22.0, BASE_BYTES=int(0.75 * GIB), BYTES_PER_ROW=24_000, T0_S=0.03,
                       T_ROW_S=4e-6, basis='CP2 measured rows, M time per pair and peak working set (PS_NG50: 48,555 rows, '
                                           '1.24 GB incl. method F storage)')


# ================================================================================================ configuration
def default_config():
    return dict(schema=CONFIG_SCHEMA, note='Resistance Explorer SETTINGS (no result). PASSIVE_LINEAR, PAIR_EQUIPOTENTIAL.',
                source=None, profile=None, mesh_um=0.2,
                footprint=dict(shape='square', side_um=0.5, convention='IDEAL_EQUIPOTENTIAL_PATCH'),
                layers=[], roi_um=None, pitch_um=2.0, min_separation_um=0.0, exclusions_um=[], access_um=dict(A=[], B=[]),
                markers=[], labels=[], manual=[],
                evaluation=dict(mode='exhaustive', reference=None, subset=None),
                current_ma=0.0, tie_rel_tolerance=1e-3, limits=dict(DEFAULT_LIMITS))


def _rect(x):
    return isinstance(x, (list, tuple)) and len(x) == 4 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in x) \
        and x[2] > x[0] and x[3] > x[1]


def validate_config(cfg, stack=None):
    """Complete structural and range validation (nothing is applied by the caller unless the list is empty)."""
    P = []
    if not isinstance(cfg, dict) or cfg.get('schema') != CONFIG_SCHEMA:
        return [f'not a Resistance Explorer settings file ({CONFIG_SCHEMA})']

    def pos(key, v, lo=0.0, hi=1e6, strict=True):
        if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                and (v > lo if strict else v >= lo) and v <= hi):
            P.append(f'{key}: must be a number in {"(" if strict else "["}{lo}, {hi}] (got {v!r})')
    pos('mesh_um', cfg.get('mesh_um'), 0.0, 10.0)
    fp = cfg.get('footprint') if isinstance(cfg.get('footprint'), dict) else {}
    if fp.get('shape') != 'square':
        P.append('footprint.shape: only "square" footprints are generated (markers, labels and manual entries keep their own shape)')
    pos('footprint.side_um', fp.get('side_um'), 0.0, 1000.0)
    pos('pitch_um', cfg.get('pitch_um'), 0.0, 1e5)
    pos('min_separation_um', cfg.get('min_separation_um'), 0.0, 1e5, strict=False)
    pos('current_ma', cfg.get('current_ma'), 0.0, 1e4, strict=False)
    pos('tie_rel_tolerance', cfg.get('tie_rel_tolerance'), 0.0, 0.5, strict=False)
    if cfg.get('roi_um') is not None and not _rect(cfg['roi_um']):
        P.append('roi_um: null (whole cell) or [x0, y0, x1, y1] with x1 > x0, y1 > y0 (um)')
    for key in ('exclusions_um',):
        if not isinstance(cfg.get(key), list) or not all(_rect(r) for r in cfg[key]):
            P.append(f'{key}: a list of [x0, y0, x1, y1] rectangles (um)')
    acc = cfg.get('access_um')
    if not isinstance(acc, dict) or set(acc) - {'A', 'B'} or not all(isinstance(acc.get(k, []), list) and all(_rect(r) for r in acc.get(k, []))
                                                                     for k in ('A', 'B')):
        P.append('access_um: {"A": [rects], "B": [rects]} (um)')
    names = set(stack.conductors) if stack is not None else None
    lay = cfg.get('layers')
    if not isinstance(lay, list) or not all(isinstance(x, str) for x in lay):
        P.append('layers: a list of conductor names')
    elif names is not None:
        P += [f'layers: {x!r} is not a conductor of profile {stack.profile_id}' for x in lay if x not in names]
    from ..profiles.technology import layer_id
    for k, m in enumerate(cfg.get('markers') or []):
        if not (isinstance(m, (list, tuple)) and len(m) == 2 and isinstance(m[0], str) and layer_id(m[0]) is not None
                and isinstance(m[1], str) and (names is None or m[1] in names)):
            P.append(f'markers[{k}]: ["layer/datatype", conductor] (got {m!r})')
    for k, m in enumerate(cfg.get('labels') or []):
        if not (isinstance(m, (list, tuple)) and len(m) == 3 and isinstance(m[0], str) and layer_id(m[0]) is not None
                and isinstance(m[1], str) and (names is None or m[1] in names) and isinstance(m[2], (int, float)) and m[2] > 0):
            P.append(f'labels[{k}]: ["layer/datatype", conductor, side_um > 0] (got {m!r})')
    for k, m in enumerate(cfg.get('manual') or []):
        if not (isinstance(m, (list, tuple)) and len(m) == 4 and isinstance(m[0], str) and (names is None or m[0] in names)
                and all(isinstance(v, (int, float)) and math.isfinite(v) for v in m[1:]) and m[3] > 0):
            P.append(f'manual[{k}]: [conductor, x_um, y_um, side_um > 0] (got {m!r})')
    for key in ('markers', 'labels', 'manual'):
        if not isinstance(cfg.get(key), list):
            P.append(f'{key}: must be a list')
    ev = cfg.get('evaluation') if isinstance(cfg.get('evaluation'), dict) else {}
    if ev.get('mode') not in ('exhaustive', 'role', 'map'):
        P.append('evaluation.mode: "exhaustive", "role" or "map"')
    if ev.get('reference') is not None and not isinstance(ev.get('reference'), str):
        # null is allowed: before discovery no candidate exists yet (the reference is chosen afterwards); preflight and
        # evaluation refuse a map request without a reference of the current candidate set (requested_pairs)
        P.append('evaluation.reference: null or the stable id of the reference candidate (map mode)')
    if ev.get('subset') is not None and not (isinstance(ev['subset'], list) and all(isinstance(x, str) for x in ev['subset'])):
        P.append('evaluation.subset: null or a list of candidate stable ids')
    lim = cfg.get('limits') if isinstance(cfg.get('limits'), dict) else {}
    for k, v in lim.items():
        if k not in DEFAULT_LIMITS:
            P.append(f'limits.{k}: unknown limit')
        elif not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= DEFAULT_LIMITS[k]):
            P.append(f'limits.{k}: must be > 0 and <= {DEFAULT_LIMITS[k]} (the authorised bound; it can only be lowered)')
    return P


def limits_of(cfg):
    return dict(DEFAULT_LIMITS, **{k: v for k, v in (cfg.get('limits') or {}).items() if k in DEFAULT_LIMITS})


def operator_digest(cfg, scope_sha=None, profile_digest=None):
    """Everything that changes the common operator or the candidate set: source revision, cell, profile digest and
    value set, mesh, footprint definition, layers, ROI, pitch, separation, exclusions, access sets, markers, labels,
    manual candidates. Evaluation mode, reference, current and tie tolerance do not change the operator."""
    keep = {k: cfg.get(k) for k in ('mesh_um', 'footprint', 'layers', 'roi_um', 'pitch_um', 'min_separation_um', 'exclusions_um',
                                    'access_um', 'markers', 'labels', 'manual')}
    keep.update(source_sha256=scope_sha, cell=(cfg.get('source') or {}).get('cell'), profile_digest=profile_digest,
                value_set=(cfg.get('profile') or {}).get('value_set'))
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


# ================================================================================================ resources
def rss_bytes(pid=None):
    """Resident set size (Windows: working set via GetProcessMemoryInfo; psutil when available); 0 if unknown."""
    try:
        import psutil
        return int(psutil.Process(pid or os.getpid()).memory_info().rss)
    except Exception:
        pass
    if os.name == 'nt':
        try:
            class PMC(ctypes.Structure):
                _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong), ('PeakWorkingSetSize', ctypes.c_size_t),
                            ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                            ('PeakPagefileUsage', ctypes.c_size_t)]
            k32 = ctypes.windll.kernel32; psapi = ctypes.windll.psapi
            k32.OpenProcess.restype = ctypes.c_void_p
            h = k32.GetCurrentProcess() if pid is None else k32.OpenProcess(0x1000 | 0x0010, False, int(pid))
            if not h:
                return 0
            c = PMC(); c.cb = ctypes.sizeof(PMC)
            ok = psapi.GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(c), c.cb)
            if pid is not None:
                k32.CloseHandle(ctypes.c_void_p(h))
            return int(c.WorkingSetSize) if ok else 0
        except Exception:
            return 0
    try:
        with open(f'/proc/{pid or os.getpid()}/statm') as f:
            return int(f.read().split()[1]) * os.sysconf('SC_PAGE_SIZE')
    except Exception:
        return 0


class LimitExceeded(RuntimeError):
    pass


class Guard:
    """Cancellation and hard limits inside the worker; checked between expensive steps and between pairs."""

    def __init__(self, limits, cancel_path=None):
        self.limits = limits; self.cancel_path = Path(cancel_path) if cancel_path else None
        self.t0 = time.time(); self.rss0 = rss_bytes(); self.peak_add = 0

    def cancelled(self):
        return bool(self.cancel_path and self.cancel_path.exists())

    def check(self):
        add = max(0, rss_bytes() - self.rss0)
        self.peak_add = max(self.peak_add, add)
        if add > self.limits['worker_rss_bytes']:
            raise LimitExceeded(f'additional worker memory {add / GIB:.2f} GiB > {self.limits["worker_rss_bytes"] / GIB:.0f} GiB')
        if time.time() - self.t0 > self.limits['run_seconds']:
            raise LimitExceeded(f'run time > {self.limits["run_seconds"]} s')


# ================================================================================================ discovery
def _square(cx, cy, s):
    h = s / 2
    return ((round(cx - h, 9), round(cy - h, 9)), (round(cx + h, 9), round(cy - h, 9)),
            (round(cx + h, 9), round(cy + h, 9)), (round(cx - h, 9), round(cy + h, 9)))


def cell_bbox_um(scope):
    b = scope.lay.cell.dbbox()
    return [b.left, b.bottom, b.right, b.top]


def discover(scope, cfg):
    """Candidate discovery and validity preview. No mesh, no solve, no change of the source."""
    st = scope.stack
    manual = []
    for cname, x, y, s in cfg.get('manual') or []:
        manual.append(Candidate(layer=layer_tuple(st.conductors[cname].gds), footprint=_square(x, y, s), origin='USER',
                                cell=scope.cell_name, source_revision=scope.sha256, notes=(f'manual entry on {cname}',)))
    roi = cfg.get('roi_um') or cell_bbox_um(scope)
    lim = limits_of(cfg)
    t0 = time.perf_counter()
    found = ld.discover(scope, layers=list(cfg.get('layers') or []), roi=tuple(roi), pitch_um=float(cfg['pitch_um']),
                        side_um=float(cfg['footprint']['side_um']), exclusions=[tuple(r) for r in cfg.get('exclusions_um') or []],
                        min_separation_um=float(cfg.get('min_separation_um') or 0.0), manual=manual,
                        markers=[tuple(m) for m in cfg.get('markers') or []],
                        labels=[(m[0], m[1], float(m[2])) for m in cfg.get('labels') or []],
                        access_regions={k: [tuple(r) for r in v] for k, v in (cfg.get('access_um') or {}).items() if v},
                        max_positions=int(lim['grid_positions_max']))
    bound = bind(scope, found['candidates'])
    cands = [b.cand for b in bound]
    short = {c.stable_id: f'C{k + 1:02d}' for k, c in enumerate(cands)}
    rows = []
    for b in bound:
        c = b.cand
        rows.append(dict(short=short[c.stable_id], stable_id=c.stable_id, origin=c.origin, layer=b.layer_name, gds=b.gds,
                         bbox_um=[round(v, 6) for v in c.bbox], centre_um=[round((c.bbox[0] + c.bbox[2]) / 2, 6), round((c.bbox[1] + c.bbox[3]) / 2, 6)],
                         footprint_um=[list(p) for p in c.footprint], area_um2=round(c.area_um2, 9),
                         conductor_overlap_um2=round(b.area_um2, 9), access_set=c.access_set, validity=b.status,
                         reason=b.reason or ('pre-assembly binding; footprint conformity is checked at assembly' if b.status == 'VALID' else ''),
                         contact_convention=c.contact.convention, contact_interface='NOT_MODELLED', notes=list(c.notes)))
    return dict(schema=CANDIDATES_SCHEMA, labels=list(LABELS), source=scope.provenance(), hierarchy=scope.hierarchy(),
                roi_um=list(roi), searched=found['searched'], unsearched=found['unsearched'], counts=found['counts'],
                rejected=found['rejected'], candidates=rows, short_ids=short, discovery_s=time.perf_counter() - t0,
                _cands=cands)


# ================================================================================================ pairs and preflight
def requested_pairs(cands_by_id, mode, *, reference=None, subset=None):
    """Unordered pairs of the request (ids). Exhaustive: all pairs of the subset (or of all candidates); role: every A x B
    of the access sets; map: reference to every other candidate of the subset."""
    ids = list(cands_by_id) if subset is None else [i for i in subset if i in cands_by_id]
    if mode == 'exhaustive':
        return list(itertools.combinations(ids, 2))
    if mode == 'map':
        if reference not in cands_by_id:
            raise ValueError('map mode needs a reference candidate of the current candidate set')
        return [(reference, i) for i in ids if i != reference]
    if mode == 'role':
        aa = [i for i in ids if cands_by_id[i].access_set == 'A']; bb = [i for i in ids if cands_by_id[i].access_set == 'B']
        return [(a, b) for a in aa for b in bb if a != b]
    raise ValueError(f'unknown evaluation mode {mode!r}')


def _meshed_area_um2(scope, bound):
    """(area um2, perimeter um) of every conductor island in the electrical components that hold a valid candidate
    (the assembled domain)."""
    from ..geometry.contact_footprints import QUANTUM_UM
    uf, islands, _ = scope.connectivity()
    comps = {b.component for b in bound if b.status in ('VALID', 'INACCESSIBLE')}
    a = p = 0.0
    for (lname, i) in uf.parent:
        if uf.find((lname, i)) in comps:
            a += islands[lname][i].area() * QUANTUM_UM * QUANTUM_UM; p += islands[lname][i].perimeter() * QUANTUM_UM
    return a, p


def preflight(scope, cands, cfg, pairs):
    """Workload and resource estimate BEFORE any assembly; returns a record with ok and the refusal reasons."""
    lim = limits_of(cfg)
    mode = cfg['evaluation']['mode']
    bound = bind(scope, cands)
    valid = [b for b in bound if b.status == 'VALID']
    used = {i for p in pairs for i in p}
    h = float(cfg['mesh_um'])
    a_mesh, p_mesh = _meshed_area_um2(scope, bound)
    a_fp = sum(b.area_um2 for b in valid)
    M = PREFLIGHT_MODEL
    rows = int(M['K_AREA'] * a_mesh / h ** 2 + M['K_PER'] * p_mesh / h + M['K_FOOT'] * a_fp / h ** 2)
    mem = int(M['BASE_BYTES'] + rows * M['BYTES_PER_ROW'])
    t_pair = M['T0_S'] + M['T_ROW_S'] * rows
    refusals = []
    n_c = len(used) if used else len(cands)
    if mode == 'exhaustive':
        if n_c > lim['exhaustive_candidates_max']:
            refusals.append(f'exhaustive evaluation of {n_c} candidates > {lim["exhaustive_candidates_max"]}: select a subset')
        if len(pairs) > lim['exhaustive_pairs_max']:
            refusals.append(f'{len(pairs)} unordered pairs > {lim["exhaustive_pairs_max"]}')
    elif mode == 'map':
        if n_c > lim['map_candidates_max']:
            refusals.append(f'map with {n_c} candidates > {lim["map_candidates_max"]}')
        if len(pairs) > lim['map_queries_max']:
            refusals.append(f'{len(pairs)} reference-to-candidate queries > {lim["map_queries_max"]}')
    elif len(pairs) > lim['role_queries_max']:
        refusals.append(f'{len(pairs)} role-restricted A x B queries > {lim["role_queries_max"]}')
    if not pairs:
        refusals.append('no pair is requested (check the evaluation mode, the access sets and the subset)')
    if rows > lim['mesh_nodes_max']:
        refusals.append(f'estimated {rows} mesh rows > {lim["mesh_nodes_max"]}: coarser mesh or a smaller layout scope')
    if mem > lim['preflight_memory_bytes']:
        refusals.append(f'estimated worker memory {mem / GIB:.2f} GiB > {lim["preflight_memory_bytes"] / GIB:.0f} GiB')
    est_s = len(pairs) * t_pair
    if est_s > lim['run_seconds']:
        refusals.append(f'estimated {est_s:.0f} s > {lim["run_seconds"]} s per run')
    return dict(ok=not refusals, refusals=refusals, mode=mode, candidates=len(cands), valid_candidates=len(valid),
                candidates_in_request=n_c, requested_pairs=len(pairs), electrical_solves_max=len(pairs),
                estimate=dict(rows=rows, memory_bytes=mem, seconds_per_pair=t_pair, seconds_total=est_s,
                              meshed_conductor_area_um2=a_mesh, meshed_perimeter_um=p_mesh, footprint_area_um2=a_fp, mesh_um=h,
                              model=dict(PREFLIGHT_MODEL), note='empirical estimate (not a measurement); the hard limits are '
                                                               'enforced again during the run'),
                limits=lim)


# ================================================================================================ evaluation
def _model(scope, cands, cfg, cache_dir, ledger=None, fixture=None, guard=None):
    from ..geometry.conforming import DEFAULT_BUDGET
    lim = limits_of(cfg)
    budget = replace(DEFAULT_BUDGET, max_total_nodes=min(DEFAULT_BUDGET.max_total_nodes, int(lim['mesh_nodes_max'])))
    cache = OperatorCache(cache_dir) if cache_dir else None
    h = float(cfg['mesh_um'])
    if cache is not None:
        m, ident = cache.get(scope, cands, h, budget=budget)
        if m is not None:
            m.timings_s = dict(m.timings_s, cache_hit=True)
            if ledger is not None:
                ledger.event('CACHE_HIT', fixture=fixture, identity=ident[:16], note='verified identity; no assembly charged')
            return m, True
    m = build_model(scope, cands, h, budget=budget, ledger=ledger, fixture=fixture)
    if guard is not None:
        guard.check()
    if cache is not None:
        cache.put(m)
    return m, False


class _Semi:
    """Production rule of probe_extraction for OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH (computed once per scope)."""

    def __init__(self, scope):
        self.scope = scope; self.uf = None
        st = scope.stack
        self.available = bool(st.semiconductor and st.semiconductor_cuts)

    def connected(self, a, b):
        if not self.available:
            return False
        if self.uf is None:
            from ..resistance.probe_extraction import _connectivity
            st = self.scope.stack
            semi_layers = dict(self.scope.layers, **{f'semi:{n}': g for n, g in st.semiconductor.items()})
            lowest = next(iter(st.conductors))
            semi_bridges = self.scope.bridges + [(g, f'semi:{s}', lowest, n) for n, g in st.semiconductor_cuts.items() for s in st.semiconductor]
            self.uf, _, _ = _connectivity(self.scope.lay, semi_layers, semi_bridges)
        ka = {self.uf.find(k) for k in a.islands}; kb = {self.uf.find(k) for k in b.islands}
        return bool(ka & kb)


def comparability_key(a, b):
    """Rankings are kept separate unless both footprints have the same layer (reference plane), footprint area and
    access resource (decision s.4)."""
    side = sorted([(a.gds, round(a.cand.area_um2, 6), a.cand.access_set or ''), (b.gds, round(b.cand.area_um2, 6), b.cand.access_set or '')])
    return json.dumps(side)


def evaluate(scope, cfg, cands, *, cache_dir=None, records_path=None, cancel_path=None, status=None, ledger=None, fixture=None,
             previous=None):
    """Assemble (or reuse) the common model and evaluate the requested pairs with M, streaming one JSON line per pair.
    previous: {(a, b): record} of an earlier run on the SAME operator identity; those pairs are reused, not re-solved."""
    status = status or (lambda text: None)
    lim = limits_of(cfg)
    guard = Guard(lim, cancel_path)
    ev = cfg['evaluation']
    by_id = {c.stable_id: c for c in cands}
    pairs = requested_pairs(by_id, ev['mode'], reference=ev.get('reference'), subset=ev.get('subset'))
    pf = preflight(scope, cands, cfg, pairs)
    out = dict(schema=RESULT_SCHEMA, labels=list(LABELS), quantity='PASSIVE_EFFECTIVE', semantics='PAIR_EQUIPOTENTIAL',
               backend=BACKEND, scope_statement=SCOPE_STATEMENT, source=scope.provenance(), configuration=_public_cfg(cfg),
               operator_digest=operator_digest(cfg, scope.sha256, scope.stack.provenance.get('profile_digest')),
               preflight=pf, mode=ev['mode'], reference=ev.get('reference'), records=[], completion='NOT_STARTED')
    if not pf['ok']:
        out.update(completion='REFUSED_PREFLIGHT', refusals=pf['refusals'])
        return out
    status(f'assembling the common mesh (estimated {pf["estimate"]["rows"]} rows)')
    t0 = time.perf_counter()
    model, hit = _model(scope, cands, cfg, cache_dir, ledger, fixture, guard)
    out['model'] = model.summary(); out['model']['cache_hit'] = hit; out['model']['build_s'] = time.perf_counter() - t0
    out['operator_identity'] = model.identity
    out['candidate_validity_after_assembly'] = {b.cand.stable_id: dict(validity=b.status, reason=b.reason,
                                                                       conformity=(b.conformity or {}).get('status'))
                                                for b in model.bound}
    labels_ = en.components(model.system.matrix)
    semi = _Semi(scope)
    prev = previous or {}
    fh = open(records_path, 'a', encoding='utf8') if records_path else None
    cancelled_reason = None
    try:
        for k, (ia, ib) in enumerate(pairs):
            a, b = model.candidate(ia), model.candidate(ib)
            key = (ia, ib)
            if cancelled_reason is None:
                if guard.cancelled():
                    cancelled_reason = 'cancelled by the user'
                else:
                    try:
                        guard.check()
                    except LimitExceeded as exc:
                        cancelled_reason = f'limit: {exc}'
            if cancelled_reason is not None:
                rec = dict(a=ia, b=ib, pair_class=None, status='CANCELLED', reason=cancelled_reason, method=None, R=None)
            elif key in prev and prev[key].get('operator_identity') == model.identity and prev[key]['status'] != 'CANCELLED':
                rec = dict(prev[key], reused=True)
            else:
                status(f'pair {k + 1} of {len(pairs)}')
                cls, st, why = en.classify(model, a, b, labels_)
                rec = dict(a=ia, b=ib, pair_class=cls, status=st, reason=why, method='M' if cls == 'VALID_DISTINCT' else None, R=None)
                if cls == 'VALID_DISTINCT':
                    r = en.direct_pair(model, a, b, ledger, fixture)
                    if r['status'] == 'OK':
                        rec.update(status='OK', R=r['R'], I_A=r['I_A'], I_B=r['I_B'], residual=r['residual'], solve_s=r['time_s'],
                                   n_free=r['n_free'], factor_nnz=r['factor_nnz'],
                                   terminal_balance=abs(r['I_A'] + r['I_B']) / abs(r['I_A']))
                    else:
                        rec.update(status='FAILED', reason=f"solver status {r['status']}", solve_s=r['time_s'])
                elif cls == 'ELECTRICALLY_EQUIVALENT':
                    rec['R'] = 0.0
                elif cls == 'DISCONNECTED':
                    rec['status'] = 'OPEN'
                    if semi.connected(a, b):
                        rec.update(status='OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH',
                                   reason='passive open; connected through Contact and a semiconductor layer of the profile (not modelled)')
                    else:
                        rec['reason'] = 'different electrical components (passive DISCONNECTED); semiconductor conduction is not modelled'
                rec['operator_identity'] = model.identity
                rec['comparability'] = comparability_key(a, b)
            rec['index'] = k
            out['records'].append(rec)
            if fh is not None:
                fh.write(json.dumps(rec, default=float) + '\n'); fh.flush()
    finally:
        if fh is not None:
            fh.close()
    out['completion'] = 'COMPLETE' if cancelled_reason is None else ('CANCELLED' if cancelled_reason.startswith('cancelled') else 'LIMIT')
    out['cancel_reason'] = cancelled_reason
    out['peak_additional_rss_bytes'] = guard.peak_add
    out['wall_s'] = time.time() - guard.t0
    out.update(summarise(out['records'], float(cfg.get('tie_rel_tolerance') or 0.0), len(pairs)))
    return out


def summarise(records, tol, n_requested):
    """Coverage accounting and rankings (OK records only, one ranking per comparability group)."""
    counts = {}
    for r in records:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    solves = sum(1 for r in records if r.get('method') == 'M' and not r.get('reused') and r['status'] in ('OK', 'FAILED'))
    reused = sum(1 for r in records if r.get('reused'))
    groups = {}
    for r in records:
        if r['status'] == 'OK':
            groups.setdefault(r.get('comparability', ''), []).append(r)
    rankings = []
    for key, recs in groups.items():
        rk = en.rank(recs, tol)
        rankings.append(dict(comparability=json.loads(key) if key else None, n=len(recs), near_tie_groups=rk['near_tie_groups'],
                             ranked=[dict(rank=x['rank'], a=x['a'], b=x['b'], R=x['R'], tie_group=x['tie_group'],
                                          order_resolved=x['order_resolved']) for x in rk['ranked']]))
    coverage = dict(requested_pairs=n_requested, attempted_classifications=sum(1 for r in records if r['status'] != 'CANCELLED'),
                    electrical_solves=solves, reused_from_earlier_run=reused, by_status=counts,
                    cancelled=counts.get('CANCELLED', 0), ranked=counts.get('OK', 0),
                    not_ranked={k: v for k, v in counts.items() if k != 'OK'},
                    complete=counts.get('CANCELLED', 0) == 0 and len(records) == n_requested)
    return dict(coverage=coverage, rankings=rankings, tie_rel_tolerance=tol, tie_basis=TIE_BASIS,
                ranking_note='Rankings contain OK records only; refused, open, equivalent, failed and cancelled queries are '
                             'listed separately and never ranked. Groups with different footprint area, layer or access set '
                             'are ranked separately.')


def read_records(path):
    out = []
    p = Path(path)
    if not p.is_file():
        return out
    for line in p.read_text(encoding='utf8').splitlines():
        try:
            out.append(json.loads(line))
        except Exception:                      # a partially written last line of a killed worker
            continue
    return out


def _public_cfg(cfg):
    return json.loads(json.dumps(cfg, default=str))


# ================================================================================================ selected pair
def free_marker_layers(scope, n, start=9100):
    """n layer numbers (datatype 0) that hold no shape in the source and are no layer of the profile."""
    used = set()
    ly = scope.lay.loader.layout
    for li in ly.layer_indexes():
        info = ly.get_info(li); used.add((info.layer, info.datatype))
    st = scope.stack
    for g in [c.gds for c in st.conductors.values()] + [k.gds for k in st.cuts.values()] + list(st.semiconductor.values()) \
            + list(st.semiconductor_cuts.values()):
        used.add(layer_tuple(g))
    out, k = [], start
    while len(out) < n:
        if (k, 0) not in used:
            out.append(f'{k}/0')
        k += 1
    return out


def derived_copy(scope, cands, dest):
    """Copy of the analysed source with each footprint written as one polygon on a free marker layer (the source file
    is read only; only the copy is written)."""
    import klayout.db as kdb
    ly = kdb.Layout(); ly.read(str(scope.path))
    top = ly.cell(scope.cell_name)
    layers = free_marker_layers(scope, len(cands))
    mk = {}
    for c, m in zip(cands, layers):
        l, d = (int(x) for x in m.split('/'))
        top.shapes(ly.layer(l, d)).insert(kdb.DPolygon([kdb.DPoint(x, y) for x, y in c.footprint]))
        mk[c.stable_id] = m
    opt = kdb.SaveLayoutOptions(); opt.write_context_info = False
    try:
        opt.gds2_write_timestamps = False
    except Exception:
        pass
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    ly.write(str(dest), opt)
    return dict(path=str(dest), sha256=hashlib.sha256(Path(dest).read_bytes()).hexdigest(), markers=mk, cell=scope.cell_name)


def selected_pair(scope, cfg, cands, a_id, b_id, *, cache_dir=None, workdir=None, production=True, ledger=None, fixture=None,
                  status=None, cancel_path=None):
    """Field reconstruction of one pair on the common mesh (one M solve) and, optionally, the production manual
    extraction of the same footprints on a derived copy. The two results are reported separately."""
    status = status or (lambda text: None)
    guard = Guard(limits_of(cfg), cancel_path)
    model, hit = _model(scope, cands, cfg, cache_dir, ledger, fixture, guard)
    a, b = model.candidate(a_id), model.candidate(b_id)
    labels_ = en.components(model.system.matrix)
    cls, st, why = en.classify(model, a, b, labels_)
    rec = dict(schema=PAIR_SCHEMA, labels=list(LABELS), scope_statement=SCOPE_STATEMENT, source=scope.provenance(),
               configuration=_public_cfg(cfg), operator_identity=model.identity, cache_hit=hit, a=a_id, b=b_id,
               pair_class=cls, status=st, reason=why, common_mesh=None, production=None, fields=None)
    if cls != 'VALID_DISTINCT':
        return rec, None, None
    status('selected pair: M solve on the common mesh and field reconstruction')
    r = en.direct_pair(model, a, b, ledger, fixture, keep_potential=True)
    if r['status'] != 'OK':
        rec['status'] = 'FAILED'; rec['reason'] = f"solver status {r['status']}"
        return rec, None, None
    cons = en.conservation_checks(model, a, b, r['v'])
    cur = float(cfg.get('current_ma') or 0.0) * 1e-3 or None
    fs, ia = en.field_solution(model, a, b, r['v'], scope.stack, current_a=cur)
    lay_loss = {}
    p_tri, p_via = cons['p_tri'], cons['p_via']
    tl = _triangle_layers(model)
    for g in sorted(set(tl)):
        lay_loss[g] = float(p_tri[np.asarray(tl) == g].sum())
    ptot = float(p_tri.sum() + p_via.sum())
    rec['common_mesh'] = dict(R_ohm=r['R'], residual=r['residual'], kcl_free_rows_normalised=cons['kcl_free_rows_normalised'],
                              terminal_balance=cons['terminal_balance'], energy_residual_relative=cons['energy_residual_relative'],
                              rows=model.n, triangles=model.summary()['triangles'], mesh_um=model.mesh['mesh_size_um'])
    rec['loss_contributions'] = dict(note='excitation-dependent loss contributions of THIS pair excitation (P_part / P_total); '
                                          'not intrinsic layer or route resistances',
                                     per_layer={g: v / ptot for g, v in lay_loss.items()}, vias=float(p_via.sum()) / ptot)
    rec['fields'] = dict(field_id=fs.field_id, physical=fs.physical, excitation=fs.excitation,
                         raw_maxima={g: dict(K_a_per_um=m['K_a_per_um'], J_a_per_um2=m['J_a_per_um2'], flags=m['flags'])
                                     for g, m in fs.raw_maxima().items()},
                         volume_current='AVAILABLE' if all(c.thickness_um for c in scope.stack.conductors.values()) else
                         'NOT_AVAILABLE for layers without a documented thickness (sheet current K stays available)')
    prod_fs = None
    if production:
        guard.check()
        if guard.cancelled():
            rec['production'] = dict(status='CANCELLED'); return rec, fs, None
        status('selected pair: production manual extraction on a derived copy')
        from ..resistance.probe_extraction import ProbeSpec, extract_probe_resistance
        dest = Path(workdir or cache_dir or '.') / f'verify_{a_id[:9]}_{b_id[:9]}.gds'
        dc = derived_copy(scope, [a.cand, b.cand], dest)
        if ledger is not None:
            ledger.charge('production_manual_total', fixture=fixture, note=f'{a_id[:9]} {b_id[:9]} h={cfg["mesh_um"]}')
        t0 = time.perf_counter()
        exc = {'current_a': cur} if cur else None
        p = extract_probe_resistance(dc['path'], scope.stack, ProbeSpec(dc['markers'][a_id], a.layer_name),
                                     ProbeSpec(dc['markers'][b_id], b.layer_name), cell_name=scope.cell_name,
                                     mesh_size_um=float(cfg['mesh_um']), excitation=exc, keep_fields=True)
        prod = dict(status=p['status'], wall_s=time.perf_counter() - t0, derived_copy=dict(dc, path=Path(dc['path']).name),
                    note='production manual extraction (probe_extraction) with the same footprints, layers, profile and mesh '
                         'size on its own mesh (only these two footprints seed it)')
        if p['status'] == 'OK':
            prod.update(R_ohm=p['resistance']['R_eff_ohm'], triangles=p['numerics']['triangles'],
                        kcl=p['conservation']['kcl_free_node_normalised'])
            prod['measured_relative_difference'] = (r['R'] - prod['R_ohm']) / prod['R_ohm']
            prod['difference_note'] = ('measured difference between two discretisations (common mesh refined around every '
                                       'candidate vs. production mesh with two electrodes); not by itself a proven '
                                       'discretisation error')
            prod_fs = p.get('_field')
        else:
            prod['diagnostics'] = [str(x)[:200] for x in p.get('diagnostics', [])][:3]
        rec['production'] = prod
    return rec, fs, prod_fs


def _triangle_layers(model):
    out = []
    for blk in model.system.element_blocks:
        out += [blk['layer']] * len(blk['tri'])
    return out


# ================================================================================================ exports
def candidates_table(disc):
    """Machine-readable candidate table (JSON-ready; the internal Candidate objects are dropped)."""
    return {k: v for k, v in disc.items() if not k.startswith('_')}


def pair_table_csv(result, short=None):
    short = short or {}
    cols = ['index', 'a', 'b', 'a_short', 'b_short', 'pair_class', 'status', 'R_ohm', 'residual', 'terminal_balance', 'reason']
    lines = [','.join(cols)]
    for r in result.get('records', []):
        row = [r.get('index'), r['a'], r['b'], short.get(r['a'], ''), short.get(r['b'], ''), r.get('pair_class') or '', r['status'],
               '' if r.get('R') is None else repr(float(r['R'])), '' if r.get('residual') is None else f"{r['residual']:.3e}",
               '' if r.get('terminal_balance') is None else f"{r['terminal_balance']:.3e}", (r.get('reason') or '').replace(',', ';')]
        lines.append(','.join(str(x) for x in row))
    return '\n'.join(lines) + '\n'


def resistance_matrix(result, ids):
    """Symmetric matrix over ids (None = not OK / not requested). Diagonal None (a footprint with itself is undefined)."""
    pos = {i: k for k, i in enumerate(ids)}
    m = [[None] * len(ids) for _ in ids]
    st = [[None] * len(ids) for _ in ids]
    for r in result.get('records', []):
        if r['a'] in pos and r['b'] in pos:
            i, j = pos[r['a']], pos[r['b']]
            st[i][j] = st[j][i] = r['status']
            if r['status'] == 'OK':
                m[i][j] = m[j][i] = r['R']
    return dict(ids=ids, R_ohm=m, status=st, labels=list(LABELS))


def resistance_map(result, disc):
    """Discrete values per evaluated candidate footprint relative to the reference (no interpolation)."""
    rows = {c['stable_id']: c for c in disc['candidates']}
    ref = result.get('reference')
    out = []
    for r in result.get('records', []):
        other = r['b'] if r['a'] == ref else r['a']
        c = rows.get(other, {})
        out.append(dict(candidate=other, short=c.get('short'), layer=c.get('layer'), gds=c.get('gds'), footprint_um=c.get('footprint_um'),
                        status=r['status'], R_ohm=r.get('R') if r['status'] == 'OK' else None))
    return dict(reference=ref, reference_short=rows.get(ref, {}).get('short'), entries=out, labels=list(LABELS),
                interpolation='none: values belong to the evaluated footprints only')


# ================================================================================================ candidate transport
def cand_to_dict(c):
    """Exact, JSON-ready transport of a Candidate (the worker evaluates exactly the previewed candidates)."""
    return dict(layer=list(c.layer), footprint=[list(p) for p in c.footprint], origin=c.origin, cell=c.cell,
                source_revision=c.source_revision, transform=list(c.transform), access_set=c.access_set,
                accessible=c.accessible, verification=c.verification, notes=list(c.notes),
                contact=dict(convention=c.contact.convention, interface_resistance_ohm=c.contact.interface_resistance_ohm,
                             interface_source=c.contact.interface_source), stable_id=c.stable_id)


def cand_from_dict(d):
    from .contract import ContactModel
    c = Candidate(layer=tuple(d['layer']), footprint=tuple(tuple(p) for p in d['footprint']), origin=d['origin'], cell=d['cell'],
                  source_revision=d['source_revision'], transform=tuple(d['transform']), access_set=d.get('access_set'),
                  accessible=d.get('accessible', True), verification=d.get('verification', 'CANDIDATE'), notes=tuple(d.get('notes', ())),
                  contact=ContactModel(**d['contact']))
    if d.get('stable_id') and c.stable_id != d['stable_id']:
        raise ValueError(f"candidate transport changed the identity ({d['stable_id']} -> {c.stable_id})")
    return c
